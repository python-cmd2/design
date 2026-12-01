"""Which cmd2 checkout a run of the harness measures, when the command line does not say.

The harness measures the cmd2 of one checkout: it imports that checkout's cmd2, reads some of its
sources, runs applications with its interpreter, and records its commit beside each result. Every
script which needs the checkout takes it from here, so that none of them names a path on one
person's machine.
"""

import os
import sys
from pathlib import Path

#: The directory of this harness, and the repository it is kept in.
HARNESS = Path(__file__).resolve().parent
DESIGN_REPOSITORY = HARNESS.parent.parent


def default_cmd2_repo() -> str:
    """Return the cmd2 checkout to measure.

    In this order:

    1. The ``CMD2_REPO`` environment variable, if it is set.
    2. The checkout which this interpreter imports cmd2 from. A harness started with
       ``uv run --project <checkout>`` imports that checkout's cmd2, so this is the one being
       measured.
    3. A checkout named ``cmd2`` beside the repository this harness is in, which is where the
       documentation suggests keeping one.
    """
    named = os.environ.get("CMD2_REPO")
    if named:
        return str(Path(named).expanduser())

    try:
        import cmd2
    except ImportError:
        imported_from = None
    else:
        imported_from = Path(cmd2.__file__).resolve().parent.parent
    if imported_from is not None and (imported_from / ".git").exists():
        return str(imported_from)

    return str(DESIGN_REPOSITORY.parent / "cmd2")


def default_cmd2_python(cmd2_repo: str | None = None) -> str:
    """Return the interpreter which runs applications from the checkout being measured.

    The ``CMD2_PYTHON`` environment variable if it is set, else the interpreter of the checkout's
    own virtual environment if it has one, else the interpreter running this script.
    """
    named = os.environ.get("CMD2_PYTHON")
    if named:
        return str(Path(named).expanduser())

    repo = Path(cmd2_repo or default_cmd2_repo())
    for candidate in (repo / ".venv" / "bin" / "python", repo / ".venv" / "Scripts" / "python.exe"):
        if candidate.exists():
            return str(candidate)
    return sys.executable
