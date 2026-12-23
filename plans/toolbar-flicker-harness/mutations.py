"""Control-to-mutation mapping: does each control actually discriminate?

    uv run --with 'pyte==0.8.2' python mutations.py

Every control claims something. This applies a mutation that breaks that specific
claim and requires *that control* to fail. A control which stays green under its own
mutation is passing for a reason other than the one it advertises -- the defect that
has now appeared twice, in both OSC controls.

Each mutation runs in a fresh process with `__pycache__` removed, because a stale
bytecode cache can make a mutation look caught when it was not.

Not every claim admits a useful second mutation. Removing the unterminated-OSC finding,
for instance, does not make the boundary differential fail: the conservative restriction
on OSC commands gates those payloads by another route. That is defence in depth for the
gate rather than a weak control, so no contrived mutation is added to force a kill. Two
of the three highest-consequence claims do carry a second, materially different
mutation; the third is noted here instead.

Output columns:
  KILLED   the control failed, as intended -- it discriminates
  SURVIVED the control passed under its own mutation -- it does not discriminate
  COLLATERAL other controls that also failed (informational, not a problem)
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OBS = HERE / "obs.py"

# (control name, what it claims, find, replace)
MUTATIONS: list[tuple[str, str, str, str] | tuple[str, str, None, None]] = [
    (
        "control_erase_and_restore_is_detected",
        "an erase and its redraw inside one read are both observed",
        # Reproduce the original r2 defect: sample once per transport read, so an
        # erase and its redraw inside one read collapse to their final state.
        "        self._raw += data\n        self.stream.feed(data)",
        (
            "        self._raw += data\n        _before = len(self.observations)\n"
            "        self.stream.feed(data)\n        del self.observations[_before:]\n"
            '        self._record("read")'
        ),
    ),
    (
        "control_disappearance_is_attributed_to_the_outer_operation",
        "inner helper calls do not record",
        "            if self._depth == 0:\n                self._record(name)",
        "            self._record(name)",
    ),
    (
        "control_draw_is_observed_before_the_next_operation",
        "a draw is observed against the screen it produced",
        '                    self._record("draw")\n                return result',
        "                pass\n                return result",
    ),
    (
        "control_every_row_of_the_band_is_watched",
        "a toolbar is present only while every one of its rows is",
        "            if all(marker in self.row_text(y + offset)",
        "            if any(marker in self.row_text(y + offset)",
    ),
    (
        "control_rows_of_the_band_keep_their_order",
        "each row of the toolbar is looked for in its own place",
        "marker in self.row_text(y + offset) for offset, marker",
        'marker in "".join(self.screen_text()) for offset, marker',
    ),
    (
        "control_cpr_uses_position_at_query_time",
        "CPR is answered during parsing from the live cursor",
        "        self.screen.write_process_input = self._on_process_input",
        "        pass  # CPR callback not installed",
    ),
    (
        "control_observations_are_chunk_invariant",
        "observations do not depend on transport chunking",
        "                for code_point in data:",
        "                for code_point in [data]:",
    ),
    (
        "control_instrumented_screen_matches_a_plain_one",
        "instrumentation does not alter the rendering",
        "                        result = method(code_point, *args, **kwargs)",
        "                        result = method(code_point.upper(), *args, **kwargs)",
    ),
    (
        "control_unsupported_sequences_are_recorded",
        "pyte's unrecognized-sequence endpoint is recorded",
        "        self.screen.debug = self._on_unsupported",
        "        pass  # debug endpoint not recorded",
    ),
    (
        "control_sharp_dispatch_is_instrumented",
        "every dispatch table is instrumented",
        # No leading indentation in these two: the formatter decides which line of obs.py this is on.
        'for table in ("csi", "escape", "basic", "sharp", "percent")',
        'for table in ("csi", "escape", "basic", "percent")',
    ),
    (
        "control_silently_skipped_sequences_are_flagged",
        "CSI with intermediates is reported",
        '                findings.append(("layout", f"CSI with intermediates skipped by parser: {params + intermediates + final!r}"))',
        "                pass",
    ),
    (
        "control_unimplemented_modes_are_flagged",
        "modes without semantics are reported",
        "                        benign = private and mode in _BENIGN_PRIVATE_MODES",
        "                        benign = True",
    ),
    (
        "control_truncated_escape_is_reported_not_raised",
        "an incomplete sequence is reported, not raised",
        '            findings.append(("layout", "truncated ESC at end of stream"))',
        '            findings.append("truncated ESC at end of stream")',
    ),
    (
        "control_sequence_split_across_feeds_is_not_truncated",
        "a sequence completed in a later feed is not called truncated",
        "            if k >= n:",
        "            if True:",
    ),
    (
        "control_layout_omission_actually_gates",
        "layout-affecting findings drive the gate decision",
        '        return "inconclusive-unsupported-sequences" if self.layout_risks else "ok"',
        '        return "ok"',
    ),
    (
        "control_c1_introduced_sequences_gate",
        "a non-UTF-8 charset selection is rejected",
        '            if selector != "G":',
        "            if False:",
    ),
    (
        "control_utf8_encoded_c1_gates",
        "decoded C1 controls are rejected",
        '        if "\\x80" <= char <= "\\x9f":',
        "        if False:",
    ),
    (
        "control_invalid_or_incomplete_encoding_gates",
        "the stream must decode as strict UTF-8",
        '        text = data.decode("utf-8")',
        '        text = data.decode("utf-8", "replace")',
    ),
    (
        "control_unfinished_sequences_gate",
        "unfinished ESC-introduced sequences are reported",
        '                findings.append(("layout", "unfinished ESC # sequence at end of stream"))',
        "                pass",
    ),
    (
        "control_valid_unicode_and_benign_sequences_are_accepted",
        "legitimate input is not gated",
        "_BENIGN_PRIVATE_MODES = {",
        "_BENIGN_PRIVATE_MODES = frozenset() and {",
    ),
    (
        "control_osc_palette_forms_do_not_hide_sequences",
        "OSC R/P end immediately, as in pyte",
        '            if code in "PR":',
        "            if False:",
    ),
    (
        "control_unfinished_osc_gates",
        "an unterminated OSC is reported",
        '                findings.append(("layout", "unterminated OSC at end of stream"))\n                break',
        "                j = n",
    ),
    (
        "control_osc_command_character_is_consumed_separately",
        "the OSC body starts after the command character",
        "            j = i + 3\n            terminated = False",
        "            j = i + 2\n            terminated = False",
    ),
    (
        "control_audit_boundaries_agree_with_pyte",
        "no layout-affecting sequence is silently swallowed",
        '                findings.append(("layout", f"CSI with intermediates skipped by parser: {params + intermediates + final!r}"))',
        "                pass",
    ),
    # --- Second, materially different mutations for the claims that drive acceptance.
    # These target a different mechanism than the first, because the failure seen three
    # times was an assertion satisfied by something other than its claim.
    (
        "control_layout_omission_actually_gates",
        "(2nd) the gate reflects layout risks, via a different mechanism",
        '        return self.debug_events + [msg for sev, msg in audit_sequences(bytes(self._raw)) if sev == "layout"]',
        "        return []",
    ),
    (
        "control_utf8_encoded_c1_gates",
        "(2nd) partial rather than total removal of the C1 rejection",
        '        if "\\x80" <= char <= "\\x9f":',
        '        if "\\x80" <= char <= "\\x8f":',
    ),
    (
        "control_sentinel_renders_where_expected",
        "the differential oracle's sentinel renders where claimed",
        None,  # validates the oracle itself, not observer behavior
        None,
    ),
]


def run_controls() -> dict[str, str]:
    shutil.rmtree(HERE / "__pycache__", ignore_errors=True)
    proc = subprocess.run([sys.executable, str(HERE / "controls.py")], cwd=HERE, capture_output=True, text=True, check=False)
    results = {}
    for line in proc.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[0].startswith("control_"):
            results[parts[0]] = "pass" if parts[1].strip() == "PASS" else "fail"
    return results


def main() -> int:
    original = OBS.read_text()
    baseline = run_controls()
    failing = [n for n, r in baseline.items() if r == "fail"]
    if failing:
        print(f"baseline is not clean; fix these first: {failing}")
        return 2
    print(f"baseline: {len(baseline)} controls passing\n")

    survived, skipped = [], []
    try:
        for name, claim, find, replace in MUTATIONS:
            if find is None or replace is None:
                skipped.append((name, claim))
                print(f"  SKIP     {name}\n           {claim}")
                continue
            if find not in original:
                print(f"  ERROR    {name}: mutation target not found in obs.py")
                survived.append(name)
                continue
            OBS.write_text(original.replace(find, replace, 1))
            results = run_controls()
            OBS.write_text(original)
            own = results.get(name, "missing")
            collateral = [n for n, r in results.items() if r == "fail" and n != name]
            verdict = "KILLED  " if own == "fail" else "SURVIVED"
            if own != "fail":
                survived.append(name)
            print(f"  {verdict} {name}\n           claims: {claim}")
            if collateral:
                print(f"           COLLATERAL: {', '.join(collateral)}")
    finally:
        OBS.write_text(original)
        shutil.rmtree(HERE / "__pycache__", ignore_errors=True)

    checked = len(MUTATIONS) - len(skipped)
    print(f"\n{checked - len(survived)}/{checked} controls discriminate; {len(skipped)} not applicable")
    if survived:
        print("NON-DISCRIMINATING (pass under their own mutation):")
        for name in survived:
            print(f"  - {name}")
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
