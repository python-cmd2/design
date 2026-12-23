"""Functional checks of the bottom toolbar in a pseudo-terminal: does cmd2 still behave?

    uv run --project <cmd2 repo> python functional.py [--cmd2-repo PATH] [--render MODE] [scenario ...]

`acceptance.py` and `dynamic_gate.py` measure one thing precisely: whether the toolbar stays on
screen across silent commands, and whether history survives. This driver is the complement. It
runs `functional_app.py` under a pyte screen and checks the behavior the toolbar has to coexist
with while a command runs: output ordering, typeahead, nested prompts, the built-in pager,
editors, shell commands, pipes, redirection, Ctrl-C, resizing, multiline toolbars, lines of
output left unfinished, and a toolbar callback that raises or blocks.

It asserts on the settled screen a user would see, not on terminal operations, so it says nothing
about flicker. Use it to catch regressions in behavior; use the gates to measure continuity.

`--render` selects `legacy` (default), `reserved` or `off`. `off` is the reference: a plain cmd2
application must pass every check that does not mention the toolbar. On `consolidated_toolbar`,
which has no `cmd2.ToolbarMode`, `legacy` means `enable_bottom_toolbar=True`.

Checks expected to fail are reported as KNOWN rather than FAIL. In legacy rendering: the toolbar
is erased and redrawn around output (the flicker reserved rendering removes), and, on a checkout
which does not bound its wait for the display, a toolbar callback blocked on a lock the command
holds across a pause hangs the application (documented in docs/features/prompt.md). In reserved
rendering: a toolbar of more than one line is clipped to one row until Stage 7, and a line exactly
as wide as the screen is misjudged because pyte drops a pending wrap when the cursor is restored.

Exit status is 0 when nothing failed unexpectedly.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import tempfile
import termios
import time
from pathlib import Path

import pyte
from cmd2_checkout import default_cmd2_repo

HERE = Path(__file__).resolve().parent
APP = HERE / "functional_app.py"
# Set in main(): whether the checkout bounds its wait for the toolbar's display to stop.
HAS_BOUNDED_WAIT = False
HAS_RESERVED_LINES = False
# Set in main(): whether the checkout has the built-in pager (cmd2/pager.py).
HAS_BUILTIN_PAGER = True


class Term:
    """A program in a pseudo-terminal, observed through the screen a terminal would show."""

    def __init__(
        self,
        argv: list[str],
        *,
        rows: int = 24,
        cols: int = 80,
        env: dict[str, str] | None = None,
        history: bool = False,
    ) -> None:
        self.rows, self.cols = rows, cols
        self.screen = pyte.HistoryScreen(cols, rows, history=5000) if history else pyte.Screen(cols, rows)
        self.stream = pyte.ByteStream(self.screen)
        self.raw = bytearray()
        self.exited: int | None = None
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
            child_env = dict(os.environ, TERM="xterm-256color", COLUMNS=str(cols), LINES=str(rows))
            child_env.pop("NO_COLOR", None)
            child_env.update(env or {})
            os.execvpe(argv[0], argv, child_env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        # Answer cursor position queries as a terminal does, from the cursor at that moment.
        self.screen.write_process_input = self._answer_query

    def _answer_query(self, data: str) -> None:
        os.write(self.fd, data.encode())

    def resize(self, rows: int, cols: int) -> None:
        self.rows, self.cols = rows, cols
        self.screen.resize(rows, cols)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        os.kill(self.pid, signal.SIGWINCH)

    def pump(self, seconds: float) -> None:
        """Read output for a fixed time."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            if not select.select([self.fd], [], [], min(left, 0.05))[0]:
                continue
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                data = b""
            if not data:
                try:
                    self.exited = os.waitpid(self.pid, os.WNOHANG)[1]
                except ChildProcessError:
                    self.exited = 0
                return
            self.raw += data
            self.stream.feed(data)

    def wait_for(self, text: str, timeout: float = 10.0) -> bool:
        """Read until text is on the screen."""
        end = time.monotonic() + timeout
        while time.monotonic() < end and self.exited is None:
            if text in self.text():
                return True
            self.pump(0.02)
        return text in self.text()

    def send(self, data: str) -> None:
        os.write(self.fd, data.encode())

    def lines(self) -> list[str]:
        return [line.rstrip() for line in self.screen.display]

    def text(self) -> str:
        return "\n".join(self.lines())

    def scrolled_and_shown(self) -> list[str]:
        """Return the rows which have scrolled off the top, then the rows on the screen."""
        if not isinstance(self.screen, pyte.HistoryScreen):
            raise TypeError("the rows which scrolled off the top are kept only by Term(history=True)")
        above = ["".join(row[column].data for column in range(self.cols)).rstrip() for row in self.screen.history.top]
        return above + self.lines()

    def bottom(self) -> str:
        return self.lines()[-1]

    def cooked(self) -> tuple[bool, bool]:
        """Whether the terminal is in canonical mode, and echoing."""
        local = termios.tcgetattr(self.fd)[3]
        return bool(local & termios.ICANON), bool(local & termios.ECHO)

    def between(self, command: str, marker: str) -> list[str]:
        """Return the rows between the last echo of command and the last row equal to marker."""
        lines = self.lines()
        starts = [index for index, line in enumerate(lines) if line.startswith(f"app> {command}")]
        ends = [index for index, line in enumerate(lines) if line == marker]
        return lines[starts[-1] + 1 : ends[-1]] if starts and ends else ["<not found>"]

    def close(self) -> None:
        if self.exited is None:
            with contextlib.suppress(ProcessLookupError):
                os.kill(self.pid, signal.SIGKILL)
            # A process which is exiting waits for the terminal to take the output it has
            # pending (macOS does, at least), so keep reading while waiting for it. A toolbar
            # with a refresh timer nearly always has some.
            end = time.monotonic() + 5
            while time.monotonic() < end:
                try:
                    if os.waitpid(self.pid, os.WNOHANG)[0]:
                        break
                except ChildProcessError:
                    break
                if select.select([self.fd], [], [], 0.02)[0]:
                    with contextlib.suppress(OSError):
                        os.read(self.fd, 65536)
        os.close(self.fd)


