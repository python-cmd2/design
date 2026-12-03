# Stage 2: the example, checked by hand

2026-12-02 · cmd2 branch `mcp-server-example` at `b1c7b922` (local, not yet pushed) · plan:
[the implementation plan](../2026-12-01-mcp-server-example-implementation-plan.md), Task 11, steps 1
and 5

These are the checks which the plan says are done by hand: with the example running in a real
terminal on macOS (step 1), and in a Linux container (step 5). Everything below was run, and the
output quoted is what was seen. What was not run is listed at the end, and is not to be assumed.

## Where it ran

| What                   | macOS                                                    | Linux                                         |
| ---------------------- | -------------------------------------------------------- | --------------------------------------------- |
| System                 | macOS 27.2.1 (26B131)                                    | Debian 12 in Docker, kernel 7.0.14-linuxkit   |
| Terminal               | iTerm2 3.7.9, zsh, driven by AppleScript                 | tmux 3.3a                                     |
| Python                 | 3.15.2                                                   | 3.13.11                                       |
| `mcp`                  | 2.3.0                                                    | 2.3.0                                         |
| `uvicorn`, `starlette` | 0.55.0, 1.10.0                                           | 0.55.0, 1.10.0                                |
| Clients                | MCP Inspector 2.17.0 on Node 22.9.0; Claude Code 2.1.334 | The SDK's own `Client`, from a second session |

The application was started from the checkout with `uv run --group examples examples/mcp_server.py`
on macOS, and with `uv run --no-default-groups --group test --group examples examples/mcp_server.py`
in the container.

## Results

| #   | Check                                                        | macOS    | Linux                |
| --- | ------------------------------------------------------------ | -------- | -------------------- |
| 1   | The MCP Inspector lists three tools                          | **PASS** | not run (no Node.js) |
| 2   | Claude Code connects with a plain `http://127.0.0.1` address | **PASS** | not run              |
| 3   | Each objective leads to the command line expected            | **PASS** | not run              |
| 4   | The prompt is not disturbed while a client calls in a loop   | **PASS** | **PASS**             |
| 5   | `quit` and `Ctrl-D` end at once; the port is free at once    | **PASS** | **PASS**             |
| 6   | A second copy on the same port warns and runs without server | **PASS** | **PASS**             |
| 7   | A client which stays connected works again after a restart   | **PASS** | **PASS**             |
| 8   | Claude Desktop through `mcp-remote`                          | not run  | not run              |

On Linux the example's tests were also run, as step 5 gives them, with
`CMD2_EXAMPLE_TESTS_NEED_SDK=1`: `130 passed in 5.00s`, none skipped. The container was given an
export of the branch's tracked files (`git archive HEAD`), so that nothing it wrote reached the
checkout.

## 1. The MCP Inspector

**The plan's command line does not work with the Inspector which is current.** Version 2.17.0 takes
the server's address as an argument and works out the transport from the path:

```sh
npx @modelcontextprotocol/inspector@latest --cli http://127.0.0.1:8765/mcp --method tools/list
```

With the plan's form (`--transport http --server-url ...`) it stopped with
`error: missing required argument 'target'`. Without `@latest`, `npx` ran a copy of version 1 left
in its cache, which still has the old switches but says that it is deprecated. Version 2.17.0 asks
for Node.js `^22.23.4 || ^24.22.1 || >=26.12.1`; on 22.9.0 npm warned about the engine and the
Inspector ran.

It listed the three tools, each with `readOnlyHint: true`, `openWorldHint: false` and an output
schema. It also reported `0 errors, 1 warning across 1 tool`. With `--strict`:

```text
Warning: tool "describe_command"
  Path: outputSchema.$defs.Argument.properties.default
  Issue: Schema carries no validation keyword at all, so it accepts any value
```

That is `Argument.default`, which the design lets be any JSON value. A call of `describe_command`
for `server tag add` gave its description; for `nosuch` it gave `isError: true` and the message
`There is no command "nosuch". The commands are: alias, deploy, edit, ...`.

## 2. Claude Code

Added at local scope, in a directory made for the check, and removed afterwards:

```sh
claude mcp add --transport http fleet http://127.0.0.1:8765/mcp
claude mcp list
```

`claude mcp list` printed `fleet: http://127.0.0.1:8765/mcp (HTTP) - ✔ Connected`. The spec had
marked a plain `http://127.0.0.1` address as not verified; it works.

