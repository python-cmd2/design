"""Stage-2 acceptance harness: continuity AND history, together.

    uv run --with 'pyte==0.8.2' python acceptance.py <app.py> --label NAME

Stage 2 asks whether accepted-line commitment can be restored while preserving both
toolbar continuity and scrollback history. Neither property alone is sufficient:

  * `consolidated_toolbar` keeps history but loses the toolbar once per Enter.
  * The finalization-bypassed, echo-disabled variant keeps the toolbar but drops
    accepted lines from history.

So a candidate must be measured on both at once, and this harness reports both. It
uses `pyte.HistoryScreen`, so lines scrolled off the viewport are still counted --
a viewport-only screen cannot establish that history was preserved.

Commands cover the input classes the design requires: empty, ordinary, and input that
wraps past the last column, with enough commands to overflow the viewport.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
shutil.rmtree(Path(__file__).resolve().parent / "__pycache__", ignore_errors=True)

import pyte  # noqa: E402
from cmd2_checkout import default_cmd2_repo  # noqa: E402
from measure import RESERVED, Driver, environment_manifest  # noqa: E402

ROWS = int(os.environ.get("HARNESS_ROWS", "24"))
COLS = int(os.environ.get("HARNESS_COLS", "100"))
WINDOW_TIMEOUT = 10.0
MARKER = "TOOLBARMARKER"
WRAPPING_INPUT = "noop " + "W" * (int(os.environ.get("HARNESS_COLS", "100")) + 25)
CONTINUATION_PROMPT = "> "


def _render(row, cols: int = COLS) -> str:
    if isinstance(row, (list, tuple)):
        return "".join(ch.data for ch in row)
    return "".join(row[x].data if x in row else " " for x in range(cols))


class HistoryRecorder:
    """A screen that keeps scrollback, so committed lines can be counted after scroll."""

    def __init__(self) -> None:
        self.screen = pyte.HistoryScreen(COLS, ROWS, history=2000)
        self.stream = pyte.ByteStream(self.screen)

    def feed(self, data: bytes) -> None:
        self.stream.feed(data)

    def all_text(self) -> str:
        rows = [_render(r) for r in self.screen.history.top]
        rows += list(self.screen.display)
        rows += [_render(r) for r in self.screen.history.bottom]
        return "\n".join(rows)


def build_commands() -> list[tuple[str, str]]:
    """(label, text to type) covering the required input classes, overflowing the viewport.

    Commands must be **silent**. The guarantee under test covers commands that produce
    no output; a printing command necessarily goes through run_in_terminal, which
    erases and repaints, and the design places that outside the guarantee. `noop`
    prints nothing while still committing its prompt line, so continuity and history
    are both measurable in scope at the same time.
    """
    commands: list[tuple[str, str]] = [("empty", "")]
    commands.extend((f"silent{i:02d}", f"noop MARKER{i:02d}") for i in range(6))
    # Input that wraps past the last column, issued early so later commands push it
    # off the viewport; history must still hold it complete and exactly once.
    commands.append(("wrapping", WRAPPING_INPUT))
    commands.extend((f"silent{i:02d}", f"noop MARKER{i:02d}") for i in range(6, ROWS + 8))
    return commands


def evaluate_history(text_all: str, commands: list[tuple[str, str]], band_rows: int = RESERVED) -> dict:
    """Check committed history for completeness, exactly-once, ordering and leakage.

    The last ``band_rows`` rows are the toolbar's own, where its marker belongs.

    A pure function so it can be exercised against deliberately damaged history --
    a check that cannot reject damage establishes nothing.
    """
    markers = [t.split()[1] for _, t in commands if t.startswith("noop MARKER")]
    counts = {m: text_all.count(f"app> noop {m}") for m in markers}

    positions, out_of_order = {}, []
    previous = -1
    for m in markers:
        idx = text_all.find(f"app> noop {m}")
        positions[m] = idx
        if idx != -1:
            if idx < previous:
                out_of_order.append(m)
            previous = idx

    # The wrapped line spans terminal rows, and prompt-toolkit renders a continuation
    # prompt at each wrap point, so a plain concatenation of rows never reconstructs
    # it. Rebuild by stripping the continuation prefix from continuation rows.
    wrapped_full = f"app> {WRAPPING_INPUT}"
    rows = text_all.splitlines()
    # Completeness and rendering are different questions. The continuation prompt on
    # a wrapped row is a rendering choice; whether all the typed characters survived
    # is the preservation question. Measure them apart.
    wrapped_count = 0
    continuation_shown = None
    for i, row in enumerate(rows):
        if not row.startswith("app> noop W"):
            continue
        rebuilt = row.rstrip()
        saw_continuation = False
        for follower in rows[i + 1 :]:
            stripped = follower.rstrip()
            if stripped.startswith(CONTINUATION_PROMPT) and "W" in stripped:
                saw_continuation = True
                rebuilt += stripped[len(CONTINUATION_PROMPT) :]
            elif stripped.startswith("W"):
                rebuilt += stripped
            else:
                break
        if rebuilt == wrapped_full:
            wrapped_count += 1
            continuation_shown = saw_continuation

    return {
        "counts": counts,
        "missing": [m for m, c in counts.items() if c == 0],
        "duplicated": [m for m, c in counts.items() if c > 1],
        "out_of_order": out_of_order,
        "wrapped_count": wrapped_count,
        "wrapped_ok": wrapped_count == 1,
        "wrapped_continuation_prompt_shown": continuation_shown,
        "toolbar_rows_in_history": sum(MARKER in row for row in text_all.splitlines()[:-band_rows]),
    }


def history_ok(report: dict) -> bool:
    return (
        not report["missing"]
        and not report["duplicated"]
        and not report["out_of_order"]
        and report["wrapped_ok"]
        and report["toolbar_rows_in_history"] == 0
    )


def self_test() -> int:
    """The history checks must accept sound history and reject damaged history.

    A check that cannot reject damage establishes nothing, so each kind of damage is
    applied to a known-good transcript and required to fail.
    """
    commands = [("empty", "")] + [(f"s{i}", f"noop MARKER{i:02d}") for i in range(3)]
    commands.append(("wrapping", WRAPPING_INPUT))
    wrapped = f"app> {WRAPPING_INPUT}"
    good = "\n".join(
        [*(f"app> noop MARKER{i:02d}" for i in range(3)), wrapped[:COLS], CONTINUATION_PROMPT + wrapped[COLS:], "app> "]
    )
    cases = {
        "sound": (good, True),
        "line missing": (good.replace("app> noop MARKER01\n", ""), False),
        "line duplicated": (good.replace("app> noop MARKER01", "app> noop MARKER01\napp> noop MARKER01"), False),
        "out of order": ("\n".join([good.splitlines()[1], good.splitlines()[0], *good.splitlines()[2:]]), False),
        "wrapped truncated": (good.replace(CONTINUATION_PROMPT + wrapped[COLS:], CONTINUATION_PROMPT + "WW"), False),
        # Content complete but rendered without the continuation prompt: preservation
        # holds, so this must pass. The rendering difference is reported separately.
        "wrapped without continuation prompt": (good.replace(CONTINUATION_PROMPT + wrapped[COLS:], wrapped[COLS:]), True),
        "toolbar leaked": (good.replace("app> noop MARKER01", MARKER), False),
    }
    # The same transcript with a toolbar of three rows below it, all of them in their place or one row too high
    band = [f"{MARKER}{number}" for number in range(1, 4)]
    tall_cases = {
        "three toolbar rows": ("\n".join([good, *band]), True),
        "a toolbar row leaked": ("\n".join([good, *band, "app> "]), False),
    }
    failures = 0
    for name, (text, expected) in (cases | tall_cases).items():
        actual = history_ok(evaluate_history(text, commands, band_rows=3 if name in tall_cases else 1))
        status = "ok" if actual == expected else "WRONG"
        if actual != expected:
            failures += 1
        print(f"  {name:20s} expected history_ok={expected!s:5s} got {actual!s:5s} {status}")
    print(f"\n{len(cases | tall_cases) - failures}/{len(cases | tall_cases)} history checks behave correctly")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("script", nargs="?")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--label", default="acceptance")
    parser.add_argument("--cmd2-repo", default=default_cmd2_repo())
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if RESERVED == 0:
        parser.error("there is no toolbar to follow with HARNESS_RESERVED=0; dynamic_gate.py has the check for that")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(__file__).parent / "runs" / f"{stamp}-{args.label}"
    out_dir.mkdir(parents=True, exist_ok=True)

    commands = build_commands()
    manifest = environment_manifest(args.cmd2_repo)
    manifest.update({"label": args.label, "script": args.script, "input_schedule": [text for _, text in commands]})

    d = Driver(args.script, out_dir / "completions.log")
    history = HistoryRecorder()
    original_drain = d._drain

    def drain(seconds: float) -> None:
        before = len(d.raw)
        original_drain(seconds)
        history.feed(bytes(d.raw[before:]))

    d._drain = drain  # type: ignore[method-assign]

    d._drain(5.0)
    result: dict = {"status": "ok", "windows": []}
    visible = d.term.visible()
    result["startup_visible"] = visible
    print(f"  toolbar visible at startup : {visible}")
    if not visible:
        print("  PRECONDITION FAILED: no toolbar rendered")
        result["status"] = "precondition-failed"
        d.close()
        (out_dir / "result.json").write_text(json.dumps(result, indent=2))
        return 2

    d.term.reset_observations()
    d._drain(3.0)
    idle = d.term.disappearances(since_present=visible)
    visible = d.term.visible()
    print(f"  idle 3s (reference)        : {len(idle)} {idle}")

    total_gone = 0
    snapshots: dict[str, str] = {}
    for label, text in commands:
        d.term.reset_observations()
        completed = d.send_and_wait(text.encode() + b"\r")
        gone = d.term.disappearances(since_present=visible)
        visible = d.term.visible()
        total_gone += len(gone)
        result["windows"].append({"label": label, "completed": completed, "disappearances": gone, "visible_after": visible})
        if not completed:
            result["status"] = "incomplete-window"
            print(f"   {label}: COMPLETION TIMEOUT")
            break
        if label == f"silent{ROWS + 7:02d}":
            # The wrapped input has scrolled off the viewport by now; history must
            # still hold it, so snapshot before the run ends.
            snapshots["after_wrapping_scrolled_offscreen"] = history.all_text()

    d.send_and_wait(b"quit\r")
    d.close()

    snapshots["before_exit"] = history.all_text()
    reports = {name: evaluate_history(text, commands) for name, text in snapshots.items()}
    history_report = reports["before_exit"]
    missing = history_report["missing"]
    duplicated = history_report["duplicated"]

    # Transitions alone under-report: once the bar is gone and stays gone, only one
    # transition is ever counted, which reads as near-perfect while the toolbar is in
    # fact absent for the rest of the session. Report coverage as well.
    windows_visible = sum(1 for w in result["windows"] if w["visible_after"])
    first_absent = next((i for i, w in enumerate(result["windows"]) if not w["visible_after"]), None)
    always_recovered = windows_visible == len(result["windows"])
    causes = [c for w in result["windows"] for c in w["disappearances"]]
    erase_caused = [c for c in causes if "erase" in c]
    other_caused = [c for c in causes if "erase" not in c]
    print(f"  toolbar disappearances     : {total_gone} transitions across {len(commands)} commands")
    print(
        f"  bar present after window   : {windows_visible}/{len(result['windows'])}"
        f"{'' if always_recovered else f'  FIRST PERMANENTLY ABSENT AT INDEX {first_absent}'}"
    )
    print(f"    erase-caused             : {len(erase_caused)}")
    # Do not label these "redraw" and exempt them. Report the operations verbatim;
    # sharing an event with the baseline shows non-regression, not harmlessness.
    print(f"    other operations         : {len(other_caused)} {sorted(set(other_caused))}")
    print(f"  committed lines found      : {len(history_report['counts']) - len(missing)}/{len(history_report['counts'])}")
    if missing:
        print(f"  MISSING from history       : {len(missing)} (e.g. {missing[:4]})")
    if duplicated:
        print(f"  DUPLICATED in history      : {len(duplicated)} (e.g. {duplicated[:4]})")
    if history_report["out_of_order"]:
        print(f"  OUT OF ORDER in history    : {history_report['out_of_order'][:4]}")
    print(f"  wrapped line, complete x1  : {history_report['wrapped_ok']} (count={history_report['wrapped_count']})")
    print(f"  wrapped continuation prompt: {history_report['wrapped_continuation_prompt_shown']}")
    print(f"  toolbar rows in history    : {history_report['toolbar_rows_in_history']}")
    for name, rep in reports.items():
        print(f"    snapshot {name:34s} history_ok={history_ok(rep)}")

    # Two different events. An erase blanks the bar; a draw transient is the bar being
    # rewritten in place, momentarily incomplete under per-code-point observation. The
    # strict criterion is zero of either; they are reported separately because the
    # baseline exhibits exactly one redraw transient too, at the first scroll.
    result["erase_caused"] = len(erase_caused)
    result["other_caused"] = len(other_caused)
    result["other_caused_ops"] = sorted(set(other_caused))
    all_completed = all(w["completed"] for w in result["windows"])
    idle_clean = len(idle) == 0
    gate_ok = d.term.gate_status() == "ok"
    continuity_ok = total_gone == 0
    # Every prerequisite blocks acceptance independently: a run with an incomplete
    # window, a dirty idle reference, or an inconclusive gate proves nothing about
    # continuity or history, however good those numbers look.
    history_all_ok = all(history_ok(rep) for rep in reports.values())
    prerequisites = {
        # The bar must be present after every window. Without this, a run where the
        # toolbar vanishes and never returns scores one transition and looks clean.
        "bar_present_after_every_window": always_recovered,
        "all_windows_completed": all_completed,
        "idle_clean": idle_clean,
        "gate_ok": gate_ok,
        "startup_visible": result["startup_visible"],
    }
    verdict = "PASS" if (continuity_ok and history_all_ok and all(prerequisites.values())) else "FAIL"
    print(
        f"  continuity={'ok' if continuity_ok else 'FAIL'}  history={'ok' if history_all_ok else 'FAIL'}"
        f"  prerequisites={ {k: v for k, v in prerequisites.items() if not v} or 'ok' }  -> {verdict}"
    )

    result.update(
        {
            "total_disappearances": total_gone,
            "windows_bar_visible_after": windows_visible,
            "first_permanently_absent_index": first_absent,
            "history_reports": reports,
            "missing": missing,
            "duplicated": duplicated,
            "prerequisites": prerequisites,
            "continuity_ok": continuity_ok,
            "history_ok": history_all_ok,
            "verdict": verdict,
            "gate_status": d.term.gate_status(),
            "layout_risks": d.term.layout_risks,
        }
    )

    sources = out_dir / "sources"
    sources.mkdir(exist_ok=True)
    here = Path(__file__).parent
    for name in ("obs.py", "controls.py", "measure.py", "acceptance.py"):
        (sources / name).write_text((here / name).read_text())
    app_src = Path(args.script)
    if app_src.exists():
        (sources / app_src.name).write_text(app_src.read_text())

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))
    (out_dir / "raw_output.b64").write_text(base64.b64encode(bytes(d.raw)).decode())
    print(f"  record: {out_dir}")
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
