"""Drive a real terminal: type into it, read its screen and scrollback, resize it.

The backend is chosen by TERMINAL_BACKEND: iterm (default), terminal (Terminal.app), tmux or
xterm. Every backend gives the same Window: line(), send(), contents(), lines(), screen(),
size(), resize(), wait_for(), wait_screen(), close(). `raw_keys` says whether send() can deliver
a key without a newline after it, which Terminal.app's scripting cannot.
"""

import contextlib
import itertools
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import ClassVar

BACKEND = os.environ.get("TERMINAL_BACKEND", "iterm")
_counter = itertools.count()


def osa(script: str) -> str:
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=60, check=False)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return result.stdout.rstrip("\n")


def quote(text: str) -> str:
    """Build an AppleScript expression for text, with control characters as ASCII character N."""
    parts: list[str] = []
    plain = ""
    for char in text:
        if ord(char) < 32 or ord(char) == 127 or char in '"\\':
            if plain:
                parts.append(f'"{plain}"')
                plain = ""
            parts.append(f"(ASCII character {ord(char)})")
        else:
            plain += char
    if plain:
        parts.append(f'"{plain}"')
    return " & ".join(parts) if parts else '""'


class Base:
    raw_keys = True
    name = "?"

    # What each terminal supplies. The methods after these three are written in terms of them.
    def send(self, text: str) -> None:
        raise NotImplementedError

    def contents(self) -> str:
        raise NotImplementedError

    def size(self) -> tuple[int, int]:
        raise NotImplementedError

    def line(self, text: str) -> None:
        self.send(text + "\r")

    def lines(self) -> list[str]:
        return [line.rstrip() for line in self.contents().split("\n")]

    def screen(self) -> list[str]:
        return self.lines()[-self.size()[0] :]

    def wait_for(self, text: str, timeout: float = 15.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if text in self.contents():
                return True
            time.sleep(0.15)
        return False

    def wait_screen(self, text: str, timeout: float = 20.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if any(text in line for line in self.screen()):
                return True
            time.sleep(0.15)
        return False

    def shot(self, path: str) -> bool:
        return False


class ITermWindow(Base):
    name = "iTerm2"

    def __init__(self, rows: int = 24, cols: int = 80) -> None:
        self.id = int(osa('tell application "iTerm2" to return id of (create window with default profile)'))
        time.sleep(1.0)
        self.resize(rows, cols)
        time.sleep(0.5)

    def _session(self, body: str) -> str:
        return osa(
            f'tell application "iTerm2" to tell current session of (first window whose id is {self.id})\n{body}\nend tell'
        )

    def send(self, text: str) -> None:
        self._session(f"write text {quote(text)} newline NO")

    def contents(self) -> str:
        return self._session("return contents")

    def size(self) -> tuple[int, int]:
        rows, cols = self._session("return {rows, columns}").split(", ")
        return int(rows), int(cols)

    def resize(self, rows: int, cols: int) -> None:
        self._session(f"set rows to {rows}\nset columns to {cols}")

    def shot(self, path: str) -> bool:
        return (
            subprocess.run(
                ["screencapture", "-x", "-o", "-l", str(self.id), path], capture_output=True, check=False
            ).returncode
            == 0
        )

    def close(self) -> None:
        self.line("exit")


class TerminalAppWindow(Base):
    """Terminal.app. Its scripting types a line and its newline, never a key alone."""

    raw_keys = False
    name = "Terminal.app"

    def __init__(self, rows: int = 24, cols: int = 80) -> None:
        osa('tell application id "com.apple.Terminal" to do script ""')
        time.sleep(1.0)
        self.id = int(osa('tell application id "com.apple.Terminal" to return id of front window'))
        self.resize(rows, cols)
        time.sleep(0.8)

    def _tab(self, body: str) -> str:
        return osa(f'tell application id "com.apple.Terminal" to tell tab 1 of window id {self.id}\n{body}\nend tell')

    def send(self, text: str) -> None:
        osa(f'tell application id "com.apple.Terminal" to do script {quote(text)} in tab 1 of window id {self.id}')

    def line(self, text: str) -> None:
        self.send(text)

    def contents(self) -> str:
        return self._tab("return history")

    def size(self) -> tuple[int, int]:
        rows, cols = self._tab("return {number of rows, number of columns}").split(", ")
        return int(rows), int(cols)

    def resize(self, rows: int, cols: int) -> None:
        self._tab(f"set number of rows to {rows}\nset number of columns to {cols}")

    def close(self) -> None:
        self.line("exit")
        time.sleep(0.8)
        with contextlib.suppress(RuntimeError):
            osa(f'tell application id "com.apple.Terminal" to close window id {self.id}')


class TmuxWindow(Base):
    name = "tmux"
    SOCKET = f"cmd2test{os.getpid()}"

    def __init__(self, rows: int = 24, cols: int = 80) -> None:
        self.session = f"w{next(_counter)}"
        conf = os.path.join(tempfile.gettempdir(), f"{self.SOCKET}.conf")
        with open(conf, "w") as handle:
            handle.write("set -g history-limit 20000\nset -g status off\nset -g escape-time 0\n")
        self._base = ["tmux", "-L", self.SOCKET, "-f", conf]
        shell = os.environ.get("TERMINAL_SHELL")
        command = [*self._base, "new-session", "-d", "-s", self.session, "-x", str(cols), "-y", str(rows)]
        subprocess.run(command + ([shell] if shell else []), check=True)
        time.sleep(1.0)

    def _tmux(self, *args: str) -> str:
        return subprocess.run([*self._base, *args], capture_output=True, text=True, check=True).stdout

    def send(self, text: str) -> None:
        self._tmux("send-keys", "-t", self.session, "-l", "--", text)

    def contents(self) -> str:
        return self._tmux("capture-pane", "-p", "-t", self.session, "-S", "-", "-E", "-").rstrip("\n")

    def size(self) -> tuple[int, int]:
        rows, cols = self._tmux("display-message", "-p", "-t", self.session, "#{pane_height} #{pane_width}").split()
        return int(rows), int(cols)

    def screen(self) -> list[str]:
        rows = self.size()[0]
        shown = self._tmux("capture-pane", "-p", "-t", self.session).split("\n")
        return [line.rstrip() for line in shown][:rows]

    def resize(self, rows: int, cols: int) -> None:
        self._tmux("resize-window", "-t", self.session, "-x", str(cols), "-y", str(rows))

    def close(self) -> None:
        subprocess.run([*self._base, "kill-session", "-t", self.session], capture_output=True, check=False)


class XtermWindow(Base):
    """A real xterm on an X display (Xvfb will do), driven without a window manager.

    Keys go in as X events. Everything else goes through the pseudo-terminal xterm gave its
    shell: the size is read from it, and escape sequences written to it ask xterm to resize
    itself and to print its scrollback and screen through its printer command.
    """

    name = "xterm"
    KEYS: ClassVar[dict[str, str]] = {
        "\r": "Return", "\x7f": "BackSpace", "\x1a": "ctrl+z", "\x03": "ctrl+c", "\x11": "ctrl+q",
        "\x1b[C": "Right", "\x1b[D": "Left", "\x1b": "Escape",
    }  # fmt: skip

    def __init__(self, rows: int = 24, cols: int = 80) -> None:
        self.tag = os.path.join(tempfile.gettempdir(), f"xt{os.getpid()}_{next(_counter)}")
        self.dump = self.tag + ".dump"
        shell = os.environ.get("TERMINAL_SHELL", "bash")
        self.process = subprocess.Popen(
            [
                "xterm", "-geometry", f"{cols}x{rows}",
                "-xrm", "XTerm*allowWindowOps: true", "-xrm", "XTerm*allowSendEvents: true",
                "-xrm", "XTerm*saveLines: 20000", "-xrm", "XTerm*printAttributes: 0",
                "-xrm", f"XTerm*printerCommand: cat > {self.dump}.new && mv {self.dump}.new {self.dump}",
                "-e", "sh", "-c", f"tty > {self.tag}.tty; exec {shell}",
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )  # fmt: skip
        end = time.monotonic() + 15
        while time.monotonic() < end and not (
            os.path.exists(self.tag + ".tty") and Path(self.tag + ".tty").read_text().strip()
        ):
            time.sleep(0.1)
        self.tty = Path(self.tag + ".tty").read_text().strip()
        found = subprocess.run(
            ["xdotool", "search", "--sync", "--pid", str(self.process.pid)], capture_output=True, text=True, check=False
        )
        self.window = found.stdout.split()[-1]
        time.sleep(0.5)

    def _to_terminal(self, sequence: str) -> None:
        with open(self.tty, "w") as handle:
            handle.write(sequence)

    def send(self, text: str) -> None:
        position = 0
        plain = ""

        def flush() -> None:
            nonlocal plain
            if plain:
                subprocess.run(
                    ["xdotool", "type", "--window", self.window, "--delay", "1", "--", plain],
                    check=True,
                    stderr=subprocess.DEVNULL,
                )
                plain = ""

        while position < len(text):
            for sequence, key in self.KEYS.items():
                if text.startswith(sequence, position) and (
                    sequence != "\x1b" or not text.startswith(("\x1b[C", "\x1b[D"), position)
                ):
                    flush()
                    subprocess.run(["xdotool", "key", "--window", self.window, key], check=True, stderr=subprocess.DEVNULL)
                    position += len(sequence)
                    break
            else:
                plain += text[position]
                position += 1
        flush()

    def contents(self) -> str:
        with contextlib.suppress(FileNotFoundError):
            os.remove(self.dump)
        self._to_terminal("\x1b[?11i")
        end = time.monotonic() + 5
        while time.monotonic() < end and not os.path.exists(self.dump):
            time.sleep(0.02)
        if not os.path.exists(self.dump):
            return ""
        with open(self.dump, errors="replace") as handle:
            return handle.read().replace("\x0c", "").rstrip("\n")

    def size(self) -> tuple[int, int]:
        with open(self.tty) as handle:
            rows, cols = subprocess.run(
                ["stty", "size"], stdin=handle, capture_output=True, text=True, check=False
            ).stdout.split()
        return int(rows), int(cols)

    def resize(self, rows: int, cols: int) -> None:
        # In character cells: xterm's size hints say how big one is.
        subprocess.run(
            ["xdotool", "windowsize", "--usehints", self.window, str(cols), str(rows)], check=True, stderr=subprocess.DEVNULL
        )

    def close(self) -> None:
        self.process.terminate()


Window = {"iterm": ITermWindow, "terminal": TerminalAppWindow, "tmux": TmuxWindow, "xterm": XtermWindow}.get(
    BACKEND, ITermWindow
)
