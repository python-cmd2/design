import time

import term

w = term.Window(24, 80)
print(term.BACKEND, "size", w.size())
w.line("clear; seq 1 60 | sed 's/^/probe /'; echo $TERM $TERM_PROGRAM")
time.sleep(1.5)
lines = w.lines()
probes = [ln for ln in lines if ln.startswith("probe ")]
print("history+screen lines:", len(lines), "| probes held:", len(probes), probes[:1], probes[-1:])
screen = w.screen()
print("screen rows:", len(screen), "| first:", screen[0], "| last non-blank:", [ln for ln in screen if ln][-1][:60])
w.resize(30, 100)
time.sleep(1.2)
print("after resize:", w.size())
w.close()
