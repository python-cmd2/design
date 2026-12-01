import sys
import time

import term
from common import BURST_APP, CLEAR, PYTHON

w = term.Window(24, 80)
w.line(f"{CLEAR} && {PYTHON} {BURST_APP} auto")
print("prompt:", w.wait_screen("burst>"))
time.sleep(1.2)
w.line("burst 30 0")
print("done:", w.wait_screen("burst done"))
time.sleep(0.8)
w.line("burst 40 250")
time.sleep(2.5)
w.resize(int(sys.argv[1]), int(sys.argv[2]))
time.sleep(12)
for i, ln in enumerate(w.lines()):
    if ln:
        print(f"{i:3d} {ln[:70]}")
w.close()
