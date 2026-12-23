"""Observation layer over pyte, for measuring bottom-toolbar visibility.

Replaces the revision-2 harness, whose three defects are documented in README.md.
Design follows review r2:

- CPR is answered when the parser processes the query, using the cursor position at
  that moment. pyte's ``Screen.report_device_status`` already does exactly this and
  calls ``write_process_input``, so the correct fix is to supply that callback rather
  than to scan transport reads for ``\\x1b[6n``.
- Presence is recorded after each screen operation, so an erase and its redraw inside
  a single read are both observed.
- Consecutive ``draw`` calls are coalesced into one observation at the end of the run.
  Text callbacks batch differently depending on how bytes arrive, so sampling per draw
  would make the observation sequence depend on transport chunking -- exactly the
  dependency this layer exists to remove. Chunk-invariance is asserted by a control.
- Visibility state is carried by the caller across windows; nothing here reseeds it.
- Unrecognized sequences are recorded. pyte routes them to ``listener.debug``, which is
  a noop by default, so an ignored sequence would otherwise silently omit whatever
  layout effect it carried. Recording them here means no second decoder is needed; the
  caller decides whether a run is inconclusive.
"""

from __future__ import annotations

import pyte
import pyte.modes as mo

# Screen methods that change what is displayed. Collected from the sequences pyte's
# parser dispatches, so the layer observes an operation even if pyte adds handlers.
_DISPATCHED = {"draw"} | {
    name for table in ("csi", "escape", "basic", "sharp", "percent") for name in getattr(pyte.Stream, table, {}).values()
}

# Modes pyte actually implements. Private modes are stored shifted left by 5, matching
# Screen.set_mode(); anything else is dispatched but carries no semantics.
_IMPLEMENTED_PRIVATE_MODES = {mo.DECTCEM, mo.DECSCNM, mo.DECOM, mo.DECAWM, mo.DECCOLM}
_IMPLEMENTED_MODES = {mo.LNM, mo.IRM}
# Private modes whose omission cannot change the screen model this gate observes:
# input encodings and presentation hints. Everything else is treated as layout
# affecting, conservatively, including the alternate-screen family.
_BENIGN_PRIVATE_MODES = {
    1,  # DECCKM: cursor-key input encoding, not the screen buffer
    12,  # cursor blink
    1000,
    1002,
    1003,
    1004,
    1005,
    1006,
    1015,  # mouse reporting / focus events
    2004,  # bracketed paste
    2026,  # synchronized output: affects presentation, not the buffer model
}
_CSI_PARAMS = set("0123456789;:<=>?")
_CSI_INTERMEDIATES = set(" !\"#$%&'()*+,-./")


