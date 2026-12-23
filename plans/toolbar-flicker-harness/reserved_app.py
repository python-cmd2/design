"""Stage 3 gate: an ordinary cmd2 application with the toolbar in reserved rows.

This is the first harness app that is simply a cmd2 application. `pinned.py` drove the Stage 2a
adapter and `pinned_dynamic.py` drove the Stage 2b painter, because in each case the machinery
existed but nothing was wired to it. Stage 3 wired it, so the thing under test is now what a
user would run:

    cmd2.Cmd(bottom_toolbar_mode=cmd2.ToolbarMode.RESERVED)

Everything the observer looks at -- the toolbar's presence at startup and after every command,
the operations that would remove it, the committed history -- is produced by cmd2's own command
loop, prompt, renderer and output paths.

The toolbar's content carries the stable marker the observer tracks plus a counter, so a run
cannot pass by having a toolbar that stopped updating. `dynamic_gate.py` checks the counter;
`acceptance.py` checks continuity and history.

The mode is forced rather than automatic on purpose. `auto` would fall back silently if a
prerequisite were missing, and a gate that can pass by not testing the thing is not a gate.

``HARNESS_RESERVED`` says how many rows to reserve, 1 if it is not set. Each row of a taller toolbar
has a marker with its number and the counter, so that losing one of them, or not updating it, shows.
With 0 there is no toolbar, and evaluating its content is an error.
"""

import os
import sys
from typing import Any

import cmd2
from cmd2.plugin import CommandFinalizationData

MARKER = "TOOLBARMARKER"
LINES = int(os.environ.get("HARNESS_RESERVED", "1"))
# Left out for one line, so that a checkout from before the setting existed can be measured too
OPTIONS: dict[str, Any] = {} if LINES == 1 else {"bottom_toolbar_reserved_lines": LINES}


class App(cmd2.Cmd):
    def __init__(self) -> None:
        super().__init__(
            allow_cli_args=False,
            bottom_toolbar_mode=cmd2.ToolbarMode.RESERVED,
            refresh_interval=0.5,
            **OPTIONS,
        )
        self.prompt = "app> "
        self._commands = 0
        self._done_path = os.environ.get("CMD2_DONE_FILE")
        self.register_cmdfinalization_hook(self._count_and_signal)

    def get_bottom_toolbar(self) -> str:
        """The toolbar cmd2 renders: on each line a fixed marker and a value that changes every command."""
        if LINES == 0:
            raise AssertionError("the content of a toolbar with no lines was asked for")
        if LINES == 1:
            return f"{MARKER} count={self._commands}"
        return "\n".join(f"{MARKER}{number} count={self._commands}" for number in range(1, LINES + 1))

    def _count_and_signal(self, data: CommandFinalizationData) -> CommandFinalizationData:
        """Advance the counter, then report that the command finished.

        The order matters for the capture: the completion signal closes a window, so the
        content change has to be inside the window it belongs to.
        """
        self._commands += 1
        if self._done_path:
            with open(self._done_path, "a") as handle:
                handle.write("done\n")
                handle.flush()
        return data

    def do_noop(self, _) -> None:
        """Do nothing, silently. The guarantee under test covers commands that print nothing."""


if __name__ == "__main__":
    sys.exit(App().cmdloop())