class Run:
    def __init__(self, repo: str, render: str, reserved_lines: int = 1) -> None:
        self.python = str(Path(repo) / ".venv" / "bin" / "python")
        self.render = render
        self.toolbar = render != "off"
        self.reserved_lines = reserved_lines
        self.results: list[tuple[str, str]] = []

    def start(self, *, history: bool = False, **env: str) -> Term:
        mode = {"TB": "0"}
        if self.toolbar:
            mode = {"TB": "1", "TBRENDER": self.render, "TBLINES": str(self.reserved_lines)}
        term = Term([self.python, str(APP)], env={**mode, **env}, history=history)
        if not term.wait_for("app>", 20):
            raise RuntimeError(f"the application did not start:\n{term.text()}")
        term.pump(0.4)
        return term

    def check(self, name: str, ok: bool, detail: object = "", *, known_in: tuple[str, ...] = ()) -> None:
        status = "PASS" if ok else "KNOWN" if self.render in known_in else "FAIL"
        self.results.append((name, status))
        print(f"  {status:5} {name}{'' if ok or detail == '' else f'  -- {detail}'}")

    def toolbar_check(self, name: str, term: Term) -> None:
        """Check the toolbar is on the bottom rows, where a toolbar is enabled at all."""
        if self.toolbar:
            self.check(name, self.toolbar_painted(term), term.lines()[-self.reserved_lines :])

    def toolbar_painted(self, term: Term) -> bool:
        """Whether every row of the toolbar is where it belongs."""
        first, *others = term.lines()[-self.reserved_lines :]
        return first.startswith("TOOLBAR n=") and others == [f"TOOLBAR row {row}" for row in range(2, len(others) + 2)]

    def stray_rows(self, term: Term) -> list[int]:
        """The rows above the toolbar which show some of an old one."""
        above = term.lines()[: -self.reserved_lines]
        return [number for number, line in enumerate(above, 1) if line.startswith("TOOLBAR")]