def audit_sequences(data: bytes) -> list[tuple[str, str]]:
    """Report control sequences pyte will not apply, or applies without semantics.

    pyte's ``debug`` endpoint does not see every such sequence: it silently skips
    CSI sequences carrying intermediate bytes (DECERA, for example), and it accepts
    mode parameters it does not implement (the alternate screen). Recording ``debug``
    alone therefore leaves layout-affecting omissions invisible, which is the
    concrete parser limitation that justifies scanning the byte stream here.

    The scan runs over the whole accumulated stream rather than incrementally, so it
    cannot be confused by a sequence split across reads.
    """
    findings: list[tuple[str, str]] = []

    # Enforce the input contract at the encoding layer. Scanning Latin-1 for ESC is
    # not enough: pyte decodes UTF-8, so C2 9B becomes U+009B and is treated as CSI,
    # reaching the same omissions an ESC-only scan cannot see.
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        findings.append(("layout", f"stream is not valid UTF-8 at byte {exc.start}: {exc.reason}; audit cannot be trusted"))
        # Audit what is decodable so other findings are still surfaced.
        text = data.decode("utf-8", "replace")

    # Under the ESC-only contract a decoded C1 control must never appear: pyte would
    # act on it as a sequence introducer while this audit models only ESC.
    for index, char in enumerate(text):
        if "\x80" <= char <= "\x9f":
            findings.append(
                ("layout", f"decoded C1 control U+{ord(char):04X} at offset {index} is outside the ESC-only contract")
            )

    i, n = 0, len(text)
    while i < n:
        if text[i] != "\x1b":
            i += 1
            continue
        if i + 1 >= n:
            findings.append(("layout", "truncated ESC at end of stream"))
            break
        kind = text[i + 1]
        if kind == "[":
            j = i + 2
            while j < n and text[j] in _CSI_PARAMS:
                j += 1
            params = text[i + 2 : j]
            k = j
            while k < n and text[k] in _CSI_INTERMEDIATES:
                k += 1
            intermediates = text[j:k]
            if k >= n:
                findings.append(("layout", f"truncated CSI {params!r}"))
                break
            final = text[k]
            if intermediates:
                findings.append(("layout", f"CSI with intermediates skipped by parser: {params + intermediates + final!r}"))
            elif final not in pyte.Stream.csi:
                findings.append(("layout", f"CSI final not implemented: {final!r}"))
            elif final in "hl":
                private = params.startswith("?")
                raw = params[1:] if private else params
                for part in raw.split(";"):
                    if not part.strip():
                        continue
                    try:
                        mode = int(part)
                    except ValueError:
                        findings.append(("layout", f"unparsable mode parameter: {part!r}"))
                        continue
                    value = mode << 5 if private else mode
                    pool = _IMPLEMENTED_PRIVATE_MODES if private else _IMPLEMENTED_MODES
                    if value not in pool:
                        benign = private and mode in _BENIGN_PRIVATE_MODES
                        findings.append(
                            (
                                "benign" if benign else "layout",
                                f"mode dispatched without semantics: {'?' if private else ''}{mode}{final}",
                            )
                        )
            i = k + 1
            continue
        if kind == "]":
            # Match pyte's boundaries exactly. It returns to normal parsing straight
            # after OSC R / OSC P (palette, unimplemented), so anything following is
            # a real sequence; consuming to BEL here would hide it. Every other OSC
            # runs to BEL or ST and must actually be terminated.
            if i + 2 >= n:
                findings.append(("layout", "unfinished OSC at end of stream"))
                break
            code = text[i + 2]
            if code in "PR":
                findings.append(("layout", f"OSC {code} (palette) is not modelled; parsing resumes immediately after it"))
                i += 3
                continue
            # pyte consumes the command character separately; the body starts after
            # it. Scanning from the command character pairs a control character there
            # with the next byte, losing the real terminator.
            j = i + 3
            terminated = False
            while j < n:
                if text[j] == "\x07":
                    j += 1
                    terminated = True
                    break
                if text[j] == "\x1b":
                    if j + 1 < n and text[j + 1] == "\\":
                        j += 2
                        terminated = True
                        break
                    # A bare ESC inside an OSC is not a terminator; pyte pairs it
                    # with the next character, so an unpaired one is unfinished.
                    if j + 1 >= n:
                        break
                    j += 2
                    continue
                j += 1
            if not terminated:
                findings.append(("layout", "unterminated OSC at end of stream"))
                break
            body = text[i + 3 : j]
            if code in "012":
                findings.append(("benign", f"OSC title/icon not applied to the screen model: {body[:20]!r}"))
            else:
                # Conservative restriction: only the OSC commands modelled here are
                # accepted. Anything else is reported rather than assumed harmless.
                findings.append(("layout", f"unsupported OSC command {code!r} (body {body[:20]!r})"))
            i = j
            continue

        if kind == "#":
            if i + 2 >= n:
                findings.append(("layout", "unfinished ESC # sequence at end of stream"))
                break
            if text[i + 2] not in pyte.Stream.sharp:
                findings.append(("layout", f"ESC # final not implemented: {text[i + 2]!r}"))
            i += 3
            continue
        if kind in "P_^X":
            findings.append(("layout", f"string sequence not implemented: ESC {kind}"))
            j = text.find("\x1b\\", i)
            i = (j + 2) if j != -1 else n
            continue
        if kind == "%":
            # Supported input contract: UTF-8 with 7-bit, ESC-introduced sequences.
            # Selecting another charset makes 0x9b act as CSI, which this audit does
            # not model, so such a stream is outside the contract and gates rather
            # than being silently half-audited.
            if i + 2 >= n:
                findings.append(("layout", "unfinished ESC % sequence at end of stream"))
                break
            selector = text[i + 2]
            if selector != "G":  # ESC % G selects UTF-8, which is the contract
                findings.append(
                    ("layout", f"stream leaves the supported input contract: ESC % {selector!r} selects a non-UTF-8 charset")
                )
            i += 3
            continue
        if kind in "()*+":
            if i + 2 >= n:
                findings.append(("layout", f"unfinished ESC {kind} sequence at end of stream"))
                break
            i += 3
            continue
        if kind not in pyte.Stream.escape:
            findings.append(("layout", f"ESC final not implemented: {kind!r}"))
        i += 2
    return findings


def band_markers(marker: str, band_rows: int) -> list[str]:
    """What each row of a toolbar of this height shows, from its first row down.

    A toolbar of one row shows the marker. Each row of a taller one has a number after it, so that a
    row which is lost, or drawn where another belongs, is not taken for the one which is still there.
    """
    if band_rows == 1:
        return [marker]
    return [f"{marker}{number}" for number in range(1, band_rows + 1)]


