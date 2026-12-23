"""Negative controls for the observation layer (stage 0).

These are the harness's own tests. Run them before trusting any measurement:

    uv run --with pyte python controls.py

Each control targets a defect found in the revision-2 harness by review r2.
"""

import random
import shutil
import sys
from pathlib import Path as _Path

import pyte

# Never import a cached compile of the observer. Restoring obs.py from a backup can
# leave a .pyc whose size and mtime still match, so a mutated build would be silently
# reused and a mutation test would report the wrong result. sys.dont_write_bytecode
# only stops *writing* caches, so existing ones must be removed before the import.
sys.dont_write_bytecode = True
shutil.rmtree(_Path(__file__).resolve().parent / "__pycache__", ignore_errors=True)

from obs import ObservedTerminal  # noqa: E402

ROWS, COLS, MARKER = 6, 40, "BAR"

# Draw the bar on the last row, erase the whole display, then draw it again --
# all of which a single PTY read can contain.
ERASE_AND_RESTORE = b"\x1b[%d;1H" % ROWS + MARKER.encode() + b"\x1b[H\x1b[J" + b"\x1b[%d;1H" % ROWS + MARKER.encode()

# A cursor-position query followed by a cursor move, in one chunk. The reply must
# describe where the cursor was when the query was parsed, not where it ended up.
QUERY_THEN_MOVE = b"\x1b[3;7H\x1b[6n\x1b[1;1H"


SENTINEL = "SENTINEL"
SENTINEL_SEQ = b"\x1b[2;1H" + SENTINEL.encode()
DECERA = b"\x1b[1;1;6;40$z"
CHUNKINGS = (
    ("whole", lambda d: [d]),
    ("bytewise", lambda d: [d[i : i + 1] for i in range(len(d))]),
    ("chunk17", lambda d: [d[i : i + 17] for i in range(0, len(d), 17)]),
)


def _plain_render(data: bytes) -> list[str]:
    """Render on a fresh, uninstrumented pyte screen."""
    screen = pyte.Screen(COLS, ROWS)
    pyte.ByteStream(screen).feed(data)
    return ["".join(screen.buffer[y][x].data for x in range(COLS)) for y in range(ROWS)]


def control_erase_and_restore_is_detected() -> str:
    """An erase and its redraw inside one read must both be observed."""
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(ERASE_AND_RESTORE)
    states = [present for _, present, _ in term.observations]
    if True not in states:
        return f"FAIL: bar never observed present; states={states}"
    if False not in states:
        return f"FAIL: intermediate erasure not observed; states={states}"
    first_true = states.index(True)
    if False not in states[first_true:]:
        return f"FAIL: erasure not observed after the bar appeared; states={states}"
    return "pass"


def _three_row_band() -> tuple[ObservedTerminal, list[bytes]]:
    """A terminal which is watched for a toolbar of three rows, and what draws each of them in its place."""
    term = ObservedTerminal(ROWS, COLS, MARKER, band_rows=3)
    draw = [b"\x1b[%d;1H%s" % (ROWS - 2 + index, marker.encode()) for index, marker in enumerate(term.markers)]
    return term, draw


def control_every_row_of_the_band_is_watched() -> str:
    """A toolbar of three rows is there while all of them are, and gone when any one is erased."""
    for lost in range(3):
        term, draw = _three_row_band()
        term.feed(draw[0] + draw[1])
        if term.visible():
            return "FAIL: two rows were taken for a toolbar of three"
        term.feed(draw[2])
        if not term.visible():
            return "FAIL: the whole toolbar was not observed"
        term.reset_observations()
        term.feed(b"\x1b[%d;1H\x1b[2K" % (ROWS - 2 + lost))
        if term.disappearances(since_present=True) != ["erase_in_line"]:
            return f"FAIL: the loss of row {lost + 1} was not observed"
    return "pass"


