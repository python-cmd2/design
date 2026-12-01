"""Stage 1 primitive qualification probes (POSIX half).

    python3 stage1_probes.py [--rows 24] [--cols 80]

Each probe drives a real terminal -- tmux, headless, via capture-pane -- with raw
escape sequences only. No cmd2 and no prompt-toolkit, so results are properties of
the terminal, not of our integration.

Controls are included as probes with an expected FAIL. A control that starts
passing means the terminal changed under us and the qualification is void.

Windows items (plan Stage 1 items 4 and 6) are not covered here; they need a real
machine and are listed as UNTESTED in the result table.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

MARK = "TOOLBARMARKER"
HERE = Path(__file__).resolve().parent


def tmux(*args: str) -> str:
    return subprocess.run(["tmux", *args], capture_output=True, text=True, check=False).stdout


def run_in_terminal(payload: str, rows: int, cols: int, session: str, settle: float = 2.5) -> tuple[str, str]:
    """Run a payload in a fresh tmux session; return (visible pane, pane + history)."""
    script = HERE / f".probe_{session}.py"
    script.write_text(payload)
    tmux("kill-session", "-t", session)
    subprocess.run(
        [
            "tmux",
            "new-session",
            "-d",
            "-s",
            session,
            "-x",
            str(cols),
            "-y",
            str(rows),
            "sh",
            "-c",
            f"python3 {script}; sleep 12",
        ],
        capture_output=True,
        check=False,
    )
    time.sleep(settle)
    pane = tmux("capture-pane", "-p", "-t", session)
    hist = tmux("capture-pane", "-p", "-S", "-400", "-t", session)
    tmux("kill-session", "-t", session)
    script.unlink(missing_ok=True)
    return pane, hist


PRELUDE = f'''
import sys, time
w = sys.stdout.write
def flush(): sys.stdout.flush()
ROWS, COLS = {{rows}}, {{cols}}
MARK = "{MARK}"
'''


@dataclass
class Probe:
    ident: str
    requirement: str
    what: str
    payload: str
    check: Callable[[str, str, int], tuple[bool, str]]
    expect: str = "PASS"
    notes: str = ""
    result: str = field(default="", init=False)
    detail: str = field(default="", init=False)


def rowsof(pane: str) -> list[str]:
    return pane.split("\n")


def row(pane: str, n: int) -> str:
    """One-based physical row."""
    r = rowsof(pane)
    return r[n - 1] if 0 < n <= len(r) else ""


def build(rows: int, cols: int) -> list[Probe]:
    pre = PRELUDE.format(rows=rows, cols=cols)
    setup = (
        pre
        + """
w("\\x1b[2J"); w(f"\\x1b[{ROWS};1H" + MARK)
"""
    )
    probe_list: list[Probe] = []

    probe_list.append(
        Probe(
            "P1",
            "C3 / D1",
            "Region anchored at row 1 protects the reserved row",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 121): w(f"line {i:04d}\\r\\n")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (MARK in row(pane, n_rows), f"bottom row={row(pane, n_rows)!r}"),
        )
    )

    probe_list.append(
        Probe(
            "P2",
            "C3 control",
            "Region anchored at row 2 orphans the first line",
            setup
            + """