class ObservedTerminal:
    """A pyte screen that records toolbar presence after every screen operation.

    The toolbar is present only while every one of its rows is.
    """

    def __init__(self, rows: int, cols: int, marker: str, on_reply=None, band_rows: int = 1) -> None:
        self.rows = rows
        self.cols = cols
        self.markers = band_markers(marker, band_rows)
        self.screen = pyte.Screen(cols, rows)
        self.observations: list[tuple[str, bool, int | None]] = []
        self.cpr_replies: list[bytes] = []
        self.debug_events: list[str] = []
        self._raw = bytearray()
        self._on_reply = on_reply
        self._depth = 0

        # Answer CPR at parse time. pyte computes the position from the live cursor.
        self.screen.write_process_input = self._on_process_input
        self.screen.debug = self._on_unsupported

        # Wrap before building the stream: pyte binds its dispatch table to the
        # listener's methods when the stream is constructed, so instrumentation
        # added afterwards is bypassed for every sequence it dispatches directly.
        for name in sorted(_DISPATCHED):
            method = getattr(self.screen, name, None)
            if callable(method):
                setattr(self.screen, name, self._wrap(name, method))

        self.stream = pyte.ByteStream(self.screen)

    # -- instrumentation -------------------------------------------------------

    def _on_process_input(self, data: str) -> None:
        reply = data.encode()
        self.cpr_replies.append(reply)
        if self._on_reply is not None:
            # Delivered as the parser produces it, so the reply describes the
            # cursor at query time even when more bytes follow in the same read.
            self._on_reply(reply)

    def _on_unsupported(self, *args, **kwargs) -> None:
        """Record a sequence pyte routed to its unrecognized-sequence endpoint."""
        self.debug_events.append(repr((args, kwargs)))

    @property
    def unsupported(self) -> list[str]:
        """Everything pyte will not apply: its debug events plus the stream audit."""
        return self.debug_events + [f"[{sev}] {msg}" for sev, msg in audit_sequences(bytes(self._raw))]

    @property
    def layout_risks(self) -> list[str]:
        """Only the omissions that could change the screen model this gate observes.

        Ignored input-encoding and presentation hints (mouse reporting, bracketed
        paste, synchronized output, window title) cannot alter the buffer, so they
        are reported but do not make a run inconclusive.
        """
        return self.debug_events + [msg for sev, msg in audit_sequences(bytes(self._raw)) if sev == "layout"]

    def gate_status(self) -> str:
        """The acceptance decision this gate makes for the stream seen so far.

        Exposed so the decision itself is testable, rather than only the finding
        lists that feed it.
        """
        return "inconclusive-unsupported-sequences" if self.layout_risks else "ok"

    def _wrap(self, name: str, method):
        if name == "draw":

            def wrapped_draw(data, *args, **kwargs):
                # Normalize printable text to decoded code points: apply and observe
                # one at a time. This is partition-invariant (pyte batches draw()
                # according to the input chunking) and, unlike deferring a batched
                # draw until the next operation, it observes the draw against the
                # screen that draw produced rather than a later, possibly erased one.
                if self._depth:
                    return method(data, *args, **kwargs)
                result = None
                for code_point in data:
                    self._depth += 1
                    try:
                        result = method(code_point, *args, **kwargs)
                    finally:
                        self._depth -= 1
                    self._record("draw")
                return result

            return wrapped_draw

        def wrapped(*args, **kwargs):
            # Screen methods call each other: erase_in_display() clears the rows and
            # then calls erase_in_line(). Only the outermost call is a parser
            # operation; recording the inner one would credit a display erase to a
            # line erase, since it runs after the outer call already cleared.
            self._depth += 1
            try:
                result = method(*args, **kwargs)
            finally:
                self._depth -= 1
            if self._depth == 0:
                self._record(name)
            return result

        return wrapped

    def _record(self, op: str) -> None:
        row = self.marker_row()
        self.observations.append((op, row is not None, row))

    # -- public API ------------------------------------------------------------

    def feed(self, data: bytes) -> None:
        """Parse bytes, recording an observation after each screen operation."""
        self._raw += data
        self.stream.feed(data)

    def reset_observations(self) -> None:
        """Start a new observation window. Visibility state is the caller's to carry."""
        self.observations = []

    def row_text(self, y: int) -> str:
        return "".join(self.screen.buffer[y][x].data for x in range(self.cols))

    def screen_text(self) -> list[str]:
        return [self.row_text(y) for y in range(self.rows)]

    def marker_row(self) -> int | None:
        """Row index of the toolbar's first row, or None unless all of its rows are on screen, in order."""
        for y in range(self.rows - len(self.markers) + 1):
            if all(marker in self.row_text(y + offset) for offset, marker in enumerate(self.markers)):
                return y
        return None

    def visible(self) -> bool:
        return self.marker_row() is not None

    def disappearances(self, since_present: bool) -> list[str]:
        """Operations that took the bar from present to absent, in order.

        The caller carries `since_present` across windows so a bar that vanished
        earlier and stayed absent is not re-counted on every later window.

        Returning the causing operations rather than a bare count keeps two very
        different events distinguishable: a full-screen erase that wipes the bar,
        versus the bar's own row being rewritten during a routine refresh. The
        latter also registers here, because this gate is deliberately conservative
        about transient erasure -- it does not model a physical terminal's
        presentation timing, where a wipe and its repaint in one write batch may
        never be shown to the user.
        """
        causes = []
        previous = since_present
        for op, present, _ in self.observations:
            if previous and not present:
                causes.append(op)
            previous = present
        return causes