def scenario_basic(run: Run, tmp: str) -> None:
    term = run.start()
    run.toolbar_check("toolbar on the bottom row at the prompt", term)
    term.send("slow 6\r")
    term.wait_for("line 2")
    if run.toolbar:
        # Typed ahead while the command runs. Without a toolbar the terminal echoes these keys
        # into the middle of the output, which is ordinary terminal behavior and not under test.
        term.send("noop")
    missing = samples = 0
    while "slow done" not in term.text() and samples < 200:
        term.pump(0.05)
        samples += 1
        missing += not run.toolbar_painted(term)
    if run.toolbar:
        run.check(
            "toolbar on the bottom row at every sample during a command",
            missing == 0,
            f"absent in {missing}/{samples} samples",
            known_in=("legacy",),
        )
    if run.toolbar:
        term.wait_for("app> noop", 3)
        run.check("typeahead replayed at the next prompt", "app> noop" in term.text())
    lines = [line for line in term.lines() if line.startswith("line ")]
    run.check("command output complete and in order", lines == [f"line {n}" for n in range(6)], lines)
    term.send("\r")
    term.pump(0.4)
    term.send("printer\r")
    term.wait_for("via stderr")
    run.check("print() and stderr output shown", "via print()" in term.text() and "via stderr" in term.text())
    term.send("boom\r")
    term.wait_for("command blew up")
    term.pump(0.4)
    run.check("a command's exception is reported", "command blew up" in term.text())
    run.toolbar_check("toolbar back after a command's exception", term)
    term.send("quit\r")
    term.pump(1.5)
    run.check("clean exit", term.exited is not None and os.WIFEXITED(term.exited) and os.WEXITSTATUS(term.exited) == 0)
    term.close()


def scenario_prompts(run: Run, tmp: str) -> None:
    term = run.start()
    term.send("ask\r")
    term.wait_for("Value:")
    term.pump(0.5)
    run.toolbar_check("read_input() keeps the toolbar", term)
    term.send("hello\r")
    run.check("read_input() returns the value", term.wait_for("got hello", 3))
    term.send("secret\r")
    term.wait_for("Secret:")
    term.pump(0.4)
    run.toolbar_check("read_secret() keeps the toolbar", term)
    term.send("hunter2\r")
    run.check("read_secret() masks and returns", term.wait_for("got 7 chars", 3) and "hunter2" not in term.text())
    term.send("pick\r")
    term.wait_for("red")
    term.pump(0.4)
    term.send("\r")
    run.check("select() returns the choice", term.wait_for("picked red", 3))
    term.pump(0.4)
    run.toolbar_check("toolbar back after select()", term)
    term.send("raw\r")
    term.wait_for("raw>")
    term.pump(0.3)
    run.check("suspend_bottom_toolbar() gives input() a cooked terminal", term.cooked() == (True, True), term.cooked())
    term.send("typed\n")
    run.check("input() under suspension returns the line", term.wait_for("raw got typed", 3))
    term.close()


def external_pager(run: Run) -> None:
    """A checkout with no built-in pager: an external one takes the terminal and gives it back."""
    term = run.start()
    term.send("page 200\r")
    term.wait_for("row 0")
    term.pump(0.8)
    paging = term.lines()[-1].startswith(":")
    run.check("external pager shows the first rows", paging and "row 5" in term.text(), term.lines()[-2:])
    if run.toolbar:
        run.check("toolbar hidden while the external pager is open", "TOOLBAR" not in term.text(), term.bottom())
    term.send(" ")
    term.pump(0.4)
    run.check("space pages forward", "row 30" in term.text(), term.lines()[0])
    term.send("qnoop")
    term.wait_for("page done", 3)
    term.pump(0.6)
    run.check("q closes the pager and the command continues", "page done" in term.text())
    run.check("keys after q become typeahead", "app> noop" in term.text())
    run.toolbar_check("toolbar back on the bottom row after the pager", term)
    term.send("\r")
    term.pump(0.3)
    term.send("page 5\r")
    term.wait_for("page done", 3)
    term.pump(0.3)
    run.check("output which fits is printed without paging", "row 4" in term.text() and "page done" in term.text())
    run.toolbar_check("toolbar on the bottom row after output which fits", term)
    term.close()