## 3. The objectives

Each was asked of Claude Code (`claude -p`, model Sonnet 5.5, with only the three tools of `fleet`
allowed), as: "I am at the prompt of the fleet console. The fleet MCP server describes its commands.
What exactly do I type at the prompt to do this? _objective_". Each answer was given after calling
`list_commands` and `describe_command`.

| Objective                                                                      | Answer                                                                                             |
| ------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| Deploy version 2.1.0 of the api service to staging, without changing anything. | `deploy api --version 2.1.0 --env staging --dry-run`                                               |
| Add the tags web and eu to the server web-2.                                   | `server tag add web-2 web eu`                                                                      |
| Show the last 50 lines of the billing service's logs, and keep following them. | `logs -n 50 --follow billing`                                                                      |
| Run four replicas of the api service.                                          | `scale api 4`                                                                                      |
| Restart the servers web-1, web-2 and db-1.                                     | `restart web-1 web-2 db-1`                                                                         |
| Back up the site service, before `plugin load backups`                         | `plugin load backups`, and it said that the plugin's commands are not described until it is loaded |
| Back up the site service, after `plugin load backups`                          | `backup site`                                                                                      |

The `logs` answer puts the service last; argparse takes it either way.

In an interactive Claude Code session, the first call of `describe_command` passed `name` and not
`command`, because Claude Code had not yet loaded the tool's schema. The SDK refused it with a
validation error which names the missing field, and the next call passed `command`. The answer was
right.

## 4. The prompt is not disturbed

While a second process called the server over and over (on macOS 25 runs of the Inspector, which
gave `ok` every time; on Linux 60 calls of `describe_command` from one process, `ok 60 failed 0`),
the following were done at the prompt:

- `deploy api --ver` typed and left for several seconds, then finished and run;
- `shell sh -c 'for i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo tick $i; sleep 0.8; done'`, which
  prints for ten seconds;
- `history | grep deploy`, a command with a pipe.

Nothing appeared but the application's own output and the typed text. (The loop of the `shell`
command is quoted because `;` ends a command at a cmd2 prompt.)

## 5. Leaving

| Key or command         | macOS                                     | Linux                                    |
| ---------------------- | ----------------------------------------- | ---------------------------------------- |
| `Ctrl-C` at the prompt | prints `^C` and a new prompt; no exit     | the same                                 |
| `quit`                 | the shell's prompt was back in 0.35 s     | the shell's prompt was back within 0.6 s |
| `Ctrl-D` at the prompt | the shell's prompt was back in 0.35 s     | the shell's prompt was back within 0.6 s |
| Started again at once  | serving on 8765 again in 0.5 s, each time | serving on 8765 again, each time         |

## 6. A second copy on the same port

On macOS:

```text
MCP server not started on port 8765: OSError: [Errno 48] Address already in use (while attempting to bind on address ('127.0.0.1', 8765)). Continuing without it.
Fleet console. No MCP server: see "mcp status".
fleet> mcp status
No MCP server: MCP server not started on port 8765: OSError: [Errno 48] Address already in use (while attempting to bind on address ('127.0.0.1', 8765)). Continuing without it.
Description 2, built 09:49:45: 21 commands in 5 categories
```

On Linux the same, with `[Errno 98]`. The status line repeats the warning whole, so it reads "No MCP
server: MCP server not started ...". That wording is the plan's; it is among the findings put to the
maintainer.

## 7. A client which stays connected

On macOS, an interactive Claude Code session asked a question through `fleet`; the application was
then quit, started again and given `plugin load backups`; the same session, which was not
reconnected, then answered `restore api` from the new application. On Linux, one SDK `Client` called
`list_commands`, the application was quit, started again and given `plugin load backups`, and the
same client then called `describe_command` for `backup` and got `Usage: backup [-h] service`.

## What was not run

- **Claude Desktop through `mcp-remote` (check 8).** It means changing the Desktop application's
  configuration and starting it again, which is the maintainer's to do. The page says it was not
  tried.
- **Checks 1 to 3 on Linux**: the container has no Node.js, and Claude Code was not run there.
- **Windows**, by hand or otherwise. The `example-tests` job will run on Windows once the branch is
  pushed.
- **The CI job**: it has not run, because the branch has not been pushed.

## Checks 5 to 7 again, at `8e83ba00`

