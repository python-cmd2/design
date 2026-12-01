"""Dynamic-marker gate: a toolbar whose content changes on every command.

Drives the *production* Stage 2b painter -- `cmd2.toolbar_painter.ToolbarPainter` over
`cmd2.terminal_display.TerminalDisplay` -- so a pass is evidence about shipped code.

    when the toolbar's content changes, does anything about the change flicker?

`pinned.py` answers a different question. There the toolbar is painted once and never
touched, so a surviving marker proves nothing removed it. Here the band is rewritten on
every command, which is the case where a naive implementation erases the row and writes it
again -- two visible states -- or blanks the band while it computes the next one.

The content has two halves, and they are checked separately:

- ``TOOLBARMARKER`` never changes. It must never disappear, and no operation may remove it.
- ``count=N`` changes every command. A capture must see the new value arrive, so that
  "nothing disappeared" cannot be satisfied by a toolbar that stopped updating.

The band is deliberately painted through the physical terminal: the adapter's contract is
that the application wrapped by it cannot reach this row.
"""

import os
import sys

import cmd2
from cmd2.plugin import CommandFinalizationData
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input.defaults import create_input
from prompt_toolkit.output.defaults import create_output
from prompt_toolkit.styles import default_ui_style

try:  # where these modules have been since Stage 6
    from cmd2.toolbar.terminal_display import TerminalDisplay
    from cmd2.toolbar.terminal_transaction import TerminalLock
    from cmd2.toolbar.toolbar_painter import ToolbarPainter
except ImportError:  # an older commit
    from cmd2.terminal_display import TerminalDisplay  # ty: ignore[import-not-found]
    from cmd2.terminal_transaction import TerminalLock  # ty: ignore[import-not-found]
    from cmd2.toolbar_painter import ToolbarPainter  # ty: ignore[import-not-found]

RESERVED = 1
MARKER = "TOOLBARMARKER"


class Toolbar:
    """The changing content, and the painter that puts it on the reserved row."""

    def __init__(self, display: TerminalDisplay) -> None:
        self._display = display
        self._count = 0
        self._painter = ToolbarPainter(
            display=display,
            lock=TerminalLock(),
            style=default_ui_style(),
            color_depth=display.terminal.output.get_default_color_depth(),
        )

    def content(self) -> str:
        """The toolbar text: a fixed marker and a value that changes every paint."""
        return f"{MARKER} count={self._count}"

    def repaint(self) -> None:
        """Evaluate the content and paint whatever changed.

        The painter reads the geometry from the display itself, so the band cannot be painted
        against a snapshot the terminal has already moved past.
        """
        prepared = self._painter.prepare(self.content)
        if prepared is None:
            return
        self._painter.paint(prepared)

    def advance(self) -> None:
        """Move the changing half of the content on by one."""
        self._count += 1


class App(cmd2.Cmd):
    def __init__(self, toolbar: Toolbar) -> None:
        # cmd2's own toolbar is off; the painted band replaces it.
        super().__init__(allow_cli_args=False, bottom_toolbar_mode=cmd2.ToolbarMode.OFF)
        self.prompt = "app> "
        self._toolbar = toolbar
        self._done_path = os.environ.get("CMD2_DONE_FILE")
        self.register_cmdfinalization_hook(self._repaint_and_signal)

    def _repaint_and_signal(self, data: CommandFinalizationData) -> CommandFinalizationData:
        """Change the toolbar, then report the command finished.

        The order matters for the capture: the completion signal is what closes a window,
        so the repaint has to be inside the window it belongs to.
        """
        self._toolbar.advance()
        self._toolbar.repaint()
        if self._done_path:
            with open(self._done_path, "a") as handle:
                handle.write("done\n")
                handle.flush()
        return data

    def do_noop(self, _) -> None:
        pass


if __name__ == "__main__":
    out = create_output(stdout=sys.stdout)
    display = TerminalDisplay(out, reserved_rows=RESERVED)
    if not display.acquire():
        sys.exit(f"reservation refused: {display.terminal.capability()[1]}")
    try:
        with create_app_session(input=create_input(), output=display.output):
            bar = Toolbar(display)
            bar.repaint()
            sys.exit(App(bar).cmdloop())
    finally:
        display.release()