def scenario_pager(run: Run, tmp: str) -> None:
    if not HAS_BUILTIN_PAGER:
        external_pager(run)
        return
    if not run.toolbar:
        print("  (skipped: the built-in pager needs a toolbar)")
        return
    term = run.start()
    term.send("page 200\r")
    term.wait_for("row 0")
    term.pump(0.6)
    run.check("pager shows the first rows", "row 0" in term.text() and "row 5" in term.text())
    run.toolbar_check("toolbar visible under the pager", term)
    term.send(" ")
    term.pump(0.4)
    run.check("space pages forward", "row 30" in term.text(), term.lines()[0])
    term.send("/row 150\r")
    term.pump(0.5)
    run.check("search jumps to a match", "row 150" in term.text(), term.lines()[0])
    term.send("qnoop")
    term.wait_for("page done", 3)
    term.pump(0.5)
    run.check("q closes the pager and the command continues", "page done" in term.text())
    run.check("keys after q become typeahead, not pager input", "app> noop" in term.text())
    run.check("pager content not left on the screen", "row 150" not in term.text())
    term.send("\r\x0c")
    term.pump(0.5)
    term.send("page 5\r")
    term.wait_for("page done", 3)
    term.pump(0.3)
    run.check("output which fits is printed without paging", "row 4" in term.text() and "page done" in term.text())
    term.close()

    # No refresh timer, which is cmd2's default. Nothing then causes a frame except the pager
    # itself, so a first frame which has to be retried must ask for that retry.
    term = run.start(TBREFRESH="0")
    term.send("page 200\r")
    run.check("pager appears without a refresh timer or a key press", term.wait_for("q: quit", 4), term.lines()[:3])
    term.send("q")
    term.wait_for("page done", 3)
    term.pump(0.3)

    # pyte does not model the alternate screen, so both of these are judged from the bytes.
    before = len(term.raw)
    term.send("pagepartial\r")
    term.wait_for("q: quit", 4)
    term.pump(0.3)
    opening = bytes(term.raw[before:])
    start, drawn = opening.find(b"Results: "), opening.find(b"row 0")
    between = opening[start + len(b"Results: ") : drawn] if 0 <= start < drawn else b""
    erase = re.search(rb"\x1b\[\d*[MJ]", between)
    newline = between.find(b"\r\n")
    run.check(
        "a line left unfinished is ended before the pager erases",
        newline != -1 and (erase is None or newline < erase.start()),
        between[:80],
    )
    term.send("q")
    term.wait_for("page done", 3)
    term.pump(0.4)
    whole = bytes(term.raw[before:])
    enters = len(re.findall(rb"\x1b\[\?(?:1049|1047|47)h", whole))
    leaves = len(re.findall(rb"\x1b\[\?(?:1049|1047|47)l", whole))
    # Until Stage 5 (9993b724), reserved rendering refused to record the switch inside a frame,
    # prompt-toolkit had already marked itself as switched, and the retried frame was painted on
    # the main screen: 0 enters and 1 leave. A checkout older than that fails here.
    run.check(
        "the pager draws on the alternate screen and leaves it once",
        (enters, leaves) == (1, 1),
        f"{enters} enters, {leaves} leaves",
    )
    term.send("q")
    term.pump(0.4)
    term.close()


def scenario_external(run: Run, tmp: str) -> None:
    editor = Path(tmp) / "fake_editor.sh"
    editor.write_text('#!/bin/sh\nprintf "EDITOR-RAN %s\\n" "$1"\nread -r reply\nprintf "EDITOR-GOT %s\\n" "$reply"\n')
    editor.chmod(0o755)
    term = run.start(EDITOR=str(editor))
    term.send("shell echo from-shell-$((40+2))\r")
    run.check("shell command output shown", term.wait_for("from-shell-42", 5))
    term.pump(0.5)
    run.toolbar_check("toolbar back after a shell command", term)
    term.send("edit notes.txt\r")
    run.check("editor launched", term.wait_for("EDITOR-RAN", 5))
    term.pump(0.3)
    run.check("editor gets a cooked terminal", term.cooked() == (True, True), term.cooked())
    term.send("answer\n")
    run.check("editor reads a line from the terminal", term.wait_for("EDITOR-GOT answer", 3))
    term.pump(0.5)
    run.toolbar_check("toolbar back after the editor", term)
    term.send("help -v | cat\r")
    run.check("output piped to a process is shown", term.wait_for("Exit this application", 5))
    term.pump(0.5)
    run.toolbar_check("toolbar back after a pipe", term)
    out = Path(tmp) / "out.txt"
    term.send(f"slow 2 > {out}\r")
    term.pump(1.5)
    content = out.read_text() if out.exists() else "<no file>"
    run.check("redirected output goes to the file only", content == "line 0\nline 1\nslow done\n", repr(content))
    term.close()


def scenario_interrupt(run: Run, tmp: str) -> None:
    term = run.start()
    term.send("slow 40\r")
    term.wait_for("line 3")
    term.send("\x03")
    term.pump(1.0)
    run.check("Ctrl-C interrupts a running command", "slow done" not in term.text() and term.lines().count("app>") >= 1)
    term.send("noop\r")
    term.pump(0.5)
    run.check("prompt usable after Ctrl-C", "app> noop" in term.text())
    run.toolbar_check("toolbar back after Ctrl-C", term)
    term.close()


