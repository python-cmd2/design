import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
from flicker import COLS, ROWS, Harness

h = Harness(sys.argv[1])
h.pump(5.0)
for cmd in (b"noop\r", b"noop\r"):
    h.send(cmd)
    h.pump(1.0)
print("--- visible screen ---")
for y in range(ROWS):
    row = "".join(h.screen.buffer[y][x].data for x in range(COLS)).rstrip()
    if row:
        print(f"  {y:2d}| {row}")
h.send(b"quit\r")
h.pump(1.0)
h.close()
