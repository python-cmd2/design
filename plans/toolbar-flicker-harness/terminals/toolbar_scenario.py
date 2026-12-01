"""Exercise the toolbar during commands in a real terminal. Usage: toolbar_scenario.py reserved|legacy"""

import sys
import time

import term
from common import CLEAR, FUNCTIONAL_APP, PYTHON

APP = FUNCTIONAL_APP
render = sys.argv[1]
ROWS, COLS = 24, 80
results: list[tuple[str, str]] = []


def check(name: str, ok: bool, detail: object = "") -> None:
    results.append((name, "PASS" if ok else "FAIL"))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}{'' if ok or detail == '' else f'  -- {detail}'}", flush=True)


w = term.Window(ROWS, COLS)


def screen() -> list[str]:
    return w.screen()


def wait_screen(text: str, timeout: float = 25.0) -> bool:
    return w.wait_screen(text, timeout)


def toolbars(lines: list[str]) -> list[int]:
    return [index for index, line in enumerate(lines) if line.startswith("TOOLBAR ")]


def one_toolbar(name: str) -> None:
    """One toolbar row in everything the terminal holds, and it is the bottom row of the screen."""
    everything = w.lines()
    rows, _ = w.size()
    found = toolbars(everything)
    check(name, found == [len(everything) - 1] and len(everything) >= rows, (found, len(everything)))


def prompt_line() -> str:
    body = [line for line in screen()[:-1] if line]
    return body[-1] if body else ""


def shot(name: str) -> None:
    pass


w.line(f"{CLEAR} && TB=1 TBRENDER={render} {PYTHON} {APP}")
check("application starts", wait_screen("app>"))
time.sleep(1.2)
one_toolbar("one toolbar, on the bottom row, at the prompt")
shot("01-prompt")

# -- output scrolling past the toolbar ---------------------------------------------------------
w.line("slow 40")
missing = samples = duplicated = 0
while samples < 300 and not any("slow done" in line for line in screen()):
    current = screen()
    samples += 1
    missing += not current[-1].startswith("TOOLBAR")
    duplicated += len(toolbars(current)) > 1
    time.sleep(0.1)
time.sleep(0.8)
check("toolbar on the bottom row at every sample during a command", missing == 0, f"absent in {missing}/{samples}")
check("never two toolbars on the screen during a command", duplicated == 0, f"{duplicated}/{samples}")
everything = w.lines()
lines = [line for line in everything if line.startswith("line ")]
check(
    "40 lines of output, once each, in order, across scrollback and screen",
    lines == [f"line {n}" for n in range(40)],
    len(lines),
)
one_toolbar("no toolbar row scrolled into the scrollback")
shot("02-after-slow")

# -- resize during a command -------------------------------------------------------------------
w.line("slow 36")
wait_screen("line 4")
w.resize(15, 60)
time.sleep(1.6)
small = screen()
check("shrunk during a command: toolbar on the new bottom row", toolbars(small) == [14], toolbars(small))
shot("03-shrunk-during-command")
wait_screen("line 16")
w.resize(32, 100)
time.sleep(1.6)
large = screen()
check("grown during a command: one toolbar, on the new bottom row", toolbars(large) == [31], toolbars(large))
shot("04-grown-during-command")
wait_screen("line 26")
w.resize(ROWS, COLS)
check("command finishes", wait_screen("slow done"))
time.sleep(1.0)
everything = w.lines()
lines = [line for line in everything if line.startswith("line ")][-36:]
check("resized command: 36 lines, once each, in order", lines == [f"line {n}" for n in range(36)], lines[:6])
one_toolbar("resized command: one toolbar in everything the terminal holds")
shot("05-after-resized-command")

# -- resize at the prompt ----------------------------------------------------------------------
for rows, cols in ((14, 70), (34, 110), (ROWS, COLS)):
    w.resize(rows, cols)
    time.sleep(1.6)
    current = screen()
    check(
        f"at the prompt, resized to {rows}x{cols}: one toolbar on the bottom row",
        toolbars(current) == [rows - 1],
        toolbars(current),
    )
    check(f"at the prompt, resized to {rows}x{cols}: prompt still shown", prompt_line().startswith("app>"), prompt_line())