def scenario_resize(run: Run, tmp: str) -> None:
    term = run.start()
    term.send("slow 10\r")
    term.wait_for("line 2")
    term.resize(16, 60)
    term.wait_for("slow done", 6)
    term.pump(0.6)
    run.toolbar_check("toolbar on the new bottom row after a resize during a command", term)
    stray = run.stray_rows(term)
    run.check("no stale toolbar left behind after a resize", not stray, f"rows {stray}")
    term.close()


def scenario_minheight(run: Run, tmp: str) -> None:
    """Shrink an idle prompt below the reservation's two-usable-row floor and grow it back.

    Stage 4's recorded Windows defect was this sequence: at 3 rows the toolbar must be fully
    painted on row 3 with the prompt above it, without Enter or Ctrl-L to repair it. That is for
    one reserved row. Each one more needs a terminal which is a row taller.
    """
    if not run.toolbar:
        print("  (skipped: needs a toolbar)")
        return
    for typed in ("", "par"):
        state = "with partly typed input" if typed else "at an empty prompt"
        term = run.start()
        if typed:
            term.send(typed)
            term.pump(0.3)
        too_short = run.reserved_lines + 1
        for rows in (too_short, too_short + 1, too_short + 2, 24, too_short + 1, 24):
            term.resize(rows, 80)
            term.pump(1.2)
            lines = term.lines()
            prompt = any(line.startswith(f"app> {typed}".rstrip()) for line in lines)
            if rows == too_short:
                run.check(f"prompt still visible at {rows} rows, {state}", prompt, lines)
                continue
            shown = lines[-run.reserved_lines - 2 :]
            run.check(f"toolbar painted on the bottom row at {rows} rows, {state}", run.toolbar_painted(term), shown)
            run.check(f"prompt above the toolbar at {rows} rows, {state}", prompt, shown)
        stray = run.stray_rows(term)
        run.check(f"no stale toolbar left behind after growing back, {state}", not stray, f"rows {stray}")
        term.send("\x15noop\r")
        term.pump(0.8)
        run.check(f"prompt takes a command after growing back, {state}", "app> noop" in term.text())
        run.toolbar_check(f"toolbar on the bottom row after that command, {state}", term)
        term.close()


def scenario_multiline(run: Run, tmp: str) -> None:
    known_in = () if HAS_RESERVED_LINES else ("reserved",)
    if not run.toolbar:
        print("  (skipped: needs a toolbar)")
        return
    wanted = ["TOOLBAR one", "TOOLBAR two"]
    # Reserved rendering has as many rows as it is told to have, on a checkout where it can be told
    term = run.start(TBMODE="multi", TBLINES="2" if HAS_RESERVED_LINES else "1")
    rows = term.lines()[-2:]
    run.check("two-line toolbar at the prompt", [row[:11] for row in rows] == wanted, rows, known_in=known_in)
    term.send("slow 4\r")
    term.wait_for("line 2")
    term.pump(0.2)
    rows = term.lines()[-2:]
    run.check("two-line toolbar during a command", [row[:11] for row in rows] == wanted, rows, known_in=known_in)
    term.close()


