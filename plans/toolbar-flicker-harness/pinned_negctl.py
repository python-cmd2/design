"""NEGATIVE CONTROL: scroll region ONLY, with the bounded erase removed.

If this passes, the gate has stopped discriminating and every positive result it has
produced is void. ED ignores the scroll margins, so the pinned row must NOT survive.

Everything below matches `pinned.py` except the adapter subclass.

Drives the *production* Stage 2a adapter -- `cmd2.terminal_display.TerminalDisplay` and
`cmd2.reserved_output.ReservedOutput` -- rather than a spike, so a pass is evidence about
shipped code. The Stage 0 version, which drove the deleted `ReservedBottomRows` context
manager, is frozen in `historical/`.

    does the reserved row + bounded erase make toolbar flicker structurally zero?

If the marker survives every command having been painted only at startup, then nothing
erased it -- a stronger result than a merely reduced flicker count.

Note what is no longer here: the Stage 0 prototype had to assign over the backend's
`get_size` by hand, and had to do it *after* sizing the region from the true height or
prompt-toolkit would draw over the pinned row. The adapter owns that ordering now, so the
harness cannot get it wrong.
"""

import os
import sys

import cmd2
from cmd2.plugin import CommandFinalizationData
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input.defaults import create_input
from prompt_toolkit.output.defaults import create_output

try:  # where these modules have been since Stage 6
    from cmd2.toolbar.reserved_output import ReservedOutput
    from cmd2.toolbar.terminal_display import TerminalDisplay
except ImportError:  # an older commit
    from cmd2.reserved_output import ReservedOutput  # ty: ignore[import-not-found]
    from cmd2.terminal_display import TerminalDisplay  # ty: ignore[import-not-found]


class UnboundedErases(ReservedOutput):
    """The adapter with its bounded erases removed, keeping only the scroll region."""

    def erase_down(self) -> None:
        self.wrapped.erase_down()

    def erase_screen(self) -> None:
        self.wrapped.erase_screen()


class MarginsOnlyDisplay(TerminalDisplay):
    def _make_adapter(self):
        return UnboundedErases(self.terminal.output, self)


RESERVED = 1


class App(cmd2.Cmd):
    def __init__(self) -> None:
        # cmd2's own toolbar is off; the pinned row replaces it.
        super().__init__(allow_cli_args=False, bottom_toolbar_mode=cmd2.ToolbarMode.OFF)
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


def paint_marker_once(display: TerminalDisplay) -> None:
    """Paint the marker on the reserved row, through the physical terminal.

    The marker is deliberately written to the physical layer: the adapter's whole contract
    is that the application it wraps cannot reach this row.
    """
    physical_rows = display.terminal.physical_size().rows
    display.terminal.output.write_raw(f"\x1b[{physical_rows};1HTOOLBARMARKER")
    display.terminal.output.write_raw("\x1b[1;1H")
    display.terminal.output.flush()


if __name__ == "__main__":
    out = create_output(stdout=sys.stdout)
    display = MarginsOnlyDisplay(out, reserved_rows=RESERVED)
    if not display.acquire():
        sys.exit(f"reservation refused: {display.terminal.capability()[1]}")
    try:
        with create_app_session(input=create_input(), output=display.output):
            paint_marker_once(display)  # painted ONCE
            sys.exit(App().cmdloop())
    finally:
        display.release()
