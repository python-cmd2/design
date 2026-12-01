"""Resize a real terminal while a command prints, in each direction.

Usage: resize_cmd.py LABEL RENDER slow|fast [repeats]
  slow: four lines a second, one resize.   fast: 200 lines a second, there and back.
"""

import re
import sys
import time

import term
from common import BURST_APP, CLEAR, PYTHON, remnants

KINDS = {"shorter": (16, 80), "taller": (32, 80), "narrower": (24, 60), "wider": (24, 110)}
label, render, rate = sys.argv[1], sys.argv[2], sys.argv[3]
repeats = int(sys.argv[4]) if len(sys.argv) > 4 else 1
count, delay, resizes = (40, 250, 1) if rate == "slow" else (700, 5, 2)
mode = {"reserved": "auto"}.get(render, render)
damaged = events = 0
for _ in range(repeats):
    for kind, (rows, cols) in KINDS.items():
        w = term.Window(24, 80)
        w.line(f"{CLEAR} && {PYTHON} {BURST_APP} {mode}")
        assert w.wait_screen("burst>"), w.screen()[-4:]
        time.sleep(1.2)
        # Fill the screen first, so that the terminal has a scrollback to bring rows back from.
        w.line("burst 30 0")
        assert w.wait_screen("burst done")
        time.sleep(0.8)
        command = f"burst {count} {delay}"
        w.line(command)
        # Well into this command's own output, not the one before it.
        marker = "burst 6\n" if rate == "slow" else "burst 99\n"
        end = time.monotonic() + 20
        while time.monotonic() < end:
            _, found, after = w.contents().rpartition(command)
            if found and marker in after:
                break
            time.sleep(0.1)
        w.resize(rows, cols)
        if resizes == 2:
            time.sleep(0.7)
            w.resize(24, 80)
        end = time.monotonic() + 40
        while time.monotonic() < end and w.contents().count("burst done") < 2:
            time.sleep(0.3)
        time.sleep(1.5)
        everything = w.lines()
        starts = [index for index, line in enumerate(everything) if command in line]
        tail = everything[starts[-1] :] if starts else everything
        numbers = [int(m.group(1)) for line in tail if (m := re.fullmatch(r"burst (\d+)", line))]
        missing = sorted(set(range(count)) - set(numbers))
        stale = remnants(tail)
        done = max(index for index, line in enumerate(tail) if "burst done" in line)
        blanks = sum(1 for line in tail[1:done] if not line)
        bottom = everything[-1][:16]
        ok = (
            bool(starts)
            and not missing
            and numbers == sorted(numbers)
            and not stale
            and not blanks
            and bottom.startswith("TOOLBAR")
        )
        damaged += not ok
        events += resizes
        print(
            f"{'PASS' if ok else 'FAIL'}  {label} {kind:8}: {'' if starts else 'COMMAND LINE GONE; '}missing lines {missing[:5] or 'none'}; blank rows {blanks}; "
            f"toolbar remnants {stale[:2] or 'none'}; bottom row {bottom!r}",
            flush=True,
        )
        w.line("quit")
        time.sleep(1.0)
        w.close()
        time.sleep(0.3)
print(f"{label} ({term.Window.name}, {rate}): {damaged} of {repeats * len(KINDS)} runs damaged", flush=True)