def scenario_unfinished(run: Run, tmp: str) -> None:
    """Output which stops in the middle of a line, with more output or the prompt after it."""
    for scrolled in (False, True):
        where = "at the bottom of a scrolled screen" if scrolled else "at the top of the screen"

        def fresh(scrolled: bool = scrolled) -> Term:
            term = run.start()
            if scrolled:
                term.send("slow 30\r")
                term.wait_for("slow done", 20)
                term.pump(0.3)
            return term

        def two_part(kind: str) -> Term:
            term = fresh()
            term.send(f"twopart {kind}\r")
            term.wait_for("twopart done", 8)
            term.pump(0.4)
            return term

        term = fresh()
        term.send("working\r")
        term.pump(0.7)
        run.check(f"unfinished line visible while the command runs, {where}", "Working..." in term.lines())
        term.pump(1.2)
        run.check(f"unfinished line continued by later output, {where}", "Working... finished" in term.lines())
        term.send("progress\r")
        term.wait_for("progress done", 5)
        term.pump(0.4)
        run.check(f"finished progress line kept, {where}", "progress 100%" in term.lines())
        term.send("endpartial\r")
        term.pump(1.0)
        run.check(f"last line without a newline kept, {where}", "last line without newline" in term.text())
        term.close()

        term = two_part("long")
        got = term.between("twopart", "twopart done")
        run.check(f"line wrapping over three rows, {where}", got == ["x" * 80, "x" * 80, "x" * 40 + "END"], got)
        term.close()
        term = two_part("exact")
        got = term.between("twopart", "twopart done")
        # Reserved rendering saves and restores the cursor around each toolbar paint. A terminal
        # keeps a pending wrap across that (DECSC saves the last-column flag), but pyte clamps
        # the cursor on restore, so under pyte the next character overwrites the last column.
        # Check this one in a real terminal:  printf '%80s' | tr ' ' y; printf '\0337\0338Z\n'
        run.check(f"line exactly as wide as the screen, {where}", got == ["y" * 80, "Z"], got, known_in=("reserved",))
        term.close()
        term = two_part("wide")
        got = "".join(term.between("twopart", "twopart done")).replace(" ", "")
        run.check(f"wide characters wrapping, {where}", got == "漢字" * 45 + "END", got[-12:])
        term.close()
        term = two_part("color")
        rows = [index for index, line in enumerate(term.lines()) if line == "red still"]
        colors = {term.screen.buffer[rows[-1]][column].fg for column in range(9)} if rows else set()
        run.check(f"color carried across two writes, {where}", colors == {"red"}, colors)
        term.close()
        term = two_part("stderr")
        got = term.between("twopart", "twopart done")
        run.check(f"stderr and stdout share a line, {where}", got == ["err partial out"], got)
        term.close()

        term = fresh()
        term.send("richbar\r")
        term.pump(0.6)
        live = [line for line in term.lines() if line.startswith("Rich")]
        term.wait_for("richbar done", 8)
        term.pump(0.4)
        got = term.between("richbar", "richbar done")
        run.check(f"Rich progress bar visible while running, {where}", len(live) == 1, live)
        run.check(f"Rich progress bar leaves one line at 100%, {where}", len(got) == 1 and "100%" in got[0], got)
        run.toolbar_check(f"toolbar on the bottom row after a progress bar, {where}", term)
        term.close()


def scenario_tall(run: Run, tmp: str) -> None:
    """An unfinished line about as tall as the screen: its first rows scroll away before it is finished.

    Such a line can't be continued in place once its start has left the screen. Whichever way
    it is finished, each of its rows must be shown exactly once, in order, counting the rows
    which scrolled off the top.
    """
    for toolbar_mode in ("plain", "multi"):
        if toolbar_mode == "multi" and not run.toolbar:
            continue
        for scrolled in (False, True):
            for height in (20, 21, 22, 23, 24, 25, 30):
                term = run.start(history=True, TBMODE=toolbar_mode)
                if scrolled:
                    term.send("slow 30\r")
                    term.wait_for("slow done", 20)
                    term.pump(0.3)
                term.send(f"tall {height}\r")
                term.wait_for("tall done", 8)
                term.pump(0.4)
                rows = term.scrolled_and_shown()
                starts = [index for index, row in enumerate(rows) if row.startswith(f"app> tall {height}")]
                ends = [index for index, row in enumerate(rows) if row == "tall done"]
                got = rows[starts[-1] + 1 : ends[-1]] if starts and ends else ["<not found>"]
                body = [f"{number:02d}" + "." * 78 for number in range(height - 1)]
                last = f"{height - 1:02d}" + "." * 38
                continued = [*body, last + "END"]
                ended = [*body, last, "END"]
                toolbar = "one-row" if toolbar_mode == "plain" else "two-row"
                where = "scrolled screen" if scrolled else "fresh screen"
                how = "continued" if got == continued else "ended" if got == ended else "wrong"
                labels = [row[:2] if row[:2].isdigit() else row[:6] for row in got]
                run.check(
                    f"unfinished line of {height} rows shown once ({how}), {toolbar} toolbar, {where}",
                    how != "wrong",
                    labels,
                )
                term.close()


