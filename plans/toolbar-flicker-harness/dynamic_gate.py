"""Dynamic-marker gate: what a changing toolbar must do, and must not do.

    uv run --project <cmd2> --with 'pyte==0.8.2' python dynamic_gate.py pinned_dynamic.py

`measure.py` and `acceptance.py` answer "did the toolbar disappear". Neither can tell a
toolbar that never disappears from one that stopped updating -- a frozen bar scores a perfect
zero. This gate adds the four questions the design asks specifically of *changing* content:

1. **The changing half changed.** ``count=N`` must advance every window. Without this the
   continuity result is unfalsifiable.
2. **Only the changed cells were written.** The paint must address the first column that
   differs, not the start of the band. A full-row rewrite would pass a marker check while
   being exactly the behaviour the differential painter exists to avoid. The one exception is the
   renewal: as a prompt begins, cmd2 installs the scroll region again and writes the whole band
   once, because a command can have cleared the screen or reset the terminal without cmd2 knowing.
   It is recognized by following the installation of the region, and allowed once in a window.
3. **Nothing erased the band.** No erase sequence may be emitted while the cursor is on a
   reserved row -- not an erase-to-end-of-line, not an erase-in-display, not a line delete.
   An erase followed by a rewrite is two visible states even when both land in one write.
4. **The prompt stayed out of the band.** Every cursor-position reply must name a row inside
   the usable region. A reply from a reserved row is the failure the design names: upstream
   computes ``U - r + 1``, which is zero on the first reserved row and negative below it.

Continuity itself is still measured by the observer, so a run reports both.

``HARNESS_RESERVED`` is how many rows the application reserves, 1 if it is not set. Every question is
asked of each of them: a toolbar of three rows of which one stops updating fails. With 0 the
application has no toolbar, and the run is the control which says so: nothing is painted, and no
scroll region is ever installed.

Run `controls.py` first. These numbers mean nothing if the observer's controls are failing.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

# Never import a cached compile of the observer; see measure.py for why this matters.
sys.dont_write_bytecode = True
shutil.rmtree(Path(__file__).resolve().parent / "__pycache__", ignore_errors=True)

from cmd2_checkout import default_cmd2_repo  # noqa: E402
from measure import RESERVED, Driver, environment_manifest  # noqa: E402
from obs import band_markers  # noqa: E402

ROWS = int(os.environ.get("HARNESS_ROWS", "24"))
COLS = int(os.environ.get("HARNESS_COLS", "100"))
MARKER = "TOOLBARMARKER"
#: The unchanging half of each row, from the first one down
STABLE_PREFIXES = [f"{marker} count=" for marker in band_markers(MARKER, max(1, RESERVED))]

#: The first column whose content can differ between two consecutive frames: everything to
#: its left is the unchanging half, which is as long on every row. One-based, as CUP counts.
FIRST_CHANGING_COLUMN = len(STABLE_PREFIXES[0]) + 1

#: Erases that would take the band with them, if emitted while the cursor is on it.
_ERASE = re.compile(r"\x1b\[[0-9;]*[JKM]")
_CUP = re.compile(r"\x1b\[(\d+);(\d+)H")
_CPR_REPLY = re.compile(r"\x1b\[(\d+);(\d+)R")
#: A scroll region being installed. The sequence without row numbers takes one away.
_MARGINS = re.compile(r"\x1b\[\d+;\d+r")
#: The paint which directly follows the installation of the region: the renewal as a prompt begins.
_RENEWAL = re.compile(r"\x1b\[\d+;\d+r\x1b8(\x1b7.*?\x1b8)", re.DOTALL)
#: A move into the band which counts from the terminal's last row, past which its first number is.
_FROM_LAST_ROW = re.compile(r"\x1b\[9999;(\d+)H(?:\x1b\[(\d+)A)?")


def with_physical_rows(chunk: str) -> str:
    """Name the row in each move which counts from the terminal's last one.

    cmd2 named the row itself until its commit ``4e30ebf3``, and output of both kinds can be measured.

    :param chunk: raw output emitted during one window
    :return: the same output, with every move into the band as a row and a column
    """
    return _FROM_LAST_ROW.sub(lambda move: f"\x1b[{ROWS - int(move[2] or 0)};{move[1]}H", chunk)


def band_rows() -> range:
    """The one-based physical rows the reservation owns."""
    return range(ROWS - RESERVED + 1, ROWS + 1)


def count_in(band: list[str]) -> int | None:
    """Read the changing half out of the rendered band.

    :param band: the band's rows as the terminal shows them
    :return: the counter's value, or ``None`` if a row does not carry one or they differ
    """
    counts = set()
    for prefix, text in zip(STABLE_PREFIXES, band, strict=True):
        match = re.search(rf"{re.escape(prefix)}(\d+)", text)
        counts.add(int(match.group(1)) if match else None)
    return counts.pop() if len(counts) == 1 else None


def paints_in_band(chunk: str) -> list[tuple[int, int]]:
    """Find the cells a chunk addressed on the reserved rows.

    :param chunk: raw output emitted during one window
    :return: the one-based row and column of every cursor move into the band
    """
    rows = set(band_rows())
    return [(int(m.group(1)), int(m.group(2))) for m in _CUP.finditer(chunk) if int(m.group(1)) in rows]


def erases_in_band(chunk: str) -> list[str]:
    """Find erases emitted while the cursor was on a reserved row.

    The cursor is tracked across absolute moves and across DECSC/DECRC save-restore pairs.
    Modelling the pair is not optional: the painter enters the band with an absolute move and
    leaves it by restoring the cursor, so a tracker that ignores the restore credits every
    later erase in the window to the band -- including the application's own bounded erase,
    which is confined to the usable region by the margins.

    An erase reached by relative motion is credited to the last row addressed absolutely,
    which is the conservative direction.

    :param chunk: raw output emitted during one window
    :return: the offending sequences, in order
    """
    rows = set(band_rows())
    found: list[str] = []
    row: int | None = None
    saved: list[int | None] = []
    for token in re.finditer(r"\x1b\[(\d+);(\d+)H|\x1b7|\x1b8|\x1b\[[0-9;]*[JKM]", chunk):
        text = token.group(0)
        if text == "\x1b7":
            saved.append(row)
            continue
        if text == "\x1b8":
            row = saved.pop() if saved else None
            continue
        move = _CUP.fullmatch(text)
        if move is not None:
            row = int(move.group(1))
        elif row in rows:
            found.append(repr(text))
    return found


def write_record(out_dir: Path, script: str, driver: Driver, manifest: dict, result: dict) -> None:
    """Keep what a run measured, what it measured it with, and everything the terminal was sent."""
    sources = out_dir / "sources"
    sources.mkdir(exist_ok=True)
    here = Path(__file__).parent
    for name in ("obs.py", "measure.py", "dynamic_gate.py"):
        (sources / name).write_text((here / name).read_text())
    app_source = Path(script)
    if app_source.exists():
        (sources / app_source.name).write_text(app_source.read_text())
    manifest["harness_sources"] = sorted(f.name for f in sources.iterdir())

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))
    (out_dir / "raw_output.b64").write_text(base64.b64encode(bytes(driver.raw)).decode())
    print(f"  record: {out_dir}")


def disabled_control(driver: Driver, commands: list[str], result: dict) -> bool:
    """Run an application whose toolbar has no lines, and require it to have no toolbar.

    The application raises if the toolbar's content is asked for, which cmd2 reports on the terminal.

    :return: whether every check passed
    """
    seen = driver.term.visible()
    windows = []
    for text in commands:
        driver.term.reset_observations()
        completed = driver.send_and_wait(text.encode() + b"\r")
        seen = seen or any(present for _, present, _ in driver.term.observations)
        windows.append({"command": text, "completed": completed})
    driver.send_and_wait(b"quit\r")
    driver.close()
    raw = bytes(driver.raw).decode("latin-1")
    checks = {
        "all_windows_completed": all(window["completed"] for window in windows),
        "nothing_was_painted": not seen,
        "no_scroll_region_was_installed": not _MARGINS.search(raw),
        "the_content_was_not_asked_for": "AssertionError" not in raw and "was asked for" not in raw,
    }
    result.update({"windows": windows, "checks": checks, "verdict": "PASS" if all(checks.values()) else "FAIL"})
    print(f"  failing checks             : { {k: v for k, v in checks.items() if not v} or 'none' }  -> {result['verdict']}")
    return all(checks.values())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("script")
    parser.add_argument("--label", default="dynamic")
    parser.add_argument("--presses", type=int, default=8)
    parser.add_argument("--cmd2-repo", default=default_cmd2_repo())
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(__file__).parent / "runs" / f"{stamp}-{args.label}"
    out_dir.mkdir(parents=True, exist_ok=True)

    commands = [f"noop MARKER{i:02d}" for i in range(args.presses)]
    manifest = environment_manifest(args.cmd2_repo)
    manifest.update(
        {
            "label": args.label,
            "script": args.script,
            "input_schedule": commands,
            "reserved_rows": RESERVED,
            "stable_prefixes": STABLE_PREFIXES,
        }
    )

    driver = Driver(args.script, out_dir / "completions.log")
    driver._drain(5.0)

    result: dict = {"status": "ok", "windows": []}
    if RESERVED == 0:
        passed = disabled_control(driver, commands, result)
        write_record(out_dir, args.script, driver, manifest, result)
        return 0 if passed else 1

    def shown_band() -> list[str]:
        return [driver.term.row_text(row - 1).rstrip() for row in band_rows()]

    visible = driver.term.visible()
    startup_band = shown_band()
    result["startup_visible"] = visible
    result["startup_band"] = startup_band
    print(f"  band at startup            : {startup_band}")
    if not visible:
        print("  PRECONDITION FAILED: nothing painted the band")
        result["status"] = "precondition-failed"
        driver.close()
        (out_dir / "result.json").write_text(json.dumps(result, indent=2))
        return 2

    previous_count = count_in(startup_band)
    total_gone = 0
    advanced = 0
    partial_paints = 0
    band_erases: list[str] = []

    for index, text in enumerate(commands):
        driver.term.reset_observations()
        start = len(driver.raw)
        completed = driver.send_and_wait(text.encode() + b"\r")
        chunk = with_physical_rows(bytes(driver.raw[start:]).decode("latin-1"))
        gone = driver.term.disappearances(since_present=visible)
        visible = driver.term.visible()
        band = shown_band()
        current_count = count_in(band)
        renewals = [paints_in_band(paint) for paint in _RENEWAL.findall(chunk)]
        paints = paints_in_band(_RENEWAL.sub("", chunk))
        columns = [column for _, column in paints]
        erases = erases_in_band(chunk)

        changed = previous_count is not None and current_count == previous_count + 1
        # A paint that starts at the first differing column is a run, not a row rewrite. The
        # counter is on every row, so every row has one.
        partial = {row for row, _ in paints} == set(band_rows()) and min(columns) >= FIRST_CHANGING_COLUMN
        renewed_once = len(renewals) <= 1 and all(paint == [(row, 1) for row in band_rows()] for paint in renewals)
        partial = partial and renewed_once
        advanced += int(changed)
        partial_paints += int(partial)
        band_erases += erases
        total_gone += len(gone)

        result["windows"].append(
            {
                "index": index,
                "command": text,
                "completed": completed,
                "disappearances": gone,
                "visible_after": visible,
                "band": band,
                "count": current_count,
                "count_advanced": changed,
                "paints": paints,
                "renewals": renewals,
                "paint_is_partial": partial,
                "band_erases": erases,
            }
        )
        flag = "" if completed else "   COMPLETION TIMEOUT"
        print(
            f"   {text}: count={current_count} advanced={changed} paints={paints} renewals={len(renewals)} erases={len(erases)} gone={len(gone)}{flag}"
        )
        if not completed:
            result["status"] = "incomplete-window"
            break
        previous_count = current_count

    driver.send_and_wait(b"quit\r")
    driver.close()

    replies = [reply.decode("latin-1") for reply in driver.term.cpr_replies]
    reported_rows = [int(m.group(1)) for reply in replies for m in _CPR_REPLY.finditer(reply)]
    usable = ROWS - RESERVED
    in_band = [row for row in reported_rows if not 1 <= row <= usable]

    windows = result["windows"]
    checks = {
        "startup_visible": result["startup_visible"],
        "all_windows_completed": all(w["completed"] for w in windows),
        "gate_ok": driver.term.gate_status() == "ok",
        "stable_half_never_disappeared": total_gone == 0,
        "changing_half_advanced_every_window": advanced == len(windows),
        "every_paint_was_partial": partial_paints == len(windows),
        "no_erase_touched_the_band": not band_erases,
        "every_cursor_report_was_outside_the_band": not in_band,
    }
    verdict = "PASS" if all(checks.values()) else "FAIL"

    print(f"  stable half disappearances : {total_gone}")
    print(f"  changing half advanced     : {advanced}/{len(windows)} windows")
    print(f"  partial (run) paints       : {partial_paints}/{len(windows)} windows")
    print(f"  erases addressed to band   : {len(band_erases)} {band_erases[:4]}")
    print(f"  cursor reports in band     : {len(in_band)} of {len(reported_rows)} (usable rows 1..{usable})")
    print(f"  failing checks             : { {k: v for k, v in checks.items() if not v} or 'none' }  -> {verdict}")

    result.update(
        {
            "total_disappearances": total_gone,
            "windows_count_advanced": advanced,
            "windows_partial_paint": partial_paints,
            "band_erases": band_erases,
            "cpr_replies": replies,
            "cpr_rows": reported_rows,
            "cpr_rows_in_band": in_band,
            "checks": checks,
            "verdict": verdict,
            "gate_status": driver.term.gate_status(),
            "layout_risks": driver.term.layout_risks,
            "unsupported_all": driver.term.unsupported,
        }
    )

    write_record(out_dir, args.script, driver, manifest, result)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