def control_rows_of_the_band_keep_their_order() -> str:
    """Rows drawn in each other's places are not the toolbar."""
    term, draw = _three_row_band()
    term.feed(b"".join(draw))
    if term.marker_row() != ROWS - 3:
        return f"FAIL: the toolbar was observed on row {term.marker_row()}, not {ROWS - 3}"
    term.feed(b"\x1b[%d;1H%s" % (ROWS - 2, term.markers[1].encode()) + b"\x1b[%d;1H%s" % (ROWS - 1, term.markers[0].encode()))
    if term.visible():
        return "FAIL: a toolbar with two of its rows swapped was taken for the toolbar"
    return "pass"


def control_cpr_uses_position_at_query_time() -> str:
    """A query followed by a move in the same chunk must get the pre-move position."""
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(QUERY_THEN_MOVE)
    if term.cpr_replies != [b"\x1b[3;7R"]:
        return f"FAIL: expected [b'\\x1b[3;7R'], got {term.cpr_replies}"
    return "pass"


def _run(stream: bytes, chunks: str) -> tuple[list, list]:
    term = ObservedTerminal(ROWS, COLS, MARKER)
    if chunks == "whole":
        term.feed(stream)
    elif chunks == "bytes":
        for i in range(len(stream)):
            term.feed(stream[i : i + 1])
    else:
        rng = random.Random(1234)
        i = 0
        while i < len(stream):
            n = rng.randint(1, 7)
            term.feed(stream[i : i + n])
            i += n
    return term.observations, term.cpr_replies


def control_observations_are_chunk_invariant() -> str:
    """Identical bytes must yield identical observations and replies, however chunked."""
    stream = ERASE_AND_RESTORE + QUERY_THEN_MOVE + b"\x1b[%d;1H" % ROWS + b"BARBARBAR"
    whole = _run(stream, "whole")
    per_byte = _run(stream, "bytes")
    random_chunks = _run(stream, "random")
    if whole[0] != per_byte[0]:
        return f"FAIL: observations differ whole vs byte-by-byte\n  whole={whole[0]}\n  bytes={per_byte[0]}"
    if whole[0] != random_chunks[0]:
        return f"FAIL: observations differ whole vs random chunks\n  whole={whole[0]}\n  random={random_chunks[0]}"
    if not (whole[1] == per_byte[1] == random_chunks[1]):
        return f"FAIL: CPR replies differ: {whole[1]} {per_byte[1]} {random_chunks[1]}"
    return "pass"


def control_disappearance_is_attributed_to_the_outer_operation() -> str:
    """An inner helper call must not be credited with the outer operation's effect.

    pyte's Screen.erase_in_display() clears the rows itself and then calls
    self.erase_in_line(). Instrumenting instance methods sees the inner call, so a
    full-display erase gets misreported as a line erase unless re-entrant calls are
    suppressed.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(b"\x1b[%d;1H" % ROWS + MARKER.encode() + b"\x1b[1;1H")
    if not term.visible():
        return "FAIL: setup did not draw the bar"
    before = term.visible()
    term.reset_observations()
    term.feed(b"\x1b[J")  # erase from cursor to end of display
    causes = term.disappearances(since_present=before)
    if causes != ["erase_in_display"]:
        return f"FAIL: expected ['erase_in_display'], got {causes}"
    return "pass"


def control_draw_is_observed_before_the_next_operation() -> str:
    """A draw must be observed against the screen it produced, not a later one.

    Reviewer probe: move to the last row, draw the bar, erase the display. If the
    pending draw is only recorded when the next control operation is applied, the
    draw's observation sees the already-erased screen, the bar is never observed
    present, and the erase reports no disappearance at all.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    # Erase the whole display (CSI 2 J) so the erase covers the bar with no
    # intervening operation between the draw and the erase -- an intervening
    # operation would give a deferred draw a chance to record before the erase.
    term.feed(b"\x1b[%d;1H" % ROWS + MARKER.encode() + b"\x1b[2J")
    states = [present for _, present, _ in term.observations]
    if True not in states:
        return f"FAIL: draw never observed against the screen it produced; states={states}"
    causes = term.disappearances(since_present=False)
    if not causes:
        return f"FAIL: erase reported no disappearance; states={states}"
    if term.visible():
        return "FAIL: bar still on screen after the erase; probe does not cover it"
    return "pass"


