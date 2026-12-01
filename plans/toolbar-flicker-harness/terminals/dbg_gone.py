import sys
import time

import term
from common import BURST_APP, CLEAR, PYTHON

w = term.Window(24, 80)
w.line(f"{CLEAR} && {PYTHON} {BURST_APP} auto")
w.wait_screen("burst>")
time.sleep(1.2)
w.line("burst 30 0")
w.wait_screen("burst done")
time.sleep(0.8)
command = "burst 40 250"
w.line(command)
end = time.monotonic() + 20
polls = 0
while time.monotonic() < end and "burst 6\n" not in w.contents().rpartition(command)[2]:
    time.sleep(0.1)
    polls += 1
print("polls", polls, "| command line present before the resize:", any(command in ln for ln in w.lines()))
if len(sys.argv) > 1:
    w.resize(16, 80)
time.sleep(12)
lines = w.lines()
print("present afterwards:", any(command in ln for ln in lines))
for i, ln in enumerate(lines[26:40], 26):
    print(f"{i:3d} {ln[:60]!r}")
w.close()
