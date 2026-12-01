"""Exercise the Textual-hosted toolbar prototype in a real terminal. Usage: textual_scenario.py [shots-prefix]"""

import os
import re
import sys
import time

import term
from common import PYTHON as PY
from common import REPO

# Which example, and its prompt. The standalone example keeps a failed application on the screen until Ctrl-Q.
EXAMPLE = os.environ.get("TEXTUAL_EXAMPLE", "examples/textual_toolbar.py")
PROMPT = "toolbar-demo>" if "tty_toolbar" in EXAMPLE else "demo>"
shots = sys.argv[1] if len(sys.argv) > 1 else None
ROWS, COLS = 24, 80
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{'' if ok or detail == '' else f'  -- {detail}'}", flush=True)


def note(text):
    print(f"  note  {text}", flush=True)


w = term.Window(ROWS, COLS)


def screen():
    return w.screen()


def bar():
    return screen()[-1]


def shot(name):
    if shots:
        w.shot(f"{shots}-{name}.png")


started = time.monotonic()
w.line(f"clear; cd {REPO} && {PY} {EXAMPLE}; echo exit-code=$?")
check("starts and shows the prompt", w.wait_screen(PROMPT, 20))
note(f"time to first prompt: {time.monotonic() - started:.1f} s (includes the driver's own polling)")
time.sleep(1.5)
check("toolbar on the bottom row at the prompt", "idle" in bar() and "commands run: 0" in bar(), bar())
clock = bar()
time.sleep(1.3)
check("toolbar clock ticks at the prompt", bar() != clock, clock)
shot("01-prompt")

# -- during a command ---------------------------------------------------------------------------
w.line("slow 30")
time.sleep(0.4)
misses = []
samples = 0
while samples < 200 and not any("slow done" in ln for ln in screen()):
    samples += 1
    if "running slow" not in bar():
        misses.append(samples)
    time.sleep(0.1)
# The toolbar and the output travel separately, so at the very end the toolbar can say the command is over a
# frame before its last line is drawn. That one sample is not the toolbar going missing.
check(
    "toolbar says 'running slow' at every sample during the command",
    not misses or misses == [samples],
    f"not in samples {misses} of {samples}",
)
time.sleep(0.8)
shown = [ln for ln in screen() if re.fullmatch(r"line \d+", ln)]
check("output scrolls above the toolbar, newest lines shown", shown and shown[-1] == "line 29", shown[-2:])
check("toolbar back to idle after the command", "idle" in bar() and "commands run: 1" in bar(), bar())
everything = [ln for ln in w.lines() if re.fullmatch(r"line \d+", ln)]
note(f"lines of the 30 still reachable in the terminal afterwards (screen + outer scrollback): {len(everything)}")
shot("02-after-slow")

# -- resize during a command -----------------------------------------------------------------------
w.line("burst 24 250")
time.sleep(1.5)
w.resize(16, 60)
time.sleep(1.5)
small = screen()
check("shrunk during a command: toolbar on the new bottom row", "running burst" in small[-1], small[-2:])
w.resize(30, 100)
time.sleep(1.5)
large = screen()
check("grown during a command: toolbar on the new bottom row", "running burst" in large[-1], large[-2:])
check("grown during a command: one toolbar only", sum("commands run" in ln for ln in large) == 1)
end = time.monotonic() + 20
while time.monotonic() < end and "commands run: 2" not in bar():
    time.sleep(0.2)
time.sleep(0.8)
shot("03-after-resizes")
after = screen()
lines = [ln for ln in after if re.fullmatch(r"burst \d+", ln)]
check(
    "after the resizes: the lines still shown are in order with none missing between them",
    lines and lines == [f"burst {n}" for n in range(24 - len(lines), 24)],
    (lines[:3], lines[-2:]),
)
note(f"lines of the 24 printed across the resizes which are still shown: {len(lines)}")
check(
    "after the resizes: prompt and idle toolbar",
    "idle" in after[-1] and any(ln.startswith(PROMPT) for ln in after),
    after[-3:],
)
w.resize(ROWS, COLS)
time.sleep(1.5)

# -- pager, nested input, completion ----------------------------------------------------------------
w.line("page 500")
time.sleep(2.0)
paging = screen()
shot("04-pager")
check(
    "external pager runs inside the pane",
    paging[0].startswith("row 0") and any(ln.startswith("row 2") for ln in paging),
    paging[:2],
)
check("toolbar stays below the pager", "running page" in paging[-1], paging[-1])
w.send(" ")
time.sleep(0.8)
check("the pager pages", not screen()[0].startswith("row 0 "), screen()[0])
w.send("q")
time.sleep(1.2)
check("prompt back after the pager", any(ln.startswith(PROMPT) for ln in screen()) and "idle" in bar(), screen()[-3:])
w.line("ask")
check("read_input prompt shown", w.wait_screen("Value:", 5))
check("toolbar says 'running ask' during read_input", "running ask" in bar(), bar())
w.line("hello")
check("read_input returns", w.wait_screen("got hello", 5))
w.send("he\t")
time.sleep(1.0)
check(
    "tab completion works in the pane",
    any("help" in ln and ln.startswith(PROMPT) for ln in screen()),
    [ln for ln in screen() if ln.startswith(PROMPT)][-1:],
)
w.send("\x03")
time.sleep(0.6)

# -- interrupting and exiting ------------------------------------------------------------------------
w.line("slow 40")
time.sleep(1.5)
w.send("\x03")
time.sleep(1.5)
check(
    "Ctrl-C interrupts a running command",
    any(ln.startswith(PROMPT) for ln in screen()[-6:]) and "idle" in bar(),
    screen()[-4:],
)
w.line("help -v")
time.sleep(1.5)
shot("05-help")
w.line("burst 20000")
began = time.monotonic()
w.wait_screen("burst done", 60)
note(
    f"burst 20000: {[ln for ln in screen() if 'burst done' in ln][-1:]}; shown on screen {time.monotonic() - began:.1f} s after it was typed"
)
w.line("fail")
time.sleep(2.5)
if "tty_toolbar" in EXAMPLE:
    check("a failed application stays on the screen, and the toolbar says so", "exited with code 3" in bar(), bar())
    w.send("\x11")
    time.sleep(2.0)
tail = [ln for ln in w.lines() if ln]
check("the application's exit code is the program's", any("exit-code=3" in ln for ln in tail[-3:]), tail[-3:])
check(
    "nothing of the session is left on the screen afterwards",
    not any("burst" in ln or PROMPT in ln for ln in w.screen()),
    w.screen()[:3],
)
w.close()
failed = [name for name, ok in results if not ok]
print(f"\n{term.Window.name}: {len(results) - len(failed)} passed, {len(failed)} failed")
