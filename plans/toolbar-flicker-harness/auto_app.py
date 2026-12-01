"""Stage 3 mode-selection control: an ordinary cmd2 application using AUTO.

This is the first harness app that is simply a cmd2 application. `pinned.py` drove the Stage 2a
adapter and `pinned_dynamic.py` drove the Stage 2b painter, because in each case the machinery
existed but nothing was wired to it. Stage 3 wired it, so the thing under test is now what a
user would run:

    cmd2.Cmd(bottom_toolbar_mode=cmd2.ToolbarMode.AUTO)

Everything the observer looks at -- the toolbar's presence at startup and after every command,
the operations that would remove it, the committed history -- is produced by cmd2's own command
loop, prompt, renderer and output paths.

The toolbar's content carries the stable marker the observer tracks plus a counter, so a run
cannot pass by having a toolbar that stopped updating. `dynamic_gate.py` checks the counter;
`acceptance.py` checks continuity and history.

AUTO selects reserved rendering only when prerequisites qualify, otherwise legacy.
Inspect the captured margin operations to establish which mode ran; use reserved_app.py
for the forced-reserved acceptance gate.
"""

import os
import sys

import cmd2
from cmd2.plugin import CommandFinalizationData

MARKER = "TOOLBARMARKER"


class App(cmd2.Cmd):
    def __init__(self) -> None:
        super().__init__(
            allow_cli_args=False,
            bottom_toolbar_mode=cmd2.ToolbarMode.AUTO,
            refresh_interval=0.5,
        )
        self.prompt = "app> "
        self._commands = 0
        self._done_path = os.environ.get("CMD2_DONE_FILE")
        self.register_cmdfinalization_hook(self._count_and_signal)

    def get_bottom_toolbar(self) -> str:
        """The toolbar cmd2 renders: a fixed marker and a value that changes every command."""
        return f"{MARKER} count={self._commands}"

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