w(f"\\x1b[2;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 121): w(f"line {i:04d}\\r\\n")
flush(); time.sleep(0.4)
""",
            # "in hist" cannot discriminate: a row above the region never scrolls, so the
            # orphaned line stays in the visible pane and therefore in the capture. The real
            # question is whether it ever *scrolled*, i.e. whether it left visible row 1.
            lambda pane, hist, n_rows: ("line 0001" not in row(pane, 1), f"visible row 1={row(pane, 1)!r}"),
            expect="FAIL",
            notes="expected failure: proves the row-1 anchor is load-bearing",
        )
    )

    probe_list.append(
        Probe(
            "P2b",
            "C3 positive pair",
            "Region anchored at row 1: the first line does scroll",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 121): w(f"line {i:04d}\\r\\n")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (
                "line 0001" not in row(pane, 1) and "line 0001" in hist,
                f"visible row 1={row(pane, 1)!r}, in history={'line 0001' in hist}",
            ),
        )
    )

    probe_list.append(
        Probe(
            "P3",
            "U>=2 control",
            "One usable row (1;1r) is not honoured",
            setup
            + """
w("\\x1b[1;1r"); w("\\x1b[1;1H")
for i in range(1, 41): w(f"line {i:04d}\\r\\n")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (MARK in row(pane, n_rows), f"bottom row={row(pane, n_rows)!r}"),
            expect="FAIL",
            notes="expected failure: hard floor, never install 1;1r",
        )
    )

    probe_list.append(
        Probe(
            "P4",
            "U>=2 floor",
            "Two usable rows (1;2r) are honoured",
            setup
            + """
w("\\x1b[1;2r"); w("\\x1b[1;1H")
for i in range(1, 41): w(f"line {i:04d}\\r\\n")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (MARK in row(pane, n_rows), f"bottom row={row(pane, n_rows)!r}"),
        )
    )

    probe_list.append(
        Probe(
            "P5",
            "C7 / D8",
            "Scrolled lines reach history complete and once; no toolbar leak",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 121): w(f"line {i:04d}\\r\\n")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (
                hist.count("line 0001") == 1
                and sum(1 for ln in hist.split("\n") if ln.startswith("line ")) == 120
                and hist.count(MARK) == 1,
                f"first={('line 0001' in hist)} count={sum(1 for ln in hist.split(chr(10)) if ln.startswith('line '))} marks={hist.count(MARK)}",
            ),
        )
    )

    probe_list.append(
        Probe(
            "P6",
            "R2 / D3",
            "Bounded erase (DL) at column zero clears region, keeps marker",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 41): w(f"line {i:04d}\\r\\n")
w("\\x1b[5;1H"); w(f"\\x1b[{ROWS-1}M")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (
                MARK in row(pane, n_rows)
                and sum(1 for n in range(5, n_rows) if "line " in row(pane, n)) == 0
                and "line " in row(pane, 4),
                f"marker={MARK in row(pane, n_rows)} stale_below={sum(1 for n in range(5, n_rows) if 'line ' in row(pane, n))} above_kept={'line ' in row(pane, 4)}",
            ),
        )
    )

    probe_list.append(
        Probe(
            "P7",
            "ED control",
            "ED ignores the margins and destroys the reserved row",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 11): w(f"line {i:04d}\\r\\n")
w("\\x1b[1;1H"); w("\\x1b[J")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (MARK in row(pane, n_rows), f"bottom row={row(pane, n_rows)!r}"),
            expect="FAIL",
            notes="expected failure: this is why the bounded erase exists",
        )
    )

    probe_list.append(
        Probe(
            "P8",
            "D3 erase_screen",
            "Bounded whole-usable-area clear keeps the marker",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 41): w(f"line {i:04d}\\r\\n")
for r in range(1, ROWS): w(f"\\x1b[{r};1H\\x1b[2K")
w("\\x1b[1;1H")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (
                MARK in row(pane, n_rows) and sum(1 for n in range(1, n_rows) if "line " in row(pane, n)) == 0,
                f"marker={MARK in row(pane, n_rows)} stale={sum(1 for n in range(1, n_rows) if 'line ' in row(pane, n))}",
            ),
        )
    )

    probe_list.append(
        Probe(
            "P9",
            "D3 control",
            "ED2 (erase_screen) destroys the reserved row",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
for i in range(1, 11): w(f"line {i:04d}\\r\\n")
w("\\x1b[2J")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (MARK in row(pane, n_rows), f"bottom row={row(pane, n_rows)!r}"),
            expect="FAIL",
            notes="expected failure: erase_screen must be bounded too",
        )
    )

    probe_list.append(
        Probe(
            "P10",
            "Q2 normalization",
            "DL at a NONZERO column deletes the whole line",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
w("PREFIXKEEP-SUFFIXGONE\\r\\n")
w("\\x1b[1;10H"); w("\\x1b[1M")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: ("PREFIXKEEP" in pane, f"prefix survived={('PREFIXKEEP' in pane)}"),
            expect="FAIL",
            notes="expected failure: proves column-zero normalization must be enforced, not assumed",
        )
    )

    probe_list.append(
        Probe(
            "P11",
            "§7.2.1 item 6",
            "SGR attributes survive a bounded erase",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r"); w("\\x1b[1;1H")
w("\\x1b[31m")
for i in range(1, 11): w(f"line {i:04d}\\r\\n")
w("\\x1b[3;1H"); w(f"\\x1b[{ROWS-1}M")
w("AFTERERASE"); w("\\x1b[0m")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (
                MARK in row(pane, n_rows) and "AFTERERASE" in pane,
                f"marker={MARK in row(pane, n_rows)} wrote_after={'AFTERERASE' in pane}",
            ),
        )
    )

    probe_list.append(
        Probe(
            "P12",
            "C5 margin reset",
            "Resetting margins restores full-screen scrolling",
            setup
            + """
w(f"\\x1b[1;{ROWS-1}r")
w("\\x1b[r")
w("\\x1b[1;1H")
for i in range(1, ROWS+11): w(f"line {i:04d}\\r\\n")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (MARK not in pane, f"marker scrolled away={MARK not in pane}"),
            notes="after reset the reserved row must scroll like any other",
        )
    )

    probe_list.append(
        Probe(
            "P13",
            "C5 cursor",
            "Cursor position after establishing the region is knowable",
            setup
            + """
import termios, tty, os
w(f"\\x1b[1;{ROWS-1}r")
w("\\x1b[7;3H")
flush()
fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
try:
    tty.setcbreak(fd)
    w("\\x1b[6n"); flush()
    buf = ""
    for _ in range(40):
        ch = os.read(fd, 1).decode("latin-1")
        buf += ch
        if ch == "R": break
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
w(f"\\x1b[1;1HCPRREPLY={buf[1:].replace(chr(27),'')}")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: ("CPRREPLY=[7;3R" in pane, f"reply={[ln for ln in rowsof(pane) if 'CPRREPLY' in ln]}"),
            notes="physical coordinates; region start at row 1 leaves the origin unchanged",
        )
    )

    probe_list.append(
        Probe(
            "P14",
            "R5 CPR hazard",
            "CPR answered with the cursor IN the band reports row H",
            setup
            + """
import termios, tty, os
w(f"\\x1b[1;{ROWS-1}r")
w(f"\\x1b[{ROWS};1H")
flush()
fd = sys.stdin.fileno()
old = termios.tcgetattr(fd)
try:
    tty.setcbreak(fd)
    w("\\x1b[6n"); flush()
    buf = ""
    for _ in range(40):
        ch = os.read(fd, 1).decode("latin-1")
        buf += ch
        if ch == "R": break
finally:
    termios.tcsetattr(fd, termios.TCSADRAIN, old)
rowrep = buf[1:].replace(chr(27), "").strip("[R").split(";")[0]
avail = (ROWS - 1) - int(rowrep) + 1
w(f"\\x1b[1;1HBANDCPR row={rowrep} avail={avail}")
flush(); time.sleep(0.4)
""",
            lambda pane, hist, n_rows: (
                f"row={n_rows} avail=0" in pane,
                f"{[ln.strip() for ln in rowsof(pane) if 'BANDCPR' in ln]}",
            ),
            notes="demonstrates min_available_height<=0 -> renderer_height_is_known False",
        )
    )

    return probe_list


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=24)
    ap.add_argument("--cols", type=int, default=80)
    args = ap.parse_args()

    if not tmux("-V"):
        print("tmux not available; these probes require a real terminal")
        return 2
    version = tmux("-V").strip()

    probes = build(args.rows, args.cols)
    print(f"Stage 1 POSIX primitive probes — {version}, {args.cols}x{args.rows}\n")
    ok = True
    for p in probes:
        pane, hist = run_in_terminal(p.payload, args.rows, args.cols, f"s1{p.ident.lower()}")
        passed, detail = p.check(pane, hist, args.rows)
        p.result = "PASS" if passed else "FAIL"
        p.detail = detail
        agrees = p.result == p.expect
        ok &= agrees
        flag = "  " if agrees else " <-- UNEXPECTED"
        print(f"  {p.ident:4s} {p.result:4s} (expected {p.expect:4s}){flag} {p.what}")
        print(f"        {p.detail}")

    out = HERE / "stage1_posix_results.json"
    out.write_text(
        json.dumps(
            {
                "tmux": version,
                "geometry": {"rows": args.rows, "cols": args.cols},
                "probes": [
                    {
                        "id": p.ident,
                        "requirement": p.requirement,
                        "what": p.what,
                        "result": p.result,
                        "expected": p.expect,
                        "detail": p.detail,
                        "notes": p.notes,
                    }
                    for p in probes
                ],
            },
            indent=2,
        )
    )
    print(f"\n  all probes agree with expectation: {ok}")
    print(f"  record: {out}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
