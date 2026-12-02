# An example cmd2 application with a built-in MCP server: design

- **Date:** 2026-12-01
- **Issue:** [#1852](https://github.com/python-cmd2/cmd2/issues/1852)
- **Status:** approved by the maintainer on 2026-12-01 and revised through four design reviews, the
  last of which found both stages ready for implementation planning. Nothing is built.
- **Plan:** the
  [implementation plan](../plans/2026-12-01-mcp-server-example-implementation-plan.md), written from
  this document on 2026-12-01. It records one fact of section 3 which did not hold when it was
  checked (an argument's `help` cannot be a Rich renderable) and one addition to this design (a way
  to leave commands out of the description).
- **Repository:** `python-cmd2/cmd2`, work based on `main`.
- **Clarification, 2026-12-02:** sections 6.3 and 6.5 distinguish Ctrl-C during startup from Ctrl-C
  inside the running cmd2 loop, and define how a stop request, worker completion and a join timeout
  affect the reported state.

## 1. Intent

A cmd2 application already holds a complete description of itself: its command names, their help
categories, and an `argparse` parser for every command written with `@with_argparser` or
`@with_annotated`. Today that description reaches a person only through `help` and tab completion,
and the person has to know which command to look for.

This work adds an **example** application which serves that description over the
[Model Context Protocol](https://modelcontextprotocol.io) (MCP) while its prompt is live. A person
working in the application can then ask an assistant (an MCP client with a language model, such as
Claude Code) for what they want in plain English, and the assistant works out which command and
which arguments do it, from the application as it is at that moment.

It is an example and not a cmd2 feature on purpose. It shows application authors how to do this with
what cmd2 provides, it adds no dependency to cmd2, and it is the trial which decides whether a
native, optional feature (like `ipy`) is worth building later.

### What the person sees

In one terminal, the application:

```text
$ uv run --group examples examples/mcp_server.py
Fleet console. MCP server: http://127.0.0.1:8765/mcp (describes commands, never runs them)
fleet> plugin load backups
Loaded the backups commands.
fleet> mcp status
Serving http://127.0.0.1:8765/mcp
Description 3, built 14:02:11 after "plugin load backups": 14 commands in 6 categories
```

In another, an assistant connected to that URL:

```text
> In the fleet console, how do I deploy version 2.4.1 of billing to staging without
  changing anything yet?

  deploy billing --version 2.4.1 --env staging --dry-run
```

The assistant gets there by calling the server's tools: it lists the commands, picks `deploy`, asks
for its description, and reads the arguments. It does not run anything; the person types the
command.

## 2. Goals, non-goals and anti-goals

**Goals**

1. An example under `examples/` whose MCP server describes every visible command and subcommand of
   the running application, with each argument's name or flags, help, whether it is required, how
   many values it takes, its default, its choices and its type.
2. The description follows the live application: it changes when a `CommandSet` is registered or
   unregistered, a command is disabled or enabled, or an alias or macro is created.
3. The server runs beside the prompt, in the same process, and neither disturbs the terminal nor
   delays the prompt noticeably.
4. A documentation page which lets a reader run it, connect a client, try it, understand how it
   works, and copy the technique into their own application.
5. The reusable part of the example (describing an application, serving the description) is separate
   from the demonstration commands, so a reader can lift it, and so it could move into cmd2 later.

**Non-goals**

- Running a command for the client. The server is read-only.
- A command inside the application which takes an English objective. That needs a model and a key,
  and the MCP client already does it.
- A stdio transport, or serving anywhere but `localhost`.
- Authentication.
- A public "describe my commands" API in cmd2. The describing code stays in the example.
- MCP resources or prompts. Tools only (see section 6.4).

**Anti-goals** (it has failed if any of these is true, even if it works)

- cmd2 gains a runtime dependency, or `import cmd2` imports anything from the MCP SDK.
- The server thread reads or changes cmd2's state.
- Anything the server or its libraries write appears on the terminal while the person is at the
  prompt or a command is running, by any route the example or the root logger set up. **One route is
  allowed, and is the application's own doing:** a logging handler which the application itself
  attached to a logger of `uvicorn` or of the SDK keeps receiving their records (6.5, rule 3), and
  if that handler writes to the terminal, they appear there.
- Using the example changes the application's logging for good, or takes away a handler the
  application set up.
- The example reaches into private cmd2 names where a public one exists, or the page tells readers
  to.
- The page documents a client or a command line which nobody ran.

## 3. Constraints and facts found

Each of these was read or run on 2026-12-01; the builder should not have to rediscover them, but
should re-verify anything marked _not verified_.

**cmd2**

- Public and sufficient: `Cmd.get_visible_commands()`, `Cmd.get_command_func(name)`,
  `Cmd.command_parsers.get(func)` (documented in `docs/features/argument_processing.md`),
  `Cmd.get_help_topics()`, `Cmd2ArgumentParser.get_subparsers_action()` (raises `ValueError` when
  there are no subcommands), `Cmd2ArgumentParser.find_parser(path)`,
  `cmd2.utils.strip_doc_annotations()`, `cmd2.string_utils.strip_style()` (which removes color and
  style sequences only, and leaves other control codes such as hyperlinks), `Cmd.aliases`,
  `Cmd.macros` (a `Macro` has `name`, `value`, `minimum_arg_count`),
  `Cmd.statement_parser.shortcuts`, and the methods `Cmd.cmdloop()`, `Cmd.onecmd_plus_hooks()` and
  `Cmd.pre_prompt()` with the flag `Cmd.sigint_protection`.
- **Not public:** a command's help category, `Cmd._get_command_category(func)`. This is the one cmd2
  change (Stage 1).
- `Cmd.onecmd_plus_hooks()` is the one method every command goes through: the prompt loop calls it,
  `runcmds_plus_hooks()` calls it for each startup command and each line of a script or a history
  replay, and the pyscript bridge calls it. Its own `finally` runs the finalization hooks.
- The finalization hooks are called in the order registered, with nothing round each call
  (`_run_cmdfinalization_hooks()`, `cmd2/cmd2.py` lines 3219 to 3221 at `aa329604`), so one which
  raises stops the rest from running for that command. They are also called, with `data.statement`
  set to `None`, for a blank line, a comment, `Ctrl-C` at the prompt and a syntax error, none of
  which reach the postparsing hooks.
- `Cmd.cmdloop()` runs the registered preloop hooks, then the `preloop()` method, prints the intro,
  runs `_cmdloop()`, and then the postloop hooks, with no `finally` (lines 6386 to 6405).
  `_cmdloop()` runs the startup commands and then prompts.
- `Cmd.pre_prompt()` is "ran just before the prompt is displayed", and its documentation calls it
  the place to update "any other state that should be current when the prompt appears". cmd2 calls
  it from the prompt session, so only when input is a terminal (`_read_command_line()` and
  `_read_raw_input()`, lines 3755 to 3768 and 4013 to 4037).
- `Ctrl-C` raises `KeyboardInterrupt` on the main thread unless `Cmd.sigint_protection` is held
  (`sigint_handler()`). `_cmdloop()` catches it round reading a line and not round the call of
  `onecmd_plus_hooks()`, which handles it inside itself.
- `argparse` has no public way to list a parser's arguments. `parser._actions` is what
  `cmd2/argparse_completer.py` and every tool of this kind uses. The example uses it and says so in
  a comment.
- cmd2 adds per-argument accessors to `argparse.Action`: `get_nargs_range()`,
  `get_choices_provider()`, `get_completer()`.
- `CommandParsers.get()` builds a parser on first use and stores it in a dictionary with no lock,
  and registering a `CommandSet` attaches subcommand parsers to existing parsers in place. cmd2's
  command tables are therefore safe to read only on the thread which changes them, which is the main
  thread.
- A parser's `description`, and an argument's `help`, may be a Rich renderable and not a string (the
  built-in `_relative_run_script` parser's description is a `rich.console.Group`).
- `parser.format_help()` returns text with terminal style codes when the application's output is a
  terminal, and without them otherwise. Measured on a pseudo-terminal.
- Describing every parser of a bare `cmd2.Cmd` (17 parsers, including `format_help()` and
  `format_usage()` for each) took about 10 ms, and the same again when repeated, on an Apple silicon
  Mac. That is about 0.6 ms a parser.
- `ty` checks only `cmd2/` (`ty.toml`), and `mypy` excludes `examples/` and `tests/`. Ruff lints
  `examples/` with annotations and docstring rules relaxed. Nothing in `tests/` imports an example
  today, and CI's test jobs install only the `test` dependency group.
- Precedent for an example with a dependency of its own: `examples/textual_tty_embed.py`,
  `docs/examples/embedding_in_textual.md`, its entries in `mkdocs.yml` and `docs/examples/index.md`,
  and `textual-tty` in the `dev` dependency group. It parses its own command line with `argparse` in
  `main()` and constructs the app with `allow_cli_args=False`.

**MCP Python SDK** (`mcp` 2.3.0, read from its `v2.3.0` tag; sources in section 12)

- Version 2 renamed the server class: `from mcp.server import MCPServer`. `mcp.server.fastmcp` no
  longer exists. Pass everything after `name` to the constructor by keyword.
- `mcp` 2.3.0 installs and imports on Python 3.11, 3.13, 3.15 and free-threaded 3.15 on macOS. _Not
  verified:_ Linux and Windows. It needs Python 3.10 or later and brings in `anyio`, `pydantic`,
  `starlette`, `uvicorn`, `httpx2`, `jsonschema`, `pyjwt[crypto]`, `opentelemetry-api`,
  `sse-starlette`, `python-multipart` and, on Windows, `pywin32`.
- `@mcp.tool()` (it must be called) takes `title=`, `annotations=` and others. The return annotation
  is the output schema. A `TypedDict`, a dataclass, a pydantic model or a `dict[str, T]` is returned
  as the object itself, with both text and structured content.
- A plain `def` tool runs on a worker thread and several may run at once.
- Read-only is `ToolAnnotations(read_only_hint=True)`, from `mcp.types`.
- `mcp.streamable_http_app(host="127.0.0.1", json_response=..., stateless_http=...)` returns a
  Starlette application with its lifespan already set, to hand to `uvicorn`. The default path is
  `/mcp`. With a `localhost` host and no `transport_security=`, the SDK validates the `Host` and
  `Origin` headers against `localhost` names (protection from DNS rebinding).
- `MCPServer.run()` keeps its `uvicorn.Server` to itself, so it cannot be stopped from outside. It
  is not usable here.
- `uvicorn.Server` installs no signal handlers when it is not on the main thread. It stops when
  `should_exit` is set. `started` becomes true when it is serving. It accepts sockets which are
  already bound (`server.run(sockets=[...])`). `timeout_graceful_shutdown` defaults to waiting for
  ever. The SDK's documentation says nothing about threads; the arrangement in section 6.5 is put
  together from these pieces. A reviewer reported a smoke test of it on macOS with `mcp` 2.3.0 and
  `uvicorn` 0.55.0: a client listed a tool and received structured output, and the server thread
  stopped cleanly. After the second revision the same reviewer probed the revised design, again on
  macOS: a separate client process listed a tool and received structured output in each of the three
  logging configurations of section 7, handlers the application owned kept receiving records, the
  delayed worker's error was contained, and the logger settings which were checked were restored
  after each run with one worker.
- The author of this document ran the arrangement of 6.5 as one piece on 2026-12-01, on macOS with
  `mcp` 2.3.0 and `uvicorn` 0.55.0, as a probe and not as the example: a socket from
  `socket.create_server()` handed to `uvicorn` already listening; the worker's target catching what
  the server raises; the logging changes of rules 1 and 2; `mcp.Client(url)` listing one read-only
  tool and receiving its structured content; a second bind refused while it served; a stop while
  another client still held a connection, which took 0.14 s and ended the worker; and a replacement
  server on the same port at once, which served the same way. Nothing was written to standard error,
  the root logger still had no handler, and `propagate` was back on. Not in that probe: cmd2, the
  mixin, two runs alive at once.
- After the third revision the reviewer probed it again, on macOS with Python 3.15.2, `mcp` 2.3.0
  and `uvicorn` 0.55.0: a separate client queried a probe mixin inside a real cmd2 prompt loop; two
  servers served at once and the logging was restored whichever stopped first; and one application
  served through two successive calls of `cmdloop()` on the same port. On Linux the reviewer
  verified the two socket behaviors only: a second listener was refused, and a replacement bound and
  served at once while the first client stayed connected.
- **Not verified by anyone:** the whole of it on Linux, and anything on Windows.
- When the application given to `uvicorn` fails its startup, `server.run(sockets=[sock])` ends with
  `SystemExit` and leaves the socket it was given open, with the port still bound (run on
  2026-12-01, macOS, `uvicorn` 0.55.0; found by a reviewer). With no logging set up, `uvicorn`'s
  error lines for that failure were printed to standard error by Python's handler of last resort.
- On macOS, after a listening socket which had a client connected is closed, binding the same port
  again at once fails with "Address already in use" unless `SO_REUSEADDR` is set.
  `socket.create_server()` sets it on POSIX, and not on Windows, and returns a socket which is bound
  and listening. While one socket is listening on a port, a second bind fails either way (run on
  2026-12-01; the restart failure was found by a reviewer with the real server).
- Records logged by `uvicorn.error` and `mcp.server.streamable_http_manager` reach a handler on the
  root logger (the same reviewer's test, with a root `StreamHandler` at `INFO`).
- What constructing the two objects does to the process's logging, run on 2026-12-01 with `mcp`
  2.3.0 and `uvicorn` 0.55.0:
    - `uvicorn.Config(app, log_config=None)` changes nothing.
    - Adding `log_level="warning"` sets the level of `uvicorn.error`, `uvicorn.access` and
      `uvicorn.asgi`.
    - Adding `access_log=False` empties the handlers of `uvicorn.access`, including one the
      application attached, and turns its `propagate` off.
    - `MCPServer()` with no handler on the root logger attaches a `RichHandler` to it and sets its
      level to `INFO`. Constructed while a temporary handler is on the root logger, it changes
      nothing.
- A worker thread which raises is reported by `threading.excepthook`, which prints the traceback to
  standard error.
- Each call of `streamable_http_app()` makes a session manager which can run once.
- `from mcp import Client`; `Client(url)` connects over HTTP and `Client(mcp)` in process. It is
  used with `async with`, and has `list_tools()` and `call_tool(name, arguments)`, whose result has
  `structured_content` and `is_error`.

**Clients**

- Claude Code: `claude mcp add --transport http <name> <url>`. _Not verified_ with a plain
  `http://127.0.0.1` URL.
- MCP Inspector 2.x, command line:
  `npx @modelcontextprotocol/inspector --cli --transport http --server-url <url> --method tools/list`.
- Claude Desktop cannot reach a `localhost` HTTP server directly. Its custom connectors connect from
  Anthropic's servers. A stdio bridge such as `mcp-remote` is the usual way round. _Not verified._

## 4. Approaches

Two choices shaped the design. The maintainer made both on 2026-12-01.

### 4.1 How the assistant reaches the application

|                                        | What it is                                                           | Trade-off                                                                                                                                                                      |
| -------------------------------------- | -------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **A. Beside the live prompt (chosen)** | HTTP on `localhost` from a background thread while the prompt runs   | The assistant sees the session as it is, which the issue's acceptance criteria need. The server shares a process with cmd2, so access to cmd2's state has to be designed (4.2) |
| B. In place of the prompt              | A switch runs the application as a stdio server and starts no prompt | Simpler, and every client can start it. There is no live session to describe                                                                                                   |
| C. Both                                | A, and B's switch as well                                            | Two code paths to document and test for one example                                                                                                                            |

A separate process in place of a thread was considered under A and set aside: a second process
cannot see the running application's commands without a channel back to it, which is the problem
over again.

### 4.2 How the server thread gets the description

cmd2 changes its command tables and parsers in place, on the main thread, with no locks.

|                                             | What it is                                                                                                                                                                                | cmd2 has to change                                                                | Trade-off                                                                                                                               |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| **1. Snapshot on the main thread (chosen)** | The application builds a plain-data description when its loop starts, before each top-level prompt, and after each command the person runs. The server only reads the latest finished one | One public method (the category)                                                  | A change made from another thread, or part of the way through a long command, shows when the command in progress ends                   |
| 2. Read live under a lock                   | The server walks cmd2 on each request                                                                                                                                                     | Locks round the parser cache and round registering and unregistering command sets | Always current. cmd2 would be promising that its command tables are safe to read from any thread, which is broad to promise and to test |
| 3. Ask the main thread                      | The server posts each request to the prompt's event loop and waits                                                                                                                        | A public "run this on the main thread" facility                                   | Current at the prompt. A request waits while a command runs                                                                             |

Approach 1 keeps every access to cmd2 on the main thread, which is how cmd2 is meant to be used, and
needs the smallest change to cmd2.

## 5. Stages

| Stage | What                                                              | Pull request                                                        |
| ----- | ----------------------------------------------------------------- | ------------------------------------------------------------------- |
| 1     | cmd2: a public way to get a command's help category               | One, into `main`, with no mention of MCP beyond a link to the issue |
| 2     | The example, its tests, its documentation page and the dependency | One, into `main`, after Stage 1 is merged                           |

Stage 2 must not start from a branch which lacks Stage 1.

**Order with the releases.** Stage 1 adds a public method, so it goes in **4.5.0**. The maintainer
intends to release 4.4.5 first, with the bug fixes now in flight. Releases are tagged from `main`,
so the Stage 1 pull request can be opened and reviewed at any time but is merged only after 4.4.5
has been released.

## 6. Design

### 6.1 Stage 1: `Cmd.get_command_category()`

- Rename `Cmd._get_command_category(self, func)` to `get_command_category`, with the same parameter,
  return value and behavior: the category given by `@with_category` (or `categorize()`), else the
  `DEFAULT_CATEGORY` of the class which defines the command (a `CommandSet` or a `Cmd` subclass),
  else `self.DEFAULT_CATEGORY`, which is that of the application's own class. The last two differ
  when the defining class has no `DEFAULT_CATEGORY` (a plain mixin) and the application's class sets
  one; the docstring and a test cover that case.
- Update its four callers in `cmd2/cmd2.py` (lines 1044, 4613, 6254 and 6335 at `aa329604`). Nothing
  in `tests/` or `docs/` uses the private name.
- No alias is kept under the old name. It was private.
- Docstring written for an application author. It appears on the `cmd2.Cmd` API page by itself,
  since that page renders the class.
- One or two sentences where `docs/features/help.md` explains categories, saying how to ask for a
  command's category.
- `CHANGELOG.md`: an entry under Enhancements, under a `4.5.0` heading (new, above the released
  `4.4.5`, if Stage 1 is the first change of 4.5.0).
- Tests which call the method directly for the three sources of a category, including a command from
  a `CommandSet` with its own `DEFAULT_CATEGORY`.

The alternative, having the example work the category out from
`constants.COMMAND_ATTR_HELP_CATEGORY` and `utils.get_defining_class()`, was rejected: it copies a
private rule into an example which readers will copy again.

**Release (decided by the maintainer):** 4.5.0, after 4.4.5 is out. See section 5.

### 6.2 Stage 2: the files

| File                                                         | What                                 |
| ------------------------------------------------------------ | ------------------------------------ |
| `examples/mcp_server.py`                                     | The example, one file                |
| `tests/test_example_mcp_server.py`                           | Its tests                            |
| `docs/examples/mcp_server.md`                                | The documentation page               |
| `mkdocs.yml`, `docs/examples/index.md`, `examples/README.md` | Entries for the page and the example |
| `pyproject.toml`, `uv.lock`                                  | The dependency (section 6.7)         |

`examples/mcp_server.py` has three parts, in this order, each usable without the ones below it:

1. **Describing.** Functions and plain data types which turn a `cmd2.Cmd` into a description. They
   import nothing from the MCP SDK and nothing from the demonstration. This is the part a reader
   copies, and the part the tests exercise in CI.
2. **Serving.** A mixin class for `cmd2.Cmd` which owns the latest description, rebuilds it, and
   runs the HTTP server thread. It imports the MCP SDK and `uvicorn` inside the method which starts
   the server, not at the top of the file, so that part 1 can be imported where the SDK is not
   installed.
3. **The demonstration application** (section 6.6) and `main()`. If the SDK is missing, `main()`
   prints one line saying how to install it and exits with a non-zero status, before the application
   starts, unless it was started with `--no-mcp`. There is no pattern to copy for this:
   `textual_tty_embed.py` lets the `ImportError` through as a traceback. (The mixin by itself is
   more forgiving, for a reader's application: a server which cannot start is a warning. See 6.5.)

**The serving part is a mixin.** It works by overriding three public methods of `cmd2.Cmd` and
calling `super()` in each: `cmdloop()` (6.5), and `pre_prompt()` and `onecmd_plus_hooks()` (6.3). It
registers no hooks. It follows `docs/mixins/mixin_template.md`: it comes before `cmd2.Cmd` in the
bases (`class FleetConsole(McpServerMixin, cmd2.Cmd)`), and its `__init__` passes its arguments on
with `super().__init__(*args, **kwargs)`. An application author adds it to their own `Cmd` subclass
in a few lines, and the page shows those lines and says that an application which overrides any of
the three methods itself must call `super()` there.

### 6.3 The description (snapshot)

A snapshot is one object holding plain data: strings, numbers, booleans, `None`, lists and
dictionaries (or frozen dataclasses or `TypedDict`s of these). It is built completely and then
published; **a published snapshot is never changed.**

It holds:

- `generation`: a count which goes up by one with each snapshot, and `built_at`: when it was built.
  Every tool's answer carries both, so a client or a person can tell how fresh it is.
- The commands returned by `get_visible_commands()`, so hidden and disabled commands are left out,
  as they are from `help`. Built-in commands (`shell`, `run_pyscript`, `history` and the rest) are
  described like any other: the person can type them.
- For each command: its name, its category (Stage 1), a one-line summary, and whether it has a
  parser.
    - The summary is the first block of the command function's docstring through
      `strip_doc_annotations()`, which is what `help -v` shows; if there is no docstring, the
      parser's description as plain text; else empty.
    - A command with no parser (a plain `do_*` method, or `@with_argument_list`) has its whole
      docstring as its help text and no arguments list. The description says that its arguments are
      free-form text.
- For each parser (a command's, and each subcommand's to any depth), found by walking
  `get_subparsers_action()`:
    - its path as typed (`server add`), `format_usage()` and `format_help()` as plain text
    - its arguments (below)
    - its subcommands: each one's name, its other names if `argparse` aliases were given, and its
      summary; and whether one of them must be given (`add_subparsers(required=True)`, as the
      built-in `alias` and `macro` have)
    - which of its arguments exclude each other, where the parser has mutually exclusive groups, and
      for each group whether one of its arguments must be given
- For each argument which is not suppressed (`help=argparse.SUPPRESS`), and leaving out `-h`:

    | Field                      | Meaning                                                                                                                                                                                                                                                                |
    | -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
    | name                       | The destination, and the metavar where one is set                                                                                                                                                                                                                      |
    | flags                      | `["-n", "--lines"]`; empty for a positional                                                                                                                                                                                                                            |
    | help                       | Plain text                                                                                                                                                                                                                                                             |
    | required                   | For an option, `action.required`; for a positional, whether at least one value is needed                                                                                                                                                                               |
    | values                     | The fewest and the most values it takes, the most being `null` when unbounded. From `nargs` and cmd2's `get_nargs_range()`: none is 1 to 1, `?` is 0 to 1, `*` is 0 up, `+` is 1 up, a number is that many, a range is itself, and a flag such as `store_true` takes 0 |
    | takes the rest of the line | True for `nargs=argparse.REMAINDER`, which the built-in `shell`, `help`, `run_pyscript`, `alias create` and `macro create` use. A count cannot say this: everything after this point belongs to the argument, including words which look like flags                    |
    | default                    | Present only when there is one worth stating (not `None`, not suppressed). A value JSON cannot hold is given as its `repr()`                                                                                                                                           |
    | choices                    | The list, as strings, when `choices=` was given                                                                                                                                                                                                                        |
    | dynamic choices            | True when the argument has a `choices_provider` or a `completer`. The provider is **not** called: it is the application's code, and may be slow or have effects                                                                                                        |
    | type                       | The name of the `type=` callable when there is one                                                                                                                                                                                                                     |
    | repeatable                 | True for the actions which may be given more than once: `append`, `append_const`, `count` and `extend`, the same four `cmd2/argparse_completer.py` treats so                                                                                                           |

- The shortcuts, the aliases (name and value) and the macros (name, value and the fewest arguments),
  since each changes what a person can type.
- The help topics which are not commands (`get_help_topics()`).
- A few facts about typing a command line, read from the application: whether redirection and pipes
  are allowed (`allow_redirection`), the terminators, and the multiline commands.

**Plain text** means no snapshot contains an escape character, and a test says so. A Rich renderable
is rendered to text through a Rich console which is not a terminal. What cmd2's formatters return
needs more than `strip_style()`, which removes color and style sequences only: a Rich hyperlink in
help text would survive it. How the rest is removed (rendering help where no terminal is claimed, or
removing every escape sequence afterwards) is the builder's. The width at which help text is wrapped
is also left to the builder; a fixed width which does not follow the terminal is better for a reader
which is a program.

**When it is built.** On the main thread only, and **never while a command is in progress.** That
second rule is one check in one place: the routine which rebuilds does nothing unless the depth
counted below is zero. A description published part of the way through a command could show a state
which the command is about to undo, and an assistant would answer from it.

There are three moments. Each is a public method of `cmd2.Cmd` which the serving part overrides,
calling `super()`:

1. **When `cmdloop()` starts,** before the server does, so that there is always a description to
   serve.
2. **Just before each top-level prompt appears,** in `pre_prompt()`. The first one picks up whatever
   the application's startup changed after moment 1: its preloop hooks, its `preloop()` method, and
   anything else it does before it first waits for the person. Later ones pick up what the
   application's own `pre_prompt()` changed, which is the place cmd2's documentation gives for
   bringing state up to date before a prompt.

    _Top-level_ matters. cmd2 calls `pre_prompt()` from two places: the command loop, for the main
    prompt, and `_complete_statement()`, for each continuation line of a multiline command
    (`cmd2/cmd2.py` lines 4059 and 3308). The second is inside `onecmd_plus_hooks()`, so a command
    is in progress and nothing is published. A reviewer showed why with a real client: an outer
    command which enabled a command, ran a multiline command and disabled it again had the enabled
    command served at the continuation prompt. Run again on 2026-12-01: without the check, the
    continuation prompt published at depth two with the command listed; with it, nothing was
    published there, and the top-level prompts before and after published as usual.

3. **Whenever the outermost call of `onecmd_plus_hooks()` ends,** whether it returns or raises. The
   override counts depth and rebuilds in a `finally`:

    ```python
    def onecmd_plus_hooks(self, line, *args, **kwargs):
        self._depth += 1
        try:
            return super().onecmd_plus_hooks(line, *args, **kwargs)
        finally:
            self._depth -= 1
            self._rebuild()  # checks depth and holds sigint_protection while building
    ```

    Every command goes through this method: one typed at the prompt, each startup command, each line
    of `run_script` or `history -r`, and each call from a pyscript. A script of a thousand lines is
    one outermost call, the `run_script`, and rebuilds once, at its end.

The three moments were tried in probes on 2026-12-01 against the cases the design reviews raised,
and each behaved as described: an application's own finalization hook which raises; a script holding
a comment and a blank line; an application whose `preloop()` disables a command; an exception which
escapes the command loop; and a continuation prompt reached while an outer command was running.

**Where an application's own override makes its changes: before it calls `super()`.** The mixin
rebuilds inside its own `pre_prompt()` and in the `finally` of its own `onecmd_plus_hooks()`. An
application which overrides either and changes which commands exist or are visible _after_ its call
of `super()` has made the change after the rebuild, and the description stays behind until the next
moment. A reviewer showed it: an override which called `super().pre_prompt()` and then disabled a
command left that command in the description which the first prompt was served with. So the rule,
which the page states and the tests pin:

- in `pre_prompt()`, change commands first and call `super().pre_prompt()` last
- in `onecmd_plus_hooks()`, do nothing to the commands after `super()` returns

**Why the hooks are not used for this.** Counting depth with a postparsing hook and a finalization
hook is the obvious way, and `examples/textual_tty_embed.py` does it. But cmd2 does not call those
two in pairs, and either of these would leave such a count wrong:

- A blank line, a comment, `Ctrl-C` at the prompt and a syntax error reach the finalization hooks,
  with `data.statement` set to `None`, and never reach the postparsing hooks.
- cmd2 calls the finalization hooks in the order they were registered and stops at the first which
  raises (`_run_cmdfinalization_hooks()`, `cmd2/cmd2.py` lines 3219 to 3221). An application's own
  hook, registered first, could raise once and leave the count at one for the rest of the session,
  and the description would never be rebuilt again.

A `try` and `finally` round the call itself cannot be left unbalanced by either, and needs no
knowledge of what the line was.

**What each moment has to get right**

- _Every rebuild handles build errors and holds `self.sigint_protection` while it builds._ Once cmd2
  has installed its SIGINT handler, this protects both prompt and post-command rebuilds. The initial
  build precedes that handler. An early Ctrl-C can therefore leave startup with `KeyboardInterrupt`;
  the serving part cleans up any resources it acquired (6.5).
- _The override passes every argument through unchanged_ and returns what `super()` returns. The
  pyscript bridge calls it with `py_bridge_call=True`.
- _A blank line or a syntax error at the prompt is an outermost call like any other_ and rebuilds.
  That costs one rebuild and changes nothing.
- _Moment 2 happens only when input is a terminal._ cmd2 calls `pre_prompt()` from the prompt
  session; when input is a pipe or a file there is no prompt. Then moment 3 is the only one after
  the start, which is why both exist.
- _An application which calls its own `cmdloop()` from inside one of its commands_ is inside a
  command for as long as that inner loop runs, so nothing is published until the outer command
  returns. The page states this as a limit.
- _In a terminal session a command is therefore followed by two rebuilds,_ one when it ends and one
  before the prompt. That is the price of the rule being simple and of the description being right
  at every top-level prompt whatever the application does in `pre_prompt()`. At the measured cost it
  is about 20 ms for a bare `cmd2.Cmd`.
- _The description is kept current whether or not the server is running,_ so that `--no-mcp`, a
  server which failed to start, and tests where the SDK is not installed all behave the same.

Rebuilding at each of these moments, and not only when something changed, is deliberate: the
application has no cheap way to know that nothing changed, and one rebuild is cheap.

**When building fails.** Building asks cmd2 for every parser, and a command's own parser factory can
raise. cmd2 itself only finds that out when the command is used, so one broken command must not cost
the rest:

- A command which cannot be described is still listed, with its name, its category where that can be
  had, and an error field which says it could not be described and why. The others are described as
  usual.
- If the build fails as a whole, which would be a defect in the describing code, the rebuild does
  not let the exception out, and the previous snapshot stays published. If there is no previous one
  (the first build), an empty snapshot which carries the error is published, and the server still
  starts.
- Either kind of failure is reported once on the main thread, not after every command, and is shown
  by `mcp status`.

**How it is published.** The serving part has one attribute which refers to the latest snapshot. The
main thread assigns a new snapshot to it; a tool reads the attribute once at the start of a call and
uses that snapshot throughout. There is no lock, and there must be no other state shared between the
threads except what section 6.5 names. This holds on free-threaded Python too, since a snapshot is
complete before it is assigned and never changes after.

### 6.4 The server's tools

Three tools, each marked `read_only_hint=True` and `open_world_hint=False`, each returning
structured data with `generation` and `built_at`:

| Tool                            | Argument                                                              | Returns                                                                                                                                                                                                         |
| ------------------------------- | --------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `list_commands`                 | none                                                                  | The categories in the order `help` shows them, each with its commands: name, summary, whether it has a parser, and the names of its subcommands. Also the help topics and the facts about typing a command line |
| `describe_command`              | `command`: a command name or a path with spaces, such as `server add` | That one parser's description from section 6.3. Subcommands are named with their summaries, not expanded; the client asks again with a longer path                                                              |
| `list_shortcuts_aliases_macros` | none                                                                  | The three tables                                                                                                                                                                                                |

- `describe_command` for a name which is not there (including a hidden or disabled command) is a
  tool error whose message says so and names the commands or subcommands which are.
- The server's `instructions` (which a client gives to its model) say: this server describes the
  commands of an interactive application which a person is using; it cannot run them; answer with a
  command line for the person to type; call `list_commands` first and `describe_command` before
  giving arguments; and the description may be one command old.
- **One level at a time, not a nested tree.** The issue asks for subcommands "to any depth".
  Addressing by path gives every depth, keeps an answer small for a model, and avoids an output
  schema which refers to itself.
- **No resources.** The issue lists them as possible. Every client supports tools and a model
  decides to call them by itself; resources are usually attached by the person. They can be added
  later from the same snapshot.

### 6.5 The server thread

**The server**

- Constructed with `MCPServer(name, instructions=..., version=...)`, all by keyword after the name.
- `app = mcp.streamable_http_app(host="127.0.0.1", json_response=True, stateless_http=True)`. The
  host is given so that the SDK's `Host` and `Origin` checks are on. `json_response` and
  `stateless_http` suit tools which only read: each request is answered with one JSON body and there
  is no session to keep, so a client which stays connected while the application is quit and started
  again has nothing to lose.
- `uvicorn.Config(app, log_config=None, timeout_graceful_shutdown=<a few seconds>)` and a
  `uvicorn.Server`. **Neither `log_level` nor `access_log=False` is passed** (see Logging).

**Starting and stopping bracket the command loop.** The serving part overrides `cmdloop()`:

```python
def cmdloop(self, intro=""):
    outermost = not self._in_cmdloop  # False for a call made from inside a command
    self._in_cmdloop = True
    try:
        if outermost:
            self._start()  # the first description, then the server
        return super().cmdloop(intro)
    finally:
        if outermost:
            self._in_cmdloop = False
            self._stop()  # safe to call twice, and after a start which failed
```

- **Only the outermost `cmdloop()` of an application starts and stops the server;** the mark is kept
  on the application, one for each instance. An application which calls its own `cmdloop()` again
  from inside a command gets neither a second server from the inner call nor, when the inner call
  returns, the loss of the one which is running. Tried on 2026-12-01 with a command which does that:
  without the mark there were two starts, and the outer run was no longer active once the inner loop
  had returned; with it there was one start and one stop, the outer run stayed active, and a change
  made in the inner loop was published when the outer command ended.
- It is an override with a `finally`, and not a pair of preloop and postloop hooks, because
  `cmd2.Cmd.cmdloop()` runs its postloop hooks only when the loop returns (`cmd2/cmd2.py` lines 6400
  to 6405). An exception which escapes the loop skips them, and the server would be left running.
  Tried on 2026-12-01: a command which raises out of the loop still reached the `finally`.
- `_start()` is inside the `try`, so a start which fails or is interrupted part of the way is undone
  by the same `_stop()`.
- **`_stop()` is idempotent** and undoes exactly what `_start()` got done, in whatever state it
  finds things: no socket yet, a listening socket and no worker, a worker which ended before it
  served, a worker which never started serving, a server which is serving. An application which does
  not use `cmdloop()` calls the two itself.
- An ordinary start failure (the SDK cannot be imported, the port is in use, the server does not
  start in time) produces one main-thread warning naming the port, and the application runs without
  a server. An early Ctrl-C propagates after cleanup, including when the application calls
  `_start()` directly. Defer SIGINT while acquiring and recording a resource so cleanup can
  distinguish a failed launch from a worker which actually started.

**One run of the server is one object.** Everything a run owns is made by `_start()` and kept
together: the listening socket, the `uvicorn.Server`, the worker thread, the stop and abandonment
marks, the record of how the worker ended, and its hold on the logging (below). The worker is given
that object and touches nothing else. This is what lets a worker outlive its command loop without
harm: `cmdloop()` called a second time on the same application, or another application started in
the same interpreter, makes a new run, and the old worker, whenever it ends, finishes with its own.

**The socket.** Made on the main thread with `socket.create_server(("127.0.0.1", port))`, before the
worker starts, and handed to `uvicorn` already bound and listening.

- A port which is in use is then an ordinary error in `_start()`, on the main thread. Because the
  socket is already listening, this holds on every platform: a second application fails to bind for
  as long as the first is serving.
- `socket.create_server()` is Python's own choice of options for each platform. On POSIX it sets
  `SO_REUSEADDR`, which is what lets an application which was quit be started again at once. Tried
  on macOS on 2026-12-01, and found by a reviewer with the real server: after a listener which had a
  client connected was closed, a plain `bind()` of the same port failed with "Address already in
  use", and `socket.create_server()` bound it at once; while the first was still listening, both
  ways failed to bind, as they should. The reviewer found the same on Linux: a second listener was
  refused, and a replacement bound and served at once while the first client stayed connected. An
  assistant which stays connected while the person restarts the application is the ordinary case, so
  this matters. On Windows `socket.create_server()` does not set that option, which means something
  else there. _Not verified_ on Windows.
- The URL the application shows is made from the port read back from the socket, so `--mcp-port 0`
  works and the tests use it.
- **The run closes its socket on every path through `_stop()`, whatever state the worker is in.**
  Closing a socket twice is harmless, and `uvicorn` closes it itself when it shuts down in the
  ordinary way. It does not when it never took the socket. Tried on 2026-12-01, and found by a
  reviewer: with an application which fails its startup, the worker ended with `SystemExit`, the
  socket was still open, and the port stayed bound until the socket was closed.

**The worker.** A daemon thread, so a server which will not stop cannot keep the process alive. Its
name says what it is and which run it belongs to (a number which goes up with each run in the
process is enough), so that a log record can be traced to its run. Its target is a function of the
serving part, not `server.run` itself:

- It calls `server.run(sockets=[sock])` and **catches everything that comes out, `SystemExit`
  included** (`uvicorn` ends that way when it cannot start). Nothing is left to reach
  `threading.excepthook`, which prints a traceback to standard error.
- It records how it ended in its run, for `mcp status`, and never prints.
- If it ends after the main thread has given up on it (below), what it records is that it was
  cancelled, with the error kept as detail. That late error is the expected result of cancelling and
  is not reported as a new failure.

After starting the worker, the main thread waits a bounded time for `server.started`. If the worker
ends first or the time runs out, that is a failure to start.

**Stopping a run.** `_stop()`, whether at the end of the loop or after a failure to start, does this
to the run, skipping what does not apply:

1. records the stop request, withdraws the URL immediately, and sets `should_exit`
2. joins the worker for a bounded time outside the run's lock. After a timeout it marks a live
   worker abandoned only if the worker has yet to publish its outcome. That decision and the
   worker's publication of its outcome and detail use the same lock. A completed outcome remains
   final even if the worker is still releasing its logging hold
3. closes the listening socket, so that nothing is listening and the port can be bound again at
   once, whether the worker has ended or not
4. releases the run's hold on the logging if the worker has ended; otherwise leaves that to the
   worker (see Logging, rule 4)

A worker which was slow and not dead will resume later. Tried on 2026-12-01 with `mcp` 2.3.0 and
`uvicorn` 0.55.0, holding the server's startup past both waits: when released, the worker found the
socket closed and raised `OSError: [Errno 9] Bad file descriptor`. With the worker's target written
as above, the error was caught there, nothing reached `threading.excepthook`, nothing was written to
standard error, and the thread ended. Without it, the error reached `threading.excepthook`. In both
cases `uvicorn` also logged the traceback, as an error on `uvicorn.error`; see rule 4 under Logging.

**`mcp status` reports the current run from the current run alone:** the worker (alive or not), the
server (started or not), whether it was cancelled, and what its own worker recorded. It does not
show a flag recorded earlier, and **it never works out whether the server has failed from log
records.** The handler which keeps the libraries' records is shared by every run in the process
(Logging, rule 4), so its records are not this run's. A reviewer released a worker which had been
given up on while its replacement was serving: the shared handler received an error record from the
old worker, and the replacement answered requests before and after. If `mcp status` shows the recent
records at all, it shows them apart from the run's state, under a heading which says they come from
every MCP server this process has run, each with its time and the name of the thread which logged
it.

A run serves only while its worker is alive, Uvicorn has started, its outcome is pending and no stop
was requested. Uvicorn can keep `started` set during lifespan shutdown after closing the listener.
The same application can start a replacement on the released port while the old worker finishes. If
a worker fails after a successful start, status reports its recorded failure detail.

**What the threads share.** The reference to the latest snapshot; and the run, which is the
`uvicorn.Server` (for `should_exit` and `started`), the listening socket, the stop and abandonment
marks, the record of how the worker ended, and the hold on the logging. Tools are plain functions
which read the snapshot and nothing else. The server's threads never print and never call a `cmd2`
output method.

**Logging.** Nothing the server logs may reach the terminal through anything the serving part or the
root logger set up, and the application's own logging must work as it did and be exactly as it was
once the last server has gone. Four rules:

1. _What the serving part changes, and nothing else._ On the top-level logger of each library the
   server uses (`uvicorn` and `mcp`; the builder finds whether any other logs while a request is
   served) it adds one handler of its own, which keeps the last few records, and turns `propagate`
   off. The records it keeps belong to the process and not to a run (see `mcp status` above). So
   those records go to its handler and do not travel up to the root logger's handlers, where an
   application which logs to standard error would print them over the prompt. With these in place a
   record from those libraries also cannot fall through to Python's handler of last resort, which
   prints warnings and errors to standard error when no handler at all is found. (Seen on
   2026-12-01: with nothing set up, `uvicorn`'s "Application startup failed. Exiting." was printed
   that way.)
2. _What it must not change._ The root logger's handlers and level; any logger's level; any handler
   it did not add. Two things would break this and are avoided. Checked on 2026-12-01:
    - `uvicorn.Config(..., access_log=False)` empties the handlers of `uvicorn.access` and turns its
      `propagate` off, and `log_level=` sets the level of three `uvicorn` loggers. With only
      `log_config=None`, constructing the `Config` changes nothing.
    - `MCPServer()` calls `logging.basicConfig()`. When the root logger has no handler, that
      attaches a handler which writes to standard error and sets the root logger's level to `INFO`.
      Constructed while a temporary handler is held on the root logger, which is then removed, it
      changes nothing. The serving part does that, or something with the same result.
3. _A handler which the application attached itself to one of those libraries' loggers is left
   alone, and keeps receiving their records._ Attaching a handler to
   `mcp.server.streamable_http_manager` or to `uvicorn.access` is the application asking for those
   records there, and turning `propagate` off higher up does not, and should not, stop it. The
   serving part never removes, empties or silences such a handler. **If such a handler writes to the
   terminal, the server's records appear on the terminal;** that is the application's doing and the
   one way they can. The page says so.
4. _The changes are owned in common, and put back when the last run has let go._ The loggers belong
   to the process, and two runs can be alive at once: a worker which was given up on can outlive its
   command loop, and another application, or the same one again, can start before it ends. If each
   run saved and restored the settings for itself, the first to finish would put propagation back on
   under the one still running, and the second would "restore" the first one's changes and leave
   propagation off for good. A reviewer showed both. So:
    - One object for the whole module holds the changes of rule 1, with a count of the runs holding
      it and a lock. The first run to take a hold saves what it found and makes the changes; the
      last to let go puts back what was saved: it removes the handler which was added and restores
      each `propagate`.
    - A run takes its hold in `_start()`, before anything of the server can log, and lets go exactly
      once, **when its worker has ended and not before.** `_stop()` lets go when its join succeeded,
      or when no worker was ever started. If `_stop()` gave up on a worker which was still alive,
      the worker lets go as its last act, because a worker which resumes after being given up on
      still logs: the traceback above would otherwise go to the application's handlers, or with none
      to standard error.
    - The builder makes the letting go free of races between the two threads.

**Address.** `127.0.0.1` always. The port is `8765` unless `--mcp-port` says otherwise; a fixed
default lets a client's configuration be written once. `--no-mcp` runs the application with no
server. These are parsed in `main()` with `argparse`, and the app is constructed with
`allow_cli_args=False`, as in `textual_tty_embed.py`.

### 6.6 The demonstration application

A "fleet console": pretend servers, services and deployments, all held in memory. No command does
anything outside the process; each prints what it would have done. It exists to give the describing
code every kind of thing to describe:

| Needed                                                                | For instance                                                                                         |
| --------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------- |
| More than one help category                                           | Servers, Deployments, Plugins, MCP                                                                   |
| A command with subcommands, and one nested two deep                   | `server list`, `server add`, `server tag add`                                                        |
| Positionals, flags, `choices`, a default, a required option, a `type` | `deploy SERVICE --version V [--env {dev,staging,prod}] [--dry-run]`, `logs SERVICE [-n LINES]`       |
| An `nargs` range, `+` or `*`                                          | `restart NAME [NAME ...]`, up to three                                                               |
| Mutually exclusive options                                            | `logs --follow` against `--since`                                                                    |
| An argument with a choices provider                                   | A server name completed from the pretend fleet                                                       |
| A `@with_annotated` command                                           | `scale SERVICE REPLICAS`                                                                             |
| A `@with_argument_list` command and a plain `do_*` command            | `note`, `status`                                                                                     |
| A `CommandSet` registered and unregistered while running              | `plugin load backups` and `plugin unload backups`                                                    |
| A command which is disabled and enabled while running                 | `maintenance on` disables the Deployments category                                                   |
| The server's own command                                              | `mcp status`: the URL or why there is no server, and the latest snapshot's generation, time and size |

The names and the story are the builder's; the left-hand column is the requirement. The intro
printed at startup gives the server's URL and says in a few words that it describes commands and
never runs them. The demonstration should stay small: it is there to be read.

### 6.7 The dependency

- A new dependency group in `pyproject.toml`, `examples = ["mcp>=2"]`, which is **not** one of
  `default-groups`. No upper bound, as for the other development dependencies. `uv.lock` is updated.
- In a checkout: `uv run --group examples examples/mcp_server.py`. This is the one way Stage 2
  documents, and it is the one which is tried.
- `mcp` is not added to `dependencies`, to the `test` group or to the `dev` group.
- **The cmd2 version.** The example needs cmd2 4.5.0, the release which will carry Stage 1 (the
  latest today is 4.4.4). The page and the example's docstring name 4.5.0 as the minimum. Stage 2
  may merge before 4.5.0 is released: the site's "latest" documents `main`, as it does for every
  unreleased feature.
- **Without a checkout: not documented until 4.5.0 is released.** Two things make
  `pip install cmd2 "mcp>=2"` wrong as an instruction. It leaves an installed cmd2 4.4.x in place,
  on which the example fails. And the wheel holds only the `cmd2` package (`pyproject.toml`), so a
  reader who installs it has no example script. When 4.5.0 is out, the page gains the standalone
  way: `pip install "cmd2>=4.5.0" "mcp>=2"`, and a link to the script at the 4.5.0 tag to download.
  That is a small follow-up change at the release, tried then against the released package, and not
  part of Stage 2.

This departs from the precedent (`textual-tty` is in `dev`). The reason is the size of what `mcp`
brings in: about fifteen packages, `cryptography` and `pydantic` among them, which every contributor
would otherwise install by default on every platform and Python, the free-threaded build included,
where a missing wheel would break `uv sync` for people who never run this example. The maintainer
confirmed this on 2026-12-01.

### 6.8 The documentation page

`docs/examples/mcp_server.md`, entered in `mkdocs.yml` under Examples after "Embedding in Textual",
and in `docs/examples/index.md`. Written to `docs/doc_conventions.md`, at most 100 characters a
line. Sections, in this order:

1. **What it is.** Two paragraphs: what MCP is in one sentence with a link, what the example's
   server tells an assistant, and that it never runs a command.
2. **Running it.** How to start it from a checkout, the cmd2 version it needs, the switches, and
   what the intro line means. The way without a checkout is added when 4.5.0 is released (section
   6.7).
3. **Connecting an assistant.** One subsection per client which was tried by hand for this work,
   each with the exact command or configuration and how to check that it is connected. Every address
   is written with `127.0.0.1`, and the page says not to use `localhost`: the server listens on the
   IPv4 address only, and `localhost` can resolve to the IPv6 one first. Claude Code and the MCP
   Inspector are required. Claude Desktop through a bridge is included only if it was made to work;
   otherwise the page says in a sentence that Desktop cannot reach a `localhost` server directly.
4. **Trying it.** Four or five objectives in English with the command line each should lead to,
   covering a subcommand, a required option, and a command which appears after
   `plugin load backups`.
5. **How it works.** The snapshot built on the main thread, the three moments it is rebuilt at and
   that it is never rebuilt while a command is in progress, why (cmd2's command tables are not safe
   to read from another thread, and a state part of the way through a command may be about to be
   undone), the three tools, and what is in a command's description. A short excerpt of the
   describing code, with a link to the file.
6. **Using it in your own application.** The few lines which add the mixin to a `Cmd` subclass, and
   what to change: the name, the port, which commands to leave out. Also what the mixin asks of the
   application: it comes before `cmd2.Cmd` in the bases; an application which overrides `cmdloop()`,
   `pre_prompt()` or `onecmd_plus_hooks()` calls `super()` there; **an override of `pre_prompt()`
   which changes which commands exist or are visible does so first and calls `super().pre_prompt()`
   last,** with a short example of the right order, and an override of `onecmd_plus_hooks()` leaves
   the commands alone after `super()` returns; and logging is set up before the loop starts.
7. **Limits and safety.** Section 8 of this document, in the reader's terms.

`examples/README.md` gets an entry like the Textual one. The docstring at the top of the example is
a short version of sections 1 to 4 of the page and links to it. It includes how to connect a client
and at least one objective in English with the command line it should lead to, since the issue asks
that a reader of the example itself be able to try one.

## 7. Tests and evidence

**Stage 1.** The tests in 6.1. `make check`, `make test`, `make docs-test`.

**Stage 2, in CI** (`tests/test_example_mcp_server.py`; no MCP SDK needed). The example is loaded
from its path, since `examples/` is not a package. **It is loaded once for the whole test session,**
not once a test: the object which owns the logging changes (6.5, rule 4) is one for the module, and
two copies of the module would be two owners. Against small applications defined in the test module,
not the demonstration.

_The description:_

- each field of the argument table in 6.3, for each `nargs` form including `argparse.REMAINDER`, a
  range, a flag, a required option, a default JSON cannot hold, `choices`, a choices provider (and
  that it was not called), a suppressed argument, each of the four repeatable actions, and mutually
  exclusive options both in a group which requires one and in a group which does not
- subcommands three deep, by path, a subcommand with an alias, and subcommands which are required
  and which are not
- **the built-in commands of a bare `cmd2.Cmd`**, so that the description is exercised against what
  every application has: `shell` and `help` take the rest of the line, `alias` requires a
  subcommand, `history` has its mutually exclusive options, and every visible built-in is described
  without an error
- a plain `do_*` command and a `@with_argument_list` command
- a `@with_annotated` command
- hidden and disabled commands are absent; enabling brings one back
- a Rich renderable as a description and as an argument's help comes out as plain text, and no
  snapshot contains an escape character when the application's output claims to be a terminal
- a command whose parser factory raises is listed with an error and the others are described; a
  failure of the whole build leaves the previous snapshot in place and does not escape the rebuild,
  and on the first build publishes an empty snapshot which carries the error
- shortcuts, aliases and macros, including one created by a command
- importing the example does not import `mcp`

_When it is rebuilt_ (with the server off, which must make no difference):

- the snapshot changes after a command registers a `CommandSet` and again after one unregisters it,
  with the command run through `onecmd_plus_hooks()`, and `generation` rises
- a script holding a comment, a command, a blank line and a command, run with `run_script`,
  publishes exactly one snapshot, after both commands have finished, and the depth is zero
  afterwards
- a blank line and a syntax error at the top level each publish once and leave the depth at zero
- **an application's own finalization hook which raises once, registered before the mixin is set up
  and, in a second case, after:** the depth is zero afterwards, and the next command which succeeds
  publishes. This is the case which froze the first design
- a command which raises out of `onecmd_plus_hooks()` (through `PassThroughException`) still leaves
  the depth at zero and publishes
- **an application whose `preloop()` method disables a command,** run through `cmdloop()` with its
  prompt session on a prompt-toolkit pipe input, as
  `tests/test_cmd2.py::test_pre_prompt_running_loop` sets one up (that test is skipped on Windows,
  and so is this one): the description published before the first prompt does not list the command
- **an application which overrides `pre_prompt()` and disables a command there before calling
  `super()`,** in the same kind of session: the description at the first prompt does not list the
  command; and one which enables it again in a later call, the same way, is listed again at that
  prompt. A second pair of tests calls `pre_prompt()` directly and covers the rule on every platform
- the wrong order, pinned so that the page's statement stays true: an override which calls
  `super().pre_prompt()` first and then disables a command leaves the command in the description
  until the next rebuild
- **nothing is published at a continuation prompt.** An outer command enables a command, runs a
  multiline command which needs a second line, and disables the command again before it returns, in
  a prompt session on a pipe input. No snapshot is published between the start of the outer command
  and its end; the one published at its end does not list the command; and the top-level prompts
  before and after it publish as usual. A second test covers the rule on every platform by calling
  `pre_prompt()` directly while a command is in progress
- a multiline command typed at the top level, with two continuation lines: one snapshot at the
  top-level prompt before it, none at its continuation prompts, one when it ends
- the application whose `preloop()` disables a command, with input which is not a terminal: the
  first command's end publishes a description without the command
- an exception which escapes `cmdloop()` still runs the cleanup, exactly once; calling the cleanup
  again does nothing; and the cleanup after a start which never happened does nothing

**Stage 2, where the SDK is installed** (the same module; skipped with `pytest.importorskip`
otherwise).

_Serving:_

- the server starts on a port chosen by the system, and `mcp.Client(url)` lists three tools, each
  read-only
- `list_commands` and `describe_command` return what the snapshot holds, as structured content
- `describe_command` for an unknown name is a tool error which names what exists
- after a command registers a `CommandSet`, the next call shows it
- **the continuation-prompt case above, seen by a real client:** while the outer command waits at
  the continuation prompt, `list_commands` still returns the generation from before the outer
  command, without the command it enabled; after the outer command ends it returns a later
  generation, still without it
- a request whose `Origin` is not `localhost` is refused
- stopping joins the worker within its timeout, the port can be bound again, and nothing was written
  to standard output or standard error by the server during the test
- `cmdloop()` run twice on the same application serves both times
- a command which calls the application's own `cmdloop()`: the inner loop starts no second server,
  and when it returns the first is still serving

_The port:_

- while one application is serving, a second on the same port fails to bind, warns, and runs without
  a server
- **a replacement binds at once:** a server is stopped while a client still has a connection to it
  open, and a second server on the same port starts immediately after. Where the test runs on a
  platform where this has not been verified (Windows), a failure there is a finding about that
  platform to report, not a test to skip quietly

_Failing to start:_

- **a server which fails at once, before it takes the socket** (an application whose startup fails):
  the application warns once; the worker has ended; the port can be bound again; `mcp status` says
  there is no server and why
- **a server made to start too slowly,** held past both of the main thread's waits: the application
  warns once; nothing is listening and the port can be bound again at once; `mcp status` says there
  is no server. **Then the held worker is released:** it ends; nothing reached
  `threading.excepthook`; nothing was written to standard error; the port is still free;
  `mcp status` still says there is no server and now shows that the worker was cancelled; and the
  logging of the process is as it was before the start (below), and was not put back before the
  worker ended

_Logging,_ each in three starting states of the process's logging, and each comparing the handlers,
level and `propagate` of the root logger, `uvicorn`, `uvicorn.error`, `uvicorn.access`,
`uvicorn.asgi`, `mcp` and `mcp.server.streamable_http_manager` before the start with the same after
a stop, after a server which failed at once, and after a server which started too slowly:

- **a handler on the root logger writing to standard error at `INFO`:** a request is served and
  nothing from the server's libraries reaches that handler; a message the application logs itself
  still does
- **a root logger with no handler:** after the start it still has none and its level is unchanged; a
  request served, and each kind of failed start, write nothing to standard error, so nothing fell
  through to Python's handler of last resort
- **a handler the application attached directly** to `mcp.server.streamable_http_manager` and
  another to `uvicorn.access`: both are still attached while the server runs and after it stops,
  neither list of handlers was emptied, and the first still receives the records logged there

_Two runs alive at once_ (the case rule 4 of the logging exists for):

- a first server is made to start too slowly and is given up on, with its worker still held; a
  second application then starts and serves in the same interpreter. **While both are alive,** the
  first worker is released and ends: nothing from the second server's libraries reaches a handler on
  the root logger, before or after that. **When both have ended,** the loggers are as they were
  before the first start, with `propagate` back on where it was
- the same with the two the other way round: the second run ends first
- **`mcp status` of the second run while this happens:** the released first worker logs an error,
  which the shared handler receives. `mcp status` goes on reporting the second run as serving, and
  the second server answers a request before the error and after it. If the command shows recent
  records, the error appears under the heading which says the records are the whole process's, with
  the first worker's thread name, and nowhere in the second run's own state

One CI job should install the `examples` group so that these run somewhere on every pull request;
which job is the builder's proposal and the maintainer's decision at review.

**By hand, recorded in the pull request.** With the example running in a real terminal: Claude Code
connected with the documented command and asked the objectives of the page's "Trying it" section,
with its answers; the Inspector's `tools/list`; the prompt and a running command undisturbed while
requests arrive; `quit` and `Ctrl-D` at the prompt both ending the process promptly with the port
released (`Ctrl-C` at a cmd2 prompt does not exit). Which platforms this was done on is stated; a
platform which was not tried is said to be untried, not assumed.

## 8. Limits the page must state

- **How fresh it is: the description is as of the last top-level prompt or the end of the last
  outermost command, whichever came later.** Nothing is published while a command is in progress, so
  a change made part of the way through a long command or a script, or at the continuation prompt of
  a multiline command, shows when the outermost command ends. A change made by another thread shows
  at the next of those two moments. A command run by calling `onecmd()` directly, and not through
  `onecmd_plus_hooks()`, does not refresh it.
- An application which calls its own `cmdloop()` from inside one of its commands is inside a command
  for as long as the inner loop runs: the description is not refreshed until the outer command
  returns, and the inner loop neither starts nor stops the server.
- An application's own `pre_prompt()` which changes its commands after calling `super()` has changed
  them too late for that prompt; the description catches up when the next command ends.
- While the server runs, the records its libraries log (`uvicorn`, `mcp`) do not reach the handlers
  on the root logger. An application which wants them attaches a handler to those loggers itself.
  **Such a handler keeps working, and if it writes to the terminal the server's records appear on
  the terminal,** over the prompt or a running command. Send it to a file.
- Dynamic choices (a `choices_provider` or a `completer`) are flagged, not listed.
- A command with no parser has only its docstring.
- Rebuilding costs time in proportion to the number of parsers, and in a terminal session it happens
  twice for each command: when the command ends and before the next prompt. It was about 0.6 ms a
  parser where measured, so about 20 ms a command for a bare `cmd2.Cmd`; an application with
  hundreds of parsers may want to rebuild less often.
- The server has no authentication. It listens on `127.0.0.1` only, so it is reachable from this
  machine and not from the network, but any program or user on the machine can read what it serves.
  That includes the values of aliases and macros, which sometimes hold things a person would not
  want read.
- It describes; it does not run. A server which ran commands would need the person's confirmation
  and a list of allowed commands, and is a different design.

## 9. Decisions and their reasons

The maintainer approved this design on 2026-12-01. It was then reviewed four times, and both stages
were found ready for implementation planning. What the reviews changed is in the sections above, and
each case they found is a regression test in section 7. This section is the decisions as they stand,
each with its reason and where it is set out.

**Scope and shape** (the maintainer's)

| Decision                                                                                                                                            | Reason                                                                                                                                | Where  |
| --------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| The server runs beside the live prompt, over HTTP on `127.0.0.1`, from a background thread                                                          | The description has to follow the session as it is, which a server run in place of the prompt cannot                                  | 4.1    |
| The description is a snapshot built on the main thread                                                                                              | cmd2's command tables are not safe to read from another thread                                                                        | 4.2    |
| Changes to cmd2 are a separate stage before the example, and go in 4.5.0, after a 4.4.5 with the bug fixes in flight                                | A new public method is a MINOR release, and releases are tagged from `main`                                                           | 5, 6.1 |
| Read-only. Hidden and disabled commands are left out, built-in commands are described, and no command in the application takes an English objective | Running commands needs confirmation and an allow list, and is a different design; the MCP client already turns English into a command | 2      |
| The describing code stays in the example                                                                                                            | The example is the trial which decides whether a native feature is worth building                                                     | 1      |
| The `mcp` dependency goes in a new `examples` dependency group which is not installed by default                                                    | It brings in about fifteen packages which every contributor would otherwise install                                                   | 6.7    |
| The example comes with a page in the documentation site                                                                                             |                                                                                                                                       | 6.8    |
| Specifications and plans are kept outside the cmd2 repository                                                                                       |                                                                                                                                       |        |

**What is served**

| Decision                                                                                                                                                     | Reason                                                                                 | Where |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------- | ----- |
| Three tools and no resources                                                                                                                                 | Every client supports tools, and a model decides to call them by itself                | 6.4   |
| `describe_command` answers one level at a time, by path                                                                                                      | Every depth is reachable, an answer stays small, and no output schema refers to itself | 6.4   |
| An argument's description says whether it takes the rest of the line, whether it may be repeated, and whether a subcommand or an exclusive group is required | A count of values cannot say these, and the built-in commands need them                | 6.3   |
| Dynamic choices are flagged and the provider is not called                                                                                                   | The provider is the application's code, and may be slow or have effects                | 6.3   |
| A command which cannot be described is listed with an error, and the rest are described                                                                      | cmd2 itself only finds a broken parser when the command is used                        | 6.3   |
| No snapshot contains an escape character                                                                                                                     | The reader is a program                                                                | 6.3   |

**When the description is rebuilt**

| Decision                                                                                                                  | Reason                                                                                                                                                                                            | Where    |
| ------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------- |
| The serving part is a mixin which overrides `cmdloop()`, `pre_prompt()` and `onecmd_plus_hooks()`, and registers no hooks | cmd2 does not call its postparsing and finalization hooks in pairs, and a hook which raises stops the ones after it, so a count kept with hooks can be left wrong for good                        | 6.2, 6.3 |
| Nothing is published while a command is in progress, checked in the one routine which rebuilds                            | A state part of the way through a command may be about to be undone. This covers the continuation prompts of a multiline command                                                                  | 6.3      |
| Rebuilt when the loop starts, before each top-level prompt, and when the outermost command ends                           | The first so there is always something to serve; the second for what startup and the application's own `pre_prompt()` change; the third because there are no prompts when input is not a terminal | 6.3      |
| An application's own override changes its commands before it calls `super()`                                              | The mixin rebuilds inside its own method                                                                                                                                                          | 6.3, 6.8 |

**The server**

| Decision                                                                                                       | Reason                                                                                                                                                                   | Where |
| -------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----- |
| Starting and stopping are a `try` and `finally` round `cmdloop()`, and only the outermost call does either     | cmd2 skips its postloop hooks when an exception escapes the loop; and an inner loop would otherwise start a second server and stop the first                             | 6.5   |
| One run of the server is one object, and a worker touches only its own                                         | A worker can outlive its command loop                                                                                                                                    | 6.5   |
| The socket is made on the main thread with `socket.create_server()` and closed on every path through `_stop()` | A port in use is then an ordinary error on the main thread; a restart with a client still connected can bind; and `uvicorn` leaves the socket open when it never took it | 6.5   |
| The worker's own function catches everything the server raises                                                 | An exception which leaves a thread is printed to standard error                                                                                                          | 6.5   |
| A server which cannot start is a warning, and the application carries on                                       | The application is the person's work; the server is an extra                                                                                                             | 6.5   |
| Port `8765` by default, `--mcp-port` and `--no-mcp`; the address is always `127.0.0.1`                         | A fixed port lets a client's configuration be written once; there is no authentication, so no other address                                                              | 6.5   |
| `mcp status` reports the current run from its own state, never from log records                                | The handler which keeps the records is shared by every run in the process                                                                                                | 6.5   |

**Logging**

| Decision                                                                                                                  | Reason                                                                                                                                                | Where              |
| ------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------ |
| The serving part adds one handler and turns `propagate` off on the libraries' top-level loggers, and changes nothing else | The records must not reach the terminal through the root logger or Python's handler of last resort, and the application's logging must work as it did | 6.5, rules 1 and 2 |
| A handler the application attached to those loggers is left alone and keeps receiving                                     | Attaching it there is the application asking for those records                                                                                        | 6.5, rule 3        |
| The changes are owned in common and put back when the last run lets go, and a run lets go only when its worker has ended  | Two runs can be alive at once, and a worker which was given up on still logs when it resumes                                                          | 6.5, rule 4        |

**Tests and documentation**

| Decision                                                                                                                                               | Reason                                                                         | Where    |
| ------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------ | -------- |
| The example has tests in `tests/`, the first example to. The ones which need the SDK are skipped where it is not installed, and one CI job installs it | The design is mostly about lifetimes and ordering, which only tests keep right | 7        |
| The tests load the example once for the session                                                                                                        | The owner of the logging changes is one for the module                         | 7        |
| The page documents only clients and command lines which were tried, and only the way from a checkout until 4.5.0 is released                           | `pip install cmd2` can leave 4.4.x in place and gives no script                | 6.7, 6.8 |
| Stage 2 may merge before 4.5.0 is released                                                                                                             | The site's "latest" documents `main`                                           | 6.7      |
| One file in three parts, with a pretend fleet console as the demonstration                                                                             | The describing part can be copied by itself                                    | 6.2, 6.6 |

**Not yet verified, to be carried into the implementation plan as open test work**

- **Linux:** the whole of it. Only two behaviors of the socket were verified there: a second
  listener is refused, and a replacement binds and serves at once while a client stays connected.
- **Windows:** everything. In particular the socket, since `socket.create_server()` does not set
  `SO_REUSEADDR` there; a restart with a client still connected; and the rules about prompts, since
  the tests which use a prompt session on a pipe input are skipped on Windows and only the tests
  which call `pre_prompt()` directly run there.
- **Clients:** Claude Code with a plain `http://127.0.0.1` address, and Claude Desktop through a
  bridge.
- **The mixin with a real server, as one piece, by the author.** A reviewer ran a probe of it on
  macOS; the author ran the rebuild rules and the server arrangement separately (section 3).

## 10. Left to the builder

- Names of functions, classes and fields, and whether the snapshot is dataclasses or `TypedDict`s,
  provided the tools' answers have an output schema.
- The width help text is wrapped at.
- How the worker and the main thread avoid a race over letting go of the logging (6.5).
- Whether anything more than `socket.create_server()` is wanted for the socket on Windows, once it
  has been tried there (6.5).
- The demonstration's commands beyond the requirements of 6.6.
- The timeouts for starting and stopping the server.
- The wording of the server's instructions and of every message.
- Which CI job installs the `examples` group.

## 11. Acceptance, against the issue

| The issue asks                                                                                            | Where                |
| --------------------------------------------------------------------------------------------------------- | -------------------- |
| A new example under `examples/` which runs with `uv run`, its dependency documented                       | 6.2, 6.7, 6.8        |
| A client can list all visible commands and get the full argument description of any command or subcommand | 6.3, 6.4, tests in 7 |
| The description changes when a `CommandSet` is registered or unregistered at runtime                      | 6.3, tests in 7      |
| Listed in `examples/README.md`                                                                            | 6.8                  |
| Commands with no parser are listed with their docstring                                                   | 6.3                  |
| Aliases, macros and shortcuts                                                                             | 6.3, 6.4             |
| Instructions for connecting a client and trying objectives                                                | 6.8                  |

The issue also asks for a page in the documentation, by the maintainer's later request (6.8).

## 12. Sources

- MCP Python SDK 2.3.0: <https://github.com/modelcontextprotocol/python-sdk/tree/v2.3.0>
  (`src/mcp/server/mcpserver/server.py`, `src/mcp/server/lowlevel/server.py`,
  `src/mcp/server/transport_security.py`, `src/mcp/client/client.py`, and `docs/`), and its
  documentation at <https://py.sdk.modelcontextprotocol.io/v2/>, the migration guide at
  <https://py.sdk.modelcontextprotocol.io/v2/migration/>.
- The MCP specification on the Streamable HTTP transport and its security requirements:
  <https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http>.
- `uvicorn`'s server: <https://github.com/encode/uvicorn/blob/master/uvicorn/server.py>.
- Claude Code and MCP: <https://code.claude.com/docs/en/mcp>.
- MCP Inspector: <https://github.com/modelcontextprotocol/inspector>.
- Custom connectors in Claude Desktop:
  <https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp>.
- `mcp-remote`: <https://github.com/geelen/mcp-remote>.
