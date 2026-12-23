"""Functional test application for `functional.py`: commands which exercise the toolbar's edges.

Unlike the continuity apps, this one prints, prompts, pages, fails and blocks on purpose. Each
command isolates one behavior the bottom toolbar has to coexist with while a command runs.

It runs on every toolbar branch. `consolidated_toolbar` (PR #1745) and `main` after it take
`enable_bottom_toolbar`; the reserved-row branches take `bottom_toolbar_mode`. Environment:

    TB=0          disable the toolbar (the reference behavior of a plain cmd2 application)
    TBRENDER=...  legacy (default) or reserved, where `cmd2.ToolbarMode` exists
    TBMODE=multi  return a two-line toolbar
    TBLINES=N     reserve N rows, and unless TBMODE says otherwise return as many lines (default 1)
    TBREFRESH=N   toolbar refresh interval in seconds (default 0.2; 0 disables the timer)
"""

import os
import sys
import threading
import time
from typing import Any

import cmd2


class App(cmd2.Cmd):
    def __init__(self):
        toolbar = os.environ.get("TB", "1") == "1"
        self.lines = int(os.environ.get("TBLINES", "1"))
        enable: dict[str, Any]
        if hasattr(cmd2, "ToolbarMode"):
            # The reserved-row branches replaced the flag with a mode.
            mode = os.environ.get("TBRENDER", "legacy") if toolbar else "off"
            enable = {"bottom_toolbar_mode": mode}
            if self.lines != 1:
                enable["bottom_toolbar_reserved_lines"] = self.lines
        else:
            enable = {"enable_bottom_toolbar": toolbar}
        super().__init__(
            **enable,
            refresh_interval=float(os.environ.get("TBREFRESH", "0.2")) if toolbar else 0,
            allow_cli_args=False,
            include_py=True,
        )
        self.prompt = "app> "
        self.calls = 0
        self.shared = threading.Lock()
        self.mode = os.environ.get("TBMODE", "plain")
        self.fail_after = None
        self.block = False

    def get_bottom_toolbar(self):
        self.calls += 1
        if self.fail_after is not None and self.calls > self.fail_after:
            raise RuntimeError("toolbar callback failed")
        if self.block:
            with self.shared:
                pass
        if self.mode == "multi":
            return f"TOOLBAR one n={self.calls}\nTOOLBAR two"
        return "\n".join([f"TOOLBAR n={self.calls}", *(f"TOOLBAR row {row}" for row in range(2, self.lines + 1))])

    def do_slow(self, arg):
        """Print lines slowly."""
        count = int(arg or 5)
        for number in range(count):
            self.poutput(f"line {number}")
            time.sleep(0.25)
        self.poutput("slow done")

    def do_quiet(self, arg):
        """Sleep without output."""
        time.sleep(float(arg or 2))
        self.poutput("quiet done")

    def do_noop(self, _):
        """Do nothing."""

    def do_ask(self, _):
        value = self.read_input("Value: ")
        self.poutput(f"got {value}")

    def do_secret(self, _):
        value = self.read_secret("Secret: ")
        self.poutput(f"got {len(value)} chars")

    def do_pick(self, _):
        self.poutput(f"picked {self.select(['red', 'green'])}")

    def do_page(self, arg):
        rows = int(arg or 200)
        self.ppaged("\n".join(f"row {number}" for number in range(rows)))
        self.poutput("page done")

    def do_pagepartial(self, arg):
        """Leave a line unfinished, then page."""
        self.poutput("Results: ", end="")
        self.ppaged("\n".join(f"row {number}" for number in range(int(arg or 200))))

    def do_partial(self, _):
        self.stdout.write("no newline at end")
        self.stdout.flush()

    def do_working(self, _):
        """An unterminated line, finished later."""
        self.stdout.write("Working...")
        self.stdout.flush()
        time.sleep(1.2)
        self.stdout.write(" finished\n")

    def do_progress(self, _):
        """A progress line redrawn in place with carriage returns."""
        for percent in range(0, 101, 10):
            self.stdout.write(f"\rprogress {percent:3d}%")
            self.stdout.flush()
            time.sleep(0.15)
        self.stdout.write("\n")
        self.poutput("progress done")

    def do_endpartial(self, _):
        self.poutput("first line")
        self.poutput("last line without newline", end="")

    def do_twopart(self, arg):
        """Write an unfinished first part, wait, then finish the line."""
        first, second = {
            "long": ("x" * 200, "END"),
            "exact": ("y" * 80, "Z"),
            "color": ("\x1b[31mred", " still\x1b[0m"),
            "wide": ("\u6f22\u5b57" * 45, "END"),
            "stderr": ("err partial ", "out"),
        }[str(arg)]
        target = sys.stderr if str(arg) == "stderr" else self.stdout
        target.write(first)
        target.flush()
        time.sleep(0.8)
        self.stdout.write(second + "\n")
        self.poutput("twopart done")

    def do_tall(self, arg):
        """Write an unfinished line of that many rows, each row numbered, then finish it."""
        rows = int(arg)
        line = "".join(f"{number:02d}" + "." * 78 for number in range(rows - 1)) + f"{rows - 1:02d}" + "." * 38
        self.stdout.write(line)
        self.stdout.flush()
        time.sleep(0.8)
        self.stdout.write("END\n")
        self.poutput("tall done")

    def do_richbar(self, _):
        from rich.console import Console
        from rich.progress import track

        console = Console(file=self.stdout, force_terminal=True, width=60)
        for _item in track(range(8), description="Rich", console=console):
            time.sleep(0.12)
        self.poutput("richbar done")

    def do_dots(self, arg):
        for _ in range(int(arg or 30)):
            self.stdout.write(".")
            self.stdout.flush()
            time.sleep(0.02)
        self.stdout.write("\n")
        self.poutput("dots done")

    def do_printer(self, _):
        print("via print()")
        sys.stderr.write("via stderr\n")

    def do_failbar(self, _):
        """Make the toolbar callback raise while a command runs."""
        self.fail_after = self.calls + 2
        time.sleep(1.5)
        self.poutput("failbar done")
        self.fail_after = None

    def do_failask(self, _):
        """Keep the toolbar callback failing across a nested prompt and command finalization."""
        self.fail_after = self.calls + 2
        time.sleep(0.8)
        with self.suspend_bottom_toolbar():
            self.poutput("failask suspended")
        self.poutput("failask resumed")
        self.onecmd_plus_hooks("noop")
        self.poutput("failask done")
        self.fail_after = None

    def do_fixbar(self, _):
        self.fail_after = None
        self.poutput("fixbar done")

    def do_deadlock(self, _):
        """Hold a lock the toolbar callback wants, across something that suspends the toolbar."""
        self.block = True
        with self.shared:
            time.sleep(0.6)
            self.poutput("about to suspend")
            with self.suspend_bottom_toolbar():
                self.poutput("suspended")
        self.block = False
        self.poutput("deadlock done")

    def do_raw(self, _):
        with self.suspend_bottom_toolbar():
            value = input("raw> ")
        self.poutput(f"raw got {value}")

    def do_boom(self, _):
        raise ValueError("command blew up")


if __name__ == "__main__":
    sys.exit(App().cmdloop())
