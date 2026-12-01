import time

import term
from common import REPO

w = term.Window(24, 80)
w.line(f"clear; cd {REPO} && .venv/bin/python examples/textual_toolbar.py; echo exit-code=$?")
print("prompt shown:", w.wait_screen("demo>", 20))
time.sleep(1.5)
for i, ln in enumerate(w.screen()):
    if ln:
        print(f"{i:2d} {ln[:78]}")
w.line("slow 8")
missing = samples = 0
while samples < 60 and not any("slow done" in ln for ln in w.screen()):
    samples += 1
    bottom = w.screen()[-1]
    missing += "running slow" not in bottom
    time.sleep(0.1)
print(f"during slow: toolbar on the bottom row saying 'running slow' in {samples - missing}/{samples} samples")
time.sleep(0.8)
for i, ln in enumerate(w.screen()):
    if ln:
        print(f"{i:2d} {ln[:78]}")
w.line("quit")
time.sleep(2.0)
print("after quit:", [ln[:60] for ln in w.lines() if ln][-3:])
w.close()
