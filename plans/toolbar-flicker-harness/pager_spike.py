"""Stage 5 pager investigation: the built-in pager against an external one, in a pseudo-terminal.

    uv run --project <cmd2 repo> python pager_spike.py [--cmd2-repo PATH] [latency] [behavior] [--sizes 1000,10000]

Drives `pager_spike_app.py` under pyte in five configurations and prints Markdown tables:

    built-in pager, legacy rendering        built-in pager, reserved rendering
    external pager, no toolbar              external pager, legacy rendering
    external pager, reserved rendering

`latency` times the first page, a jump to the end, a search and quitting, for inputs of several
sizes. `behavior` checks what a user sees: the toolbar while paging, navigation, search, wide
characters, chopping, color, typeahead, resizing, Ctrl-C, Ctrl-Z and fg under an interactive
bash, what is left on the screen and in the scrollback, and a missing pager program.

Results are also written as JSON under runs/<timestamp>-stage5-pager-<label>/.

Limits: pyte does not model the alternate screen, so its use is judged from the bytes; times
include this driver's own polling (5 ms) and pyte's parsing; Windows is not covered at all.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from cmd2_checkout import default_cmd2_python, default_cmd2_repo
from functional import Term

HERE = Path(__file__).resolve().parent
APP = HERE / "pager_spike_app.py"
CONFIGS = [
    ("builtin", "legacy"),
    ("builtin", "reserved"),
    ("external", "off"),
    ("external", "legacy"),
    ("external", "reserved"),
]
ALT_ENTER = re.compile(rb"\x1b\[\?(?:1049|1047|47)h")
ALT_LEAVE = re.compile(rb"\x1b\[\?(?:1049|1047|47)l")


def label(config: tuple[str, str]) -> str:
    pager, render = config
    return f"{'built-in' if pager == 'builtin' else 'external'}, {'no toolbar' if render == 'off' else render}"


def wait(term: Term, condition, timeout: float) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end and term.exited is None:
        if condition():
            return True
        term.pump(0.005)
    return bool(condition())


class Session:
    def __init__(self, python: str, config: tuple[str, str], *, rows: int = 24, cols: int = 80, **env: str) -> None:
        self.pager, self.render = config
        self.toolbar = self.render != "off"
        handle, self.log = tempfile.mkstemp(suffix=".jsonl")
        os.close(handle)
        settings = {"PAGER_MODE": self.pager, "TBRENDER": self.render, "SPIKE_LOG": self.log, **env}
        self.term = Term([python, str(APP)], rows=rows, cols=cols, env=settings, history=True)
        if not self.term.wait_for("app>", 30):
            raise RuntimeError(f"the application did not start:\n{self.term.text()}")
        self.term.pump(0.4)

    def events(self) -> list[dict]:
        return [json.loads(line) for line in Path(self.log).read_text(encoding="utf-8").splitlines()]

    def event(self, name: str) -> dict | None:
        found = [event for event in self.events() if event["event"] == name]
        return found[-1] if found else None

    def paging(self) -> bool:
        """Whether a pager is waiting for a key."""
        lines = self.term.lines()
        if self.pager == "builtin":
            return any("q: quit" in line for line in lines[-3:])
        last = [line for line in lines if line][-1:] or [""]
        return last[0] in (":", "(END)") or lines[-1].startswith(":")

    def shows(self, text: str) -> bool:
        return text in self.term.text()

    def page(self, command: str, timeout: float = 20) -> bool:
        self.term.send(command + "\r")
        return wait(self.term, lambda: self.paging() and self.shows("row "), timeout)

    def quit(self, timeout: float = 10) -> bool:
        self.term.send("q")
        done = wait(self.term, lambda: self.shows("page done"), timeout)
        self.term.pump(0.3)
        return done

    def close(self) -> None:
        self.term.close()
        Path(self.log).unlink(missing_ok=True)


# ---------------------------------------------------------------------------------------- latency


def measure(python: str, config: tuple[str, str], count: int, kind: str, limit: float) -> dict:
    session = Session(python, config)
    term = session.term
    result: dict = {"config": label(config), "lines": count, "kind": kind}
    try:
        sent = time.time()
        term.send(f"gen {count} {kind}\r")
        first = wait(term, lambda: session.paging() and session.shows("row 0 "), limit)
        first_page_s = round(time.time() - sent, 3) if first else None
        result["first_page_s"] = first_page_s
        started = session.event("command started")
        handed = session.event("builtin pager called") or session.event("external pager started")
        if started and handed:
            # Rich renders the text before any pager sees it. Both kinds of pager pay for that.
            result["rendering_s"] = round(handed["t"] - started["t"], 3)
            if first_page_s is not None:
                result["pager_s"] = round(sent + first_page_s - handed["t"], 3)
        if not first:
            return result

        sent = time.time()
        term.send("G")
        reached = wait(term, lambda: session.shows(f"row {count - 1} "), limit)
        result["to_end_s"] = round(time.time() - sent, 3) if reached else None

        term.send("g")
        wait(term, lambda: session.shows("row 0 "), limit)
        target = f"row {count // 2} "
        sent = time.time()
        term.send(f"/{target}\r")
        found = wait(term, lambda: session.shows(target), limit)
        result["search_s"] = round(time.time() - sent, 3) if found else None

        sent = time.time()
        closed = session.quit(limit)
        result["quit_s"] = round(time.time() - sent - 0.3, 3) if closed else None
        finished = session.event("command finished")
        if finished:
            result["rss_mb"] = round(finished["rss_mb"])
            result["pager_rss_mb"] = round(finished["children_rss_mb"])
    finally:
        session.close()
    return result


def latency(python: str, sizes: list[int], kinds: list[str], limit: float) -> list[dict]:
    results = []
    for kind in kinds:
        for count in sizes:
            for config in CONFIGS:
                if config == ("external", "reserved"):
                    continue  # The external pager does the same work whichever way the toolbar is drawn.
                result = measure(python, config, count, kind, limit)
                results.append(result)
                print(f"  {result}", flush=True)
    return results


def latency_table(results: list[dict]) -> str:
    def cell(value) -> str:
        return "timeout" if value is None else f"{value:.2f}" if isinstance(value, float) else str(value)

    rows = [
        (
            "| Lines | Text | Pager | Rich rendering (s) | Pager to first page (s) | To end (s) | Search (s) | Quit (s) "
            "| cmd2 RSS (MB) | Pager RSS (MB) |"
        ),
        "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for result in results:
        fields = ("rendering_s", "pager_s", "to_end_s", "search_s", "quit_s", "rss_mb", "pager_rss_mb")
        cells = [cell(result.get(field, "-")) for field in fields]
        rows.append(f"| {result['lines']:,} | {result['kind']} | {result['config']} | " + " | ".join(cells) + " |")
    return "\n".join(rows)


# --------------------------------------------------------------------------------------- behavior


class Matrix:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, str]] = {}

    def record(self, check: str, config: tuple[str, str], outcome: object) -> None:
        text = {True: "yes", False: "NO"}.get(outcome, str(outcome)) if isinstance(outcome, bool) else str(outcome)
        self.rows.setdefault(check, {})[label(config)] = text
        print(f"  {label(config):30} {check}: {text}", flush=True)

    def table(self) -> str:
        names = [label(config) for config in CONFIGS]
        rows = ["| Check | " + " | ".join(names) + " |", "| --- |" + " --- |" * len(names)]
        for check, outcomes in self.rows.items():
            rows.append(f"| {check} | " + " | ".join(outcomes.get(name, "-") for name in names) + " |")
        return "\n".join(rows)


def check_toolbar(python: str, config, matrix: Matrix) -> None:
    session = Session(python, config)
    term = session.term
    try:
        session.page("gen 2000")
        term.pump(0.3)

        def counter() -> int | None:
            match = re.search(r"TOOLBAR n=(\d+)", term.text())
            return int(match.group(1)) if match else None

        before = counter()
        term.pump(1.0)
        after = counter()
        if before is None or after is None:
            matrix.record("Toolbar visible while paging", config, False)
        else:
            on_bottom = term.bottom().startswith("TOOLBAR")
            matrix.record(
                "Toolbar visible while paging",
                config,
                "yes, refreshing" if after > before and on_bottom else "stale or misplaced",
            )

        term.send(" ")
        term.pump(0.3)
        forward = session.shows("row 30 ")
        term.send("b")
        term.pump(0.3)
        back = session.shows("row 0 ")
        term.send("G")
        end = wait(term, lambda: session.shows("row 1999 "), 5)
        term.send("g")
        start = wait(term, lambda: session.shows("row 0 "), 5)
        term.send("j")
        term.pump(0.3)
        line = term.lines()[0].startswith("row 1 ")
        matrix.record(
            "Space, b, G, g, j",
            config,
            all((forward, back, end, start, line)) or f"{forward=} {back=} {end=} {start=} {line=}",
        )

        term.send("/row 150 \r")
        literal = wait(term, lambda: session.shows("row 150 "), 3)
        term.send("g")
        wait(term, lambda: session.shows("row 0 "), 3)
        term.send("/row 15\r")
        wait(term, lambda: session.shows("row 15 "), 3)
        term.send("n")
        following = wait(term, lambda: session.shows("row 150 "), 3)
        matrix.record("Search and next match", config, literal and following)
        term.send("g")
        wait(term, lambda: session.shows("row 0 "), 3)
        term.send("/ro. 77[0-9] the\r")
        matrix.record("Regular expression search", config, wait(term, lambda: session.shows("row 770 "), 2))
        term.pump(0.3)
        term.send("g")
        wait(term, lambda: session.shows("row 0 "), 3)
        term.send("/ROW 300 \r")
        matrix.record("Search ignores case", config, wait(term, lambda: session.shows("row 300 "), 2))
        if session.pager == "external":
            term.send("\r")  # less waits for RETURN after "Pattern not found"
        term.pump(0.3)

        term.send("qnoop\r")
        done = wait(term, lambda: session.shows("page done"), 5)
        term.pump(0.6)
        typed = any(line.startswith("app> noop") for line in term.scrolled_and_shown())
        matrix.record("Keys after q run as the next command", config, done and typed)
        if session.toolbar:
            matrix.record("Toolbar back on the bottom row afterwards", config, term.bottom().startswith("TOOLBAR"))
    finally:
        session.close()


def check_text(python: str, config, matrix: Matrix) -> None:
    session = Session(python, config)
    term = session.term
    try:
        session.page("gen 200 wide")
        term.pump(0.3)
        lines = term.lines()
        # 6 + 200 + 4 cells: the first logical line takes three rows of 80, and no wide
        # character is split across two of them.
        full = "row 0 " + "\u6f22\u5b57" * 18 + "\u6f22"
        wrapped = lines[0] == full and lines[2].endswith(" end") and lines[3].startswith("row 1 ")
        matrix.record("Wide characters wrap on cell boundaries", config, wrapped or [line[:12] for line in lines[:4]])
        session.quit()

        session.page("gen 200 long chop")
        term.pump(0.3)
        cut = (
            term.lines()[0].startswith("row 0 abcdefghij")
            and "tail0" not in term.text()
            and term.lines()[1].startswith("row 1 ")
        )
        scrolled = False
        # less turns on application cursor keys, where the right arrow is ESC O C.
        right = "\x1bOC" if session.pager == "external" else "\x1b[C"
        for _ in range(10):
            term.send(right)
            term.pump(0.15)
            scrolled = scrolled or "tail0" in term.text()
        matrix.record("Chopped lines scroll sideways", config, (cut and scrolled) or f"{cut=} {scrolled=}")
        session.quit()

        session.page("gen 200 color")
        term.pump(0.3)
        row = next((index for index, line in enumerate(term.lines()) if line.startswith("row 0 ")), None)
        if row is None:
            matrix.record("Colors kept", config, False)
        else:
            cells = term.screen.buffer[row]
            matrix.record("Colors kept", config, cells[0].fg == "green" and cells[12].fg == "red" and cells[12].bold)
        session.quit()

        before = len(term.raw)
        term.send("gen 5\r")
        direct = wait(term, lambda: b"page done" in bytes(term.raw[before:]), 5)
        matrix.record("Output which fits is printed without paging", config, direct and b"row 4 " in bytes(term.raw[before:]))
    finally:
        session.close()


def check_resize(python: str, config, matrix: Matrix) -> None:
    session = Session(python, config)
    term = session.term
    try:
        session.page("gen 2000")
        term.pump(0.3)
        term.resize(16, 72)
        term.pump(1.2)
        small = session.paging() and (
            not session.toolbar or session.pager == "external" or term.bottom().startswith("TOOLBAR")
        )
        term.resize(30, 100)
        term.pump(1.2)
        term.send(" ")
        term.pump(0.5)
        large = session.paging() and len([line for line in term.lines() if line.startswith("row ")]) >= 20
        closed = session.quit()
        term.send("noop\r")
        term.pump(0.6)
        prompt = [line for line in term.lines() if line.startswith("app>")]
        bottom = not session.toolbar or term.bottom().startswith("TOOLBAR")
        ok = small and large and closed and bool(prompt) and bottom
        matrix.record("Resize while paging, then quit", config, ok or f"{small=} {large=} {closed=} {bottom=}")
    finally:
        session.close()


def check_interrupt(python: str, config, matrix: Matrix) -> None:
    session = Session(python, config)
    term = session.term
    try:
        session.page("gen 2000")
        term.pump(0.3)
        term.send("\x03")
        closed = wait(term, lambda: session.shows("page done"), 2)
        if closed:
            outcome = "closes the pager, command continues"
        else:
            still = session.paging()
            closed_by_q = session.quit()
            outcome = f"ignored, pager stays{'' if still and closed_by_q else ' (and q failed)'}"
        term.pump(0.3)
        term.send("noop\r")
        term.pump(0.6)
        alive = any(line.startswith("app> noop") for line in term.scrolled_and_shown())
        matrix.record("Ctrl-C in the pager", config, outcome if alive else outcome + "; application did not recover")
    finally:
        session.close()


def check_restoration(python: str, config, matrix: Matrix) -> None:
    session = Session(python, config)
    term = session.term
    try:
        term.send("history 40\r")
        wait(term, lambda: session.shows("hist 39"), 5)
        term.pump(0.4)
        before = len(term.raw)
        session.page("gen 2000")
        term.pump(0.3)
        term.send(" ")
        term.pump(0.3)
        term.send(" ")
        term.pump(0.3)
        session.quit()
        term.pump(0.4)
        everything = term.scrolled_and_shown()
        history = [line for line in everything if line.startswith("hist ")]
        intact = history == [f"hist {number}" for number in range(40)]
        left = len([line for line in everything if line.startswith("row ")])
        shown = len([line for line in term.lines() if line.startswith("row ")])
        raw = bytes(term.raw[before:])
        enters, leaves = len(ALT_ENTER.findall(raw)), len(ALT_LEAVE.findall(raw))
        # pyte has no alternate screen, so what it shows as left behind says nothing here.
        # check_tmux judges that in a terminal which has one.
        del intact, left, shown
        matrix.record("Alternate screen sequences sent: enter, leave", config, f"{enters}, {leaves}")
    finally:
        session.close()


class Tmux:
    """A program in a detached tmux pane: a terminal which has an alternate screen and scrollback."""

    def __init__(self, command: list[str], env: dict[str, str]) -> None:
        self.socket = f"pager-spike-{os.getpid()}"
        handle, self.conf = tempfile.mkstemp(suffix=".conf")
        os.write(handle, b"set -g history-limit 50000\nset -g status off\n")
        os.close(handle)
        settings = [item for name, value in env.items() for item in ("-e", f"{name}={value}")]
        self.run("-f", self.conf, "new-session", "-d", "-x", "80", "-y", "24", *settings, *command)

    def run(self, *args: str) -> str:
        return subprocess.run(["tmux", "-L", self.socket, *args], capture_output=True, text=True, check=False).stdout

    def type(self, text: str) -> None:
        self.run("send-keys", "-l", text)

    def enter(self) -> None:
        self.run("send-keys", "Enter")

    def screen(self) -> list[str]:
        return self.run("capture-pane", "-p").split("\n")[:24]

    def everything(self) -> list[str]:
        return self.run("capture-pane", "-p", "-S", "-", "-E", "-").split("\n")

    def alternate(self) -> bool:
        return self.run("display-message", "-p", "#{alternate_on}").strip() == "1"

    def wait(self, condition, timeout: float) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if condition():
                return True
            time.sleep(0.05)
        return bool(condition())

    def close(self) -> None:
        self.run("kill-server")
        Path(self.conf).unlink(missing_ok=True)


def check_tmux(python: str, config, matrix: Matrix) -> None:
    """What paging leaves on the screen and in the scrollback, in a terminal which has both."""
    if shutil.which("tmux") is None:
        matrix.record("tmux: earlier output intact after paging", config, "no tmux")
        return
    pager, render = config
    tmux = Tmux([python, str(APP)], {"PAGER_MODE": pager, "TBRENDER": render})
    try:
        tmux.wait(lambda: any(line.startswith("app>") for line in tmux.screen()), 30)
        tmux.type("history 40")
        tmux.enter()
        tmux.wait(lambda: "hist 39" in tmux.screen(), 5)
        time.sleep(0.4)
        toolbars_before = len([line for line in tmux.everything() if line.startswith("TOOLBAR")])
        tmux.type("gen 2000")
        tmux.enter()
        tmux.wait(lambda: any(line.startswith("row 0 ") for line in tmux.screen()), 10)
        time.sleep(0.6)
        matrix.record("tmux: pager is on the alternate screen", config, tmux.alternate())
        tmux.type(" ")
        time.sleep(0.3)
        tmux.type(" ")
        time.sleep(0.3)
        tmux.type("q")
        tmux.wait(lambda: any(line == "page done" for line in tmux.everything()), 5)
        time.sleep(0.8)
        everything = tmux.everything()
        history = [line for line in everything if line.startswith("hist ")]
        intact = history == [f"hist {number}" for number in range(40)]
        matrix.record("tmux: earlier output intact after paging", config, intact or f"{len(history)} of 40 lines")
        rows = [line for line in everything if line.startswith("row ")]
        matrix.record("tmux: paged rows left in the scrollback", config, len(rows))
        toolbars = len([line for line in everything if line.startswith("TOOLBAR")])
        chrome = len([line for line in everything if "Space/PgDn" in line])
        matrix.record("tmux: pager's own key summary left in the scrollback", config, chrome)
        matrix.record("tmux: toolbar rows added to the scrollback by paging", config, toolbars - toolbars_before)
        tail = [line for line in everything if line.strip()]
        expected = ["page done", "app>"] + (["TOOLBAR"] if render != "off" else [])
        end_ok = [line.split(" n=")[0].strip() for line in tail[-len(expected) :]] == expected
        matrix.record("tmux: screen ends with the command's output and the prompt", config, end_ok or tail[-4:])
        matrix.record("tmux: left the alternate screen", config, not tmux.alternate())
    finally:
        tmux.close()


def check_job_control(python: str, config, matrix: Matrix) -> None:
    bash = shutil.which("bash")
    if bash is None:
        matrix.record("Ctrl-Z, then fg", config, "no bash")
        return
    pager, render = config
    env = {"PS1": "OUTER> ", "PAGER_MODE": pager, "TBRENDER": render}
    term = Term([bash, "--noprofile", "--norc", "-i"], env=env, history=True)
    try:
        if not term.wait_for("OUTER>", 10):
            matrix.record("Ctrl-Z, then fg", config, "the shell did not start")
            return
        term.send(f"{python} {APP}\r")
        term.wait_for("app>", 30)
        term.pump(0.4)
        term.send("gen 2000\r")
        term.wait_for("row 0 ", 10)
        term.pump(0.6)
        term.send("\x1a")
        stopped = wait(
            term, lambda: term.lines().count("OUTER>") + sum(line.endswith("OUTER>") for line in term.lines()) > 0, 5
        )
        term.pump(0.5)
        term.send("echo shell-$((20+3))\r")
        shell = term.wait_for("shell-23", 5)
        term.send("fg\r")
        term.pump(1.5)
        term.send(" ")
        term.pump(0.6)
        resumed = any(line.startswith("row ") for line in term.lines())
        reports = bool(re.search(r"\^\[\[\d+;\d+R", term.text()))
        term.send("q")
        done = term.wait_for("page done", 5)
        term.pump(0.5)
        term.send("noop\r")
        term.pump(0.6)
        usable = any(line.startswith("app> noop") for line in term.scrolled_and_shown())
        ok = stopped and shell and resumed and done and usable and not reports
        detail = f"{stopped=} {shell=} {resumed=} {done=} {usable=} {reports=}"
        matrix.record("Ctrl-Z, then fg", config, ok or detail)
    finally:
        term.close()


def check_missing_pager(python: str, config, matrix: Matrix) -> None:
    if config[0] != "external":
        matrix.record("Pager program not installed", config, "not applicable")
        return
    session = Session(python, config, SPIKE_PAGER="no-such-pager-program -R")
    term = session.term
    try:
        before = len(term.raw)
        term.send("gen 2000\r")
        wait(term, lambda: session.shows("page done"), 8)
        term.pump(0.4)
        raw = bytes(term.raw[before:])
        printed = raw.count(b"row ")
        message = next((line for line in term.scrolled_and_shown() if "not found" in line or "No such" in line), "")
        matrix.record("Pager program not installed", config, f"{printed} of 2000 lines shown; {message.strip()[:60]!r}")
    finally:
        session.close()


def check_no_timer(python: str, config, matrix: Matrix) -> None:
    session = Session(python, config, TBREFRESH="0")
    try:
        shown = session.page("gen 2000", 4)
        matrix.record("First page without a refresh timer", config, shown)
        session.quit()
    finally:
        session.close()


CHECKS = [
    check_toolbar,
    check_text,
    check_resize,
    check_interrupt,
    check_restoration,
    check_tmux,
    check_job_control,
    check_missing_pager,
    check_no_timer,
]


def behavior(python: str) -> Matrix:
    matrix = Matrix()
    for check in CHECKS:
        for config in CONFIGS:
            try:
                check(python, config, matrix)
            except Exception as error:  # noqa: BLE001 - one broken check must not hide the others
                matrix.record(check.__name__, config, f"driver error: {error!r}"[:120])
    return matrix


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("parts", nargs="*", choices=["latency", "behavior", []], help="default: both")
    parser.add_argument("--cmd2-repo", default=default_cmd2_repo())
    parser.add_argument("--sizes", default="1000,10000,100000")
    parser.add_argument("--kinds", default="plain,color")
    parser.add_argument("--limit", type=float, default=180.0, help="seconds to wait for any one step")
    parser.add_argument("--label", default=platform.system().lower())
    args = parser.parse_args()

    python = default_cmd2_python(args.cmd2_repo)
    parts = args.parts or ["latency", "behavior"]
    report: dict = {"platform": platform.platform(), "python": sys.version.split()[0], "less": shutil.which("less")}
    if "behavior" in parts:
        print("behavior:")
        matrix = behavior(python)
        report["behavior"] = matrix.rows
        print("\n" + matrix.table() + "\n")
    if "latency" in parts:
        print("latency:")
        results = latency(python, [int(size) for size in args.sizes.split(",")], args.kinds.split(","), args.limit)
        report["latency"] = results
        print("\n" + latency_table(results) + "\n")

    runs = HERE / "runs"
    if runs.is_dir() and os.access(runs, os.W_OK):
        out = runs / f"{time.strftime('%Y%m%d-%H%M%S')}-stage5-pager-{args.label}"
        out.mkdir()
        (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