def scenario_failures(run: Run, tmp: str) -> None:
    if not run.toolbar:
        print("  (skipped: needs a toolbar)")
        return
    term = run.start()
    before = len(term.raw)
    term.send("failbar\r")
    done = term.wait_for("failbar done", 8)
    term.pump(1.0)
    tracebacks = term.raw[before:].count(b"Traceback")
    run.check("command survives a toolbar callback which raises", done)
    run.check("a raising toolbar callback is not reported repeatedly", tracebacks <= 1, f"{tracebacks} tracebacks")
    term.send("noop\r")
    term.pump(0.8)
    run.toolbar_check("toolbar back for the next command once the callback works again", term)
    term.send("failask\r")
    run.check("command survives a callback which keeps raising across a pause", term.wait_for("failask done", 8))
    term.pump(0.8)
    run.check("the application is still running", term.exited is None)
    term.close()

    term = run.start()
    term.send("deadlock\r")
    term.wait_for("about to suspend", 5)
    # Either the command finishes, or cmd2 gives up on the toolbar and fails the command. What
    # must not happen is an application which never takes another command. `consolidated_toolbar`
    # waits without bound, so this is expected to fail there; the reserved-row branches bound it.
    recovered = term.wait_for("deadlock done", 15)
    if not recovered:
        term.pump(1.0)
        term.send("noop\r")
        term.pump(2.0)
        lines = term.lines()
        echoed = [index for index, line in enumerate(lines) if line == "app> noop"]
        recovered = bool(echoed) and any(line.startswith("app>") for line in lines[echoed[-1] + 1 :])
    run.check(
        "the application takes commands again after a toolbar callback blocked on the command's lock",
        recovered,
        "no prompt 18 seconds later",
        known_in=("legacy",) if not HAS_BOUNDED_WAIT else (),
    )
    term.close()


def scenario_latency(run: Run, tmp: str) -> None:
    term = run.start()
    samples = []
    for number in range(15):
        started = time.monotonic()
        term.send("noop\r")
        deadline = started + 5
        while time.monotonic() < deadline:
            term.pump(0.002)
            if sum(line.startswith("app>") for line in term.lines()) >= number + 2:
                break
        samples.append(time.monotonic() - started)
    term.close()
    median = sorted(samples)[len(samples) // 2]
    run.check(f"an empty command returns to the prompt promptly ({median * 1000:.0f} ms median)", median < 0.25)


SCENARIOS = {
    name.removeprefix("scenario_"): function for name, function in list(globals().items()) if name.startswith("scenario_")
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("scenarios", nargs="*", choices=[*SCENARIOS, []], help="default: all")
    parser.add_argument("--cmd2-repo", default=default_cmd2_repo())
    parser.add_argument("--render", choices=["legacy", "reserved", "off"], default="legacy")
    parser.add_argument("--reserved-lines", type=int, choices=[1, 2, 3], default=1, help="with --render reserved")
    args = parser.parse_args()
    if args.reserved_lines != 1 and args.render != "reserved":
        parser.error("--reserved-lines needs --render reserved")

    global HAS_BOUNDED_WAIT, HAS_BUILTIN_PAGER, HAS_RESERVED_LINES  # noqa: PLW0603
    HAS_RESERVED_LINES = "bottom_toolbar_reserved_lines" in (Path(args.cmd2_repo) / "cmd2" / "cmd2.py").read_text(
        encoding="utf-8"
    )
    HAS_BUILTIN_PAGER = (Path(args.cmd2_repo) / "cmd2" / "pager.py").exists()
    toolbar_source = Path(args.cmd2_repo) / "cmd2" / "command_toolbar.py"
    HAS_BOUNDED_WAIT = "_SHUTDOWN_TIMEOUT" in toolbar_source.read_text(encoding="utf-8")
    run = Run(args.cmd2_repo, args.render, args.reserved_lines)
    with tempfile.TemporaryDirectory() as tmp:
        for name in args.scenarios or SCENARIOS:
            print(f"{name}:")
            try:
                SCENARIOS[name](run, tmp)
            except Exception as error:  # noqa: BLE001 - one broken scenario must not hide the others
                run.check(f"scenario {name} ran to completion", False, repr(error))

    counts = {status: sum(1 for _, got in run.results if got == status) for status in ("PASS", "KNOWN", "FAIL")}
    print(
        f"\n{counts['PASS']} passed, {counts['KNOWN']} known limitations, {counts['FAIL']} failed  (render={args.render}, reserved lines={args.reserved_lines})"
    )
    for name, status in run.results:
        if status != "PASS":
            print(f"  {status}: {name}")
    return 1 if counts["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())
