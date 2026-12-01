"""Paths shared by the scenarios.

CMD2_REPO names the cmd2 checkout the scenarios run, and CMD2_PYTHON the interpreter they run it with.
Without them, cmd2_checkout.py in the directory above says which checkout and interpreter are used.
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from cmd2_checkout import default_cmd2_python, default_cmd2_repo  # noqa: E402

REPO = default_cmd2_repo()
PYTHON = default_cmd2_python(REPO)
FUNCTIONAL_APP = os.path.join(os.path.dirname(HERE), "functional_app.py")
BURST_APP = os.path.join(HERE, "burst_app.py")
CLEAR = "clear && printf '\\033[3J'"


def toolbars(lines: list[str]) -> list[int]:
    return [index for index, line in enumerate(lines) if line.startswith("TOOLBAR")]


def remnants(lines: list[str]) -> list[str]:
    """Rows other than the last which hold any of a toolbar's text."""
    return [line[:44] for line in lines[:-1] if re.search(r"TOOLBAR|n=\d+|\d\d:\d\d:\d\d", line)]