# Sequences that exercise the cases where per-code-point application could diverge
# from batched application: wrapping past the last column, wide characters, and
# combining characters.
EQUIVALENCE_CASES = {
    "plain": b"\x1b[1;1Hhello world",
    "wrapping": b"\x1b[1;1H" + b"x" * (COLS + 12),
    "wide_chars": b"\x1b[2;1H" + "\u754c\u754c\u754c ok".encode(),
    "combining": b"\x1b[3;1H" + "e\u0301a\u0300 done".encode(),
    "wrap_wide": b"\x1b[4;%dH" % (COLS - 2) + "\u754c\u754c".encode(),
}


def control_instrumented_screen_matches_a_plain_one() -> str:
    """Normalizing draws to code points must not change the resulting screen.

    Applying text one code point at a time is only a valid normalization if the
    screen ends in the same state as batched application would produce.
    """
    for name, data in EQUIVALENCE_CASES.items():
        observed = ObservedTerminal(ROWS, COLS, MARKER)
        observed.feed(data)

        plain_screen = pyte.Screen(COLS, ROWS)
        pyte.ByteStream(plain_screen).feed(data)
        plain = ["".join(plain_screen.buffer[y][x].data for x in range(COLS)) for y in range(ROWS)]

        if observed.screen_text() != plain:
            for y, (a, b) in enumerate(zip(observed.screen_text(), plain, strict=False)):
                if a != b:
                    return f"FAIL[{name}]: row {y} differs\n  instrumented={a!r}\n  plain       ={b!r}"
            return f"FAIL[{name}]: screens differ in shape"
    return "pass"


def control_unsupported_sequences_are_recorded() -> str:
    """A sequence pyte ignores must be visible to the caller, not silently dropped.

    pyte's unrecognized-sequence endpoint is a noop, so an ignored sequence would
    otherwise omit whatever layout effect it carried with no trace. Without this the
    harness cannot tell a clean run from one where a layout-affecting sequence was
    skipped.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(b"\x1b[1;1Hok")
    if term.debug_events:
        return f"FAIL: plain sequences reached the unrecognized-sequence endpoint: {term.debug_events}"
    term.feed(b"\x1b[99Z")  # not a sequence pyte implements
    # Assert on debug_events specifically. Checking `unsupported` would also be
    # satisfied by the stream auditor's own finding for this sequence, so the control
    # would pass even with the debug endpoint unrecorded.
    if not term.debug_events:
        return "FAIL: pyte's unrecognized-sequence endpoint was not recorded"
    return "pass"


def control_sharp_dispatch_is_instrumented() -> str:
    """Screen-changing operations on every dispatch table must be observed.

    Reviewer probe: ESC # 8 (DECALN) fills the screen through the `sharp` table.
    If that table is not instrumented the bar vanishes with no disappearance
    reported at all.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(b"\x1b[%d;1H" % ROWS + MARKER.encode())
    before = term.visible()
    if not before:
        return "FAIL: setup did not draw the bar"
    term.reset_observations()
    term.feed(b"\x1b#8")
    if term.visible():
        return "FAIL: probe did not remove the bar; DECALN not applied"
    causes = term.disappearances(since_present=before)
    if not causes:
        return "FAIL: bar removed but no disappearance reported"
    return "pass"


