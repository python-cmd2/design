"""PR #1745 (`consolidated_toolbar`) candidate: an ordinary cmd2 application on that branch's API.

`consolidated_toolbar` predates `cmd2.ToolbarMode`. Its toolbar is enabled with

    cmd2.Cmd(enable_bottom_toolbar=True)

and is rendered the way `ToolbarMode.LEGACY` renders it on the reserved-row branches, so this is
the same application as `legacy_app.py` with the older constructor argument. Run it only with a
checkout of `consolidated_toolbar`, or of `main` once that branch has merged.

Expectations are those of the legacy control. Native erase-and-redraw rendering loses the toolbar
once per Enter, so `acceptance.py` reports continuity FAIL by design. What must hold is everything
else it measures: the toolbar is visible at startup and after every completed command, every
window completes, and committed history is complete, ordered, exactly-once and free of toolbar
rows.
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
            # This application is for the consolidated_toolbar branch, whose cmd2 takes this argument.
            # The cmd2 which the harness is type checked against has bottom_toolbar_mode in its place.
            enable_bottom_toolbar=True,  # ty: ignore[unknown-argument]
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
