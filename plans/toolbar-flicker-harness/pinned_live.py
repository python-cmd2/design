"""Prototype: toolbar on a reserved row, repainted LIVE on a timer.

Throwaway. Wires cmd2.scroll_region into a cmd2 app without touching production
code, to answer one question before part 3's architecture is committed to:

    does an in-place repaint of the pinned row reintroduce flicker?

A static bar is the easy case. A real toolbar updates on a timer, so this
repaints the reserved row continuously while commands run.
"""

import os
import sys
import threading
import time

import cmd2
from cmd2.plugin import CommandFinalizationData

# ReservedBottomRows was removed from cmd2 after Stage 0, so this prototype no longer runs. It is kept
# because the design specification cites it. The copy in historical/ is the one of that time.
from cmd2.scroll_region import ReservedBottomRows  # ty: ignore[import-not-found]
from prompt_toolkit.application import create_app_session
from prompt_toolkit.data_structures import Size
from prompt_toolkit.input.defaults import create_input
from prompt_toolkit.output.defaults import create_output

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


if __name__ == "__main__":
    out = create_output(stdout=sys.stdout)
    true_rows = out.get_size().rows
    true_cols = out.get_size().columns

    region = ReservedBottomRows(out, reserved_rows=RESERVED)

    # Only AFTER the region is sized from the true height may pt be told it owns
    # one row fewer; otherwise it draws over the pinned row.
    out.get_size = lambda: Size(true_rows - RESERVED, true_cols)

    stop = threading.Event()

    def repaint() -> None:
        """Overwrite the pinned row in place, without erasing it first."""
        n = 0
        while not stop.is_set():
            n += 1
            # Save cursor, write the row, restore cursor -- no erase anywhere.
            out.write_raw(f"\x1b7\x1b[{true_rows};1HTOOLBARMARKER n={n:04d}\x1b8")
            out.flush()
            time.sleep(0.2)

    with region, create_app_session(input=create_input(), output=out):
        out.write_raw(f"\x1b[{true_rows};1HTOOLBARMARKER n=0000")
        out.write_raw("\x1b[1;1H")
        out.flush()
        t = threading.Thread(target=repaint, daemon=True)
        t.start()
        try:
            sys.exit(App().cmdloop())
        finally:
            stop.set()
