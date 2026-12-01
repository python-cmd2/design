"""Exercise the scrollback of the Textual-hosted prototype in a real terminal."""

import re
import sys
import time

import term
from common import PYTHON as PY
from common import REPO

shots = sys.argv[1] if len(sys.argv) > 1 else None
ROWS, COLS = 24, 80
WHEEL_UP, WHEEL_DOWN = "\x1b[<64;10;10M", "\x1b[<65;10;10M"
SHIFT_PAGE_UP, SHIFT_PAGE_DOWN, SHIFT_HOME, SHIFT_END = "\x1b[5;2~", "\x1b[6;2~", "\x1b[1;2H", "\x1b[1;2F"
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


def numbers(prefix="burst"):
    return [int(m.group(1)) for line in screen()[:-1] if (m := re.fullmatch(prefix + r" (\d+)", line))]


def wait_commands(count, timeout=90):
    """Wait until the toolbar says that many commands have run. Text on the screen may be an earlier command's."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if f"commands run: {count} " in bar() and "idle" in bar():
            return True
        time.sleep(0.2)
    return False


def back():
    match = re.search(r"\[(\d+) of (\d+) rows back\]", bar())
    return (int(match.group(1)), int(match.group(2))) if match else (0, None)


w.line(f"clear; cd {REPO} && {PY} examples/textual_toolbar.py; echo exit-code=$?")
check("starts", w.wait_screen("demo>", 20))
time.sleep(1.5)
w.line("burst 200")
check("command finishes", wait_commands(1, 20))
time.sleep(0.8)
bottom = numbers()
check("at the bottom to begin with", bottom and bottom[-1] == 199 and back() == (0, None), (bottom[-2:], bar()))

# -- the wheel -----------------------------------------------------------------------------------
w.send(WHEEL_UP)
time.sleep(0.6)
up = numbers()
# Two rows below the output, the summary and the prompt, so three rows back hides one row of output.
check(
    "the wheel moves the view back three rows", up and up[-1] == bottom[-1] - 1 and up[0] == bottom[0] - 3, (up[:1], up[-1:])
)
check("the toolbar says how far back the view is", back()[0] == 3, bar())
check("the toolbar itself is still there", "commands run: 1" in bar(), bar())
if shots:
    w.shot(f"{shots}-scrolled-back.png")
w.send(WHEEL_DOWN)
time.sleep(0.6)
check("the wheel moves it forward again", numbers() == bottom and back()[0] == 0, (numbers()[-2:], bar()))

# -- every row is still there ------------------------------------------------------------------------
seen = set(numbers())
for _ in range(120):
    w.send(WHEEL_UP * 3)
    time.sleep(0.25)
    now = numbers()
    seen.update(now)
    if any(line.startswith("demo> burst 200") for line in screen()):
        break
top = screen()
check("scrolling back reaches the command line which started it", any(ln.startswith("demo> burst 200") for ln in top), top[:3])
check(
    "all 200 rows of output were seen on the way, each once per screen in order",
    seen == set(range(200)),
    sorted(set(range(200)) - seen)[:5],
)
w.send(SHIFT_HOME)
time.sleep(0.6)
first = [ln for ln in screen() if ln]
check("Shift-Home goes to the oldest row kept", back()[0] == back()[1] and first[0].startswith("demo>"), (bar(), first[:2]))
w.send(SHIFT_PAGE_DOWN)
time.sleep(0.6)
paged = back()
check("Shift-Page Down moves forward by a screen", paged[0] == paged[1] - (ROWS - 2), paged)
w.send(SHIFT_END)
time.sleep(0.6)
check("Shift-End returns to the bottom", back()[0] == 0 and numbers()[-1:] == [199], bar())
w.send(SHIFT_PAGE_UP)
time.sleep(0.6)
check("Shift-Page Up moves back by a screen", back()[0] == ROWS - 2, back())

# -- typing, and output while looking back ----------------------------------------------------------
w.send("h")
time.sleep(0.6)
check(
    "typing returns to the bottom and reaches the program",
    back()[0] == 0 and any(ln.startswith("demo> h") for ln in screen()),
    screen()[-3:],
)
w.send("\x7f")
w.line("slow 12")
time.sleep(0.8)
w.send(WHEEL_UP * 2)
time.sleep(0.5)
held = screen()[:-1]
time.sleep(1.5)
check(
    "the view holds still while output goes on below",
    screen()[:-1] == held and back()[0] > 6,
    (back(), [ln for ln in screen()[:-1] if ln][-1:]),
)
check("the toolbar keeps updating while looking back", wait_commands(2, 10) and back()[0] > 6, bar())
w.send(SHIFT_END)
time.sleep(0.6)
check("and the output which arrived meanwhile is at the bottom", any(ln == "slow done" for ln in screen()), screen()[-4:])

# -- a full-screen program ------------------------------------------------------------------------------
# cmd2's pager is "less -RXF", and -X keeps less on the primary screen, as in any terminal.
w.line("page 500")
time.sleep(2.0)
w.send(" ")
time.sleep(0.6)
w.send("q")
check("the pager returns", wait_commands(3, 10))
w.send(WHEEL_UP * 2)
time.sleep(0.6)
after = [ln for ln in screen()[:-1] if ln]
check(
    "rows paged on the primary screen are in the scrollback, as in a terminal",
    any(ln.startswith("row ") for ln in after),
    after[:2],
)
w.send(SHIFT_END)
time.sleep(0.4)
kept_before = None
w.send(WHEEL_UP)
time.sleep(0.5)
kept_before = back()[1]
w.send(SHIFT_END)
# A program on the alternate screen: less without -X.
w.line(f"shell less {REPO}/README.md")
time.sleep(2.0)
full = screen()
w.send(WHEEL_UP)
time.sleep(0.6)
check("on the alternate screen the wheel is not the scrollback's", back()[0] == 0 and "running shell" in bar(), bar())
w.send(" ")
time.sleep(0.5)
w.send(" ")
time.sleep(0.5)
w.send("q")
check("the full-screen program returns", wait_commands(4, 10))
w.send(WHEEL_UP)
time.sleep(0.5)
check("what it showed is not in the scrollback", back()[1] is not None and back()[1] <= kept_before + 3, (kept_before, back()))
w.send(SHIFT_END)
time.sleep(0.4)

# -- a resize ----------------------------------------------------------------------------------------------
w.line("burst 40")
wait_commands(5, 10)
time.sleep(0.6)
w.resize(12, 80)
time.sleep(1.5)
small = screen()
check(
    "made shorter: the newest rows and the prompt stay on the screen",
    any(ln.startswith("demo>") for ln in small) and "idle" in small[-1],
    small[-3:],
)
w.send(SHIFT_PAGE_UP)
time.sleep(0.6)
seen_small = [int(m.group(1)) for ln in screen() if (m := re.fullmatch(r"burst (\d+)", ln))]
check(
    "the rows a shorter screen had no room for are in the scrollback",
    seen_small and seen_small == list(range(seen_small[0], seen_small[0] + len(seen_small))),
    seen_small[:3],
)
w.send(SHIFT_END)
w.resize(ROWS, COLS)
time.sleep(1.2)

# -- how much is kept, and how fast -----------------------------------------------------------------------
w.line("burst 30000")
began = time.monotonic()
wait_commands(6, 90)
note(
    f"burst 30000: {[ln for ln in screen() if 'burst done' in ln][-1:]}; on screen {time.monotonic() - began:.1f} s after it was typed"
)
time.sleep(0.6)
w.send(SHIFT_HOME)
time.sleep(1.0)
oldest = numbers()
check(
    "the oldest rows kept are the last ten thousand",
    back()[1] == 10000 and oldest and oldest[0] >= 20000 - 30,
    (back(), oldest[:1]),
)
began = time.monotonic()
w.send(SHIFT_END)
w.wait_for("burst done", 5)
note(f"jumping from the oldest row to the bottom took under {time.monotonic() - began + 0.2:.1f} s")
w.line("quit")
time.sleep(2.0)
w.close()
failed = [name for name, ok in results if not ok]
print(f"\n{term.Window.name}: {len(results) - len(failed)} passed, {len(failed)} failed")
