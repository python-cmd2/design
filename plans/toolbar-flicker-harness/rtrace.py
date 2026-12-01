"""Instrumented tbapp: log the renderer's per-render diff state.

Answers: after the terminal scrolls, does the renderer do a full repaint
(_last_screen is None) or only a diff -- and does the toolbar row get written?
"""

import os
import sys

import cmd2
from cmd2.plugin import CommandFinalizationData
from prompt_toolkit.renderer import Renderer

LOG = open(os.environ["RTRACE_LOG"], "w", buffering=1)  # noqa: SIM115 - open for as long as the application runs
# RTRACE_FIX: positive control. "last_screen" nulls the diff baseline once per
# command (forcing a full repaint); "abs_cursor" additionally re-syncs the
# renderer's cursor model the way prompt_toolkit does after external output.
FIX = os.environ.get("RTRACE_FIX", "")
_n = [0]
_renderers = []
_orig = Renderer.render


def render(self, app, layout, is_done=False):
    _n[0] += 1
    last = self._last_screen

    # Where does the renderer believe the toolbar currently is?
    def marker_rows(scr):
        if scr is None:
            return None
        rows = []
        for y, row in scr.data_buffer.items():
            text = "".join(row[x].char for x in sorted(row))
            if "TOOLBARMARKER" in text:
                rows.append(y)
        return rows

    before = marker_rows(last)
    if self not in _renderers:
        _renderers.append(self)
    _orig(self, app, layout, is_done=is_done)
    after = marker_rows(self._last_screen)
    LOG.write(
        f"render {_n[0]:4d} is_done={int(is_done)} full_repaint={int(last is None)} "
        f"cursor={self._cursor_pos.y},{self._cursor_pos.x} "
        f"min_avail={self._min_available_height} "
        f"marker_rows_before={before} marker_rows_after={after}\n"
    )


Renderer.render = render

_orig_erase = Renderer.erase


def erase(self, leave_alternate_screen=True):
    LOG.write("ERASE (nulls _last_screen)\n")
    _orig_erase(self, leave_alternate_screen=leave_alternate_screen)


Renderer.erase = erase

_orig_reset = Renderer.reset


def reset(self, _scroll=False, leave_alternate_screen=True):
    LOG.write("RESET (nulls _last_screen)\n")
    _orig_reset(self, _scroll=_scroll, leave_alternate_screen=leave_alternate_screen)


Renderer.reset = reset


class App(cmd2.Cmd):
    def __init__(self) -> None:
        super().__init__(allow_cli_args=False, bottom_toolbar_mode=cmd2.ToolbarMode.LEGACY, refresh_interval=0.5)
        self.prompt = "app> "
        self._done_path = os.environ.get("CMD2_DONE_FILE")
        self.register_cmdfinalization_hook(self._signal_done)

    def _signal_done(self, data: CommandFinalizationData) -> CommandFinalizationData:
        if self._done_path:
            with open(self._done_path, "a") as h:
                h.write("done\n")
                h.flush()
        LOG.write(f"--- command complete --- fix={FIX!r}\n")
        for r in _renderers:
            if FIX in ("last_screen", "abs_cursor"):
                r._last_screen = None
            if FIX == "abs_cursor":
                try:
                    r.request_absolute_cursor_position()
                except Exception as exc:  # noqa: BLE001 - diagnostic only: whatever fails is logged
                    LOG.write(f"    request_absolute_cursor_position failed: {exc!r}\n")
        return data

    def get_bottom_toolbar(self):
        return [("", "TOOLBARMARKER")]

    def do_noop(self, _) -> None:
        pass


if __name__ == "__main__":
    sys.exit(App().cmdloop())
