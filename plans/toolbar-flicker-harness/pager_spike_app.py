"""Application for the Stage 5 pager investigation. Driven by pager_spike.py.

Environment:
    TBRENDER=...     off, legacy (default) or reserved
    PAGER_MODE=...   builtin (default) or external
    SPIKE_PAGER=...  replace the external pager command, for both wrapping and chopping
    SPIKE_LOG=path   append one JSON object per timing event
    TBREFRESH=N      toolbar refresh interval in seconds (default 0.2)
"""

import json
import os
import resource
import subprocess
import sys
import time
from typing import Any

import cmd2
from cmd2 import command_toolbar

LOG = os.environ.get("SPIKE_LOG")


def note(event, **fields):
    if LOG:
        with open(LOG, "a", encoding="utf-8") as log:
            log.write(json.dumps({"event": event, "t": time.time(), **fields}) + "\n")


_page = command_toolbar.CommandToolbar.page


def page(self, text, *, chop):
    note("builtin pager called", chars=len(text))
    return _page(self, text, chop=chop)


command_toolbar.CommandToolbar.page = page

_popen = subprocess.Popen


class Popen(_popen):
    def __init__(self, *args, **kwargs):
        note("external pager started", command=str(args[0]) if args else "")
        super().__init__(*args, **kwargs)


# Every process cmd2 starts from here on is this class, so that starting the external pager is noted.
subprocess.Popen = Popen  # ty: ignore[invalid-assignment]


def lines_of(kind, count):
    if kind == "plain":
        return (f"row {number} the quick brown fox jumps over the lazy dog" for number in range(count))
    if kind == "color":
        return (f"\x1b[32mrow {number}\x1b[0m plain \x1b[1;31mbold red\x1b[0m plain again" for number in range(count))
    if kind == "wide":
        return (f"row {number} " + "漢字" * 50 + " end" for number in range(count))
    if kind == "long":
        return (f"row {number} " + "abcdefghij" * 30 + f" tail{number}" for number in range(count))
    raise ValueError(kind)


class App(cmd2.Cmd):
    def __init__(self):
        render = os.environ.get("TBRENDER", "legacy")
        toolbar = render != "off"
        enable: dict[str, Any] = (
            {"bottom_toolbar_mode": render} if hasattr(cmd2, "ToolbarMode") else {"enable_bottom_toolbar": toolbar}
        )
        super().__init__(
            **enable,
            refresh_interval=float(os.environ.get("TBREFRESH", "0.2")) if toolbar else 0,
            allow_cli_args=False,
        )
        self.prompt = "app> "
        self.calls = 0
        if os.environ.get("PAGER_MODE", "builtin") == "external":
            self.use_builtin_pager = False
        if "SPIKE_PAGER" in os.environ:
            self.pager = self.pager_chop = os.environ["SPIKE_PAGER"]

    def get_bottom_toolbar(self):
        self.calls += 1
        return f"TOOLBAR n={self.calls}"

    # This replaces cmd2's own history command, whose signature is not this one, on purpose.
    def do_history(self, arg):  # ty: ignore[incompatible-attribute-override]
        """Print numbered lines, to have something on the screen and in the scrollback."""
        for number in range(int(arg or 40)):
            self.poutput(f"hist {number}")

    def do_gen(self, arg):
        """gen COUNT [plain|color|wide|long] [chop]: page that many generated lines."""
        words = str(arg).split()
        count = int(words[0])
        kind = words[1] if len(words) > 1 else "plain"
        text = "\n".join(lines_of(kind, count))
        note("command started", lines=count, kind=kind)
        self.ppaged(text, chop="chop" in words)
        own = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        children = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        # Kilobytes on Linux, bytes on macOS.
        unit = 1 if sys.platform == "darwin" else 1024
        note("command finished", rss_mb=own * unit / 1e6, children_rss_mb=children * unit / 1e6)
        self.poutput("page done")

    def do_noop(self, _):
        """Do nothing."""

    def do_which(self, _):
        self.poutput(f"builtin={self.use_builtin_pager} pager={self.pager!r} chop={self.pager_chop!r}")


if __name__ == "__main__":
    sys.exit(App().cmdloop())
