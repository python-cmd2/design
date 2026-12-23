"""Check one, two and three reserved rows in a real tmux, by what tmux shows.

    CMD2_REPO=<cmd2 checkout> uv run --project <cmd2 checkout> python terminals/reserved_lines_tmux.py

`functional.py` reads the screen of an emulator. This drives the same application in tmux, whose scroll region, scrollback
and handling of a resize are its own. For each number of rows it runs a command whose output scrolls, and resizes the
window to the heights around the smallest which still has the rows reserved. It uses a tmux server of its own and stops it.
"""

import os
import subprocess
import sys
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HARNESS))

from cmd2_checkout import default_cmd2_repo  # noqa: E402

PYTHON = Path(default_cmd2_repo()) / ".venv" / "bin" / "python"
SOCKET = f"reserved-lines-{os.getpid()}"


def tmux(*arguments: str) -> str:
    command = ["tmux", "-L", SOCKET, "-f", "/dev/null", *arguments]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout


def drive(job: tuple[int, bool]) -> tuple[str, int, list[str]]:
    """Run the application once.

    :param job: the number of reserved rows, and whether to go below the height they need
    :return: what was run, how many checks passed, and those which did not
    """
    lines, below_the_floor = job
    session = f"r{lines}{below_the_floor:d}"
    toolbar = [f"TOOLBAR row {row}" for row in range(2, lines + 1)]
    passed = 0
    failed: list[str] = []

    def rows(*options: str) -> list[str]:
        return [row.rstrip() for row in tmux("capture-pane", "-p", *options, "-t", session).split("\n")[:-1]]

    def check(name: str, height: int, more: Callable[[list[str]], bool], *, reserved: bool = True) -> None:
        nonlocal passed
        end = time.monotonic() + 4
        while True:
            # tmux leaves out empty rows at the bottom
            shown = rows()
            shown += [""] * (height - len(shown))
            painted = shown[-lines].startswith("TOOLBAR n=") and shown[len(shown) - lines + 1 :] == toolbar
            if (painted or not reserved) and more(shown):
                passed += 1
                return
            if time.monotonic() > end:
                failed.append(f"{name}: {shown[-lines - 3 :]}")
                return
            time.sleep(0.1)

    def settle(name: str, ok: bool, detail: object) -> None:
        nonlocal passed
        if ok:
            passed += 1
        else:
            failed.append(f"{name}: {detail}")

    environment = ["TB=1", "TBRENDER=reserved", f"TBLINES={lines}"]
    options = [option for setting in environment for option in ("-e", setting)]
    command = f"{PYTHON} {HARNESS / 'functional_app.py'}; echo SHELL BACK; sleep 30"
    tmux("new-session", "-d", "-s", session, "-x", "80", "-y", "24", *options, command)
    check("at startup", 24, lambda shown: any(row.startswith("app>") for row in shown))
    tmux("send-keys", "-t", session, "slow 30", "Enter")
    time.sleep(3)
    check("while a command prints", 24, lambda shown: any(row.startswith("line ") for row in shown))
    time.sleep(6)
    check("after its output scrolled", 24, lambda shown: "slow done" in shown and shown[-lines - 1].startswith("app>"))

    smallest = lines + 2
    if below_the_floor:
        heights = [smallest + 1, smallest, smallest - 1, smallest, 24, smallest - 1, 40, 24]
    else:
        heights = [smallest + 1, smallest, 24, smallest, 40, 24]
    for height in heights:
        tmux("resize-window", "-t", session, "-x", "80", "-y", str(height))
        time.sleep(0.7)
        check(
            f"at {height} rows",
            height,
            lambda shown: (
                any(row.startswith("app>") for row in shown) and sum(row.startswith("TOOLBAR n=") for row in shown) == 1
            ),
            reserved=height >= smallest,
        )
    tmux("send-keys", "-t", session, "noop", "Enter")
    check("a command after the resizes", 24, lambda shown: "app> noop" in shown)

    tmux("send-keys", "-t", session, "quit", "Enter")
    end = time.monotonic() + 5
    while "SHELL BACK" not in rows() and time.monotonic() < end:
        time.sleep(0.1)
    everything = rows("-S", "-")
    settle("the shell is back", "SHELL BACK" in everything, everything[-6:])
    printed = [row for row in everything if row.startswith("line ")]
    settle("each line of output is there once", printed == [f"line {number}" for number in range(30)], printed)
    if not below_the_floor:
        # Below that height prompt-toolkit draws the toolbar with the prompt, as in legacy rendering, and leaves
        # some of it in the scrollback when the window shrinks, as legacy rendering does.
        left = [row for row in everything if "TOOLBAR" in row]
        settle("no toolbar row is left on the screen or in the scrollback", not left, left[:6])
    where = "also below" if below_the_floor else "never below"
    return f"{lines} reserved, {where} the height they need", passed, failed


def main() -> int:
    print(subprocess.run(["tmux", "-V"], capture_output=True, text=True, check=True).stdout.strip())
    failures = 0
    try:
        with ThreadPoolExecutor(6) as executor:
            for name, passed, failed in executor.map(
                drive, [(lines, below) for below in (False, True) for lines in (1, 2, 3)]
            ):
                print(f"  {name}: {passed} passed, {len(failed)} failed")
                for failure in failed:
                    print(f"    FAIL {failure}")
                failures += len(failed)
    finally:
        subprocess.run(["tmux", "-L", SOCKET, "kill-server"], capture_output=True, check=False)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