def control_silently_skipped_sequences_are_flagged() -> str:
    """A sequence the parser drops without calling debug must still be reported.

    Reviewer probe: CSI 1;1;6;40 $ z (DECERA) carries intermediate bytes, which
    pyte skips silently -- its debug endpoint is never called, so recording debug
    alone does not close the unsupported-sequence policy.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(b"\x1b[1;1;6;40$z")
    if not term.unsupported:
        return "FAIL: silently skipped DECERA was not reported"
    return "pass"


def control_unimplemented_modes_are_flagged() -> str:
    """A mode pyte dispatches but does not implement must be reported.

    Reviewer probe: CSI ? 1049 h is accepted by set_mode, but pyte has no
    alternate-screen semantics, so the layout effect is silently missing.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(b"\x1b[?1049h")
    # Assert the gate decision, not the finding list: `unsupported` includes benign
    # findings, so a mode wrongly classified as benign would still appear there.
    if term.gate_status() == "ok":
        return f"FAIL: unimplemented mode 1049 did not gate; unsupported={term.unsupported}"
    known = ObservedTerminal(ROWS, COLS, MARKER)
    known.feed(b"\x1b[?25l")  # DECTCEM: pyte implements this one
    if known.unsupported:
        return f"FAIL: implemented mode reported as unsupported: {known.unsupported}"
    return "pass"