one_toolbar("after resizing at the prompt: one toolbar in everything the terminal holds")
shot("06-after-prompt-resizes")

# -- lines which do not end ---------------------------------------------------------------------
w.line("progress")
check("progress line finishes", wait_screen("progress done"))
time.sleep(0.6)
check(
    "progress line redrawn in place",
    sum("progress " in line and "%" in line for line in w.lines()) == 1,
    [ln for ln in w.lines() if "%" in ln],
)
w.line("working")
check("unfinished line continued by the next write", wait_screen("Working... finished"))
time.sleep(0.6)
w.line("partial")
time.sleep(1.5)
current = [line for line in screen()[:-1] if line]
check(
    "a line left unfinished is kept, and the prompt starts below it",
    current[-2:] == ["no newline at end", "app>"],
    current[-3:],
)
w.line("twopart long")
check("a long unfinished line is continued", wait_screen("twopart done"))
time.sleep(0.6)
text = "".join(line for line in w.lines())
check("long unfinished line wraps and ends with END", "x" * 200 + "END" in text.replace("\n", ""))
w.line("twopart wide")
wait_screen("twopart done")
time.sleep(0.4)
w.line("richbar")
check("Rich progress bar finishes", wait_screen("richbar done"))
time.sleep(0.6)
one_toolbar("after unfinished lines: one toolbar in everything the terminal holds")
shot("07-unfinished-lines")

# -- nested prompts ----------------------------------------------------------------------------
w.line("ask")
check("read_input prompt shown", wait_screen("Value:"))
time.sleep(0.8)
check("toolbar stays during read_input", toolbars(screen()) == [ROWS - 1], toolbars(screen()))
w.line("hello")
check("read_input returns", wait_screen("got hello"))
w.line("pick")
time.sleep(1.2)
picking = screen()
shot("08-select")
check("toolbar on the bottom row during select", picking[-1].startswith("TOOLBAR") or render == "legacy", picking[-3:])
w.line("")
check("select returns", wait_screen("picked "))
time.sleep(0.6)

# -- handing the terminal to another program ----------------------------------------------------
w.line(f"!less {APP}")
time.sleep(2.0)
guest = screen()
shot("09-less")
check("toolbar gone while less has the terminal", not toolbars(guest), toolbars(guest))
check("less uses the whole window", guest[-1].strip() != "", guest[-2:])
w.send("q")
time.sleep(1.5)
check("toolbar back after less", toolbars(screen()) == [ROWS - 1], toolbars(screen()))
check("prompt back after less", prompt_line().startswith("app>"), prompt_line())

# -- Ctrl-Z during a command --------------------------------------------------------------------
w.line("slow 16")
wait_screen("line 3")
w.send("\x1a")
time.sleep(1.5)
stopped = screen()
shot("10-suspended")
check(
    "Ctrl-Z during a command returns to the shell",
    any("suspended" in line or "Stopped" in line for line in stopped),
    stopped[-4:],
)
check("no toolbar left while suspended", not toolbars(stopped), [stopped[i] for i in toolbars(stopped)])
w.line("fg")
check("the command finishes after fg", wait_screen("slow done"))
time.sleep(1.0)
lines = [line for line in w.lines() if line.startswith("line ")][-16:]
check("suspended command: 16 lines, once each, in order", lines == [f"line {n}" for n in range(16)], lines)
one_toolbar("after fg: one toolbar in everything the terminal holds")

# -- typeahead and exit --------------------------------------------------------------------------
w.line("quiet 2")
time.sleep(0.5)
w.send("noop")
check("quiet command finishes", wait_screen("quiet done"))
time.sleep(0.8)
check("typeahead replayed at the next prompt", any(line.startswith("app> noop") for line in screen()), prompt_line())
if w.raw_keys:
    w.line("")
time.sleep(0.6)
w.line("quit")
time.sleep(2.0)
everything = w.lines()
check("no toolbar row left after quitting", not toolbars(everything), [everything[i] for i in toolbars(everything)][:3])
w.line("seq 1 60 | sed 's/^/after /'")
time.sleep(1.2)
after = screen()
shot("11-after-quit")
w.close()
failed = [name for name, status in results if status == "FAIL"]
print(f"\n{term.Window.name} {render}: {len(results) - len(failed)} passed, {len(failed)} failed")
