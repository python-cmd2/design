"""Resize the terminal at the moment a command line is submitted.

Usage: resize_at_submit.py LABEL RENDER [repeats]
"""

import re
import sys
import time

import term
from common import BURST_APP, CLEAR, PYTHON, remnants

label, render = sys.argv[1], sys.argv[2]
repeats = int(sys.argv[3]) if len(sys.argv) > 3 else 4
mode = {"reserved": "auto"}.get(render, render)
SIZES = [(16, 80), (32, 80), (24, 60), (24, 110)]
lost = damaged = 0
for attempt in range(repeats):
    rows, cols = SIZES[attempt % len(SIZES)]
    w = term.Window(24, 80)
    w.line(f"{CLEAR} && {PYTHON} {BURST_APP} {mode}")
    assert w.wait_screen("burst>")
    time.sleep(1.2)
    w.line("burst 30 0")
    assert w.wait_screen("burst done")
    time.sleep(0.8)
    command = "burst 20 100"
    w.line(command)
    w.resize(rows, cols)
    end = time.monotonic() + 20
    while time.monotonic() < end and w.contents().count("burst done") < 2:
        time.sleep(0.2)
    time.sleep(1.2)
    everything = w.lines()
    after_first = everything[
        max(i for i, line in enumerate(everything) if line == "burst done" or line.endswith("burst done")) - 25 :
    ]
    first_done = next(i for i, line in enumerate(everything) if "burst done" in line)
    tail = everything[first_done + 1 :]
    echoed = any(command in line for line in tail)
    numbers = [int(m.group(1)) for line in tail if (m := re.fullmatch(r"burst (\d+)", line))]
    missing = sorted(set(range(20)) - set(numbers))
    stale = remnants(tail)
    lost += not echoed
    bad = bool(missing or stale or not everything[-1].startswith("TOOLBAR"))
    damaged += bad
    print(
        f"{'ok  ' if echoed and not bad else 'FAIL'} {label} to {rows}x{cols}: command line shown: {echoed}; first rows after the earlier output: "
        f"{[line[:22] for line in tail[:3]]}; missing output {missing[:4] or 'none'}; toolbar remnants {stale[:2] or 'none'}",
        flush=True,
    )
    w.line("quit")
    time.sleep(0.8)
    w.close()
print(
    f"{label} ({term.Window.name}): command line lost in {lost} of {repeats}; output otherwise damaged in {damaged} of {repeats}",
    flush=True,
)
