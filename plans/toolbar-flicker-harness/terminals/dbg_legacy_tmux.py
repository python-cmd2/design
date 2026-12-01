import sys
import time

import term
from common import CLEAR, FUNCTIONAL_APP, PYTHON

render = sys.argv[1]
w = term.Window(24, 80)
w.line(f"{CLEAR} && TB=1 TBRENDER={render} {PYTHON} {FUNCTIONAL_APP}")
w.wait_screen("app>")
time.sleep(1.2)
print(
    "at the prompt, toolbar rows on screen:",
    [i for i, ln in enumerate(w.screen()) if ln.startswith("TOOLBAR")],
    "history lines",
    len(w.lines()),
)
w.line("slow 6")
w.wait_screen("slow done")
time.sleep(1.0)
lines = w.lines()
print("after `slow 6` (no scrolling needed):")
for i, ln in enumerate(lines):
    if ln:
        print(f"  {i:3d} {ln[:50]}")
w.line("quit")
time.sleep(1)
w.close()
