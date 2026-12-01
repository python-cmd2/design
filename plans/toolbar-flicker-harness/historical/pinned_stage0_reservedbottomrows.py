"""Prototype: toolbar on a reserved row, painted ONCE and never repainted.

Throwaway. Wires cmd2.scroll_region into a cmd2 app without touching production
code, to answer one question before part 3's architecture is committed to:

    does the reserved row + bounded erase make toolbar flicker structurally zero?

If the marker survives every command having been painted only at startup, then
nothing erased it -- a stronger result than a merely reduced flicker count.
"""
import os
import sys

from prompt_toolkit.application import create_app_session
from prompt_toolkit.data_structures import Size
from prompt_toolkit.input.defaults import create_input
from prompt_toolkit.output.defaults import create_output

import cmd2
from cmd2.plugin import CommandFinalizationData
from cmd2.scroll_region import ReservedBottomRows

RESERVED = 1


class App(cmd2.Cmd):
    def __init__(self) -> None:
        # cmd2's own toolbar is off; the pinned row replaces it.
        super().__init__(allow_cli_args=False, enable_bottom_toolbar=False)
        self.prompt = "app> "
        self._done_path = os.environ.get("CMD2_DONE_FILE")
        self.register_cmdfinalization_hook(self._signal_done)

    def _signal_done(self, data: CommandFinalizationData) -> CommandFinalizationData:
        if self._done_path:
            with open(self._done_path, "a") as h:
                h.write("done\n")
                h.flush()
        return data

    def do_noop(self, _) -> None:
        pass


if __name__ == "__main__":
    out = create_output(stdout=sys.stdout)
    true_rows = out.get_size().rows
    true_cols = out.get_size().columns

    region = ReservedBottomRows(out, reserved_rows=RESERVED)

    # Only AFTER the region is sized from the true height may pt be told it owns
    # one row fewer; otherwise it draws over the pinned row.
    setattr(out, "get_size", lambda: Size(true_rows - RESERVED, true_cols))

    with region, create_app_session(input=create_input(), output=out):
        out.write_raw(f"\x1b[{true_rows};1HTOOLBARMARKER")  # painted ONCE
        out.write_raw("\x1b[1;1H")
        out.flush()
        sys.exit(App().cmdloop())
