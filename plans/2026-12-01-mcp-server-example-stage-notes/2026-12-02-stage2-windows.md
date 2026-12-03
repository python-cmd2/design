# Stage 2: the example, checked by hand on Windows

2026-12-02 · cmd2 branch `mcp-server-example` at `7777733b` (PR #1855), fetched from `origin` and
unchanged · plan:
[the implementation plan](../2026-12-01-mcp-server-example-implementation-plan.md), Task 11, step 1
· the macOS and Linux runs: [2026-12-02-stage2-example.md](2026-12-02-stage2-example.md)

Everything below was run on one Windows machine, and the output quoted is what was seen. The
maintainer typed at the example's prompt and pasted its window; everything else was run from a
Claude Code session on that machine, which wrote this report. Two notes were added when it was read
on macOS, and are marked "Added after". Times are the machine's local time. `%USERPROFILE%` stands
for the home directory, and the checkout is `%USERPROFILE%\src\python\cmd2`.

## Where it ran

| What                                  | Windows                                                                             |
| ------------------------------------- | ----------------------------------------------------------------------------------- |
| System                                | Windows 11 Pro, version 26H2, build 26300.10075                                     |
| Architecture                          | ARM64. The Python which uv chose is an x86-64 build, so it ran under x64 emulation  |
| Terminal and shell                    | Windows Terminal 1.25.3131.0, Windows PowerShell 5.1 (5.1.26100.10068)              |
| `uv run --group examples python -VV`  | `Python 3.15.2 (main, Dec  1 2026, 16:00:09) [MSC v.1952 64 bit (AMD64)]`           |
| `mcp`, `uvicorn`, `starlette`         | 2.3.0, 0.55.0, 1.10.0 (from `importlib.metadata`; the same as on macOS and Linux)   |
| `cmd2` as installed from the checkout | `4.4.6.dev22+g7777733b8` (setuptools-scm's name for the commit; it has 4.5.0's API) |
| `node --version`                      | `v26.14.0`, which meets the Inspector's `>=26.12.1`                                 |
| `claude --version`                    | `2.1.334 (Claude Code)`, the same as on macOS                                       |
| MCP Inspector                         | 2.17.0, run by `npx` with `@latest`                                                 |
| Model for the objectives (check 3)    | `claude-opus-5-5`, Claude Code's default here (macOS used Sonnet 5.5)               |
| uv                                    | 0.13.12 (aarch64-pc-windows-msvc)                                                   |

The example was started from the checkout with `uv run --group examples examples/mcp_server.py`,
each time in a Windows Terminal window which the maintainer opened, so it did not inherit the Claude
Code shell's environment.

## Results

| #   | Check                                                        | Windows                                 |
| --- | ------------------------------------------------------------ | --------------------------------------- |
| 1   | The MCP Inspector lists three tools                          | **PASS**                                |
| 2   | Claude Code connects with a plain `http://127.0.0.1` address | **PASS**                                |
| 3   | Each objective leads to the command line expected            | **PASS**                                |
| 4   | The prompt is not disturbed while a client calls in a loop   | **PASS**                                |
| 5   | `quit` and `Ctrl-D` end at once; the port is free at once    | **PASS**                                |
| 6   | A second copy on the same port warns and runs without server | **PASS** (`[Errno 10048]`, see check 6) |
| 7   | A client which stays connected works again after a restart   | **PASS**                                |
| 8   | Claude Desktop through `mcp-remote`                          | not run: to be skipped unless asked     |

One more check was added, since none of checks 5 to 7 had a TCP connection open at the moment of
quitting: **`quit` with a client's connection open, and a restart at once: PASS.** It is described
after check 7, with a probe of Windows's rules for binding a port again.

## The example's tests on this machine

In Windows PowerShell, from the checkout (`-rs` added, to list the skips):

```powershell
$env:CMD2_EXAMPLE_TESTS_NEED_SDK = "1"; uv run --group examples pytest tests/test_example_mcp_server.py --no-cov -rs
```

```text
======================= 143 passed, 5 skipped in 26.37s =======================
```

The five skips are the tests marked `needs_a_pipe_prompt` (`tests/test_example_mcp_server.py` lines
903, 914, 947, 966 and 1596), each with the reason
`Don't have a real Windows console with how we are currently running tests in GitHub Actions`. The
mark skips them on every Windows run, not only in CI. 143 + 5 is the 148 which Linux passed at
`8e83ba00`, none skipped.

## Each check

### 1. The MCP Inspector

```powershell
npx @modelcontextprotocol/inspector@latest --cli http://127.0.0.1:8765/mcp --method tools/list
```

It listed three tools. Summarized from its JSON:

```text
3 tools
list_commands {"readOnlyHint": true, "openWorldHint": false} True
describe_command {"readOnlyHint": true, "openWorldHint": false} True
list_shortcuts_aliases_macros {"readOnlyHint": true, "openWorldHint": false} True
```

(the last column: it has an output schema). It ended with
`Schema portability: 0 errors, 1 warning across 1 tool. Re-run with --strict for details.`, as on
macOS. `npx` ran version 2.17.0, whose `engines` field is `^22.23.4 || ^24.22.1 || >=26.12.1`; Node
26.14.0 meets it, so npm gave no engine warning (macOS, on 22.9.0, had one). npm's own `npm notice`
lines went to stderr, which Windows PowerShell 5.1 shows as a `NativeCommandError`; that is
PowerShell's, and harmless. `--strict` and the Inspector's `tools/call` were not run here.

### 2. Claude Code connects

From the checkout. There was no `fleet` server before.

```text
> claude mcp add --transport http fleet http://127.0.0.1:8765/mcp
Added HTTP MCP server fleet with URL: http://127.0.0.1:8765/mcp to local config
File modified: %USERPROFILE%\.claude.json [project: %USERPROFILE%/src/python/cmd2]
> claude mcp list
Checking MCP server health…
fleet: http://127.0.0.1:8765/mcp (HTTP) - ✔ Connected
```

The same as macOS. It was removed at the end (see "Cleanup").

### 3. The objectives

Each was asked in a headless run from the checkout:

```sh
claude -p "What do I type at the fleet console's prompt to <objective>?" --allowedTools "mcp__fleet" --output-format stream-json --verbose
```

`--output-format stream-json --verbose` was added to record which tools each run called. The first
five ran in parallel, before the plugin was loaded; the last after `plugin load backups` had been
typed at the prompt, which printed `Loaded the backups plugin: backup, restore.` Each run saw
`fleet` as `connected` when it started, ended with `success`, and had no permission denials.

| Objective (after "to")                                                        | Expected                                             | Answer on Windows                                    | Tools called, after loading their schemas with ToolSearch                                                                   |
| ----------------------------------------------------------------------------- | ---------------------------------------------------- | ---------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------- |
| deploy version 2.1.0 of the api service to staging, without changing anything | `deploy api --version 2.1.0 --env staging --dry-run` | `deploy api --version 2.1.0 --env staging --dry-run` | `list_commands`, `describe_command` deploy                                                                                  |
| add the tags web and eu to the server web-2                                   | `server tag add web-2 web eu`                        | `server tag add web-2 web eu`                        | `list_commands`, `describe_command` "server tag", "server tag add"                                                          |
| run four replicas of the api service                                          | `scale api 4`                                        | `scale api 4`                                        | `list_commands`, `describe_command` scale                                                                                   |
| restart the servers web-1, web-2 and db-1                                     | `restart web-1 web-2 db-1`                           | `restart web-1 web-2 db-1`                           | `list_commands`, `list_shortcuts_aliases_macros`, `describe_command` restart                                                |
| back up the site service, before `plugin load backups`                        | `plugin load backups`, with a note                   | `plugin load backups`, with the note (quoted below)  | `list_commands`, `list_shortcuts_aliases_macros`, `describe_command` "plugin load", "plugin", "backup" (an error), "deploy" |
| back up the site service, after `plugin load backups`                         | `backup site`                                        | `backup site`                                        | `list_commands`, `describe_command` backup, `list_shortcuts_aliases_macros`                                                 |

Before the plugin was loaded, the answer said: "The fleet console doesn't have a backup command
right now; it comes from a plugin called `backups` that isn't loaded. Until it's loaded, the server
can't show me what the command is called or what arguments it takes, so anything I wrote for that
part would be a guess." Its call of `describe_command` for `backup` was refused, as designed:

```text
Error executing tool describe_command: There is no command "backup". The commands are: alias, deploy, edit, help, history, logs, macro, maintenance, mcp, note, plugin, quit, restart, run_pyscript, run_script, scale, server, set, shell, shortcuts, status.
```

**The description was rebuilt around the real prompt.** The first five runs were answered from
description 2, built at 17:04:09, which is the start's build (1) and the first prompt's (2). The run
after `plugin load backups` was answered from description 4, built at 17:12:31: one rebuild when the
command ended and one before the next prompt. This is what the skipped tests cover, and it works on
Windows.

Differences from macOS: the question's wording is this run's, not macOS's longer framing, and the
model was Opus 5.5, not Sonnet 5.5. Every run loaded the tools' schemas first, so no call passed
`name` for `command`, which macOS's interactive session did once. Two answers had small asides which
are the model's and not about the server: the `scale` answer said to "run `maintenance`" to turn
maintenance off (the command is `maintenance off`), and the first `backup` answer said that the
server's view "can be one command behind".

_Added after:_ the report said that the design rules out the second aside. It does not quite: since
nothing is published while a command is in progress, a client which asks during a command is
answered from the description built before that command. Between commands the description is
current.

### 4. The prompt is not disturbed

One round of 300 calls takes about 38 s here, so `loop_calls.py ... 300` was run round after round
in the background, from the checkout, until the maintainer had finished:

```text
round 1: 17:13:24 to 17:14:03, exit 0, output: done 300 calls
round 2: 17:14:03 to 17:14:40, exit 0, output: done 300 calls
round 3: 17:14:40 to 17:15:18, exit 0, output: done 300 calls
round 4: 17:15:18 to 17:15:55, exit 0, output: done 300 calls
round 5: 17:15:56 to 17:16:34, exit 0, output: done 300 calls
round 6: 17:16:34 to 17:17:12, exit 0, output: done 300 calls
round 7: 17:17:12 to 17:17:50, exit 0, output: done 300 calls
```

That is 2,100 calls of `list_commands`, with no `error at call` line. Meanwhile, at the prompt:

- `deploy api --ver` was typed and left for about 10 seconds, then finished and run;
- `logs billing --follow`. In this example it prints one line, so as on macOS a command which prints
  for several seconds was added: `shell ping -n 8 127.0.0.1`, about 7 s;
- Tab after `server tag add ` (the server names), then the line was finished and run;
- `status`, which was forgotten at first and run during round 7.

The window, as pasted (two stray spaces are typing):

```text
fleet> plugin load backups
Loaded the backups plugin: backup, restore.
fleet> deploy api --version  2.1.0 --env staging --dry-run
Would deploy api 2.1.0 to staging (dry run).
fleet>  logs billing --follow
Would show the logs of billing: follow.
fleet> server tag add web-2 web
Would tag web-2 with web.
fleet> shell ping -n 8 127.0.0.1

Pinging 127.0.0.1 with 32 bytes of data:
Reply from 127.0.0.1: bytes=32 time<1ms TTL=128
(seven more lines like it)

Ping statistics for 127.0.0.1:
    Packets: Sent = 8, Received = 8, Lost = 0 (0% loss),
Approximate round trip times in milli-seconds:
    Minimum = 0ms, Maximum = 0ms, Average = 0ms
fleet> status
3 servers, 2 deployed services.
```

No log line from uvicorn or the SDK, no traceback, and the prompt and the typed text were intact.
The maintainer reported that the completion of the server names worked as expected; the menu itself
is not in the pasted text, since it goes when the line is run. On macOS the loop was 25 runs of the
Inspector, and on Linux 60 calls of `describe_command`; the result is the same.

### 5. Leaving

Clients had connected by then (checks 1 to 4). Since the restart was to be at once, a watcher ran
`netstat -ano -p TCP` about every 100 ms, kept the lines for `:8765`, and recorded when each
listening process exited (from its process handle). That stands in for one
`netstat -ano | findstr :8765` after the quit, which would have raced the restart.

The first part, as pasted (the shell's prompt shortened):

```text
fleet>
^C
fleet> quit
PS %USERPROFILE%\src\python\cmd2>  uv run --group examples examples/mcp_server.py
Fleet console. MCP server: http://127.0.0.1:8765/mcp (describes commands, never runs them)
fleet>
```

Before the second part, clients used the restarted copy: a 30-call `loop_calls.py` (`done 30 calls`)
and the Inspector's `tools/list` (the three tools). Then:

```text
fleet>

PS %USERPROFILE%\src\python\cmd2>  uv run --group examples examples/mcp_server.py
Fleet console. MCP server: http://127.0.0.1:8765/mcp (describes commands, never runs them)
fleet>
```

`Ctrl-D` echoes nothing; the empty line is the prompt's end. From the watcher:

| Way out  | Listener last seen | Listener gone | Process exited (code) | New process started | Listening again |
| -------- | ------------------ | ------------- | --------------------- | ------------------- | --------------- |
| `quit`   | 17:19:11.194       | 17:19:11.423  | 17:19:11.673 (0)      | 17:19:17.781        | 17:19:18.945    |
| `Ctrl-D` | one poll before    | 17:21:13.488  | 17:21:13.798 (0)      | 17:21:20.003        | 17:21:21.283    |

- `Ctrl-C` at an empty prompt printed `^C` and a new prompt, and did not exit.
- After `quit` and after `Ctrl-D`, the maintainer saw the shell's prompt back at once. The watcher
  cannot time the key, but the process exited 0.25 to 0.31 s after the listener went, and nothing
  listened on 8765 from then until the new copy.
- Each new copy bound 8765 on its first try, with the same intro and no warning. It started
  listening about 1.2 s after its process started (Python under emulation); the rest of the gap was
  the maintainer's time to restart it.
- Only client-side `TIME_WAIT`s were on the port at these two quits: every client had closed its
  connection first.

The same as macOS and Linux.

### 6. A second copy on the same port

With the first copy serving (its listening process PID 2844), a second was started in a second
Windows Terminal window. Its window, as pasted:

```text
MCP server not started on port 8765: OSError: [Errno 10048] Only one usage of each socket address (protocol/network address/port) is normally permitted (while attempting to bind on address ('127.0.0.1', 8765)). Continuing without it.
Fleet console. No MCP server: see "mcp status".
fleet> mcp status
No MCP server: MCP server not started on port 8765: OSError: [Errno 10048] Only one usage of each socket address (protocol/network address/port) is normally permitted (while attempting to bind on address ('127.0.0.1', 8765)). Continuing without it.
Description 2, built 17:23:10: 21 commands in 5 categories
fleet>
```

- The warning says why, with error 10048 (`WSAEADDRINUSE`). It reads `[Errno 10048]`, not
  `[WinError 10048]`: `socket.create_server()` catches the bind's error and raises a new
  `OSError(err.errno, msg)`, which has no `winerror`, so its text starts with `[Errno ...]`. That is
  CPython's, and not a fault.
- The intro and `mcp status` are as on macOS and Linux, with Windows's error in place of
  `[Errno 48]` and `[Errno 98]`. `21 commands in 5 categories` is the same count.
- The first copy still served: the Inspector's `tools/list` against 8765, run while both copies were
  up, listed the three tools, each `readOnlyHint: true`.
- Only PID 2844 ever listened on 8765 while both ran; the second copy's process (PID 6964) never
  did. Windows did not let the two share the port.

The second copy was then quit.

### 7. A client which stays connected

`stay_connected.py http://127.0.0.1:8765/mcp %TEMP%\mcp-checks\go` was started in the background,
from the checkout:

```text
17:24:06.187 before: False 2
```

The maintainer then quit the example, started it again, and typed `plugin load backups`:

```text
PS %USERPROFILE%\src\python\cmd2>  uv run --group examples examples/mcp_server.py
Fleet console. MCP server: http://127.0.0.1:8765/mcp (describes commands, never runs them)
fleet> plugin load backups
Loaded the backups plugin: backup, restore.
fleet>
```

`%TEMP%\mcp-checks\go` was created at 17:25:16.599:

```text
17:25:16.772 after: False Usage: backup [-h] service
```

The same client worked again without being told anything, and saw the rebuilt description, as on
macOS and Linux. The empty line which the client printed after it is the served usage's own trailing
newline (see "Problems found").

What the watcher saw of the client's connection:

- At 17:24:11.119, five seconds after `before:` and 25 s before the quit, the server's end of the
  connection (`127.0.0.1:8765 ↔ :51556`) was in `FIN_WAIT_2` and the client's in `CLOSE_WAIT`. That
  is uvicorn's keep-alive timeout, 5 s by default. So the client was connected at the MCP level, but
  no TCP connection was open when the example was quit. Since that is uvicorn's default, it was
  presumably so on macOS and Linux too (inferred, not seen there).
- The old process exited at 17:24:37.178 (code 0), leaving that `FIN_WAIT_2` behind, still listed
  under its PID. The new copy bound 8765 at 17:24:43.488 regardless.
- On its second call the client's connection pool dropped the stale connection and opened a new one.
  That left a **server-side** `TIME_WAIT` on `127.0.0.1:8765`, the kind which could keep a port
  busy.

### Extra: `quit` with a client's connection open

So that a connection was open at the quit, `loop_calls.py http://127.0.0.1:8765/mcp 3000` was
started at 17:26:45, calling every 0.1 s, so its connection never went idle. `netstat` showed
`127.0.0.1:8765 ↔ 127.0.0.1:51584 ESTABLISHED`. The maintainer quit and started the example again at
once:

```text
fleet> quit
PS %USERPROFILE%\src\python\cmd2>  uv run --group examples examples/mcp_server.py
Fleet console. MCP server: http://127.0.0.1:8765/mcp (describes commands, never runs them)
fleet>
```

- Nothing was printed between `quit` and the shell's prompt, with a request in flight.
- At 17:27:12.278 the listener was gone, and the server's end of `↔ :51584` was in `TIME_WAIT`: the
  server closed it in its shutdown. The one from check 7 (`↔ :51556`) was still there.
- The process exited at 17:27:12.468 (code 0). The new copy's process started at 17:27:13.353 and
  listened on 8765 at 17:27:14.730, with **both server-side `TIME_WAIT`s still on the port.** No
  warning.
- The client's next connection was refused, and it ended with
  `httpx2.ConnectError: All connection attempts failed`, as expected once the server was gone. It
  printed no `error at call` line before that.

**A probe of the rule.** `bind_probe.py` left one connection on a free port in each state, closed
the listener, and called `socket.create_server(("127.0.0.1", port))` again, as the example does. On
Windows that call sets neither `SO_REUSEADDR` nor `SO_EXCLUSIVEADDRUSE`.

```text
--- A. server closed first, client then closed: server-side TIME_WAIT (port 51565)
    netstat: 127.0.0.1:51565 127.0.0.1:51566 TIME_WAIT
    bind again: bound
--- B. as A, the listener closed before the connection (uvicorn's order) (port 51567)
    netstat: 127.0.0.1:51567 127.0.0.1:51568 TIME_WAIT
    bind again: bound
--- C. client closed first: client-side TIME_WAIT only (port 51569)
    netstat: 127.0.0.1:51570 127.0.0.1:51569 TIME_WAIT
    bind again: bound
--- D. server closed, client has not: server-side FIN_WAIT_2, client CLOSE_WAIT (port 51571)
    netstat: 127.0.0.1:51571 127.0.0.1:51572 FIN_WAIT_2
    netstat: 127.0.0.1:51572 127.0.0.1:51571 CLOSE_WAIT
    bind again: bound
--- E. connection still ESTABLISHED, listener closed (port 51573)
    netstat: 127.0.0.1:51573 127.0.0.1:51574 ESTABLISHED
    netstat: 127.0.0.1:51574 127.0.0.1:51573 ESTABLISHED
    bind again: bound
```

On Windows only another listener on the address keeps the port busy, as in check 6. Connections left
closing do not, so a restart at once cannot be refused because of them. The probe ran in one
process; the restarts above show the same across processes for `TIME_WAIT` and `FIN_WAIT_2`.

## Problems found

**None on Windows.** Every check passed, and nothing appeared at the prompt but the console's own
output.

One small thing was noticed, on every platform and not only Windows. It is cosmetic:

- **The served `usage` and `help` end with newlines.** Root cause: `_format_at_help_width()`
  (`examples/mcp_server.py:258`) returns `plain_text(parser.format_usage())` and
  `plain_text(parser.format_help())`. argparse ends usage with `"\n"` and help with `"\n\n"`, and
  `plain_text()` keeps them. Evidence, from `describe_command` against the running example:

    ```text
    backup usage: 'Usage: backup [-h] service\n'
    backup help ends: '-help  show this help message and exit\n\n'
    deploy usage: 'Usage: deploy [-h] --version VERSION [--env {dev,staging,prod}] [--dry-run] service\n'
    server tag add usage: 'Usage: server tag add [-h] name tag [tag ...]\n'
    ```

    A client which prints the usage prints an empty line after it, as `stay_connected.py` did in
    check 7. Proposed fix: strip the trailing newlines in `_format_at_help_width()`, then update any
    test which compares the exact text.

    _Added after:_ fixed in `2664dcda`, which strips trailing whitespace from both, with a test
    which failed first. No other test compared the exact text.

For the page, not a problem: `docs/examples/mcp_server.md` said, in "Running the Example" and
"Connecting an Assistant", that the example had not been tried by hand on Windows. It says that it
was since `23706fd0`.

## What was not run

- **Check 8, Claude Desktop through `mcp-remote`:** skipped as instructed. Claude Desktop was not
  installed or changed.
- **The five tests skipped on Windows** (`needs_a_pipe_prompt`). Checks 3 and 7 show the description
  rebuilt at real prompts on Windows (descriptions 2 and 4 in check 3). Not checked by hand: a
  multiline command's continuation prompts publishing nothing, and the `preloop()` and
  `pre_prompt()` overrides of those tests.
- **Other terminals and shells:** only Windows Terminal with Windows PowerShell 5.1. Not conhost,
  the legacy console, mintty, PowerShell 7 or cmd.
- **A native ARM64 Python:** uv chose an x86-64 CPython, which ran under emulation. Nor
  free-threaded Python.
- **Check 1's extras from macOS:** the Inspector's `--strict` and its `tools/call`. Check 3's runs
  called `describe_command`, including the error for an unknown name.
- **Timing of the rebuild on Windows:** not measured.

## Cleanup

- `claude mcp remove fleet` in the checkout: `Removed MCP server "fleet" from local config`;
  `claude mcp get fleet` then said there is none.
- Every copy of the example was quit; the last one exited at 17:27:56.055 with code 0. Afterwards
  nothing listened on 8765, and no Python process of the example or of the checks was left.
- The checkout is still at `7777733b`, with no changes; nothing was committed, pushed or posted.
- Left on that machine in `%TEMP%\mcp-checks\`: the two client scripts, the session's helper scripts
  and its records of each check. Some of them hold full paths under `%USERPROFILE%`. The Inspector
  stays in npm's `npx` cache.
