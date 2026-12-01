"""Minimal cmd2 app with a stable toolbar marker, for flicker measurement.

Signals command completion on a diagnostic channel -- a file named by CMD2_DONE_FILE --
rather than printing into the terminal under test, so the driver can wait on an
observable command-completed condition instead of sleeping.
"""

import os
import sys

import cmd2
from cmd2.plugin import CommandFinalizationData


class App(cmd2.Cmd):
    def __init__(self) -> None:
        super().__init__(allow_cli_args=False, bottom_toolbar_mode=cmd2.ToolbarMode.LEGACY, refresh_interval=0.5)
        self.prompt = "app> "
        self._done_path = os.environ.get("CMD2_DONE_FILE")
        self.register_cmdfinalization_hook(self._signal_done)

    def _signal_done(self, data: CommandFinalizationData) -> CommandFinalizationData:
        """Append one line per completed command, out of band."""
        if self._done_path:
            with open(self._done_path, "a") as handle:
                handle.write("done\n")
                handle.flush()
        return data

    def get_bottom_toolbar(self):
        return [("", "TOOLBARMARKER")]

    def do_noop(self, _) -> None:
        pass


if __name__ == "__main__":
    sys.exit(App().cmdloop())
