import time

import term
from common import CLEAR, FUNCTIONAL_APP, PYTHON

w = term.Window(24, 80)
assert isinstance(w, term.TerminalAppWindow), "this script is for Terminal.app: run it with TERMINAL_BACKEND=terminal"
w.line(f"{CLEAR} && TB=1 TBRENDER=reserved {PYTHON} {FUNCTIONAL_APP}")
w.wait_for("app>")
time.sleep(1.5)
w.line("slow 3")
w.wait_for("slow done")
time.sleep(1.0)
contents = w._tab("return contents").split("\n")
history = w._tab("return history").split("\n")
print("contents:", len(contents), "lines; non-blank at", [i for i, ln in enumerate(contents) if ln.strip()])
print("history :", len(history), "lines; non-blank at", [i for i, ln in enumerate(history) if ln.strip()])
print("last 3 of contents:", [ln[:20] for ln in contents[-3:]])
print("last 3 of history :", [ln[:20] for ln in history[-3:]])
w.line("quit")
time.sleep(1)
w.close()
