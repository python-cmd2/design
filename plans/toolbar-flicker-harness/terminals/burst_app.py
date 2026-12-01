"""A cmd2 application whose `burst` command prints numbered lines at a chosen rate."""

import sys
import time

import cmd2


class Burst(cmd2.Cmd):
    def __init__(self, mode: str) -> None:
        super().__init__(allow_cli_args=False, bottom_toolbar_mode=cmd2.ToolbarMode(mode), refresh_interval=0.5)
        self.prompt = "burst> "

    def get_bottom_toolbar(self) -> str:
        return f"TOOLBAR {time.strftime('%H:%M:%S')}"

    def do_burst(self, arg: cmd2.Statement) -> None:
        """burst COUNT DELAY_MS: print that many numbered lines, pausing between them."""
        count, delay = (int(word) for word in str(arg).split())
        for number in range(count):
            self.poutput(f"burst {number}")
            if delay:
                time.sleep(delay / 1000)
        self.poutput("burst done")


if __name__ == "__main__":
    sys.exit(Burst(sys.argv[1]).cmdloop())
