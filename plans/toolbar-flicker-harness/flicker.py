"""Measure toolbar disappearances using a real terminal emulator (pyte)."""

import contextlib
import os
import pty
import select
import sys
import time

import pyte

FIXED_CPR = os.environ.get("FIXED_CPR") == "1"

ROWS, COLS = 24, 100
MARK = "TOOLBARMARKER"
CPR = b"\x1b[6n"


class Harness:
    def __init__(self, script):
        self.screen = pyte.Screen(COLS, ROWS)
        self.stream = pyte.ByteStream(self.screen)
        self.tail = b""
        self.samples = []  # (label, bottom_row_has_marker)
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.environ["TERM"] = "xterm-256color"
            os.environ["COLUMNS"], os.environ["LINES"] = str(COLS), str(ROWS)
            os.execv(sys.executable, [sys.executable, script])
        import fcntl
        import struct
        import termios

        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))

    def bottom(self):
        return "".join(self.screen.buffer[ROWS - 1][x].data for x in range(COLS))

    def row_of_marker(self):
        for y in range(ROWS):
            row = "".join(self.screen.buffer[y][x].data for x in range(COLS))
            if MARK in row:
                return y
        return None

    def pump(self, seconds, label=None):
        end = time.time() + seconds
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.02)
            if not r:
                continue
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                break
            if not data:
                break
            # Answer CPR accurately, tolerating a query split across reads.
            buf = self.tail + data
            n = buf.count(CPR)
            self.tail = buf[-(len(CPR) - 1) :] if len(CPR) > 1 else b""
            self.stream.feed(data)
            for _ in range(n):
                if FIXED_CPR:
                    os.write(self.fd, b"\x1b[24;1R")
                else:
                    os.write(self.fd, b"\x1b[%d;%dR" % (self.screen.cursor.y + 1, self.screen.cursor.x + 1))
            if label is not None:
                self.samples.append((label, self.row_of_marker()))

    def send(self, b):
        os.write(self.fd, b)

    def close(self):
        with contextlib.suppress(OSError):
            os.close(self.fd)
        with contextlib.suppress(ChildProcessError):
            os.waitpid(self.pid, 0)


def run(script, presses=6):
    h = Harness(script)
    h.pump(5.0)
    startup_ok = MARK in h.bottom()
    idle_before = h.bottom().strip()
    results = []
    for i in range(presses):
        h.samples.clear()
        h.send(b"\r")
        h.pump(1.0, label=f"enter{i}")
        rows = [r for _, r in h.samples]
        seq = [r is not None for r in rows]
        # count transitions where the bar was present and then went missing
        gone = sum(1 for a, b in zip([startup_ok, *seq], seq, strict=False) if a and not b)
        results.append((gone, seq.count(False), len(seq), h.row_of_marker(), rows))
    h.send(b"quit\r")
    h.pump(1.0)
    h.close()
    return startup_ok, idle_before, results


if __name__ == "__main__":
    ok, idle, res = run(sys.argv[1])
    print(f"  toolbar rendered at startup : {ok}")
    print(f"  bottom row at rest          : {idle[:60]!r}")
    for i, (gone, blanks, frames, row_end, rows) in enumerate(res):
        print(
            f"   Enter {i}: gone={gone}  no_bar={blanks}/{frames}  marker_row_after={row_end} (bottom={ROWS - 1})  rows={rows}"
        )
    tot = sum(r[0] for r in res)
    print(f"  TOTAL disappearances across {len(res)} Enters: {tot}")
