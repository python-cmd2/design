"""One pager session with three resizes and a Ctrl-Z, then what the terminal's scrollback holds.

Usage: pager_leftover.py LABEL RENDER
"""

import sys
import time

import term
from common import CLEAR, FUNCTIONAL_APP, PYTHON

label, render = sys.argv[1], sys.argv[2]
w = term.Window(24, 100)
w.line(f"{CLEAR} && TB=1 TBRENDER={render} {PYTHON} {FUNCTIONAL_APP}")
assert w.wait_screen("app>"), w.screen()[-5:]
time.sleep(1.2)
w.line("slow 30")
assert w.wait_screen("slow done")
time.sleep(0.8)
w.line("page 300")
assert w.wait_screen("q: quit"), w.screen()[-4:]
time.sleep(0.8)
w.send(" ")
time.sleep(0.6)
steps = []
for rows, cols in ((18, 80), (30, 110), (24, 100)):
    w.resize(rows, cols)
    time.sleep(1.5)
    now = w.screen()
    steps.append(
        f"{rows}x{cols}: toolbar rows {[i + 1 for i, line in enumerate(now) if line.startswith('TOOLBAR')]}, "
        f"summary rows {[i + 1 for i, line in enumerate(now) if 'q: quit' in line]}, paged {sum(line.startswith('row ') for line in now)}"
    )
w.send("\x1a")
time.sleep(1.5)
stopped = not any("q: quit" in line for line in w.screen())
w.line("fg")
back = w.wait_screen("q: quit")
time.sleep(0.8)
w.send("q")
time.sleep(1.5)
closed = [line for line in w.screen() if line]
w.line("quit")
time.sleep(1.5)
lines = [line for line in w.lines() if line.strip()]
w.close()
print(f"{label}: while paging -> " + " | ".join(steps))
print(f"{label}: Ctrl-Z left the pager: {stopped}; fg brought it back: {back}; after q the screen ends {closed[-2:]}")
print(
    f"{label}: LEFT BEHIND -> paged rows {sum(line.startswith('row ') for line in lines)}; key summaries {sum('q: quit' in ln for ln in lines)}; "
    f"toolbar rows {sum(ln.startswith('TOOLBAR') for ln in lines)}; earlier output lines {sum(ln.startswith('line ') for ln in lines)} of 30",
    flush=True,
)
