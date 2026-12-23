"""Measure bottom-toolbar disappearances per Enter, using the stage-0 observation layer.

    uv run --with pyte python measure.py <app.py> [--label NAME] [--presses N]

Every run writes a reproducible record to ./runs/<timestamp>-<label>/ containing the
manifest (revisions, modifications, versions, geometry, input schedule), the raw PTY
output, the CPR replies, any unrecognized sequences, and the per-window observations.

An Enter window ends when the application signals command completion on a diagnostic
channel, not after a fixed sleep. A window that times out fails the run: a sleep
followed by a visible toolbar is not proof the Enter was processed.

Run controls.py first; these numbers mean nothing if the controls are not passing.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import fcntl
import json
import os
import pty
import select
import shutil
import struct
import subprocess
import sys
import termios
import time
from datetime import datetime, timezone
from pathlib import Path
from pathlib import Path as _Path

# Never import a cached compile of the observer. Restoring obs.py from a backup can
# leave a .pyc whose size and mtime still match, so a mutated build would be silently
# reused and a mutation test would report the wrong result. sys.dont_write_bytecode
# only stops *writing* caches, so existing ones must be removed before the import.
sys.dont_write_bytecode = True
shutil.rmtree(_Path(__file__).resolve().parent / "__pycache__", ignore_errors=True)

from cmd2_checkout import default_cmd2_repo  # noqa: E402
from obs import ObservedTerminal  # noqa: E402

ROWS = int(os.environ.get("HARNESS_ROWS", "24"))
COLS = int(os.environ.get("HARNESS_COLS", "100"))
#: How many rows the application reserves for its toolbar. 0 is an application with no toolbar.
RESERVED = int(os.environ.get("HARNESS_RESERVED", "1"))
MARKER = "TOOLBARMARKER"
WINDOW_TIMEOUT = 10.0
REPO = Path(__file__).resolve()


def _run(cmd: list[str], cwd: str | None = None) -> str:
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False).stdout.strip()
    except OSError as exc:  # pragma: no cover - diagnostic only
        return f"<unavailable: {exc}>"


def environment_manifest(cmd2_repo: str) -> dict:
    """Immutable revisions, uncommitted modifications, and the exact dependency set."""
    import cmd2 as cmd2_module
    import prompt_toolkit

    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "cmd2_repo": cmd2_repo,
        # Immutable revision, not a moving branch name.
        "cmd2_commit": _run(["git", "rev-parse", "HEAD"], cmd2_repo),
        "cmd2_branch_hint": _run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cmd2_repo),
        "cmd2_dirty": _run(["git", "status", "--porcelain"], cmd2_repo),
        "cmd2_modifications_diff": _run(["git", "diff"], cmd2_repo),
        "cmd2_imported_from": os.path.dirname(cmd2_module.__file__),
        "python": sys.version,
        "prompt_toolkit": prompt_toolkit.__version__,
        "pyte": __import__("importlib.metadata", fromlist=["version"]).version("pyte"),
        "geometry": {"rows": ROWS, "cols": COLS, "reserved": RESERVED},
        "marker": MARKER,
    }


class Driver:
    def __init__(self, script: str, done_path: Path) -> None:
        self.raw = bytearray()
        self.done_path = done_path
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.environ["TERM"] = "xterm-256color"
            os.environ["COLUMNS"], os.environ["LINES"] = str(COLS), str(ROWS)
            os.environ["CMD2_DONE_FILE"] = str(done_path)
            os.execv(sys.executable, [sys.executable, script])
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))
        self.term = ObservedTerminal(ROWS, COLS, MARKER, on_reply=self._reply, band_rows=max(1, RESERVED))

    def _reply(self, data: bytes) -> None:
        os.write(self.fd, data)

    def _drain(self, seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.02)
            if not r:
                continue
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                return
            if not data:
                return
            self.raw += data
            self.term.feed(data)

    def completions(self) -> int:
        try:
            return sum(1 for _ in self.done_path.open())
        except FileNotFoundError:
            return 0

    def send_and_wait(self, data: bytes, settle: float = 0.4) -> bool:
        """Send input, then pump until the app reports the command finished.

        Returns False if the completion signal never arrived, which fails the run.
        """
        before = self.completions()
        os.write(self.fd, data)
        deadline = time.time() + WINDOW_TIMEOUT
        while time.time() < deadline:
            self._drain(0.05)
            if self.completions() > before:
                self._drain(settle)  # let the post-command redraw arrive
                return True
        return False

    def close(self) -> None:
        with contextlib.suppress(OSError):
            os.close(self.fd)
        try:
            os.kill(self.pid, 9)
            os.waitpid(self.pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("script")
    parser.add_argument("--label", default="run")
    parser.add_argument("--presses", type=int, default=6)
    parser.add_argument("--cmd2-repo", default=default_cmd2_repo())
    args = parser.parse_args()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = Path(__file__).parent / "runs" / f"{stamp}-{args.label}"
    out_dir.mkdir(parents=True, exist_ok=True)
    done_path = out_dir / "completions.log"

    schedule = ["startup"] + ["\\r"] * args.presses + ["quit\\r"]
    manifest = environment_manifest(args.cmd2_repo)
    manifest.update({"label": args.label, "script": args.script, "input_schedule": schedule})

    d = Driver(args.script, done_path)
    d._drain(5.0)

    result: dict = {"windows": [], "status": "ok"}
    visible = d.term.visible()
    result["startup_visible"] = visible
    result["startup_marker_row"] = d.term.marker_row()
    print(f"  toolbar visible at startup : {visible}  (row {d.term.marker_row()})")
    if not visible:
        print("  PRECONDITION FAILED: no toolbar rendered; measurement is meaningless")
        result["status"] = "precondition-failed"
    else:
        # Measure idle on its own window. Leaving startup's observations in place
        # and judging them against startup's ending visibility attributed the
        # opening ('reset_mode', absent) frame to idle.
        d.term.reset_observations()
        d._drain(4.0)
        idle = d.term.disappearances(since_present=visible)
        visible = d.term.visible()  # carry idle's ending state forward
        result["idle_reference"] = idle
        print(f"  idle 4s (reference)        : {len(idle)} {idle}")

        total = 0
        for i in range(args.presses):
            d.term.reset_observations()
            completed = d.send_and_wait(b"\r")
            gone = d.term.disappearances(since_present=visible)
            visible = d.term.visible()
            total += len(gone)
            result["windows"].append(
                {
                    "index": i,
                    "completed": completed,
                    "disappearances": gone,
                    "visible_after": visible,
                    "marker_row": d.term.marker_row(),
                    "observations": d.term.observations,
                }
            )
            flag = "" if completed else "   COMPLETION TIMEOUT"
            print(f"   Enter {i}: {len(gone)} {gone}  visible_after={visible}{flag}")
            if not completed:
                result["status"] = "incomplete-window"
                break
        result["total_disappearances"] = total
        print(f"  TOTAL over {args.presses} Enters: {total} disappearances")

    result["unsupported_all"] = d.term.unsupported
    risks = d.term.layout_risks
    gate = d.term.gate_status()
    result["gate_status"] = gate
    if gate != "ok":
        result["status"] = gate
        result["layout_risks"] = risks
        print(f"  INCONCLUSIVE: {len(risks)} layout-affecting sequence(s) the parser did not apply")
        for seq in risks[:6]:
            print(f"      {seq}")
    else:
        benign = len(d.term.unsupported)
        print(f"  unsupported sequences     : 0 layout-affecting ({benign} benign, reported not gating)")

    d.send_and_wait(b"quit\r")
    d.close()

    result["cpr_replies"] = [r.decode("latin-1") for r in d.term.cpr_replies]
    sources = out_dir / "sources"
    sources.mkdir(exist_ok=True)
    here = Path(__file__).parent
    for name in ("obs.py", "controls.py", "measure.py"):
        (sources / name).write_text((here / name).read_text())
    app_src = Path(args.script)
    if app_src.exists():
        (sources / app_src.name).write_text(app_src.read_text())
    manifest["harness_sources"] = sorted(f.name for f in sources.iterdir())

    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (out_dir / "result.json").write_text(json.dumps(result, indent=2))
    (out_dir / "raw_output.b64").write_text(base64.b64encode(bytes(d.raw)).decode())
    print(f"  status: {result['status']}")
    print(f"  record: {out_dir}")
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
