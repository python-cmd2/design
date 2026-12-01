"""Real-terminal scrollback check for the cmd2 bottom toolbar.

    uv run --project <cmd2 checkout> python scrollback_check.py

A human drives this in a real terminal, because no emulator run substitutes for
one: pyte models a screen, not a terminal's own scrollback, its scroll regions,
its resize behaviour, or how fast a frame is actually presented.

Every committed line is uniquely numbered and self-describing, so a later
inspection of the scrollback can establish completeness, ordering and
exactly-once without the tester having to remember what was typed.
"""

import sys

import cmd2

WIDE = "W" * 125  # forces a wrapped input line at any usual terminal width


class App(cmd2.Cmd):
    def __init__(self) -> None:
        super().__init__(allow_cli_args=False, bottom_toolbar_mode=cmd2.ToolbarMode.LEGACY, refresh_interval=0.5)
        self.prompt = "sbcheck> "
        self._n = 0

    def get_bottom_toolbar(self):
        return [("", f"TOOLBARMARKER n={self._n}")]

    def do_line(self, _) -> None:
        """Emit one uniquely numbered, self-describing scrollback line."""
        self._n += 1
        self.poutput(f"LINE {self._n:04d} of the scrollback check -- if you can read this, it survived")

    def do_burst(self, _) -> None:
        """Emit 60 numbered lines at once, to force several scrolls in one command."""
        for _ in range(60):
            self.do_line(_)

    def do_wide(self, _) -> None:
        """Emit one line wider than the terminal, to test wrapped-line scrollback."""
        self._n += 1
        self.poutput(f"WIDE {self._n:04d} {WIDE} END{self._n:04d}")


if __name__ == "__main__":
    print("Type 'line' repeatedly, then 'burst', then 'wide'. See the procedure doc.")
    sys.exit(App().cmdloop())