def control_truncated_escape_is_reported_not_raised() -> str:
    """An incomplete sequence must be reported, not crash the audit.

    Reviewer probe: feeding a bare ESC made the audit append a bare string where a
    (severity, message) pair was expected, so reading either audit property raised
    ValueError -- and in measure.py that happened before the record was saved.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(b"\x1b")
    try:
        unsupported = term.unsupported
        risks = term.layout_risks
    except Exception as exc:  # noqa: BLE001 - any exception at all is the failure this control reports
        return f"FAIL: audit raised {type(exc).__name__}: {exc}"
    if not unsupported:
        return "FAIL: truncated escape was not reported"
    if term.gate_status() == "ok":
        return f"FAIL: truncated sequence did not gate; risks={risks}"
    return "pass"


def control_sequence_split_across_feeds_is_not_truncated() -> str:
    """A sequence completed in a later feed must not be reported as incomplete."""
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed(b"\x1b[6;1")
    term.feed(b"H" + MARKER.encode())
    if not term.visible():
        return "FAIL: split sequence was not applied"
    if term.gate_status() != "ok":
        return f"FAIL: completed split sequence reported as a risk: {term.layout_risks}"
    return "pass"


def control_layout_omission_actually_gates() -> str:
    """The inconclusive decision must be tested, not just the finding list."""
    benign = ObservedTerminal(ROWS, COLS, MARKER)
    benign.feed(b"\x1b[?2004h\x1b[?1l\x1b]0;title\x07")
    if benign.gate_status() != "ok":
        return f"FAIL: benign-only stream gated: {benign.layout_risks}"
    risky = ObservedTerminal(ROWS, COLS, MARKER)
    risky.feed(b"\x1b[1;1;6;40$z")
    if risky.gate_status() == "ok":
        return "FAIL: DECERA omission did not gate"
    return "pass"


def control_c1_introduced_sequences_gate() -> str:
    """C1-introduced sequences must not reopen the same omissions in another encoding.

    Reviewer probe: after ESC % @ selects a non-UTF-8 charset, 0x9b acts as CSI, so
    \x9b?1049h and \x9b1;1;6;40$z reach the same alternate-screen and rectangular-erase
    omissions while an ESC-only audit sees nothing.
    """
    # Assert the charset rejection specifically. A raw 0x9b is invalid UTF-8, so
    # checking only the gate would be satisfied by the encoding check and this control
    # would pass with charset rejection removed entirely.
    switch = ObservedTerminal(ROWS, COLS, MARKER)
    switch.feed(b"\x1b%@")
    if not any("input contract" in risk for risk in switch.layout_risks):
        return f"FAIL: non-UTF-8 charset selection was not rejected; risks={switch.layout_risks}"
    for payload in (b"\x9b?1049h", b"\x9b1;1;6;40$z"):
        term = ObservedTerminal(ROWS, COLS, MARKER)
        term.feed(b"\x1b%@")
        term.feed(payload)
        if term.gate_status() == "ok":
            return f"FAIL: {payload!r} after a charset switch did not gate"
    return "pass"


def control_utf8_encoded_c1_gates() -> str:
    """C1 controls encoded in UTF-8 must be rejected under the ESC-only contract.

    Reviewer probe: pyte decodes C2 9B to U+009B and treats it as CSI, so these reach
    the alternate-screen and rectangular-erase omissions while a Latin-1 ESC scan sees
    nothing. Rejecting ESC % @ does not close this route.
    """
    for payload in (b"\xc2\x9b?1049h", b"\xc2\x9b1;1;6;40$z"):
        for label, chunker in CHUNKINGS:
            term = ObservedTerminal(ROWS, COLS, MARKER)
            for chunk in chunker(payload):
                term.feed(chunk)
            if term.gate_status() == "ok":
                return f"FAIL: {payload!r} fed {label} did not gate"
    return "pass"


def control_invalid_or_incomplete_encoding_gates() -> str:
    """Undecodable and unfinished input must be rejected at finalization."""
    cases = {"invalid utf-8": b"\xff", "unfinished character": b"\xc2"}
    for name, payload in cases.items():
        term = ObservedTerminal(ROWS, COLS, MARKER)
        term.feed(payload)
        if term.gate_status() == "ok":
            return f"FAIL: {name} ({payload!r}) did not gate"
    return "pass"


def control_unfinished_sequences_gate() -> str:
    """Unfinished escape sequences must be rejected, beyond the bare-ESC case."""
    for payload in (b"\x1b", b"\x1b#", b"\x1b(", b"\x1b[6;1"):
        term = ObservedTerminal(ROWS, COLS, MARKER)
        term.feed(payload)
        if term.gate_status() == "ok":
            return f"FAIL: unfinished {payload!r} did not gate"
    return "pass"


def control_valid_unicode_and_benign_sequences_are_accepted() -> str:
    """The rejection rules must not gate legitimate input.

    Guards against closing the encoding holes by rejecting everything.
    """
    term = ObservedTerminal(ROWS, COLS, MARKER)
    term.feed("\x1b[1;1Hh\u00e9llo \u754c \u0301 ok".encode())
    term.feed(b"\x1b[?2004h\x1b[?1l\x1b]0;title\x07\x1b[?25l")
    term.feed(b"\x1b[%d;1H" % ROWS + MARKER.encode())
    if term.gate_status() != "ok":
        return f"FAIL: legitimate input gated: {term.layout_risks}"
    if not term.visible():
        return "FAIL: legitimate input was not applied to the screen"
    return "pass"


def control_osc_palette_forms_do_not_hide_sequences() -> str:
    """OSC R and OSC P end immediately in pyte; the audit must agree.

    Asserts on *which* findings appear. The conservative restriction on OSC commands
    gates these payloads either way, so gate status alone cannot distinguish a
    modelled boundary from one that swallows everything to BEL.

    Reviewer probe: pyte returns to normal parsing straight after OSC R / OSC P
    (palette, unimplemented), so the bytes that follow are real sequences.
    """
    cases = (
        (b"\x1b]R\x1b[?1049h\x07", "1049", "the alternate-screen mode after OSC R was not audited"),
        (b"\x1b]P\x1b[1;1;6;40$z\x07", "intermediates", "DECERA after OSC P was not audited"),
    )
    for payload, expected, why in cases:
        for label, chunker in CHUNKINGS:
            term = ObservedTerminal(ROWS, COLS, MARKER)
            for chunk in chunker(payload):
                term.feed(chunk)
            if term.gate_status() == "ok":
                return f"FAIL: {payload!r} fed {label} did not gate"
            if not any(expected in risk for risk in term.layout_risks):
                return f"FAIL: {payload!r} fed {label}: {why}; risks={term.layout_risks}"
    return "pass"


def control_unfinished_osc_gates() -> str:
    """An unterminated OSC must be rejected at finalization but may span feeds."""
    for payload in (b"\x1b]0;unfinished", b"\x1b]0;unfinished\x1b"):
        term = ObservedTerminal(ROWS, COLS, MARKER)
        term.feed(payload)
        if term.gate_status() == "ok":
            return f"FAIL: unterminated OSC {payload!r} did not gate"
    split = ObservedTerminal(ROWS, COLS, MARKER)
    split.feed(b"\x1b]0;ti")
    split.feed(b"tle\x07" + b"\x1b[%d;1H" % ROWS + MARKER.encode())
    if split.gate_status() != "ok":
        return f"FAIL: OSC completed across feeds was rejected: {split.layout_risks}"
    if not split.visible():
        return "FAIL: split OSC stream was not applied"
    return "pass"


def control_osc_command_character_is_consumed_separately() -> str:
    """The OSC body starts after the command character, as it does in pyte.

    Asserts on *what* the audit found, not merely that it gated. The conservative
    restriction on OSC commands gates these payloads either way, so gate status alone
    cannot tell a correct boundary from a wrong one -- only the findings can.

    Reviewer probes: pyte takes the first ESC as the OSC command, reads ESC \\ as the
    terminator, and processes what follows; an audit starting the body at the command
    character pairs the two ESCs and swallows the rest. And in b"\\x1b]\\x07" pyte takes
    BEL as the command and stays inside the OSC, so the stream is unterminated.
    """
    cases = (
        (b"\x1b]\x1b\x1b\\\x1b[?1049h\x07", "1049", "sequence after the OSC terminator was not audited"),
        (b"\x1b]\x1b\x1b\\\x1b[1;1;6;40$z\x07", "intermediates", "DECERA after the OSC terminator was not audited"),
        (b"\x1b]\x07", "unterminated", "BEL as the OSC command was misread as a terminator"),
    )
    for payload, expected, why in cases:
        for label, chunker in CHUNKINGS:
            term = ObservedTerminal(ROWS, COLS, MARKER)
            for chunk in chunker(payload):
                term.feed(chunk)
            risks = term.layout_risks
            if term.gate_status() == "ok":
                return f"FAIL: {payload!r} fed {label} did not gate"
            if not any(expected in risk for risk in risks):
                return f"FAIL: {payload!r} fed {label}: {why}; risks={risks}"
    return "pass"


# Prefixes exercising every branch of the audit. The invariant below compares the
# audit's sequence boundaries against pyte's for all of them at once.
BOUNDARY_PREFIXES = (
    b"",
    b"\x1b",
    b"\x1b#",
    b"\x1b(",
    b"\x1b%",
    b"\x1b%@",
    b"\x1b%G",
    b"\x1b[",
    b"\x1b[6;1",
    b"\x1b[1;1H",
    b"\x1b[?2004h",
    b"\x1b]",
    b"\x1b]R",
    b"\x1b]P",
    b"\x1b]\x07",
    b"\x1b]\x1b\x1b\\",
    b"\x1b]0;title\x07",
    b"\x1b]8;;http://x\x07",
    b"\x1bP",
    b"\x1b_",
    b"\x1b^",
    b"\x1bX",
    b"\xc2\x9b",
    b"\xc2\x9b?1049h",
)


def control_audit_boundaries_agree_with_pyte() -> str:
    """Systematic check: no layout-affecting sequence may be silently swallowed.

    For each prefix, render two streams on fresh plain screens -- one with DECERA and
    one without -- each followed by a sentinel draw at a known position. DECERA is a
    sequence pyte never applies, so:

      * if the two renderings differ, DECERA produced an observable difference, so it
        was not silently dropped and accepting the stream is correct;
      * if they are observably equivalent, DECERA had no effect we can see, so the
        audit must gate.

    Note the limit of this oracle: observable equivalence of final screens is not proof
    that pyte consumed and discarded the payload. The sentinel rules out comparing two
    empty screens, but a difference could still be overwritten by later drawing, and
    two streams can leave the parser in different states without differing on screen.
    The invariant is therefore stated as observable equivalence, not consumption.

    Comparing whole renderings rather than searching for the payload as text avoids
    the cases where text is hidden by overwriting, erasure or clipping, and the
    trailing sentinel exposes a probe that leaves the parser in a different state
    without immediately changing the screen. Each case uses a fresh terminal, and
    every stream is checked under three chunkings.
    """
    for prefix in BOUNDARY_PREFIXES:
        with_decera = prefix + DECERA + SENTINEL_SEQ
        without = prefix + SENTINEL_SEQ
        observably_equivalent = _plain_render(with_decera) == _plain_render(without)
        for label, chunker in CHUNKINGS:
            term = ObservedTerminal(ROWS, COLS, MARKER)
            for chunk in chunker(with_decera):
                term.feed(chunk)
            # The instrumented screen must match an uninstrumented one exactly,
            # otherwise the observation layer itself has altered the rendering.
            if term.screen_text() != _plain_render(with_decera):
                return f"FAIL: prefix {prefix!r} fed {label}: instrumented rendering differs from plain pyte"
            if observably_equivalent and term.gate_status() == "ok":
                return (
                    f"FAIL: prefix {prefix!r} fed {label}: DECERA produced no observable difference and the audit did not gate"
                )
    return "pass"


def control_sentinel_renders_where_expected() -> str:
    """Validate the differential oracle independently of the observer.

    This control has no observer behavior to mutate, so its exclusion from the
    mutation mapping does not by itself say the oracle is strong. What establishes
    its expected result is stated here and checked executably:

      1. The sentinel's expected rendering follows from the sequence alone -- CUP to
         row 2, column 1, then literal text -- and is asserted at that exact position
         and nowhere else. If it never rendered, the differential would be comparing
         two equally empty screens and would pass vacuously.
      2. The oracle must be able to detect a difference, not only equivalence. A
         prefix is used for which pyte is known to draw the payload as text
         (ESC ( consumes the following ESC as its charset code), and the two
         renderings must differ. Without this, an oracle that reported everything as
         equivalent would look healthy.
    """
    rows = _plain_render(SENTINEL_SEQ)
    if SENTINEL not in rows[1]:
        return f"FAIL: sentinel not on row 1; row1={rows[1].strip()!r}"
    if any(SENTINEL in row for i, row in enumerate(rows) if i != 1):
        return "FAIL: sentinel rendered on an unexpected row"

    drawn_prefix = b"\x1b("
    if _plain_render(drawn_prefix + DECERA + SENTINEL_SEQ) == _plain_render(drawn_prefix + SENTINEL_SEQ):
        return "FAIL: oracle reported equivalence for a payload pyte draws as text"

    consumed_prefix = b""
    if _plain_render(consumed_prefix + DECERA + SENTINEL_SEQ) != _plain_render(consumed_prefix + SENTINEL_SEQ):
        return "FAIL: oracle reported a difference for a payload pyte silently drops"
    return "pass"


CONTROLS = [
    control_erase_and_restore_is_detected,
    control_disappearance_is_attributed_to_the_outer_operation,
    control_draw_is_observed_before_the_next_operation,
    control_every_row_of_the_band_is_watched,
    control_rows_of_the_band_keep_their_order,
    control_cpr_uses_position_at_query_time,
    control_observations_are_chunk_invariant,
    control_instrumented_screen_matches_a_plain_one,
    control_unsupported_sequences_are_recorded,
    control_sharp_dispatch_is_instrumented,
    control_silently_skipped_sequences_are_flagged,
    control_unimplemented_modes_are_flagged,
    control_truncated_escape_is_reported_not_raised,
    control_sequence_split_across_feeds_is_not_truncated,
    control_layout_omission_actually_gates,
    control_c1_introduced_sequences_gate,
    control_utf8_encoded_c1_gates,
    control_invalid_or_incomplete_encoding_gates,
    control_unfinished_sequences_gate,
    control_valid_unicode_and_benign_sequences_are_accepted,
    control_osc_palette_forms_do_not_hide_sequences,
    control_unfinished_osc_gates,
    control_osc_command_character_is_consumed_separately,
    control_audit_boundaries_agree_with_pyte,
    control_sentinel_renders_where_expected,
]

if __name__ == "__main__":
    failures = 0
    for control in CONTROLS:
        result = control()
        status = "PASS" if result == "pass" else result
        print(f"  {control.__name__:48s} {status}")
        failures += result != "pass"
    print(f"\n{len(CONTROLS) - failures}/{len(CONTROLS)} controls passing")
    sys.exit(1 if failures else 0)