Added later on 2026-12-02. Task 12, which built the revision of the spec and the plan, changed how a
run starts and stops. So checks 5 to 7 were done again at `8e83ba00`, after Task 12 and the fixes
which followed the review of the whole branch. They were done in the same way as before, on macOS in
iTerm2 from the checkout, and on Linux in tmux in the same image (Python 3.13.11, `uvicorn` 0.55.0),
given an export of that commit's tracked files. In the container, the example's tests gave
`148 passed`, none skipped. In check 7 the client was the SDK's own `Client`, on both systems.

| #   | Check                                                        | macOS    | Linux    |
| --- | ------------------------------------------------------------ | -------- | -------- |
| 5   | `quit` and `Ctrl-D` end at once; the port is free at once    | **PASS** | **PASS** |
| 6   | A second copy on the same port warns and runs without server | **PASS** | **PASS** |
| 7   | A client which stays connected works again after a restart   | **PASS** | **PASS** |

- **Check 5:** `Ctrl-C` at the prompt printed `^C` and a new prompt. After `quit`, and after
  `Ctrl-D`, the shell's prompt was back within 0.6 s, and the example started again at once, serving
  on 8765.
- **Check 6:** the warning and `mcp status` read as before, with `[Errno 48]` on macOS and
  `[Errno 98]` on Linux.
- **Check 7:** the client listed the commands (description 2). The application was quit, started
  again and given `plugin load backups`. Then the same client called `describe_command` for `backup`
  and got `Usage: backup [-h] service`.

## Check 8, at `ec9104f0`

Added later on 2026-12-02, after #1856 was merged and `main` was merged into the branch. The
maintainer asked the questions in Claude Desktop. The rest was set up from the session, with the
maintainer's approval to change Desktop's configuration, to run `mcp-remote` with `npx`, and to
start the application in iTerm2.

| What           | macOS                                                        |
| -------------- | ------------------------------------------------------------ |
| Claude Desktop | 7.37095.0                                                    |
| Bridge         | `mcp-remote` 0.17.2, run by `npx`, on Node 22.9.0 from nvm   |
| Application    | iTerm2, from the checkout at `ec9104f0`, as in the first run |

The entry added to Desktop's configuration file, with `~` standing for the home directory, which the
file gives in full. It was removed after the check.

```json
"fleet": {
  "command": "~/.nvm/versions/node/v22.9.0/bin/npx",
  "args": ["-y", "mcp-remote@0.17.2", "http://127.0.0.1:8765/mcp", "--transport", "http-only"],
  "env": { "PATH": "~/.nvm/versions/node/v22.9.0/bin:/usr/bin:/bin" }
}
```

| #   | Check                               | macOS    |
| --- | ----------------------------------- | -------- |
| 8   | Claude Desktop through `mcp-remote` | **PASS** |

- **The bridge alone, first.** Started as Desktop starts it, with only nvm's directory, `/usr/bin`
  and `/bin` on `PATH`, it answered `initialize` (server `cmd2 application`, protocol `2025-06-18`),
  listed the three tools, each `readOnlyHint: true`, and answered `list_commands`. The application's
  prompt was not disturbed.
- **The objectives of check 3, asked in Desktop.** Each gave the command line which the page gives:
  `deploy api --version 2.1.0 --env staging --dry-run`, `server tag add web-2 web eu`, `scale api 4`
  and `restart web-1 web-2 db-1`. Asked to back up the site service, it answered
  `plugin load backups`, and said that it could not see the plugin's commands until the plugin was
  loaded. After `plugin load backups` it answered `backup site`, and mentioned `restore`.
- **A restart, as in check 7.** The application was quit, and a question was asked before it was
  started again. It failed: the bridge which had answered so far got `ECONNREFUSED` from
  `127.0.0.1:8765` and ended, and the one Desktop started in its place failed the same way at
  20:25:17 UTC. Claude said that the server had stopped responding. The application was started
  again at 20:25:25 UTC. The next question was answered through a new bridge, which Desktop started
  by itself, with nothing done in Desktop. Unlike the client of check 7, the bridge does not live
  through the restart: Desktop replaces it.

The page has a section for Claude Desktop since `7777733b`, with the entry above in a general form.

## Windows

Checks 1 to 7 by hand on Windows, at `7777733b`, are in
[2026-12-02-stage2-windows.md](2026-12-02-stage2-windows.md). They passed.
