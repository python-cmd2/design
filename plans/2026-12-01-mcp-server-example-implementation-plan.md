# MCP Server Example Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development
> (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add `examples/mcp_server.py` to cmd2: an application which serves a description of its own
commands and arguments over MCP while its prompt is live, with tests and a documentation page, after
one small change to cmd2 which makes a command's help category public.

**Architecture:** The example is one file in three parts. Pure functions turn a `cmd2.Cmd` into a
snapshot of frozen dataclasses. A mixin rebuilds that snapshot on the main thread (when the loop
starts, before each top-level prompt, when the outermost command ends) and runs an HTTP server on
`127.0.0.1` in a worker thread whose tools only read the latest snapshot. A small "fleet console"
demonstrates it.

**Tech Stack:** Python 3.11+, cmd2 (`main`), MCP Python SDK 2.x (`mcp>=2`, which brings `uvicorn`,
`starlette` and `pydantic`), pytest, uv, Zensical for the documentation.

**Spec:**
[An example cmd2 application with a built-in MCP server: design](../specs/2026-12-01-mcp-server-example-design.md).
Section numbers below (6.3, 6.5 and so on) are that document's. Read it before starting: this plan
gives the names, the order and the tests, and the spec gives the reasons.

**Execution:** the maintainer chose subagent-driven execution. The plan was begun on 2026-12-01.
What was done with it, and where the work departed from it, is recorded in its last section, "How
the plan was carried out".

## Global Constraints

- **No dependency for cmd2.** `mcp` is not added to `dependencies`, to the `test` group or to the
  `dev` group. It goes in a new dependency group, `examples = ["mcp>=2"]`, with no upper bound,
  which is not one of `default-groups`. `import cmd2` imports nothing from the MCP SDK.
- **Python 3.11 is the floor.** Everything runs on 3.11 through 3.15 and free-threaded 3.15.
- **The address is `127.0.0.1` always.** The port is `8765` unless `--mcp-port` says otherwise;
  `--no-mcp` runs with no server. The path is `/mcp`. Documents write `127.0.0.1`, never
  `localhost`.
- **Read-only.** Three tools, `list_commands`, `describe_command` and
  `list_shortcuts_aliases_macros`, each with `read_only_hint=True` and `open_world_hint=False`, each
  answer carrying `generation` and `built_at`. No resources, no prompts.
- **cmd2 is touched on the main thread only.** The server's threads read the latest snapshot and the
  run they belong to, and nothing else. They never print and never call a cmd2 output method.
- **Nothing is published while a command is in progress.** One check, in the one routine which
  rebuilds.
- **No snapshot contains an escape character.**
- **Logging.** `uvicorn.Config` is given `log_config=None` and neither `log_level` nor
  `access_log=False`. The serving part adds one handler and turns `propagate` off on the loggers
  `uvicorn` and `mcp`, changes nothing else, and puts both back when the last run has let go.
- **Public cmd2 names only**, where one exists. `parser._actions` is the one exception, with a
  comment which says why (`argparse` has no public way to list a parser's arguments).
- **The example needs cmd2 4.5.0.** Its docstring and the page name that version.
- **The page documents only what was run.** A client or a command line which nobody ran is not on
  it. A platform which was not tried is said to be untried.
- **The cmd2 repository's rules:** uv only, never `pip install`; `make check`, `make test` and
  `make docs-test` pass before every commit; Python lines at most 127 characters, Markdown at most
  100; a command writes with `poutput()`, `pwarning()` or `perror()`, never `print()`; user-visible
  changes go in `CHANGELOG.md`; no "Co-Authored-By" line, AI attribution or session link in any
  commit, pull request or other Git metadata.
- **Commits are made on the stage's branch, never on `main`.** Pushing and opening a pull request
  wait for the maintainer to ask.

## Review Focus

The inputs and conditions the spec implies and its own list of tests (section 7) does not exercise.
Each has a test in the task named.

1. **`describe_command` is given what a model actually sends:** extra spaces, a path through a
   subcommand's alias (`server ls`), an empty string, a disabled command. Expected: spaces are
   normalized, an alias path reaches the same description, and the other two are tool errors which
   name what exists. (Task 4)
2. **`--mcp-port` is given a number which is not a port** (70000, or -1). Python raises
   `OverflowError` there and not `OSError`. Expected: one warning which names the port, and the
   application runs without a server, as for a port in use. (Task 7)
3. **Text which the person typed carries escape sequences:** the value of an alias or a macro, or a
   `choices` list or a default set by the application. Expected: the "no escape character" rule
   holds for these too. (Task 4)
4. **A client reads while the main thread rebuilds,** many times, on a free-threaded build as well.
   Expected: every answer is whole, with the content of the generation it states. (Task 5)
5. **An argument carries metadata of an awkward shape:** a tuple `metavar`, `choices` which are not
   strings, a `type` with no `__name__` (a `functools.partial`), a command with no docstring and no
   parser description. Expected: each is described, as strings, with no exception. (Tasks 2 and 4)

## Stages, branches and pull requests

| Stage | Tasks   | Branch                    | Base                                                        | Pull request                                                                                        |
| ----- | ------- | ------------------------- | ----------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| 1     | 1       | `public-command-category` | `main`                                                      | One, into `main`. No mention of MCP beyond a link to the issue. Merged only after 4.4.5 is released |
| 2     | 2 to 11 | `mcp-server-example`      | `main` once Stage 1 is merged; until then, Stage 1's branch | One, into `main`, after Stage 1 is merged                                                           |

Stage 2 must not start from a branch which lacks Stage 1. `main` is at `c76a5014` as this is
written, and `CHANGELOG.md` has `## 4.4.5 (TBD)` at its top: 4.4.5 is not released.

Notes on each stage as it is carried out go in `plans/2026-12-01-mcp-server-example-stage-notes/` in
this repository, one file a stage, named for the day it was begun.

## File structure

| File (in the cmd2 repository)                                                | Stage | Responsibility                                                         |
| ---------------------------------------------------------------------------- | ----- | ---------------------------------------------------------------------- |
| `cmd2/cmd2.py`                                                               | 1     | `Cmd.get_command_category()` and its four callers                      |
| `tests/test_categories.py`                                                   | 1     | Tests of the method                                                    |
| `docs/features/help.md`, `CHANGELOG.md`                                      | 1     | How to ask for a command's category; the 4.5.0 entry                   |
| `examples/mcp_server.py`                                                     | 2     | The example: describing, serving, the demonstration, in that order     |
| `tests/test_example_mcp_server.py`                                           | 2     | Its tests. The first example to have any                               |
| `pyproject.toml`, `uv.lock`                                                  | 2     | The `examples` dependency group                                        |
| `.github/workflows/tests.yml`                                                | 2     | A job which installs the `examples` group and runs the example's tests |
| `docs/examples/mcp_server.md`                                                | 2     | The documentation page                                                 |
| `mkdocs.yml`, `docs/examples/index.md`, `examples/README.md`, `CHANGELOG.md` | 2     | Entries for the page and the example                                   |

`examples/mcp_server.py` is one file because the spec asks for one (6.2): a reader copies the first
part, or the first two, out of it. It will be long. Its three parts are separated by a comment
banner, and nothing in a part refers to a part below it.

## Decisions made here which the spec left to the builder

- **The snapshot is frozen dataclasses holding tuples,** not `TypedDict`s. pydantic, which the SDK
  uses to make a tool's output schema, refuses `typing.TypedDict` before Python 3.12, and the
  describing part may not import `typing_extensions`. Probed on 2026-12-01 with Python 3.11.18 and
  `mcp` 2.3.0: a tool which returns a frozen dataclass with tuple fields and nested dataclasses gets
  an output schema, and its structured content equals `dataclasses.asdict()` of the answer with
  tuples as lists.
- **A tool reports "no such command" by raising the SDK's `ToolError`**
  (`mcp.server.mcpserver.exceptions`). Same probe: the client gets `is_error` true and the text
  `Error executing tool describe_command: <message>`. Any other exception loses its message (the
  client sees only `Error executing tool describe_command`) and is logged with a traceback.
- **Help text is wrapped at 100 columns** (`HELP_WIDTH`), whatever the terminal's size.
- **Names in the mixin start with `mcp_` or `_mcp_`,** because a mixin shares one namespace with
  `cmd2.Cmd` and with the application. The spec's `_start()`, `_stop()`, `_rebuild()`, `_depth` and
  `_in_cmdloop` are `mcp_start()`, `mcp_stop()`, `_mcp_rebuild()`, `_mcp_depth` and
  `_mcp_in_cmdloop` here. Starting and stopping are public because an application which does not use
  `cmdloop()` calls them itself (6.5).
- **Timeouts:** 5 seconds to start serving, 3 seconds to join the worker, 2 seconds for `uvicorn`'s
  graceful shutdown. Each is a class attribute, so a test can shorten it.
- **Stopping and abandonment.** A stop request immediately withdraws the URL. If the join times out,
  the run's lock decides whether the worker has already recorded its outcome or must record
  cancellation when it finishes. Each new start owns a separate run.
- **Ctrl-C during startup.** The first rebuild precedes cmd2's signal handler. An early
  `KeyboardInterrupt` propagates after any acquired resources have been accounted for. Task 7 defers
  delivery across the short steps that transfer ownership, including thread launch.
- **Letting go of the logging without a race:** a run's release is one method which a lock and a
  flag make happen once. The worker always calls it as its last act. `mcp_stop()` calls it only when
  the worker has ended or was never started.
- **The CI job** is proposed in Task 10. Which job installs the group is the maintainer's decision
  at review (spec, section 7).
- **The status line does not say which command the description followed.** The spec's illustration
  (section 1) shows `Description 3, built 14:02:11 after "plugin load backups"`. In a terminal the
  description is rebuilt again before the next prompt, so by the time `mcp status` runs it no longer
  follows that command. The line here is
  `Description <generation>, built <time>: <n> commands in <m> categories`.

## One addition to the spec's design, for the maintainer to accept or strike

The spec's page (6.8, section 6) tells a reader what to change in their own application: "the name,
the port, which commands to leave out". The name and the port are arguments of the mixin. The spec
designs no way to leave a command out, other than hiding it from `help` as well. This plan adds the
smallest one: `build_snapshot()` takes `leave_out`, a collection of command names, and the mixin
takes `mcp_leave_out` and passes it on. A command named there is treated as a hidden one is: not
listed, and not described when asked for. If this is struck, the page's sentence goes with it, and
so do the parameter, the keyword and their two tests (Tasks 4 and 5).

## Found while writing this plan

Run against cmd2 at `c76a5014` on 2026-12-01, on macOS with Python 3.15.2.

- **An argument's `help` cannot be a Rich renderable.** The spec says it may be (section 3, and a
  test in section 7). cmd2's documentation says otherwise (`docs/features/argument_processing.md`:
  "the `help` field is simply a string"), and `format_help()` raises
  `AttributeError: 'Text' object has no attribute 'strip'` for a parser which has one. A parser's
  `description` and `epilog` may be renderables, and a `Group` as a description was formatted. So
  the tests here give a Rich renderable as a description only, and give an argument's help as a
  string which carries style sequences.
- **The width of help text follows `os.get_terminal_size()`, and the `COLUMNS` environment variable
  overrides it.** With a terminal of 40 columns the longest line of help was 38 characters, with one
  of 200 it was 197, and with `COLUMNS=100` over the 40-column terminal it was 98. Setting `COLUMNS`
  for the length of a build is therefore enough to fix the width (Task 3).
- **The typing rules are on the statement parser:** `app.statement_parser.terminators` and
  `app.statement_parser.multiline_commands`. `Cmd` has `allow_redirection` and has neither of the
  other two as attributes.
- **Behaviors the tests of Task 5 depend on, each seen:** a command which raises
  `PassThroughException(wrapped_ex=RuntimeError(...))` makes `onecmd_plus_hooks()` raise the
  `RuntimeError`; a finalization hook which raises is reported and `onecmd_plus_hooks()` returns
  normally; an unclosed quote and a blank line each return `False` without raising; a script with a
  comment and a blank line runs its two commands; and `py_bridge_call=True` with
  `add_to_history=False` is accepted and adds nothing to the history.
- **`@with_annotated` gives a `str` parameter no `type`** and an `int` parameter `int`.
- **`pytest-repeat` is not installed,** so a test is repeated with a shell loop (Task 8).

## Open verification carried from the spec

The spec ends section 9 with what nobody has verified. Each item is test work here, and none may be
reported as done on the strength of another platform.

| Not verified                                                                                                          | Where it is done                                                    |
| --------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| **Linux:** the whole of it                                                                                            | Task 10 (CI, `ubuntu-latest`) and Task 11 (by hand, in a container) |
| **Windows:** everything, and in particular the socket, a restart with a client connected, and the rules about prompts | Task 10 (CI, `windows-latest`) and Task 11 (by hand)                |
| **Clients:** Claude Code with a plain `http://127.0.0.1` address; Claude Desktop through a bridge                     | Task 11                                                             |
| **The mixin with a real server, as one piece**                                                                        | Tasks 7 and 8 (tests), Task 11 (by hand)                            |

A test which fails only on Windows is a finding about Windows to record and put to the maintainer.
It is not skipped quietly, and it is not "fixed" by weakening the assertion.

---

## Stage 1: a public way to get a command's help category

### Task 1: `Cmd.get_command_category()`

**Files:**

- Modify: `cmd2/cmd2.py` (the definition at line 3646 and its callers at lines 1044, 4613, 6254
  and 6335)
- Modify: `docs/features/help.md` (the section "Categorizing Commands")
- Modify: `CHANGELOG.md`
- Test: `tests/test_categories.py`

**Interfaces:**

- Produces: `Cmd.get_command_category(self, func: BoundCommandFunc[...]) -> str`, with the
  parameter, return value and behavior which `_get_command_category()` has today.

- [ ] **Step 1: Write the failing tests** in `tests/test_categories.py`

```python
class _PlainMixin:
    """Defines a command and has no DEFAULT_CATEGORY of its own."""

    def do_from_mixin(self, _: cmd2.Statement) -> None:
        """A command from a plain mixin."""


class _CategorySet(cmd2.CommandSet):
    DEFAULT_CATEGORY = "Set Commands"

    def do_from_set(self, _: cmd2.Statement) -> None:
        """A command from a command set."""


class _CategoryApp(_PlainMixin, cmd2.Cmd):
    DEFAULT_CATEGORY = "App Commands"

    @cmd2.with_category("Chosen")
    def do_chosen(self, _: cmd2.Statement) -> None:
        """A command with a category of its own."""

    def do_own(self, _: cmd2.Statement) -> None:
        """A command of the application's class."""


def _category(app: cmd2.Cmd, command: str) -> str:
    func = app.get_command_func(command)
    assert func is not None
    return app.get_command_category(func)


def test_get_command_category_given_by_the_command() -> None:
    assert _category(_CategoryApp(), "chosen") == "Chosen"


def test_get_command_category_of_the_defining_class() -> None:
    app = _CategoryApp(command_sets=[_CategorySet()])
    assert _category(app, "own") == "App Commands"
    assert _category(app, "help") == "Cmd2 Commands"
    assert _category(app, "from_set") == "Set Commands"


def test_get_command_category_falls_back_to_the_application() -> None:
    # _PlainMixin has no DEFAULT_CATEGORY, so the application's class decides.
    assert _category(_CategoryApp(), "from_mixin") == "App Commands"


def test_the_private_name_is_gone() -> None:
    assert not hasattr(cmd2.Cmd, "_get_command_category")
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_categories.py -k "get_command_category or private_name" --no-cov`

Expected: the first three fail with
`AttributeError: '_CategoryApp' object has no attribute 'get_command_category'`, and the fourth
fails on its assertion.

- [ ] **Step 3: Rename `_get_command_category` to `get_command_category` in `cmd2/cmd2.py`** and
      update the four callers. No alias is kept under the old name. Give it this docstring, written
      for an application author, since it appears on the `cmd2.Cmd` API page:

```python
    def get_command_category(self, func: BoundCommandFunc[...]) -> str:
        """Return the help category of a command.

        This is the heading which ``help`` lists the command under. It is, in this order:

        1. the category given to the command with [@with_category][cmd2.with_category] or
           [categorize()][cmd2.categorize]
        2. the ``DEFAULT_CATEGORY`` of the class which defines the command, which may be a
           [CommandSet][cmd2.CommandSet] or a class your application inherits from
        3. this application's own ``DEFAULT_CATEGORY``, when the defining class has none, as with a plain mixin

        :param func: the bound ``do_*`` method of the command, as returned by
                     [get_command_func()][cmd2.Cmd.get_command_func]
        :return: the name of the category
        """
```

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/test_categories.py --no-cov`

Expected: all pass. Then `git grep -n _get_command_category -- cmd2 docs examples` prints nothing
and exits 1. (`tests/` is left out of the search: the fourth test above names the private name, to
say that it is gone.)

- [ ] **Step 5: Document it.** In `docs/features/help.md`, at the end of "Categorizing Commands"
      (after the three ways of setting a category), add two sentences: that
      `self.get_command_category(func)` returns the category a command is listed under, and that
      `func` comes from `self.get_command_func("name")`. Link the method as
      `[get_command_category()][cmd2.Cmd.get_command_category]`. In `CHANGELOG.md`, add a heading
      `## 4.5.0 (TBD)` above `## 4.4.5 (TBD)` with the entry below. The changelog is not rendered by
      mkdocstrings, so the method is a code span there and not a reference:

```markdown
## 4.5.0 (TBD)

- Enhancements
    - Added `Cmd.get_command_category()`, which returns the help category a command is listed under.
      It was the private `_get_command_category()`.
```

- [ ] **Step 6: Run the gates**

Run: `make check && make test && make docs-test`

Expected: all three pass.

- [ ] **Step 7: Commit**

```bash
git add cmd2/cmd2.py tests/test_categories.py docs/features/help.md CHANGELOG.md
git commit -m "Make a command's help category public as Cmd.get_command_category()"
```

The pull request's description links to issue 1852 and says nothing else about MCP. It is opened
when the maintainer asks, and merged only after 4.4.5 is released.

---

## Stage 2: the example

Every test of Stage 2 is in `tests/test_example_mcp_server.py` and loads the example through the
loader of Task 2. The applications the tests describe are small ones defined in the test module, not
the demonstration (spec, section 7).

Run one group with, for example,
`uv run pytest tests/test_example_mcp_server.py -k argument --no-cov`.

### Task 2: the file, its loader, and describing one argument

**Files:**

- Create: `examples/mcp_server.py`
- Create: `tests/test_example_mcp_server.py`

**Interfaces:**

- Produces, in `examples/mcp_server.py`:

```python
HELP_WIDTH = 100


def plain_text(value: object) -> str:
    ...
    # A string, a Rich renderable or None, as text with no escape sequence and no control
    # character other than a newline or a tab. None is "".


@dataclass(frozen=True)
class Argument:
    name: str  # the destination
    metavar: str | None  # where one is set; a tuple metavar joined with spaces
    flags: tuple[str, ...]  # ("-n", "--lines"); () for a positional
    help: str
    required: bool
    min_values: int
    max_values: int | None  # None when unbounded
    takes_rest_of_line: bool  # nargs=argparse.REMAINDER
    default: Any  # None when there is none worth stating
    choices: tuple[str, ...] | None  # None unless choices= was given
    dynamic_choices: bool  # a choices_provider or a completer; never called
    type: str | None
    repeatable: bool  # append, append_const, count, extend


def describe_argument(action: argparse.Action) -> Argument: ...
```

- Produces, in the test module: `ex`, the example loaded once for the process, and
  `assert_plain(value)`.

- [ ] **Step 1: Write the loader and the first failing tests**

```python
EXAMPLE = Path(__file__).parent.parent / "examples" / "mcp_server.py"
MODULE_NAME = "cmd2_example_mcp_server"


def _load_example() -> ModuleType:
    """Load the example once for the process. Two copies would be two owners of the logging changes."""
    if MODULE_NAME in sys.modules:
        return sys.modules[MODULE_NAME]
    spec = importlib.util.spec_from_file_location(MODULE_NAME, EXAMPLE)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module  # before it runs, or its dataclasses cannot find their module
    spec.loader.exec_module(module)
    return module


ex = _load_example()


def assert_plain(value: object) -> None:
    """Fail if any string anywhere in the value holds an escape or another control character."""
    text = repr(dataclasses.asdict(value)) if dataclasses.is_dataclass(value) else repr(value)
    assert "\\x1b" not in text
    assert not re.search(r"\\x(0[0-8bcef]|1[0-9a-f]|7f)", text)


def test_importing_the_example_does_not_import_the_sdk() -> None:
    code = (
        "import importlib.util, sys\n"
        f"spec = importlib.util.spec_from_file_location('m', {str(EXAMPLE)!r})\n"
        "module = importlib.util.module_from_spec(spec)\n"
        "sys.modules['m'] = module\n"
        "spec.loader.exec_module(module)\n"
        "assert not {'mcp', 'uvicorn', 'starlette', 'pydantic'} & set(sys.modules)\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_plain_text() -> None:
    styled = "\x1b[1mbold\x1b[0m \x1b]8;;https://example.com\x1b\\link\x1b]8;;\x1b\\"
    assert ex.plain_text(styled) == "bold link"
    assert ex.plain_text(None) == ""
    rendered = ex.plain_text(Group(Text("one", style="bold red"), "two"))
    assert "one" in rendered
    assert "two" in rendered
    assert_plain(rendered)
```

A subprocess is used for the first test because the tests which need the SDK import it into this
process.

- [ ] **Step 2: Write the failing tests of one argument**

```python
def _argument(*flags: str, **kwargs: Any) -> Any:
    parser = cmd2.Cmd2ArgumentParser()
    return ex.describe_argument(parser.add_argument(*flags, **kwargs))


@pytest.mark.parametrize(
    ("flags", "kwargs", "low", "high", "rest", "required"),
    [
        (("name",), {}, 1, 1, False, True),
        (("name",), {"nargs": "?"}, 0, 1, False, False),
        (("names",), {"nargs": "*"}, 0, None, False, False),
        (("names",), {"nargs": "+"}, 1, None, False, True),
        (("pair",), {"nargs": 2}, 2, 2, False, True),
        (("names",), {"nargs": (1, 3)}, 1, 3, False, True),
        (("names",), {"nargs": (2,)}, 2, None, False, True),
        (("rest",), {"nargs": argparse.REMAINDER}, 0, None, True, False),
        (("--dry-run",), {"action": "store_true"}, 0, 0, False, False),
        (("--version",), {"required": True}, 1, 1, False, True),
        (("--env",), {}, 1, 1, False, False),
    ],
)
def test_argument_values(flags, kwargs, low, high, rest, required) -> None:
    argument = _argument(*flags, **kwargs)
    assert (argument.min_values, argument.max_values) == (low, high)
    assert argument.takes_rest_of_line is rest
    assert argument.required is required


def test_argument_names_flags_type_and_default() -> None:
    argument = _argument("-n", "--lines", type=int, default=10, metavar="COUNT", help="how many")
    assert (argument.name, argument.metavar, argument.flags) == ("lines", "COUNT", ("-n", "--lines"))
    assert (argument.type, argument.default, argument.help) == ("int", 10, "how many")
    assert _argument("name").flags == ()
    assert _argument("name").default is None  # none worth stating
    assert _argument("pair", nargs=2, metavar=("A", "B")).metavar == "A B"


def test_argument_default_which_json_cannot_hold() -> None:
    assert _argument("--out", default=Path("out")).default == repr(Path("out"))


def test_argument_default_is_a_copy_which_later_changes_do_not_reach() -> None:
    default = {"tags": ["a", "\x1b[31mred\x1b[0m"]}
    argument = _argument("--meta", default=default)
    default["tags"].append("later")
    assert argument.default == {"tags": ["a", "red"]}
    assert_plain(argument)


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan"), {"limits": [float("inf")]}])
def test_argument_nonfinite_default_uses_plain_repr(value: Any) -> None:
    assert _argument("--limit", default=value).default == repr(value)


def test_argument_choices_are_strings() -> None:
    assert _argument("--env", choices=["dev", "staging", "prod"]).choices == ("dev", "staging", "prod")
    assert _argument("--count", type=int, choices=[1, 2]).choices == ("1", "2")
    assert _argument("--env").choices is None


def test_argument_dynamic_choices_are_flagged_and_never_called() -> None:
    def provider(_: cmd2.Cmd) -> list[str]:
        raise AssertionError("the provider was called")

    assert _argument("server", choices_provider=provider).dynamic_choices is True
    assert _argument("path", completer=cmd2.Cmd.path_complete).dynamic_choices is True
    assert _argument("server").dynamic_choices is False


@pytest.mark.parametrize(
    "kwargs",
    [{"action": "append"}, {"action": "append_const", "const": 1}, {"action": "count"}, {"action": "extend", "nargs": "+"}],
)
def test_argument_repeatable(kwargs) -> None:
    assert _argument("--tag", **kwargs).repeatable is True
    assert _argument("--one").repeatable is False


def test_argument_of_an_awkward_shape() -> None:  # Review Focus 5
    partial = _argument("--mask", type=functools.partial(int, base=16))
    assert isinstance(partial.type, str)
    assert partial.type
    styled = _argument("--color", choices=["\x1b[31mred\x1b[0m"], default="\x1b[31mred\x1b[0m", help="\x1b[1mpick\x1b[0m")
    assert styled.choices == ("red",)  # Review Focus 3
    assert styled.default == "red"
    assert styled.help == "pick"
    assert_plain(styled)
```

- [ ] **Step 3: Run them to see them fail**

Run: `uv run pytest tests/test_example_mcp_server.py --no-cov`

Expected: collection fails, because `examples/mcp_server.py` does not exist.

- [ ] **Step 4: Create `examples/mcp_server.py`** with its module docstring (a placeholder sentence
      for now: Task 9 writes it), the banner of part 1, `HELP_WIDTH`, `plain_text()`, `Argument` and
      `describe_argument()`. At the top level it imports only the standard library, `rich` and
      `cmd2`.

The rules which the signature and the tests do not settle:

- `plain_text()` renders a Rich renderable through a `rich.console.Console` which is not a terminal
  (`force_terminal=False`, `color_system=None`, `width=HELP_WIDTH`), then removes every escape
  sequence which is left (CSI sequences, and OSC sequences ended by BEL or by ESC `\`, which is what
  a hyperlink is), then every remaining control character except newline and tab.
  `cmd2.string_utils.strip_style()` is not enough: it leaves hyperlinks.
- Values: no `nargs` is 1 to 1; `?` is 0 to 1; `*` is 0 up; `+` is 1 up; a number is that many; a
  range comes from `action.get_nargs_range()`, with `cmd2.constants.INFINITY` as `None`;
  `argparse.REMAINDER` is 0 up with `takes_rest_of_line`; an action whose `nargs` is 0 takes none.
- `required`: for an option, `action.required`; for a positional, `min_values >= 1`.
- `default`: use `None` for `None` or `argparse.SUPPRESS`. Otherwise copy the value with
  `json.loads(json.dumps(value, allow_nan=False))` and pass every string, including dictionary keys,
  through `plain_text()`. On `TypeError` or `ValueError`, use `plain_text(repr(value))` for the
  whole default. This also covers NaN and either infinity inside a container. The SDK can serialize
  those floats as JSON null, which would tell a client the argument has no default.
- `choices`: each through `str()` and then `plain_text()`.
- `type`: the callable's `__name__` when it has one, else its `repr()`.
- `repeatable`: the four action classes which `cmd2/argparse_completer.py` treats as repeatable.
  Find them there and test for the same ones.

- [ ] **Step 5: Run the tests to see them pass**

Run: `uv run pytest tests/test_example_mcp_server.py --no-cov`

Expected: all pass.

- [ ] **Step 6: Run `make check`, then commit**

```bash
git add examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Begin the MCP server example: describe one argument of a command"
```

### Task 3: describing a parser and its subcommands

**Files:**

- Modify: `examples/mcp_server.py` (part 1)
- Test: `tests/test_example_mcp_server.py`

**Interfaces:**

- Consumes: `Argument`, `describe_argument()`, `plain_text()`, `HELP_WIDTH` (Task 2).
- Produces:

```python
@dataclass(frozen=True)
class ExclusiveGroup:
    arguments: tuple[str, ...]  # the names of the arguments which exclude each other
    required: bool  # one of them must be given


@dataclass(frozen=True)
class Subcommand:
    name: str
    aliases: tuple[str, ...]
    summary: str


@dataclass(frozen=True)
class Description:
    path: str  # as typed: "server tag add"
    summary: str
    usage: str
    help: str
    has_parser: bool  # False: the arguments are free-form text
    arguments: tuple[Argument, ...]
    exclusive_groups: tuple[ExclusiveGroup, ...]
    subcommands: tuple[Subcommand, ...]
    subcommand_required: bool
    error: str | None  # why it could not be described; else None


def describe_parser(parser: Cmd2ArgumentParser, path: str, summary: str) -> dict[str, Description]:
    ...
    # The parser's own description under `path`, and one for every subcommand at every depth
    # under its own path. A subcommand's alias is a second key for the same object.
```

- [ ] **Step 1: Write the test application.** `ParserApp(cmd2.Cmd)` in the test module, built with
      `@with_argparser` and `@as_subcommand_to`, with:
    - `server`, description "Manage servers.", whose subcommand is required
      (`add_subparsers(required=True)`), with subcommands `list` (alias `ls`, help "List the
      servers."), `add` (help "Add a server.") and `tag` (help "Change a server's tags.")
    - `server tag`, whose subcommand is not required, with `add` and `remove`; `server tag add`
      takes `name` and `tag` (`nargs="+"`)
    - `logs`, with `service` and a mutually exclusive group of `--follow` (`store_true`) and
      `--since`, which is not required
    - `pick`, with a mutually exclusive group of `--first` and `--last` (both `store_true`) which is
      required
    - `quiet`, with `visible` and with `--internal` given `help=argparse.SUPPRESS`
    - `rich`, whose function has no docstring, and whose parser's description is a Rich renderable:
      `Group(Text("Rich description.", style="bold"), "Second line.")`

- [ ] **Step 2: Write the failing tests**

```python
def _descriptions(app: cmd2.Cmd, command: str) -> dict[str, Any]:
    func = app.get_command_func(command)
    assert func is not None
    parser = app.command_parsers.get(func)
    assert parser is not None
    return ex.describe_parser(parser, command, "a summary")


def test_parser_subcommands_three_deep_by_path() -> None:
    found = _descriptions(ParserApp(), "server")
    assert set(found) == {
        "server",
        "server list",
        "server ls",
        "server add",
        "server tag",
        "server tag add",
        "server tag remove",
    }
    assert found["server ls"] is found["server list"]
    assert found["server list"].path == "server list"
    assert [argument.name for argument in found["server tag add"].arguments] == ["name", "tag"]  # no -h
    assert found["server"].summary == "a summary"
    assert found["server tag"].summary == "Change a server's tags."


def test_parser_names_its_subcommands_and_says_whether_one_is_required() -> None:
    found = _descriptions(ParserApp(), "server")
    by_name = {subcommand.name: subcommand for subcommand in found["server"].subcommands}
    assert set(by_name) == {"list", "add", "tag"}
    assert by_name["list"].aliases == ("ls",)
    assert by_name["list"].summary == "List the servers."
    assert found["server"].subcommand_required is True
    assert found["server tag"].subcommand_required is False
    assert found["server add"].subcommands == ()


def test_parser_exclusive_groups() -> None:
    logs = _descriptions(ParserApp(), "logs")["logs"]
    assert logs.exclusive_groups == (ex.ExclusiveGroup(arguments=("follow", "since"), required=False),)
    pick = _descriptions(ParserApp(), "pick")["pick"]
    assert pick.exclusive_groups == (ex.ExclusiveGroup(arguments=("first", "last"), required=True),)


def test_parser_leaves_out_a_suppressed_argument() -> None:
    quiet = _descriptions(ParserApp(), "quiet")["quiet"]
    assert [argument.name for argument in quiet.arguments] == ["visible"]


def test_parser_usage_and_help_are_plain_text() -> None:
    add = _descriptions(ParserApp(), "server")["server tag add"]
    assert "server tag add" in add.usage
    assert "tag" in add.help.lower()
    assert (add.has_parser, add.error) == (True, None)


def test_parser_description_which_is_a_rich_renderable() -> None:
    rich = _descriptions(ParserApp(), "rich")["rich"]
    assert "Rich description." in rich.help
    assert "Second line." in rich.help
    assert_plain(rich)


@with_ansi_style(ru.AllowStyle.ALWAYS)
def test_parser_text_is_plain_when_styles_are_always_on() -> None:
    for description in _descriptions(ParserApp(), "server").values():
        assert_plain(description)


def test_parser_help_does_not_follow_the_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "get_terminal_size", lambda fd=1: os.terminal_size((40, 24)))
    narrow = _descriptions(ParserApp(), "logs")["logs"]
    monkeypatch.setattr(os, "get_terminal_size", lambda fd=1: os.terminal_size((200, 24)))
    assert _descriptions(ParserApp(), "logs")["logs"] == narrow
```

`with_ansi_style` is in `tests/conftest.py`; `ru` is `cmd2.rich_utils`.

- [ ] **Step 3: Run them to see them fail**

Run: `uv run pytest tests/test_example_mcp_server.py -k parser --no-cov`

Expected: FAIL with `AttributeError: module 'cmd2_example_mcp_server' has no attribute`
`'describe_parser'`.

- [ ] **Step 4: Implement `ExclusiveGroup`, `Subcommand`, `Description` and `describe_parser()`**

- Arguments come from `parser._actions`, with the comment the Global Constraints ask for. Leave out
  the help action, the subparsers action, and any action whose `help` is `argparse.SUPPRESS`.
- Subcommands come from `parser.get_subparsers_action()`, which raises `ValueError` when there are
  none. A subcommand's name is the first name its parser was added under; its aliases are the other
  names which lead to the same parser. Its summary is the `help=` it was added with, else the first
  line of its own parser's description, through `plain_text()`.
- Exclusive groups come from the parser's mutually exclusive groups: each one's arguments by name,
  and its `required`. A group left with fewer than two described arguments is left out.
- `usage` and `help` are `parser.format_usage()` and `parser.format_help()` through `plain_text()`,
  formatted at `HELP_WIDTH` columns whatever the terminal reports. The `COLUMNS` environment
  variable overrides the terminal's width for both (see "Found while writing this plan"), so set it
  to `HELP_WIDTH` for the length of the two calls and restore what was there in a `finally`. This
  runs on the main thread only. The last test above fails without it: `tests/conftest.py` fixes the
  terminal at 80 columns by replacing `os.get_terminal_size`, which is what that test changes.

- [ ] **Step 5: Run the tests to see them pass**

Run: `uv run pytest tests/test_example_mcp_server.py --no-cov`

Expected: all pass.

- [ ] **Step 6: Run `make check`, then commit**

```bash
git add examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Describe a command's parser and its subcommands to any depth"
```

### Task 4: the snapshot, and the three answers

**Files:**

- Modify: `examples/mcp_server.py` (part 1)
- Test: `tests/test_example_mcp_server.py`

**Interfaces:**

- Consumes: `Description`, `describe_parser()`, `plain_text()` (Tasks 2 and 3);
  `Cmd.get_command_category()` (Task 1).
- Produces:

```python
@dataclass(frozen=True)
class Command:
    name: str
    category: str
    summary: str
    has_parser: bool
    subcommands: tuple[str, ...]  # the names of its first level of subcommands
    error: str | None


@dataclass(frozen=True)
class Shortcut:
    shortcut: str
    command: str


@dataclass(frozen=True)
class Alias:
    name: str
    value: str


@dataclass(frozen=True)
class Macro:
    name: str
    value: str
    minimum_arg_count: int


@dataclass(frozen=True)
class TypingRules:
    allow_redirection: bool
    terminators: tuple[str, ...]
    multiline_commands: tuple[str, ...]


@dataclass(frozen=True)
class Snapshot:
    generation: int
    built_at: str  # local time with its offset, ISO 8601, to the second
    commands: tuple[Command, ...]  # in the order help sorts them
    descriptions: Mapping[str, Description]  # by path, every depth, alias paths included
    help_topics: tuple[str, ...]  # the topics which are not commands
    shortcuts: tuple[Shortcut, ...]
    aliases: tuple[Alias, ...]
    macros: tuple[Macro, ...]
    typing: TypingRules
    error: str | None  # why the whole build failed; else None


def build_snapshot(app: cmd2.Cmd, generation: int, leave_out: Collection[str] = ()) -> Snapshot: ...
def failed_snapshot(generation: int, error: str) -> Snapshot: ...  # empty, carrying the error


@dataclass(frozen=True)
class Category:
    name: str
    commands: tuple[Command, ...]


@dataclass(frozen=True)
class CommandList:
    generation: int
    built_at: str
    categories: tuple[Category, ...]  # in the order help shows them
    help_topics: tuple[str, ...]
    typing: TypingRules
    error: str | None


@dataclass(frozen=True)
class CommandDescription:
    generation: int
    built_at: str
    description: Description


@dataclass(frozen=True)
class Tables:
    generation: int
    built_at: str
    shortcuts: tuple[Shortcut, ...]
    aliases: tuple[Alias, ...]
    macros: tuple[Macro, ...]


class UnknownCommandError(LookupError): ...  # str() says what is missing and names what exists


def answer_list_commands(snapshot: Snapshot) -> CommandList: ...
def answer_describe_command(snapshot: Snapshot, command: str) -> CommandDescription: ...
def answer_tables(snapshot: Snapshot) -> Tables: ...
```

- [ ] **Step 1: Write the test application.** `SnapshotApp(cmd2.Cmd)`, with
      `DEFAULT_CATEGORY = "Snapshot Commands"` and:
    - `do_status`, a plain command whose docstring is "Show the status.", a blank line, then
      "Nothing is contacted."
    - `do_note`, with `@with_argument_list` and a docstring
    - `do_bare`, a plain command with no docstring
    - `do_scale`, with `@with_annotated`, taking `service: str` and `replicas: int`
    - `do_secret`, added to `self.hidden_commands` in `__init__`
    - `do_gated`, in the category "Gated", which the test disables and enables
    - `do_broken`, with `@with_argparser` given `_raises_boom`, a function of the test module which
      raises `RuntimeError("boom")` when cmd2 asks it for the parser
    - `help_extra`, a help topic which is not a command, and `help_status`, one which is
    - `do_server` from Task 3's shape, by also inheriting the commands of `ParserApp`

- [ ] **Step 2: Write the failing tests**

```python
def _names(snapshot: Any) -> set[str]:
    return {command.name for command in snapshot.commands}


def test_snapshot_describes_every_built_in_command_of_a_bare_application() -> None:
    app = cmd2.Cmd()
    snapshot = ex.build_snapshot(app, 1)
    assert snapshot.error is None
    assert _names(snapshot) == set(app.get_visible_commands())
    assert [command.name for command in snapshot.commands if command.error] == []
    assert {command.category for command in snapshot.commands} == {"Cmd2 Commands"}
    assert snapshot.descriptions["shell"].arguments[-1].takes_rest_of_line is True
    assert snapshot.descriptions["help"].arguments[-1].takes_rest_of_line is True
    assert snapshot.descriptions["alias"].subcommand_required is True
    assert snapshot.descriptions["history"].exclusive_groups != ()
    assert "alias create" in snapshot.descriptions


@with_ansi_style(ru.AllowStyle.ALWAYS)
def test_snapshot_holds_no_escape_character() -> None:
    app = SnapshotApp()
    app.onecmd_plus_hooks("alias create red echo \x1b[31mred\x1b[0m")  # Review Focus 3
    assert_plain(ex.build_snapshot(app, 1))
    assert_plain(ex.build_snapshot(cmd2.Cmd(), 1))


def test_snapshot_commands_with_no_parser() -> None:
    snapshot = ex.build_snapshot(SnapshotApp(), 1)
    status = snapshot.descriptions["status"]
    assert (status.has_parser, status.arguments, status.summary) == (False, (), "Show the status.")
    assert status.help == "Show the status.\n\nNothing is contacted."
    assert snapshot.descriptions["note"].has_parser is False
    bare = snapshot.descriptions["bare"]  # Review Focus 5
    assert (bare.summary, bare.help, bare.error) == ("", "", None)


def test_snapshot_annotated_command() -> None:
    scale = ex.build_snapshot(SnapshotApp(), 1).descriptions["scale"]
    assert [(argument.name, argument.type) for argument in scale.arguments] == [("service", None), ("replicas", "int")]


def test_snapshot_leaves_out_hidden_and_disabled_commands() -> None:
    app = SnapshotApp()
    app.disable_command("gated", "not now")
    snapshot = ex.build_snapshot(app, 1)
    assert not {"secret", "gated"} & _names(snapshot)
    assert "gated" not in snapshot.descriptions
    app.enable_command("gated")
    assert "gated" in _names(ex.build_snapshot(app, 2))


def test_snapshot_lists_a_command_which_cannot_be_described() -> None:
    snapshot = ex.build_snapshot(SnapshotApp(), 1)
    broken = next(command for command in snapshot.commands if command.name == "broken")
    assert "boom" in broken.error
    assert broken.category == "Snapshot Commands"
    assert "boom" in snapshot.descriptions["broken"].error
    assert snapshot.error is None
    assert snapshot.descriptions["status"].error is None


def test_snapshot_summary_from_a_rich_description_when_there_is_no_docstring() -> None:
    assert ex.build_snapshot(SnapshotApp(), 1).descriptions["rich"].summary == "Rich description."


def test_snapshot_leaves_out_the_commands_it_is_told_to() -> None:
    snapshot = ex.build_snapshot(SnapshotApp(), 1, leave_out={"shell", "broken"})
    assert not {"shell", "broken"} & _names(snapshot)
    assert not {"shell", "broken"} & set(snapshot.descriptions)
    with pytest.raises(ex.UnknownCommandError):
        ex.answer_describe_command(snapshot, "shell")


def test_failed_snapshot() -> None:
    snapshot = ex.failed_snapshot(4, "the build failed")
    assert (snapshot.generation, snapshot.commands, snapshot.error) == (4, (), "the build failed")
    assert dict(snapshot.descriptions) == {}


def test_snapshot_tables_help_topics_and_typing_rules() -> None:
    app = SnapshotApp(multiline_commands=["note"])
    app.onecmd_plus_hooks("alias create ll shell ls -l")
    app.onecmd_plus_hooks("macro create twice {1} {1}")
    snapshot = ex.build_snapshot(app, 1)
    assert ex.Alias("ll", "shell ls -l") in snapshot.aliases
    assert ex.Macro("twice", "{1} {1}", 1) in snapshot.macros
    assert ex.Shortcut("?", "help") in snapshot.shortcuts
    assert "extra" in snapshot.help_topics
    assert "status" not in snapshot.help_topics
    assert snapshot.typing == ex.TypingRules(allow_redirection=True, terminators=(";",), multiline_commands=("note",))


def test_snapshot_generation_and_time() -> None:
    snapshot = ex.build_snapshot(cmd2.Cmd(), 7)
    assert snapshot.generation == 7
    assert datetime.fromisoformat(snapshot.built_at).tzinfo is not None


def test_answer_list_commands() -> None:
    app = SnapshotApp()
    snapshot = ex.build_snapshot(app, 3)
    answer = ex.answer_list_commands(snapshot)
    assert (answer.generation, answer.built_at) == (3, snapshot.built_at)
    names = [category.name for category in answer.categories]
    assert names == sorted(names, key=cmd2.utils.DEFAULT_STR_SORT_KEY)
    assert {"Cmd2 Commands", "Gated", "Snapshot Commands"} <= set(names)
    server = next(command for category in answer.categories for command in category.commands if command.name == "server")
    assert set(server.subcommands) == {"list", "add", "tag"}
    assert (answer.help_topics, answer.typing) == (snapshot.help_topics, snapshot.typing)


def test_answer_describe_command() -> None:  # Review Focus 1
    app = SnapshotApp()
    app.disable_command("gated", "not now")
    snapshot = ex.build_snapshot(app, 3)
    answer = ex.answer_describe_command(snapshot, "  server   tag  add ")
    assert (answer.generation, answer.description.path) == (3, "server tag add")
    assert ex.answer_describe_command(snapshot, "server ls").description.path == "server list"
    for missing in ("nonesuch", "", "gated", "secret"):
        with pytest.raises(ex.UnknownCommandError) as raised:
            ex.answer_describe_command(snapshot, missing)
        assert "status" in str(raised.value)
        assert "server" in str(raised.value)
    with pytest.raises(ex.UnknownCommandError) as raised:
        ex.answer_describe_command(snapshot, "server nonesuch")
    assert {"list", "add", "tag"} <= set(re.findall(r"\w+", str(raised.value)))


def test_answer_tables() -> None:
    snapshot = ex.build_snapshot(SnapshotApp(), 3)
    answer = ex.answer_tables(snapshot)
    assert (answer.generation, answer.shortcuts, answer.aliases, answer.macros) == (
        3,
        snapshot.shortcuts,
        snapshot.aliases,
        snapshot.macros,
    )
```

- [ ] **Step 3: Run them to see them fail**

Run: `uv run pytest tests/test_example_mcp_server.py -k "snapshot or answer" --no-cov`

Expected: FAIL with `AttributeError: ... has no attribute 'build_snapshot'`.

- [ ] **Step 4: Implement the types and functions of the Interfaces block**

- The commands are `app.get_visible_commands()`, sorted with `cmd2.utils.DEFAULT_STR_SORT_KEY`.
- A command's summary is the first block of its function's docstring through
  `cmd2.utils.strip_doc_annotations()`, which is what `help -v` shows (`cmd2/cmd2.py`,
  `_print_documented_command_topics()`, is the model); with no docstring, the first line of the
  parser's description; else `""`. Through `plain_text()`.
- A command with no parser gets a `Description` with `has_parser=False`, its whole docstring (after
  `inspect.cleandoc()`, through `plain_text()`) as `help`, and `usage=""`.
- **One command's failure is its own.** Everything asked of cmd2 for one command, the parser most of
  all, is inside one `try`. On any `Exception` the command is still listed, with its category if
  that can be had (else `""`), and with `error` set to
  `f"This command could not be described: {type(exc).__name__}: {exc}"`, in the `Command` and in a
  `Description` under its name.
- Aliases, macros and shortcuts: every name and value through `plain_text()`, sorted by name.
  `Cmd.statement_parser.shortcuts` is the shortcuts.
- Help topics: `app.get_help_topics()` less the visible commands, sorted the same way.
- The typing rules: `app.allow_redirection`, `app.statement_parser.terminators` and
  `app.statement_parser.multiline_commands`.
- `leave_out`: a command named there is skipped before anything is asked of cmd2 about it, so it is
  in neither `commands` nor `descriptions`, and its parser is never built.
- `built_at` is `datetime.now().astimezone().isoformat(timespec="seconds")`.
- `answer_list_commands()` groups by category and sorts the categories with `DEFAULT_STR_SORT_KEY`,
  as `do_help()` does.
- `answer_describe_command()` normalizes the path with `" ".join(command.split())`. For an unknown
  first word, or an empty path, the error names every command. For a known command with an unknown
  subcommand, it names the subcommands of the longest part of the path which exists.

- [ ] **Step 5: Run the tests to see them pass**

Run: `uv run pytest tests/test_example_mcp_server.py --no-cov`

Expected: all pass.

- [ ] **Step 6: Run `make check`, then commit**

```bash
git add examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Build a snapshot of an application's commands, and the answers made from it"
```

### Task 5: the mixin, and when the snapshot is rebuilt

No server yet: `mcp_start()` builds the first description and `mcp_stop()` does nothing more than
exist. The spec requires that the server being off makes no difference to any of this (6.3).

**Files:**

- Modify: `examples/mcp_server.py` (part 2 begins)
- Test: `tests/test_example_mcp_server.py`

**Interfaces:**

- Consumes: `Snapshot`, `build_snapshot()`, `failed_snapshot()` (Task 4).
- Produces:

```python
DEFAULT_PORT = 8765


class McpServerMixin:
    """Comes before cmd2.Cmd in the bases: class FleetConsole(McpServerMixin, cmd2.Cmd)."""

    def __init__(
        self,
        *args: Any,
        mcp_port: int | None = DEFAULT_PORT,
        mcp_name: str = "cmd2 application",
        mcp_leave_out: Collection[str] = (),
        **kwargs: Any,
    ) -> None:
        ...
        # mcp_port=None: no server. Everything else goes to super().__init__(*args, **kwargs).

    mcp_snapshot: Snapshot  # the latest; replaced whole, never changed
    mcp_port: int | None
    mcp_name: str
    mcp_leave_out: frozenset[str]  # commands which are never described
    mcp_build_error: str | None  # why the latest build failed as a whole; None once one has succeeded
    _mcp_depth: int  # calls of onecmd_plus_hooks() in progress
    _mcp_in_cmdloop: bool

    def cmdloop(self, intro: RenderableType = "") -> int: ...
    def pre_prompt(self) -> None: ...
    def onecmd_plus_hooks(self, line: str, *args: Any, **kwargs: Any) -> bool: ...
    def mcp_start(self) -> None: ...  # reports startup errors; an early Ctrl-C propagates after cleanup
    def mcp_stop(self) -> None: ...  # idempotent cleanup
    def _mcp_rebuild(self) -> None: ...  # reports build errors; runs only at depth zero
    def _mcp_build(self) -> Snapshot: ...  # build_snapshot(self, next generation); a seam for tests
```

Before the first build, `mcp_snapshot` is `failed_snapshot(0, "The description has not been built`
`yet.")`, so the first one built has generation 1.

- [ ] **Step 1: Write the test applications**

```python
class ExtraCommands(cmd2.CommandSet):
    def do_extra(self, _: cmd2.Statement) -> None:
        """A command which comes and goes."""


class RebuildApp(ex.McpServerMixin, cmd2.Cmd):
    """Counts starts and stops, and has commands which change which commands there are."""

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("mcp_port", None)
        super().__init__(allow_cli_args=False, multiline_commands=["multi"], **kwargs)
        self.extra = ExtraCommands()
        self.starts = 0
        self.stops = 0
        self.disable_command("gated", "not now")

    def mcp_start(self) -> None:
        self.starts += 1
        super().mcp_start()

    def mcp_stop(self) -> None:
        self.stops += 1
        super().mcp_stop()

    def do_load(self, _: cmd2.Statement) -> None:
        self.register_command_set(self.extra)

    def do_unload(self, _: cmd2.Statement) -> None:
        self.unregister_command_set(self.extra)

    def do_gated(self, _: cmd2.Statement) -> None:
        """Disabled until something enables it."""

    def do_multi(self, statement: cmd2.Statement) -> None:
        """A multiline command."""

    def do_fail(self, _: cmd2.Statement) -> None:
        raise cmd2.exceptions.PassThroughException(wrapped_ex=RuntimeError("out of the command"))
```

and a helper, `_listed(app) -> set[str]`, the names in `app.mcp_snapshot.commands`.

- [ ] **Step 2: Write the failing tests of moment 3 and of a build which fails**

```python
def test_rebuilt_when_a_command_registers_and_unregisters_a_command_set() -> None:
    app = RebuildApp()
    app.mcp_start()
    first = app.mcp_snapshot.generation
    app.onecmd_plus_hooks("load")
    assert "extra" in _listed(app)
    assert app.mcp_snapshot.generation == first + 1
    app.onecmd_plus_hooks("unload")
    assert "extra" not in _listed(app)
    assert app.mcp_snapshot.generation == first + 2


def test_a_script_publishes_once(tmp_path: Path) -> None:
    script = tmp_path / "script.txt"
    script.write_text("# a comment\nload\n\nunload\n", encoding="utf-8")
    app = RebuildApp()
    app.mcp_start()
    first = app.mcp_snapshot.generation
    app.onecmd_plus_hooks(f"run_script {su.quote(str(script))}")
    assert app.mcp_snapshot.generation == first + 1
    assert "extra" not in _listed(app)
    assert app._mcp_depth == 0


@pytest.mark.parametrize("line", ["", 'echo "no closing quote'])
def test_a_blank_line_and_a_syntax_error_publish_once(line: str) -> None:
    app = RebuildApp()
    app.mcp_start()
    first = app.mcp_snapshot.generation
    app.onecmd_plus_hooks(line)
    assert (app.mcp_snapshot.generation, app._mcp_depth) == (first + 1, 0)


@pytest.mark.parametrize("registered", ["before the mixin is set up", "after"])
def test_a_finalization_hook_which_raises_once_does_not_freeze_the_description(registered: str) -> None:
    calls = []

    def hook(data: cmd2.plugin.CommandFinalizationData) -> cmd2.plugin.CommandFinalizationData:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("once")
        return data

    class RegistersEarly(cmd2.Cmd):
        """Below the mixin in the bases, so its __init__ has finished before the mixin's has."""

        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            if registered == "before the mixin is set up":
                self.register_cmdfinalization_hook(hook)

    class HookApp(ex.McpServerMixin, RegistersEarly):
        def __init__(self) -> None:
            super().__init__(mcp_port=None, allow_cli_args=False)
            self.extra = ExtraCommands()

        def do_load(self, _: cmd2.Statement) -> None:
            self.register_command_set(self.extra)

    app = HookApp()
    if registered == "after":
        app.register_cmdfinalization_hook(hook)
    app.mcp_start()
    app.onecmd_plus_hooks("help")  # the hook raises; cmd2 reports it and carries on
    assert app._mcp_depth == 0
    app.onecmd_plus_hooks("load")
    assert "extra" in _listed(app)


def test_a_command_which_raises_out_still_publishes() -> None:
    app = RebuildApp()
    app.mcp_start()
    first = app.mcp_snapshot.generation
    with pytest.raises(RuntimeError, match="out of the command"):
        app.onecmd_plus_hooks("fail")
    assert (app.mcp_snapshot.generation, app._mcp_depth) == (first + 1, 0)


def test_arguments_are_passed_through_unchanged() -> None:
    app = RebuildApp()
    before = len(app.history)
    assert app.onecmd_plus_hooks("help", add_to_history=False, py_bridge_call=True) is False
    assert len(app.history) == before


@pytest.mark.parametrize("moment", ["mcp_start", "pre_prompt", "the end of a command"])
def test_every_rebuild_is_protected_from_ctrl_c(moment: str, monkeypatch: pytest.MonkeyPatch) -> None:
    app = RebuildApp()
    protected = []
    build = app._mcp_build
    monkeypatch.setattr(app, "_mcp_build", lambda: (protected.append(bool(app.sigint_protection)), build())[1])
    if moment == "mcp_start":
        app.mcp_start()
    elif moment == "pre_prompt":
        app.pre_prompt()
    else:
        app.onecmd_plus_hooks("help")
    assert protected == [True]
    assert not app.sigint_protection


def test_ctrl_c_before_cmd2_has_its_handler_leaves_the_loop_and_still_stops(monkeypatch: pytest.MonkeyPatch) -> None:
    app = RebuildApp()
    monkeypatch.setattr(app, "_mcp_build", mock.Mock(side_effect=KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        app.cmdloop()
    assert (app.starts, app.stops, app._mcp_in_cmdloop) == (1, 1, False)


def test_a_build_which_fails_keeps_the_previous_snapshot_and_is_reported_once(monkeypatch, capsys) -> None:
    app = RebuildApp()
    app.mcp_start()
    previous = app.mcp_snapshot
    monkeypatch.setattr(app, "_mcp_build", mock.Mock(side_effect=RuntimeError("a defect")))
    for _ in range(3):
        app.onecmd_plus_hooks("help")
    assert app.mcp_snapshot is previous
    assert capsys.readouterr().err.count("a defect") == 1


def test_a_build_failure_is_kept_until_a_build_succeeds_and_is_reported_again_if_it_returns(monkeypatch, capsys) -> None:
    app = RebuildApp()
    app.mcp_start()
    good = app.mcp_snapshot
    assert app.mcp_build_error is None
    build = app._mcp_build
    monkeypatch.setattr(app, "_mcp_build", mock.Mock(side_effect=RuntimeError("a defect")))
    app.onecmd_plus_hooks("help")
    assert app.mcp_snapshot is good  # the last good one is still served
    assert "a defect" in app.mcp_build_error  # and the mixin knows that it is stale
    monkeypatch.setattr(app, "_mcp_build", build)
    app.onecmd_plus_hooks("help")
    assert app.mcp_build_error is None
    assert app.mcp_snapshot.generation == good.generation + 1
    monkeypatch.setattr(app, "_mcp_build", mock.Mock(side_effect=RuntimeError("a defect")))
    app.onecmd_plus_hooks("help")
    assert capsys.readouterr().err.count("a defect") == 2  # once for each time it began to fail


def test_a_first_build_which_fails_publishes_an_empty_snapshot_with_the_error(monkeypatch) -> None:
    app = RebuildApp()
    monkeypatch.setattr(app, "_mcp_build", mock.Mock(side_effect=RuntimeError("a defect")))
    app.mcp_start()
    assert app.mcp_snapshot.commands == ()
    assert "a defect" in app.mcp_snapshot.error


def test_a_command_which_cannot_be_described_is_reported_once(capsys) -> None:
    class BrokenApp(RebuildApp):
        @cmd2.with_argparser(_raises_boom)  # the parser factory of Task 4 which raises RuntimeError("boom")
        def do_broken(self, _: argparse.Namespace) -> None:
            """A command whose parser cannot be built."""

    app = BrokenApp()
    app.mcp_start()
    for _ in range(3):
        app.onecmd_plus_hooks("help")
    assert capsys.readouterr().err.count("boom") == 1


def test_the_mixin_leaves_out_the_commands_it_is_told_to() -> None:
    app = RebuildApp(mcp_leave_out=["shell"])
    app.mcp_start()
    app.onecmd_plus_hooks("load")
    assert "shell" not in _listed(app)
    assert "extra" in _listed(app)
```

If `capsys` does not see what `pwarning()` writes in this suite, read it the way the tests beside
`run_cmd()` in `tests/conftest.py` do, and keep the assertion: the text appears once.

- [ ] **Step 3: Write the failing tests of moment 2, of the depth rule, and of moment 1**

The tests which need a prompt use a prompt session on a prompt-toolkit pipe input, set up as
`tests/test_cmd2.py::test_pre_prompt_running_loop` sets one up, and are skipped on Windows with the
same `skipif` and reason. Each has a partner which calls `pre_prompt()` directly and runs
everywhere. Write a fixture, `piped(app)`, which replaces `app.main_session` that way and yields the
pipe input.

```python
class PromptApp(RebuildApp):
    """Records what is published each time cmd2 is about to prompt."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.at_prompts: list[tuple[int, int, frozenset[str]]] = []  # depth, generation, names

    def pre_prompt(self) -> None:
        super().pre_prompt()
        self.at_prompts.append((self._mcp_depth, self.mcp_snapshot.generation, frozenset(_listed(self))))
```

| Test                                                                                           | What it does                                                                                                                                                                                                                  | Asserts                                                                                                                                                                                                                                                                                    |
| ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `test_pre_prompt_publishes_at_the_top_level`                                                   | `app.pre_prompt()` directly, with `_mcp_depth` 0                                                                                                                                                                              | The generation rises by 1                                                                                                                                                                                                                                                                  |
| `test_pre_prompt_publishes_nothing_while_a_command_is_in_progress`                             | A command which enables `gated` and calls `self.pre_prompt()`, run with `onecmd_plus_hooks()`                                                                                                                                 | The generation is unchanged at that call, with depth 1; when the command has ended it has risen by exactly 1                                                                                                                                                                               |
| `test_preloop_which_disables_a_command_is_seen_at_the_first_prompt` (pipe; skipped on Windows) | An application whose `preloop()` disables `help`; `cmdloop()` with `quit` on the pipe                                                                                                                                         | `at_prompts[0]` does not list `help`, and its depth is 0                                                                                                                                                                                                                                   |
| `test_pre_prompt_override_which_changes_commands_before_super` (pipe; skipped on Windows)      | An override which disables `help` at its first call and enables it at its second, each **before** `super().pre_prompt()`; `help` then `quit` on the pipe                                                                      | The first prompt does not list `help`; the second does                                                                                                                                                                                                                                     |
| `test_pre_prompt_override_before_super_called_directly`                                        | The same override, `pre_prompt()` called twice directly                                                                                                                                                                       | The same                                                                                                                                                                                                                                                                                   |
| `test_pre_prompt_override_which_changes_commands_after_super_is_too_late`                      | An override which calls `super().pre_prompt()` and **then** disables `help`; called directly                                                                                                                                  | `help` is still listed after the call, and is gone after the next `onecmd_plus_hooks("")`. This pins the page's statement                                                                                                                                                                  |
| `test_nothing_is_published_at_a_continuation_prompt` (pipe; skipped on Windows)                | A command `outer` which enables `gated`, runs `self.onecmd_plus_hooks("multi one")` (which needs a second line: `two;` is on the pipe), and disables `gated` again. The pipe holds `outer`, the continuation line, and `quit` | Every entry of `at_prompts` made between the start and the end of `outer` has a depth above 0 and the generation from before `outer`; the snapshot after `outer` does not list `gated`; no entry anywhere lists `gated`; the top-level prompts before and after each raised the generation |
| `test_a_multiline_command_at_the_top_level_publishes_at_its_end` (pipe; skipped on Windows)    | `multi one`, `two`, `three;`, `quit` on the pipe                                                                                                                                                                              | One rise at the top-level prompt before it, none at its two continuation prompts, one when it ends                                                                                                                                                                                         |
| `test_preloop_which_disables_a_command_is_seen_when_input_is_not_a_terminal`                   | The `preloop()` application, with input which is not a terminal (`app.stdin` replaced, as the tests near `app.stdin = custom_stdin` in `tests/test_cmd2.py` do), running `help -v` then `quit`                                | `pre_prompt()` was never called; the snapshot after the first command does not list `help`                                                                                                                                                                                                 |
| `test_an_exception_which_escapes_the_loop_still_stops_once`                                    | An application whose `preloop()` raises `RuntimeError`; run this case in a subprocess because cmd2 installs process signal handlers before calling `preloop()`                                                                | `starts == 1` and `stops == 1`; `_mcp_in_cmdloop` is false; `mcp_stop()` again raises nothing; on a fresh application `mcp_stop()` with no start raises nothing                                                                                                                            |
| `test_only_the_outermost_cmdloop_starts_and_stops`                                             | A command `inner` which calls `self.cmdloop()`; input which is not a terminal: `inner`, `load`, `quit` (ends the inner loop), `quit`                                                                                          | `starts == 1` and `stops == 1`; `_mcp_in_cmdloop` was still true after the inner loop returned (record it in the command); `extra` is listed once `inner` has ended                                                                                                                        |
| `test_cmdloop_twice_starts_and_stops_twice`                                                    | `cmdloop()` run twice on one application, input not a terminal, `quit` each time                                                                                                                                              | `starts == 2` and `stops == 2`                                                                                                                                                                                                                                                             |
| `test_a_reader_always_sees_a_whole_snapshot` (Review Focus 4)                                  | A thread calls `ex.answer_list_commands(app.mcp_snapshot)` in a loop while the main thread runs `load` and `unload` 100 times each                                                                                            | In every answer, `extra` is listed if and only if the answer's generation is one which followed a `load` (record generation to state on the main thread after each command); the thread raised nothing                                                                                     |

- [ ] **Step 4: Run them to see them fail**

Run: `uv run pytest tests/test_example_mcp_server.py --no-cov`

Expected: an error at collection, `AttributeError: ... has no attribute 'McpServerMixin'`, since the
test applications are defined when the module is imported.

- [ ] **Step 5: Implement `McpServerMixin` as far as the Interfaces block of this task**

The three overrides are the spec's, with this plan's names. They are exact, so here they are:

```python
def cmdloop(self, intro: RenderableType = "") -> int:
    outermost = not self._mcp_in_cmdloop  # False for a call made from inside a command
    self._mcp_in_cmdloop = True
    try:
        if outermost:
            self.mcp_start()  # the first description, then the server
        return super().cmdloop(intro)
    finally:
        if outermost:
            self._mcp_in_cmdloop = False
            self.mcp_stop()  # safe to call twice, and after a start which failed


def pre_prompt(self) -> None:
    super().pre_prompt()
    self._mcp_rebuild()  # does nothing at the continuation prompt of a multiline command


def onecmd_plus_hooks(self, line: str, *args: Any, **kwargs: Any) -> bool:
    self._mcp_depth += 1
    try:
        return super().onecmd_plus_hooks(line, *args, **kwargs)
    finally:
        self._mcp_depth -= 1
        self._mcp_rebuild()  # returns immediately when a command is still in progress
```

- `_mcp_rebuild()` returns at once unless `_mcp_depth == 0`. Everything else it does is inside
  `with self.sigint_protection:`. It calls `_mcp_build()` inside a `try` which catches `Exception`
  and not `BaseException` (see "Decisions made here" for `Ctrl-C` before cmd2 has its handler).
- When the build fails, it keeps the snapshot it has, unless that one has generation 0, in which
  case it publishes `failed_snapshot(1, message)`. It sets `mcp_build_error` to the message, and
  reports it with `self.pwarning()` only if `mcp_build_error` was not already that message. When the
  build succeeds it publishes the snapshot and sets `mcp_build_error` to `None`, so a failure which
  comes back after a success is reported again.
- A command which could not be described (`Command.error`) is reported the same way, once for each
  distinct message.
- `_mcp_build()` is `build_snapshot(self, self.mcp_snapshot.generation + 1, self.mcp_leave_out)`.
- The mixin registers no hooks (spec 6.3, "Why the hooks are not used for this"), and its `__init__`
  calls `super().__init__(*args, **kwargs)` before it sets anything of its own.
- `mcp_start()` in this task: `self._mcp_rebuild()`. `mcp_stop()`: nothing yet.
- `pre_prompt()` runs inside prompt-toolkit's event loop. The build is synchronous and short; do not
  start a loop or a thread there.

- [ ] **Step 6: Run the tests to see them pass**

Run: `uv run pytest tests/test_example_mcp_server.py --no-cov`

Expected: all pass, with the pipe tests skipped on Windows only.

- [ ] **Step 7: Run `make check`, then commit**

```bash
git add examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Rebuild the description at the start, before each prompt and after each command"
```

### Task 6: one owner for the changes to the process's logging

This part uses only `logging` and `threading`, so its tests run everywhere, with no SDK.

**Files:**

- Modify: `examples/mcp_server.py` (part 2)
- Test: `tests/test_example_mcp_server.py`

**Interfaces:**

- Produces:

```python
LIBRARY_LOGGERS = ("uvicorn", "mcp")  # the top-level logger of each library the server uses
RECORDS_KEPT = 50


class _SharedLogging:
    """The changes to the libraries' loggers, owned by every run in the process together."""

    def take(self) -> None: ...  # the first hold saves what it finds and makes the changes
    def release(self) -> None: ...  # the last one puts back what was saved
    @property
    def holds(self) -> int: ...
    def records(self) -> list[logging.LogRecord]: ...  # the last RECORDS_KEPT, oldest first


_shared_logging = _SharedLogging()  # one for the module


@contextlib.contextmanager
def _root_logger_left_alone() -> Iterator[None]:
    ...
    # Holds a temporary handler on the root logger, so that logging.basicConfig(), which
    # MCPServer() calls, changes nothing. Removes it afterwards. The root's level is not touched.
```

- [ ] **Step 1: Write a helper and the failing tests**

```python
WATCHED = ("", "uvicorn", "uvicorn.error", "uvicorn.access", "uvicorn.asgi", "mcp", "mcp.server.streamable_http_manager")


def logging_state() -> dict[str, tuple[tuple[logging.Handler, ...], int, bool]]:
    """The handlers, level and propagate of every logger the server could touch."""
    return {
        name: (tuple(logging.getLogger(name).handlers), logging.getLogger(name).level, logging.getLogger(name).propagate)
        for name in WATCHED
    }


def test_shared_logging_makes_its_changes_once_and_puts_them_back() -> None:
    before = logging_state()
    ex._shared_logging.take()
    during = logging_state()
    for name in ex.LIBRARY_LOGGERS:
        assert during[name][2] is False  # propagate
        assert len(during[name][0]) == len(before[name][0]) + 1
        assert during[name][1] == before[name][1]  # the level is not touched
    assert during[""] == before[""]
    ex._shared_logging.take()
    assert logging_state() == during  # a second hold changes nothing more
    ex._shared_logging.release()
    assert logging_state() == during  # the first to let go puts nothing back
    ex._shared_logging.release()
    assert logging_state() == before
    assert ex._shared_logging.holds == 0


def test_shared_logging_keeps_records_from_the_root_and_from_the_handler_of_last_resort(capsys) -> None:
    root_saw = []
    handler = logging.Handler()
    handler.emit = root_saw.append
    logging.getLogger().addHandler(handler)
    ex._shared_logging.take()
    try:
        logging.getLogger("uvicorn.error").error("from the server")
        logging.getLogger("mcp.server.lowlevel").warning("from the sdk")
        logging.getLogger("the.application").error("from the application")
    finally:
        ex._shared_logging.release()
        logging.getLogger().removeHandler(handler)
    assert [record.getMessage() for record in root_saw] == ["from the application"]
    assert {"from the server", "from the sdk"} <= {record.getMessage() for record in ex._shared_logging.records()}
    assert capsys.readouterr().err == ""


def test_shared_logging_leaves_the_applications_own_handlers_alone() -> None:
    own_saw = []
    own = logging.Handler()
    own.emit = own_saw.append
    logger = logging.getLogger("mcp.server.streamable_http_manager")
    logger.addHandler(own)
    try:
        ex._shared_logging.take()
        logger.warning("asked for")
        assert own in logger.handlers
        ex._shared_logging.release()
        assert own in logger.handlers
    finally:
        logger.removeHandler(own)
    assert [record.getMessage() for record in own_saw] == ["asked for"]


def test_root_logger_left_alone_when_it_has_no_handler() -> None:
    root = logging.getLogger()
    saved, root.handlers = root.handlers, []
    try:
        level = root.level
        with ex._root_logger_left_alone():
            logging.basicConfig(level=logging.INFO)  # what MCPServer() does
        assert (root.handlers, root.level) == ([], level)
    finally:
        root.handlers = saved


def test_shared_logging_release_is_safe_from_two_threads() -> None:
    before = logging_state()
    for _ in range(200):
        ex._shared_logging.take()
        ex._shared_logging.take()
        threads = [threading.Thread(target=ex._shared_logging.release) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert logging_state() == before
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_example_mcp_server.py -k "shared_logging or root_logger" --no-cov`

Expected: FAIL with `AttributeError: ... has no attribute '_shared_logging'`.

- [ ] **Step 3: Implement `_SharedLogging`, `_shared_logging` and `_root_logger_left_alone()`**

One `threading.Lock` guards the count and the saved state. The first `take()` saves each library
logger's `propagate`, adds one handler of its own (a `logging.Handler` which appends to a
`collections.deque(maxlen=RECORDS_KEPT)`) and sets `propagate = False`. The last `release()` removes
that handler and restores each `propagate`. A `release()` with no hold does nothing. It never
touches a level, the root logger, or a handler it did not add. The kept records are not cleared when
the last hold goes: they belong to the process.

- [ ] **Step 4: Run the tests to see them pass**

Run: `uv run pytest tests/test_example_mcp_server.py --no-cov`

Expected: all pass.

- [ ] **Step 5: Run `make check`, then commit**

```bash
git add examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Own the changes to the server libraries' logging in one place"
```

### Task 7: the server, when it starts and stops as it should

**Files:**

- Modify: `pyproject.toml`, `uv.lock`
- Modify: `examples/mcp_server.py` (part 2)
- Test: `tests/test_example_mcp_server.py`

**Interfaces:**

- Consumes: `_shared_logging`, `_root_logger_left_alone()` (Task 6); the answers (Task 4);
  `McpServerMixin` (Task 5).
- Produces:

```python
HOST = "127.0.0.1"
INSTRUCTIONS: str  # what a client gives its model; see step 4


class _Run:
    """One run of the server, and everything it owns. A worker touches its own run and nothing else."""

    number: int  # goes up with each run in the process
    port: int  # read back from the socket
    url: str  # f"http://127.0.0.1:{port}/mcp"
    sock: socket.socket | None
    server: Any  # the uvicorn.Server, or None
    worker: threading.Thread | None  # daemon, named f"mcp-server-{number}"
    stop_requested: bool  # mcp_stop() was called for it
    abandoned: bool  # the join timed out before the worker recorded its outcome
    outcome: str | None  # "stopped", "failed" or "cancelled", set by the worker when it ends
    detail: str | None  # the error it ended with, as text
    problem: str | None  # why this run is not serving, for the person

    def serving(self) -> bool: ...  # no stop request or outcome, worker alive, server started
    def release_logging(self) -> None: ...  # once, whoever calls it and however often


class McpServerMixin:  # added to Task 5's
    MCP_START_TIMEOUT = 5.0  # seconds to wait for the server to begin serving
    MCP_STOP_TIMEOUT = 3.0  # seconds to wait for the worker to end
    MCP_SHUTDOWN_TIMEOUT = 2  # uvicorn's timeout_graceful_shutdown

    _mcp_run: _Run | None

    @property
    def mcp_url(self) -> str | None: ...  # the URL while this application is serving, else None
    def mcp_status(self) -> list[str]: ...  # lines for the person; see step 4
    def _mcp_asgi_app(self) -> Any: ...  # the SDK's application with the three tools; a seam for tests
```

- [ ] **Step 1: Add the dependency group.** In `pyproject.toml`, in `[dependency-groups]`, in
      alphabetical order (after `docs`):

```toml
# What the examples need and cmd2 does not. Not installed by default: "uv run --group examples ...".
examples = ["mcp>=2"]
```

Leave `default-groups` as it is. Run `uv lock`, then `uv sync --group examples`.

Expected: `uv lock` adds `mcp` and what it brings in, and changes no other package's version.
`uv run python -c "import mcp, uvicorn"` succeeds.

- [ ] **Step 2: Write the test helpers**

```python
@pytest.fixture
def sdk() -> None:
    """Skip a test where the MCP SDK is not installed, unless this run exists to run it."""
    if os.environ.get("CMD2_EXAMPLE_TESTS_NEED_SDK"):
        import mcp  # noqa: F401  (a failure here fails the test: the CI job of Task 10 sets the variable)
        import uvicorn  # noqa: F401

        return
    pytest.importorskip("mcp")
    pytest.importorskip("uvicorn")


CLIENT = """
import asyncio, json, sys
from mcp import Client


async def main(url, tool, arguments):
    async with Client(url) as client:
        if not tool:
            return [
                {
                    "name": found.name,
                    "read_only": found.annotations.read_only_hint,
                    "open_world": found.annotations.open_world_hint,
                    "has_output_schema": bool(found.output_schema),
                }
                for found in (await client.list_tools()).tools
            ]
        result = await client.call_tool(tool, arguments)
        return {
            "is_error": result.is_error,
            "structured": result.structured_content,
            "text": [getattr(part, "text", None) for part in result.content],
        }


print(json.dumps(asyncio.run(main(sys.argv[1], sys.argv[2], json.loads(sys.argv[3])))))
"""


def ask(url: str, tool: str = "", arguments: dict[str, Any] | None = None) -> Any:
    """List the tools, or call one, from a process of its own, and return what it printed.

    A process, so that the client's own logging (its HTTP library logs each request at INFO) is not in
    the application's process, where the tests measure what the server logs; and so that the deadline
    is real, and it can be called from inside prompt-toolkit's running event loop.
    """
    done = subprocess.run(
        [sys.executable, "-c", CLIENT, url, tool, json.dumps(arguments or {})],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(done.stdout)


def run_without_sdk(body: str) -> subprocess.CompletedProcess[str]:
    """Run code in a fresh interpreter in which the SDK cannot be imported, installed or not.

    A fresh one, because hiding ``mcp`` in a process which has already imported it leaves its
    submodules importable. The example is loaded as ``ex`` before the code runs.
    """
    preamble = (
        "import sys\n"
        "sys.modules['mcp'] = None\n"
        "sys.modules['uvicorn'] = None\n"
        "import importlib.util, json, logging\n"
        "import cmd2\n"
        f"spec = importlib.util.spec_from_file_location('ex', {str(EXAMPLE)!r})\n"
        "ex = importlib.util.module_from_spec(spec)\n"
        "sys.modules['ex'] = ex\n"
        "spec.loader.exec_module(ex)\n"
    )
    return subprocess.run([sys.executable, "-c", preamble + body], capture_output=True, text=True, timeout=60, check=False)


def can_bind(port: int) -> bool:
    """Whether the port can be bound again at once, the way the example binds it."""
    try:
        socket.create_server(("127.0.0.1", port)).close()
    except OSError:
        return False
    return True


@pytest.fixture
def serving(sdk: None) -> Iterator[Any]:
    """A RebuildApp serving on a port the system chose; stopped afterwards."""
    app = RebuildApp(mcp_port=0)
    app.mcp_start()
    assert app.mcp_url is not None, app.mcp_status()
    yield app
    app.mcp_stop()
```

- [ ] **Step 3: Write the failing tests**

```python
def test_serves_three_read_only_tools(serving) -> None:
    tools = {tool["name"]: tool for tool in ask(serving.mcp_url)}
    assert set(tools) == {"list_commands", "describe_command", "list_shortcuts_aliases_macros"}
    for tool in tools.values():
        assert (tool["read_only"], tool["open_world"], tool["has_output_schema"]) == (True, False, True)


def test_tools_return_what_the_snapshot_holds(serving) -> None:
    listed = ask(serving.mcp_url, "list_commands")
    assert listed["is_error"] is False
    assert listed["structured"] == as_json(ex.answer_list_commands(serving.mcp_snapshot))
    described = ask(serving.mcp_url, "describe_command", {"command": "help"})
    assert described["structured"] == as_json(ex.answer_describe_command(serving.mcp_snapshot, "help"))
    tables = ask(serving.mcp_url, "list_shortcuts_aliases_macros")
    assert tables["structured"] == as_json(ex.answer_tables(serving.mcp_snapshot))


def test_describe_command_preserves_a_nonfinite_default_over_mcp(sdk) -> None:
    class LimitApp(RebuildApp):
        limit_parser = cmd2.Cmd2ArgumentParser()
        limit_parser.add_argument("--limit", type=float, default=float("inf"))

        @cmd2.with_argparser(limit_parser)
        def do_budget(self, args: argparse.Namespace) -> None:
            """Show the limit."""

    app = LimitApp(mcp_port=0)
    try:
        app.mcp_start()
        result = ask(app.mcp_url, "describe_command", {"command": "budget"})
        assert result["is_error"] is False
        [argument] = result["structured"]["description"]["arguments"]
        assert (argument["name"], argument["default"]) == ("limit", "inf")
    finally:
        app.mcp_stop()


def test_describing_an_unknown_command_is_a_tool_error_which_names_what_exists(serving) -> None:
    result = ask(serving.mcp_url, "describe_command", {"command": "nonesuch"})
    assert result["is_error"] is True
    assert "help" in result["text"][0]


def test_the_next_call_shows_a_command_set_which_a_command_registered(serving) -> None:
    before = ask(serving.mcp_url, "list_commands")["structured"]
    serving.onecmd_plus_hooks("load")
    after = ask(serving.mcp_url, "list_commands")["structured"]
    assert after["generation"] == before["generation"] + 1
    assert "extra" in json.dumps(after)
    assert "extra" not in json.dumps(before)


def test_a_request_from_another_origin_is_refused(serving) -> None:
    request = urllib.request.Request(
        serving.mcp_url,
        data=b'{"jsonrpc":"2.0","id":1,"method":"tools/list"}',
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Origin": "https://example.com",
        },
    )
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(request, timeout=10)
    assert 400 <= refused.value.code < 500


def test_stopping_ends_the_worker_frees_the_port_and_writes_nothing(sdk, capfd) -> None:
    before = logging_state()
    app = RebuildApp(mcp_port=0)
    app.mcp_start()
    run = app._mcp_run
    ask(app.mcp_url, "list_commands")
    app.mcp_stop()
    assert not run.worker.is_alive()
    assert (run.outcome, run.stop_requested, run.abandoned) == ("stopped", True, False)
    assert can_bind(run.port)
    assert app.mcp_url is None
    assert logging_state() == before
    assert capfd.readouterr() == ("", "")
    app.mcp_stop()  # again: nothing


def test_cmdloop_run_twice_serves_both_times(sdk) -> None: ...
def test_an_inner_cmdloop_starts_no_second_server_and_leaves_the_first_serving(sdk) -> None: ...
def test_a_second_application_on_the_same_port_warns_and_runs_without_a_server(serving, capsys) -> None: ...
def test_a_replacement_binds_at_once_while_a_client_is_still_connected(sdk) -> None: ...
def test_a_port_which_is_not_a_port_is_a_warning(sdk, capsys) -> None: ...  # Review Focus 2
def test_without_the_sdk_the_application_warns_and_carries_on() -> None: ...
def test_a_start_which_fails_part_of_the_way_is_undone(step: str, sdk, capsys) -> None: ...  # parametrized
def test_ctrl_c_part_of_the_way_through_a_start_is_undone_by_the_loop(sdk) -> None: ...
def test_nothing_is_published_at_a_continuation_prompt_as_a_client_sees_it(sdk) -> None: ...
def test_status_lines(serving) -> None: ...
```

`as_json(value)` is `dataclasses.asdict()` with every tuple turned into a list, recursively. In the
rows below, "a probe" is a call of `ask()`, and its answer is the `"structured"` part of what
`ask()` returns. What the ten tests above with no body assert:

| Test                                                                                                | What it does                                                                                                                                                                                                                                                                                                                                                                                              | Asserts                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| --------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test_cmdloop_run_twice_...`                                                                        | One application with a fixed free port; a command `probe` which stores `ask(self.mcp_url, "list_commands")`; `cmdloop()` twice, input not a terminal, `probe` then `quit`                                                                                                                                                                                                                                 | Both probes got an answer; the two `_Run`s are different objects with different numbers; the port can be bound after the second                                                                                                                                                                                                                                                                                                                                                                 |
| `test_an_inner_cmdloop_...`                                                                         | The `inner` command of Task 5, with `probe` run inside the inner loop and again after it                                                                                                                                                                                                                                                                                                                  | One `_Run` for the whole of it; both probes answered; `mcp_url` was the same throughout                                                                                                                                                                                                                                                                                                                                                                                                         |
| `test_a_second_application_on_the_same_port_...`                                                    | A second `RebuildApp(mcp_port=serving._mcp_run.port)`, `mcp_start()`                                                                                                                                                                                                                                                                                                                                      | Its `mcp_url` is `None`; exactly one warning, which contains the port number; the first still answers; the second's `mcp_status()` says there is no server and why                                                                                                                                                                                                                                                                                                                              |
| `test_a_replacement_binds_at_once_...`                                                              | Start on a free port; open a raw TCP connection to it and keep it open; `mcp_stop()`; at once start a second application on the same port                                                                                                                                                                                                                                                                 | The second serves and answers. **No `skipif`.** On Windows a failure here is a finding to record in the stage notes and report (spec 6.5, "The socket")                                                                                                                                                                                                                                                                                                                                         |
| `test_a_port_which_is_not_a_port_...`                                                               | `RebuildApp(mcp_port=70000)`, and `-1`; `mcp_start()`                                                                                                                                                                                                                                                                                                                                                     | No exception; `mcp_url` is `None`; one warning containing the number; `logging_state()` is as before                                                                                                                                                                                                                                                                                                                                                                                            |
| `test_without_the_sdk_...`                                                                          | `run_without_sdk()` with code which defines `class App(ex.McpServerMixin, cmd2.Cmd)`, takes the handlers, level and `propagate` of the root logger, `uvicorn` and `mcp`, calls `App(mcp_port=0, allow_cli_args=False).mcp_start()`, and prints as JSON the URL, the number of commands in the snapshot, the first status line, and whether the logging is as it was. No `sdk` fixture: it runs everywhere | The process exits with 0; the URL is `None`; the snapshot has commands; `MCP server not started` is in its standard error exactly once, with `--group examples`; the status line starts `No MCP server`; the logging is as it was                                                                                                                                                                                                                                                               |
| `test_a_start_which_fails_part_of_the_way_...`                                                      | Parametrized over the step which raises `RuntimeError("part way")`: `_mcp_asgi_app()`; `uvicorn.Server` (replaced in the `uvicorn` module); and `threading.Thread.start`, replaced by one which raises only for a thread whose name starts `mcp-server-`. `RebuildApp(mcp_port=0).mcp_start()`                                                                                                            | No exception; exactly one warning, which holds `part way`; `can_bind()` of the run's port at once; `ex._shared_logging.holds == 0` and `logging_state()` is as before, at once and not after a wait; `mcp_url` is `None`; the first line of `mcp_status()` starts `No MCP server` and holds `part way`; the run's `worker` is `None`                                                                                                                                                            |
| `test_ctrl_c_part_of_the_way_through_a_start_...`                                                   | `_mcp_asgi_app()` raises `KeyboardInterrupt`, which is after the socket is bound and the logging is held; `cmdloop()` inside `pytest.raises(KeyboardInterrupt)`                                                                                                                                                                                                                                           | The interrupt reaches the caller; cleanup from the start and the outer loop releases the hold just once; `can_bind()` of the run's port; `ex._shared_logging.holds == 0`; `logging_state()` is as before                                                                                                                                                                                                                                                                                        |
| `test_nothing_is_published_at_a_continuation_prompt_as_a_client_sees_it` (pipe; skipped on Windows) | Task 5's continuation-prompt test, with an override of `pre_prompt()` which stores `ask(self.mcp_url, "list_commands")["structured"]`                                                                                                                                                                                                                                                                     | The answer taken at the continuation prompt has the generation from before `outer` and does not hold `gated`; the one at the prompt after `outer` has a later generation and does not hold `gated` either                                                                                                                                                                                                                                                                                       |
| `test_status_lines`                                                                                 | `mcp_status()` while serving; again after `_mcp_build` is replaced by one which raises `RuntimeError("a defect")` and a command is run; again after the real one is put back and a command is run; and again after `mcp_stop()`                                                                                                                                                                           | While serving, the first line is `Serving http://127.0.0.1:<port>/mcp` and another line starts `Description <generation>, built ` and ends `<n> commands in <m> categories`. After the failed build there is also a line which starts `The description is out of date` and holds `a defect`, the generation shown is unchanged, and the first line is still `Serving ...`. After the build which succeeded that line is gone. After the stop, the first line is `No MCP server: it was stopped` |

- [ ] **Step 4: Run them to see them fail**

Run: `uv run --group examples pytest tests/test_example_mcp_server.py --no-cov`.

Expected: FAIL, the first with `AssertionError` from the `serving` fixture, because `mcp_url` is
`None`.

- [ ] **Step 5: Implement `_Run`, `mcp_start()`, `mcp_stop()`, `mcp_url`, `mcp_status()` and
      `_mcp_asgi_app()`**

`mcp_start()` never raises an `Exception`. In this order:

1. `self._mcp_rebuild()`. If `self.mcp_port is None`, or the current run is serving, return. Clean
   up a previous inactive run before replacing it. A run whose stop was already requested can be
   replaced while its worker finishes. That worker uses only its old run.
2. **Record the attempt before anything can fail:** make the `_Run` (the next number, the port asked
   for, no socket, no server, no worker) and assign it to `self._mcp_run`. From here on, whatever
   goes wrong, the status has a run to report and `mcp_stop()` has a run to undo.
3. Everything below is inside one `try`. On `Exception`, set `run.problem` (the text below), call
   `self.mcp_stop()`, and warn. On `KeyboardInterrupt`, clean up the recorded attempt and re-raise.
   This also covers an application which calls `mcp_start()` directly. The outer loop's subsequent
   stop is idempotent.
4. Import `uvicorn`, `mcp.server.MCPServer`, `mcp.types.ToolAnnotations` and
   `mcp.server.mcpserver.exceptions.ToolError`, here and not at the top of the file. For an
   `ImportError` the reason says how to install: `uv sync --group examples`.
5. `_shared_logging.take()` for the run, before anything of the server can log. The run remembers
   that it holds it, so that `run.release_logging()` does nothing for a run which never took it.
6. `run.sock = socket.create_server((HOST, self.mcp_port))`; read the port back from the socket into
   `run.port` and `run.url`.
7. `app = self._mcp_asgi_app()`;
   `uvicorn.Config(app, log_config=None, timeout_graceful_shutdown=self.MCP_SHUTDOWN_TIMEOUT)`;
   `run.server = uvicorn.Server(config)`.
8. Make the daemon thread named `mcp-server-<number>`. On the main thread, defer SIGINT across
   **both** `worker.start()` and `run.worker = worker`. If launch raises before creating a thread,
   leave the field empty. If Ctrl-C arrives during launch, complete the assignment before delivering
   it. A worker which starts and exits immediately is still recorded and can be joined.
9. Wait until `run.server.started`, or the worker has ended, or `MCP_START_TIMEOUT` has passed,
   polling every few hundredths of a second. If the run is not serving, raise, with the reason: the
   worker's `detail` if it has ended, else that the server did not start within the timeout.

**Deferring SIGINT.** Use a main-thread context manager for the short ownership transfers in steps
5, 6 and 8. Save the current SIGINT handler. If callable, temporarily replace it with one that
records the first pending interrupt, restore the saved handler in a `finally`, then invoke it with
the saved signal and frame if an interrupt arrived. Preserve `SIG_IGN` and `SIG_DFL` as installed.
Keep imports, server construction, the wait for readiness and joins outside these sections.
`sigint_protection` alone cannot protect the first launch because cmd2 installs its handler later.

**The worker's target** calls `run.server.run(sockets=[run.sock])` and catches `BaseException`,
including `SystemExit`. Once that call ends, take the run's lock and publish `detail` and `outcome`
together. This is the completion decision used by the timed join below. Record:

- `"cancelled"` if `run.abandoned` is set when it ends, whatever was raised, with the error kept in
  `detail`
- else `"failed"` if anything was raised or the server returned before starting (give the reason in
  `detail`)
- else `"stopped"`

Drop the lock and call `run.release_logging()` in a `finally` as the worker's last act. Recording
completion and releasing logging have different purposes. A worker can pause between them.

**The warning,** once for each failed start, through `self.pwarning()`:
`MCP server not started on port <port>: <why>. Continuing without it.` The same text is the run's
`problem`.

**`mcp_stop()`** undoes what the current run acquired. With no run, or after a completed stop, it
returns. Otherwise use a `finally` around the join so an interrupt during the wait still reaches the
socket and logging cleanup:

1. Set `run.stop_requested` under the run's lock. From that moment `run.serving()` is false and
   `mcp_url` returns `None`, even if Uvicorn still has `started=True`. Set the server's
   `should_exit` if there is a server.
2. Join a launched worker for `MCP_STOP_TIMEOUT` outside the lock. In the cleanup after that wait,
   take the same run lock the worker uses to publish its outcome. If the worker is still alive **and
   its outcome is still pending**, set `abandoned`. If completion won the lock first, keep the
   outcome it published. If abandonment won first, only the worker publishes the eventual
   `"cancelled"` outcome. Read these fields together under that lock for status. Never hold it
   across a join.
3. Close the socket, if there is one, whatever the worker is doing.
4. If there is no worker, or it has ended: `run.release_logging()`. Otherwise leave that to the
   worker, which calls it as its last act.

| The state `mcp_stop()` finds                                                               | What there is to undo                                                             |
| ------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------- |
| The run is recorded and nothing else (the import failed)                                   | Nothing                                                                           |
| The logging is held, no socket (the bind failed)                                           | The hold on the logging                                                           |
| A socket, no server or no worker (construction failed, or the thread could not be started) | The socket and the hold                                                           |
| A worker which ended before it served                                                      | The socket, which `uvicorn` never took, and the hold if the worker has not let go |
| A worker still alive after the wait                                                        | Abandon if its outcome is pending; close the socket; the worker releases logging  |
| A server which is serving                                                                  | It is asked to stop and joined; the socket is closed; the hold is let go          |

The run stays in `_mcp_run` after it is stopped, so that `mcp_status()` can say what became of it. A
new start replaces it.

`_mcp_asgi_app()` constructs
`MCPServer(self.mcp_name, instructions=INSTRUCTIONS, version=<cmd2's version>)` inside
`_root_logger_left_alone()`, registers the three tools with
`@server.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))`, and returns
`server.streamable_http_app(host=HOST, json_response=True, stateless_http=True)`. Each tool is a
plain `def` which reads `self.mcp_snapshot` **once**, into a local, and returns the answer made from
it. `describe_command` turns `UnknownCommandError` into `ToolError(str(error))`. Each tool's
docstring is its description for the model; `describe_command`'s says that a path with spaces, such
as `server add`, names a subcommand.

`INSTRUCTIONS` says, in the builder's words (spec 6.4): this server describes the commands of an
interactive application which a person is using; it cannot run them; answer with a command line for
the person to type; call `list_commands` first and `describe_command` before giving arguments; the
description may be one command old.

`mcp_status()` returns lines made from the current run and the mixin's own state, never from log
records:

- `Serving <url>` requires a current run with a live worker, a started server, no stop request and a
  pending outcome. Otherwise return `No MCP server: <why>`. Prefer the recorded startup problem,
  then a worker failure and its detail, then an explicit stop. For a worker which returned on its
  own, report its recorded outcome. With no run, report `--no-mcp was given` or
  `it has not been started` as appropriate.
- when `run.abandoned`: `The worker of run <number> was cancelled`, and whether it has ended, from
  the worker itself and the `outcome` it recorded
- `Description <generation>, built <HH:MM:SS>: <n> commands in <m> categories`, and the number of
  commands which could not be described, if any
- when `mcp_build_error` is set:
  `The description is out of date: the last rebuild failed: <mcp_build_error>`
- only if there are any, the heading
  `Recent log records from every MCP server this process has run:` and under it the last few of
  `_shared_logging.records()`, each with its time, its thread's name and its message

- [ ] **Step 6: Run the tests to see them pass**

Run: `uv run --group examples pytest tests/test_example_mcp_server.py --no-cov`

Expected: all pass. Then run it without the group, `uv run pytest tests/test_example_mcp_server.py`
`--no-cov` in an environment synced without it (`uv sync`): the SDK tests are skipped and the rest
pass.

- [ ] **Step 7: Run `make check`, then commit**

```bash
git add pyproject.toml uv.lock examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Serve the description over MCP from a worker thread beside the prompt"
```

### Task 8: the server, when it fails to start, and two runs alive at once

These are the cases which the design reviews found. Each of them was a defect in an earlier revision
of the design (spec 6.5 and section 7).

**Files:**

- Modify: `examples/mcp_server.py` (part 2), only where a test finds a fault
- Test: `tests/test_example_mcp_server.py`

**Interfaces:**

- Consumes: everything of Task 7, and `logging_state()`, `ask()`, `can_bind()`.

- [ ] **Step 1: Write two test applications which fail to start**

```python
class FailsAtOnce(RebuildApp):
    """Its server fails its startup, so uvicorn ends with SystemExit and never takes the socket."""

    def _mcp_asgi_app(self) -> Any:
        from starlette.applications import Starlette

        @contextlib.asynccontextmanager
        async def lifespan(_: Starlette) -> AsyncIterator[None]:
            raise RuntimeError("the startup failed")
            yield

        return Starlette(lifespan=lifespan)


class StartsTooSlowly(RebuildApp):
    """Its server's startup is held until the test lets it go, past both of the main thread's waits."""

    MCP_START_TIMEOUT = 0.3
    MCP_STOP_TIMEOUT = 0.3

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.hold = threading.Event()

    def _mcp_asgi_app(self) -> Any:
        app = super()._mcp_asgi_app()
        inner = app.router.lifespan_context

        @contextlib.asynccontextmanager
        async def lifespan(starlette: Any) -> AsyncIterator[None]:
            while not self.hold.is_set():  # a sleep, so the worker's event loop is not blocked
                await asyncio.sleep(0.01)
            async with inner(starlette):
                yield

        app.router.lifespan_context = lifespan
        return app
```

If the SDK's application does not take its lifespan this way, hold the startup by whatever means
does, and say in the stage notes what was used. What matters is that the worker is alive, has not
begun serving, and resumes when the test says.

- [ ] **Step 2: Write the tests**

Each test takes the `sdk` fixture. `capfd` is used wherever "nothing was written" is asserted. A
fixture, `no_thread_exceptions`, sets `threading.excepthook` to one which records its calls, and
asserts after the test that there were none.

**A held worker is never left for the next test.** Every test which starts a `StartsTooSlowly` gets
it from this fixture, or releases and joins the worker in a `finally` of its own in the same way.
Without that, a test which failed half way would leave a worker holding the process's logging, and
the tests after it would fail for a reason which is not theirs.

```python
@pytest.fixture
def given_up_on(sdk: None) -> Iterator[Any]:
    """A StartsTooSlowly whose start was given up on, with its worker still held."""
    app = StartsTooSlowly(mcp_port=0)
    app.mcp_start()
    worker = app._mcp_run.worker
    try:
        yield app
    finally:
        app.hold.set()
        worker.join(timeout=30)
        assert not worker.is_alive()
```

| Test                                                               | What it does                                                                                                                                                                                                             | Asserts                                                                                                                                                                                                                                                                                             |
| ------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test_a_server_which_fails_at_once`                                | `FailsAtOnce(mcp_port=0).mcp_start()`                                                                                                                                                                                    | One warning; the worker has ended with `outcome == "failed"`; `can_bind(port)`; the first line of `mcp_status()` starts `No MCP server` and holds the reason; `logging_state()` is as before; nothing on standard output or standard error but the warning; no thread exception                     |
| `test_a_server_which_starts_too_slowly_is_given_up_on`             | `StartsTooSlowly(mcp_port=0).mcp_start()`                                                                                                                                                                                | One warning; the worker is **still alive**; `can_bind(port)` at once; `mcp_status()` says there is no server; **`logging_state()` is not yet as before** (the worker still holds the logging)                                                                                                       |
| `test_the_worker_which_was_given_up_on_ends_quietly_when_released` | The same, then `app.hold.set()` and join the worker                                                                                                                                                                      | The worker ended; `outcome == "cancelled"`, with the error it met kept in `detail`; no thread exception; nothing on standard error; `can_bind(port)` still; `mcp_status()` still says there is no server and now says the worker was cancelled; `logging_state()` is as before                      |
| `test_two_runs_alive_at_once_first_ends_first`                     | A root handler which records; `StartsTooSlowly` is given up on with its worker held; a second, ordinary application starts and serves; a request; release the first worker and join it; another request; stop the second | No record from `uvicorn` or `mcp` reached the root handler at any point; the second answered both requests; after the first worker ended and while the second served, `propagate` was still off on both library loggers; when both have ended `logging_state()` is as it was before the first start |
| `test_two_runs_alive_at_once_second_ends_first`                    | The same, but the second application is stopped before the first worker is released                                                                                                                                      | While the first worker is still held, `propagate` is still off; when it has ended `logging_state()` is as before                                                                                                                                                                                    |
| `test_status_of_one_run_is_not_changed_by_another_runs_error`      | As the first of the two above; take `mcp_status()` of the second application after the first worker has ended                                                                                                            | Its first line is still `Serving ...`; if the error which the released worker logged appears, it is below the heading `Recent log records from every MCP server this process has run:`, on a line which holds the first worker's thread name, `mcp-server-<number>`                                 |

One more, because rule 1 of the logging (spec 6.5) asks the builder to find whether any library
other than `uvicorn` and `mcp` logs: `test_no_other_library_logs_at_info_or_above`. With a recording
handler on the root logger and the root logger's level at `INFO` (both put back afterwards), serve a
request, stop, and run a start which fails at once. It asserts that the root handler received no
record at all. The request is made with `ask()`, so the client is in another process and what the
root handler sees is the server's side alone. If it receives a record, look at which code logged it
before changing anything: only a library which the **server** uses is added to `LIBRARY_LOGGERS`
(and to `WATCHED` in the tests), and the stage notes say which it was. A logger which the
application might use for itself is not silenced on the strength of this test.

Exercise these orderings explicitly. Use bounded `threading.Event` waits to establish which
operation happened first. Release every gate, stop the application and join its workers in a
`finally`. Keep a reference to the first run when a test replaces it.

- **Ctrl-C at launch.** In a subprocess, wrap the real `Thread.start()` for the named server worker.
  Call the original, then deliver `signal.raise_signal(signal.SIGINT)` on the main thread before the
  wrapper returns. Hold the ASGI startup past both waits. After `KeyboardInterrupt` reaches the
  caller, assert that the original SIGINT handler is restored, the launched worker belongs to the
  run, the port can be rebound, and that worker still holds the logging. Release it, join it, and
  check the final outcome and the original logger settings. Run through `cmdloop()` and through a
  direct `mcp_start()`. Keep Task 7's complementary test where `start()` raises before launching
  anything. Check handler restoration on that path too.
- **Abandonment wins.** Start a real server. Hold only its first ASGI lifespan shutdown after
  Uvicorn closes the listener. Stop it with a short join timeout. While its worker is alive and
  `server.started` remains true, assert `mcp_url is None`, status reports the stop, and the first
  run is abandoned with a pending outcome. Set this application's `mcp_port` to the first run's
  actual port and start it again. A client gets a reply on the same port both before and after the
  old worker is released. The old outcome becomes `"cancelled"`, the new run keeps its logging hold,
  and stopping it restores the original settings.
- **Completion wins.** Gate the worker just as it enters `release_logging()`, after publishing its
  ordinary `"stopped"` outcome and before taking the logging lock. Let the main thread's join expire
  there. The worker is alive, its hold remains, and `abandoned` stays false. Release it and assert
  that the outcome is unchanged and logging was restored exactly once.
- **Failure after readiness.** Gate Uvicorn's main loop, let `mcp_start()` return, then make that
  worker raise `RuntimeError("after startup")`. Join it before reading status. The URL is absent,
  the outcome is `"failed"`, and the first status line includes the recorded reason. A subsequent
  start cleans up the old listener and serves on the same port.

**Probe results, 2026-12-02.** On macOS 27.2.1 arm64, a standalone probe on Python 3.11.18 and
3.15.2 with MCP 2.3.0 and Uvicorn 0.55.0 exercised the launch handoff, both timeout orderings and a
worker failure after readiness. A replacement on the same port answered an MCP call before and after
the first worker finished. MCP also returned the expected strings for NaN, both infinities and a
nested infinite default. These runs exercised the proposed rules in isolation. The tests above still
need to exercise the mixin on its supported platforms.

Then the logging, as one parametrized test over three starting states and three ways a run ends,
nine cases, each comparing `logging_state()` before the start with after the end (after the held
worker has been released and has ended, for the slow one):

```python
@pytest.mark.parametrize("ending", ["stopped", "failed at once", "started too slowly"])
@pytest.mark.parametrize(
    "state", ["root handler on stderr at INFO", "root with no handler", "handlers the application attached"]
)
def test_logging_is_as_it_was(state: str, ending: str, sdk, capfd, no_thread_exceptions) -> None: ...
```

- **A root handler on standard error at `INFO`:** while a request is served, nothing from the
  libraries is written by that handler; a message the application logs itself still is.
- **A root logger with no handler:** after the start it still has none and its level is unchanged; a
  request served, and each kind of failed start, write nothing to standard error, so nothing fell
  through to Python's handler of last resort.
- **A handler attached to `mcp.server.streamable_http_manager` and another to `uvicorn.access`:**
  both are still attached while the server runs and after it stops, neither logger's list of
  handlers was emptied, and the first received the records logged there while a request was served.

Each state is set up and taken down by the test itself, so the next test starts from what pytest
left.

- [ ] **Step 3: Run them**

Run: `uv run --group examples pytest tests/test_example_mcp_server.py --no-cov`.

Expected: these are tests of behavior which Task 7 was written to have, so some may pass at once.
**For each which passes at once, break the code it guards and see it fail, then put the code back:**

- remove the `except BaseException` of the worker's target: the "fails at once" and "released" tests
  must fail on the thread exception
- remove the closing of the socket from `mcp_stop()`: `can_bind()` must fail after "fails at once"
- make `mcp_stop()` release the logging even when the worker is alive: "not yet as before" and the
  two-runs tests must fail
- pass `access_log=False` to `uvicorn.Config`: the "handlers the application attached" cases must
  fail

For the new lifecycle cases, deliver SIGINT with the deferral removed, ignore `stop_requested` in
`serving()`, and mark a live worker abandoned even after it published its outcome, one change at a
time. The launch, restart and completion-first tests respectively must detect those faults.

Record in the stage notes which tests failed under which change. A test which does not fail under
its change is not testing it: fix the test.

- [ ] **Step 4: Fix what the tests find,** one fault at a time, each with the test which showed it.
      Use superpowers:systematic-debugging for anything which is not obvious from the failure.

- [ ] **Step 5: Run everything, twenty times over, to find a race**

```sh
sh -c 'for run in $(seq 20); do
  uv run --group examples pytest tests/test_example_mcp_server.py --no-cov -q || exit 1
done' && echo "twenty runs passed"
```

Expected: `twenty runs passed`. The command exits with a failure at the first run which fails, and
does not print that line. A failure once in twenty is a defect, not a flake to retry. If one appears
only under load, the way to bring it out is to keep every processor busy while the loop runs.

- [ ] **Step 6: Run `make check`, then commit**

```bash
git add examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Test the server when it cannot start, and with two runs alive at once"
```

### Task 9: the demonstration application and `main()`

**Files:**

- Modify: `examples/mcp_server.py` (part 3, and the module docstring)
- Test: `tests/test_example_mcp_server.py`

**Interfaces:**

- Consumes: `McpServerMixin`, `DEFAULT_PORT` (Tasks 5 and 7).
- Produces:

```python
class BackupCommands(cmd2.CommandSet): ...  # registered by "plugin load backups"


class FleetConsole(McpServerMixin, cmd2.Cmd): ...  # the pretend fleet, all in memory


def main(argv: list[str] | None = None) -> int: ...
```

- [ ] **Step 1: Write the failing tests.** They check that the demonstration gives the describing
      code each kind of thing the spec lists (6.6), not what its commands print.

```python
@pytest.fixture
def fleet() -> Any:
    app = ex.FleetConsole(mcp_port=None, allow_cli_args=False)
    app.mcp_start()
    return app


def test_the_demonstration_is_described_without_an_error(fleet) -> None:
    snapshot = fleet.mcp_snapshot
    assert snapshot.error is None
    assert [command.name for command in snapshot.commands if command.error] == []
    assert_plain(snapshot)


def test_the_demonstration_has_every_kind_of_thing_to_describe(fleet) -> None:
    found = fleet.mcp_snapshot.descriptions
    categories = {command.category for command in fleet.mcp_snapshot.commands}
    assert {"Servers", "Deployments", "Plugins", "MCP"} <= categories
    assert {"server list", "server add", "server tag add"} <= set(found)
    deploy = {argument.name: argument for argument in found["deploy"].arguments}
    assert deploy["version"].required is True
    assert deploy["env"].choices == ("dev", "staging", "prod")
    assert deploy["env"].default == "dev"
    assert deploy["dry_run"].max_values == 0
    lines = next(argument for argument in found["logs"].arguments if argument.name == "lines")
    assert (lines.type, lines.flags) == ("int", ("-n", "--lines"))
    assert found["logs"].exclusive_groups == (ex.ExclusiveGroup(arguments=("follow", "since"), required=False),)
    restart = found["restart"].arguments[0]
    assert (restart.min_values, restart.max_values) == (1, 3)
    assert any(argument.dynamic_choices for description in found.values() for argument in description.arguments)
    assert [argument.name for argument in found["scale"].arguments] == ["service", "replicas"]
    assert found["note"].has_parser is False
    assert found["status"].has_parser is False
    assert "mcp status" in found


def test_the_demonstration_loads_and_unloads_a_command_set(fleet) -> None:
    before = {command.name for command in fleet.mcp_snapshot.commands}
    fleet.onecmd_plus_hooks("plugin load backups")
    loaded = {command.name for command in fleet.mcp_snapshot.commands}
    assert loaded > before
    fleet.onecmd_plus_hooks("plugin unload backups")
    assert {command.name for command in fleet.mcp_snapshot.commands} == before


def test_the_demonstration_disables_and_enables_a_category(fleet) -> None:
    fleet.onecmd_plus_hooks("maintenance on")
    assert "deploy" not in {command.name for command in fleet.mcp_snapshot.commands}
    fleet.onecmd_plus_hooks("maintenance off")
    assert "deploy" in {command.name for command in fleet.mcp_snapshot.commands}


def test_mcp_status_prints_the_status_lines(fleet) -> None:
    expected = fleet.mcp_status()  # before: the command sees this description, and its end publishes the next
    generation = fleet.mcp_snapshot.generation
    out, _ = run_cmd(fleet, "mcp status")
    assert out == expected
    assert out[0].startswith("No MCP server")
    assert fleet.mcp_snapshot.generation == generation + 1


def test_main_without_the_sdk_says_how_to_install_it() -> None:
    done = run_without_sdk("raise SystemExit(ex.main([]))\n")
    assert done.returncode not in (0, 2)
    assert "uv run --group examples examples/mcp_server.py" in done.stderr
    assert len(done.stderr.strip().splitlines()) == 1


def test_main_no_mcp_runs_without_a_server(monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("quit\n"))
    assert ex.main(["--no-mcp"]) == 0
    assert "No MCP server" in capsys.readouterr().out


def test_main_no_mcp_runs_where_the_sdk_is_missing() -> None:
    done = run_without_sdk("import io\nsys.stdin = io.StringIO('quit\\n')\nraise SystemExit(ex.main(['--no-mcp']))\n")
    assert (done.returncode, done.stderr) == (0, "")


def test_main_serves_on_the_port_it_is_given(sdk, monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("quit\n"))
    assert ex.main(["--mcp-port", "0"]) == 0
    assert "MCP server: http://127.0.0.1:" in capsys.readouterr().out


def test_main_refuses_a_port_which_is_not_a_number() -> None:
    with pytest.raises(SystemExit) as stopped:
        ex.main(["--mcp-port", "x"])
    assert stopped.value.code == 2
```

`run_cmd` is in `tests/conftest.py`, and `run_without_sdk()` is Task 7's. Only
`test_main_serves_on_the_port_it_is_given` needs the SDK. If `capsys` does not see the intro, which
cmd2 writes to the application's `stdout`, read it the way `run_cmd()` does and keep the assertion.

- [ ] **Step 2: Run them to see them fail**

Run:
`uv run --group examples pytest tests/test_example_mcp_server.py -k "demonstration or main or mcp_status" --no-cov`

Expected: FAIL with `AttributeError: ... has no attribute 'FleetConsole'`.

- [ ] **Step 3: Implement the demonstration.** Small, since it is there to be read. Servers,
      services and deployments are held in dictionaries on the application. No command does anything
      outside the process: each prints what it would have done, with `poutput()`. The commands, with
      the kind of thing each is there to show:

| Command                                                                                                          | Category    | Shows                                                                                                   |
| ---------------------------------------------------------------------------------------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------- |
| `server list`, `server add NAME [--region R]`, `server tag add NAME TAG [TAG ...]`, `server tag remove NAME TAG` | Servers     | Subcommands, one nested two deep; `NAME` of `server tag` has a choices provider over the pretend fleet  |
| `restart NAME [NAME ...]`, at most three                                                                         | Servers     | An `nargs` range, `nargs=(1, 3)`                                                                        |
| `deploy SERVICE --version V [--env {dev,staging,prod}] [--dry-run]`                                              | Deployments | A positional, a required option, `choices` with the default `dev`, a flag                               |
| `logs SERVICE [-n LINES] [--follow \| --since WHEN]`                                                             | Deployments | A `type` (`int`) with a default, and mutually exclusive options                                         |
| `scale SERVICE REPLICAS`                                                                                         | Deployments | `@with_annotated`                                                                                       |
| `note TEXT...`                                                                                                   | Servers     | `@with_argument_list`                                                                                   |
| `status`                                                                                                         | Servers     | A plain `do_*` command                                                                                  |
| `plugin load NAME`, `plugin unload NAME`, with `choices=["backups"]`                                             | Plugins     | A `CommandSet` registered and unregistered while running: `BackupCommands`, with `backup` and `restore` |
| `maintenance {on,off}`                                                                                           | Plugins     | `disable_category("Deployments", ...)` and `enable_category("Deployments")`                             |
| `mcp status`                                                                                                     | MCP         | The server's own command: prints `self.mcp_status()`                                                    |

`FleetConsole.__init__` sets the prompt to `fleet> ` and passes its arguments on. The intro is
printed in `preloop()`, which cmd2 calls after the mixin has started the server, so that it can give
the real address:

- serving: `Fleet console. MCP server: <url> (describes commands, never runs them)`
- not: `Fleet console. No MCP server: see "mcp status".`

`main()` parses `--mcp-port PORT` (an `int`, default `DEFAULT_PORT`) and `--no-mcp` with `argparse`,
and constructs
`FleetConsole(mcp_port=None if args.no_mcp else args.mcp_port, allow_cli_args=False)`, as
`examples/textual_tty_embed.py` does. Unless `--no-mcp` was given, it first imports `mcp` inside a
`try` (an `import`, not `importlib.util.find_spec()`, which raises `ValueError` and not
`ImportError` for the test's missing module), and on `ImportError` prints this one line to standard
error and returns 1, before the application exists:

```text
This example needs the MCP SDK: uv run --group examples examples/mcp_server.py (or pass --no-mcp to run without the server)
```

It returns what `cmdloop()` returns. The file ends with `if __name__ == "__main__":` and
`sys.exit(main())`.

- [ ] **Step 4: Write the module docstring.** A short version of sections 1 to 4 of the page (Task
      11): what the example is and that it never runs a command; that it needs cmd2 4.5.0 or later;
      how to run it (`uv run --group examples examples/mcp_server.py`) and the two switches; how to
      connect a client; at least one objective in English with the command line it should lead to;
      and a link to the page, `https://cmd2.readthedocs.io/en/latest/examples/mcp_server/`. Only the
      Inspector's command line is known to the spec; **leave the client lines out until Task 11 has
      run them,** and add them there.

- [ ] **Step 5: Run the tests to see them pass, and run it by hand once**

Run: `uv run --group examples pytest tests/test_example_mcp_server.py --no-cov`

Expected: all pass.

Run: `uv run --group examples examples/mcp_server.py`, type `mcp status`, `plugin load backups`,
`mcp status`, `quit`.

Expected: the intro gives `http://127.0.0.1:8765/mcp`; the second status shows more commands and a
later description than the first; the process ends at once.

- [ ] **Step 6: Run `make check`, then commit**

```bash
git add examples/mcp_server.py tests/test_example_mcp_server.py
git commit -m "Add the fleet console which demonstrates the MCP server, and its command line"
```

### Task 10: a CI job which installs the `examples` group

The proposal, for the maintainer to accept or change at review: a second job in
`.github/workflows/tests.yml`, on Linux and Windows, on the oldest and the newest Python. Windows is
there because nothing of this design has been verified on Windows, and Linux because only two socket
behaviors were.

**Files:**

- Modify: `.github/workflows/tests.yml`

- [ ] **Step 1: Add the job,** after `tests` and before `all-tests-passed`, with the same pinned
      actions, `permissions`, `defaults` and checkout options as `tests`:

```yaml
# The MCP server example is the one example with tests, and its tests of the server itself need
# the MCP SDK, which the test group does not install. This job installs it, so that they run
# somewhere on every pull request.
example-tests:
    strategy:
        matrix:
            os: [ubuntu-latest, windows-latest]
            python-version: ["3.11", "3.15"]
        fail-fast: false
    runs-on: ${{ matrix.os }}
    timeout-minutes: 10
    env:
        # With this set, a test which needs the SDK fails where the SDK is missing. It is not skipped.
        CMD2_EXAMPLE_TESTS_NEED_SDK: "1"
    steps:
        # ... check out, install uv, set up Python: as in the tests job ...
        - name: Install the project with the examples group
          run: uv sync --no-default-groups --group test --group examples
        - name: Run the example's tests
          run: >-
              uv run --no-default-groups --group test --group examples python -Xutf8 -m pytest
              tests/test_example_mcp_server.py --no-cov -rs
```

Add `example-tests` to the `needs` of `all-tests-passed` and to its failure condition, so that the
one required check covers it.

**In this job a missing SDK is a failure.** The `sdk` fixture of Task 7 imports the SDK outright
when `CMD2_EXAMPLE_TESTS_NEED_SDK` is set, so if the group was not installed, or the SDK cannot be
imported on that platform, every test which needs it fails and the job with it. `-rs` then lists
what was skipped for any other reason: on Linux the list must be empty, and on Windows it must hold
only the tests which use a prompt session on a pipe. Check this by running the job's two commands
locally with the variable set, once with the `examples` group and once without it (`--group test`
alone): the first passes, and the second fails and does not skip.

- [ ] **Step 2: Check the workflow.** Run `make check` (the YAML hooks) and
      `uvx zizmor .github/workflows/tests.yml`.

Expected: both pass, with nothing above what `zizmor` already reports for the file.

- [ ] **Step 3: Commit.** The job first runs when the branch is pushed, which waits for the
      maintainer. Its results are read in Task 11.

```bash
git add .github/workflows/tests.yml
git commit -m "Run the MCP server example's tests in CI with the MCP SDK installed"
```

### Task 11: the documentation page, the checks by hand, and the platforms

**Files:**

- Create: `docs/examples/mcp_server.md`
- Modify: `mkdocs.yml`, `docs/examples/index.md`, `examples/README.md`, `CHANGELOG.md`
- Modify: `examples/mcp_server.py` (the docstring's client lines)
- Create, in this repository:
  `plans/2026-12-01-mcp-server-example-stage-notes/<date>-stage2-example.md`

- [ ] **Step 1: Do the checks by hand on macOS, and write down what happened.** With the example
      running in a real terminal, record in the stage notes the terminal, the operating system and
      the versions of Python, `mcp`, `uvicorn` and each client, and for each line below the command
      and what was seen:

1. **MCP Inspector:**
   `npx @modelcontextprotocol/inspector --cli --transport http --server-url http://127.0.0.1:8765/mcp --method tools/list`.
   Expected: three tools.
2. **Claude Code:** `claude mcp add --transport http fleet http://127.0.0.1:8765/mcp`, then
   `claude mcp list`. The spec marks this _not verified_ with a plain `http://127.0.0.1` address. If
   it does not connect, record what it said, find the form which does, and document that one.
3. **The objectives.** Ask Claude Code each objective of the page's "Trying it" section (step 2
   below) and record its answer beside the command line expected. One of them is asked after
   `plugin load backups`, about a command which exists only then.
4. **The prompt is not disturbed.** While the Inspector's request is repeated in a loop from another
   terminal, type at the prompt and run `logs billing --follow` or another command which prints for
   a few seconds. Expected: nothing but the application's own output appears.
5. **Leaving.** `quit`, and `Ctrl-D` at the prompt, each end the process at once, and the port can
   be bound again immediately (start the example again at once). `Ctrl-C` at the prompt does not
   exit.
6. **A second copy on the same port** warns and runs without a server, and its `mcp status` says
   why.
7. **A client which stays connected while the application is quit and started again** works again
   without being told anything.
8. **Claude Desktop through `mcp-remote`:** try it. It goes on the page only if it was made to work.
   Otherwise the page says in one sentence that Desktop cannot reach a `localhost` server directly.

- [ ] **Step 2: Write `docs/examples/mcp_server.md`,** to `docs/doc_conventions.md`, at most 100
      characters a line, with these sections in this order (spec 6.8):

1. **What it is.** Two paragraphs.
2. **Running it.** From a checkout: `uv run --group examples examples/mcp_server.py`. That it needs
   cmd2 4.5.0. `--mcp-port` and `--no-mcp`. What the intro line means. Nothing about running it
   without a checkout: that is added when 4.5.0 is released (spec 6.7).
3. **Connecting an assistant.** One subsection for each client which step 1 made work, with the
   exact command which was run and how to check that it is connected. Every address is written with
   `127.0.0.1`, and the page says not to use `localhost` and why (the server listens on the IPv4
   address only).
4. **Trying it.** Four or five objectives in English, each with the command line it should lead to,
   covering a subcommand (`server tag add ...`), a required option (`deploy ... --version ...`), and
   a command which appears after `plugin load backups`. These are the ones step 1 asked.
5. **How it works.** The snapshot built on the main thread; the three moments, and that it is never
   rebuilt while a command is in progress; why; the three tools; what is in a command's description.
   A short excerpt of `build_snapshot()` or `describe_argument()`, with a link to the file.
6. **Using it in your own application.** The few lines which add `McpServerMixin` to a `Cmd`
   subclass, and what to change: the name (`mcp_name`), the port (`mcp_port`), and which commands to
   leave out (`mcp_leave_out`). What it asks: it comes before `cmd2.Cmd` in the bases; an
   application which overrides `cmdloop()`, `pre_prompt()` or `onecmd_plus_hooks()` calls `super()`
   there; an override of `pre_prompt()` which changes which commands exist or are visible does so
   **first** and calls `super().pre_prompt()` **last**, with a short example of the right order; an
   override of `onecmd_plus_hooks()` leaves the commands alone after `super()` returns; logging is
   set up before the loop starts; an application which does not use `cmdloop()` calls `mcp_start()`
   and `mcp_stop()` itself.
7. **Limits and safety.** Each of the nine limits of the spec's section 8, in the reader's terms.
   None may be left out.

- [ ] **Step 3: Add the entries**

- `mkdocs.yml`: `- examples/mcp_server.md` after `- examples/embedding_in_textual.md`.
- `docs/examples/index.md`: `- [MCP Server](mcp_server.md)` after the Textual line.
- `examples/README.md`: an entry in alphabetical order, like the Textual one, which says that it
  needs the `mcp` package from the `examples` dependency group and is not a cmd2 dependency.
- `CHANGELOG.md`, under `## 4.5.0 (TBD)`, Enhancements: the new example and its page, in the form of
  the entry for `textual_tty_toolbar.py` under 4.4.x.
- The example's docstring: the client lines which step 1 made work.

- [ ] **Step 4: Run the gates**

Run: `make check && make test && make docs-test`

Expected: all pass. Open the built page and read it through once: every command on it is one
recorded in step 1.

- [ ] **Step 5: Linux, by hand.** In a container with the checkout mounted (the image the toolbar
      harness uses has uv and Python 3.13):

```sh
docker run --rm -it -v "$PWD":/src -w /src \
  -e UV_PROJECT_ENVIRONMENT=/tmp/venv -e UV_LINK_MODE=copy -e SETUPTOOLS_SCM_PRETEND_VERSION=4.5.0 \
  ghcr.io/astral-sh/uv:python3.13-bookworm-slim \
  uv run --no-default-groups --group test --group examples python -m pytest tests/test_example_mcp_server.py --no-cov -rs
```

This command has not been run as written; adjust it until it runs and record what was run. Expected:
every test passes and none is skipped. Then, in the same image with `tmux`, lines 4 to 7 of step 1,
with the Inspector's request sent by `ask()` from a second pane if Node.js is not in the image.
Record it under "Linux" in the stage notes.

- [ ] **Step 6: Commit, then stop for the maintainer**

```bash
git add docs/examples/mcp_server.md mkdocs.yml docs/examples/index.md examples/README.md CHANGELOG.md examples/mcp_server.py
git commit -m "Document the MCP server example"
```

What is left needs the maintainer, and is not to be assumed done:

- **Pushing the branch and opening the pull request.** Its description carries the record of step 1
  and of step 5: what was run, on which platforms, with which versions, and what was not tried.
- **Reading the `example-tests` job on Linux and on Windows.** A failure on Windows is recorded in
  the stage notes with its output and put to the maintainer as a finding about the design on
  Windows: the socket (`socket.create_server()` does not set `SO_REUSEADDR` there), a restart with a
  client connected, and anything else. Whether to change the example, or to state a limit on the
  page, is the maintainer's decision.
- **Windows by hand,** on a real Windows machine: lines 1, 4, 5, 6 and 7 of step 1. Until it is
  done, the page says that the example has not been tried by hand on Windows.
- **Adding the way to run it without a checkout,** when 4.5.0 is released (spec 6.7). A small change
  of its own, tried then against the released package.

## How the plan was carried out

_Added on 2026-12-02. Everything above this section is the plan as it was written and revised. This
section records what was done with it._

**Subcommand lookup and rendering**
([cmd2 commit `dfb92d47`](https://github.com/python-cmd2/cmd2/commit/dfb92d47)).

- Append the subcommand's `typed` spelling to its parent's lookup path. This distinguishes the
  single subcommand in `report "list all"` from the nested subcommand in `report list all`.
  `list_commands` also returns the typed spellings.
- Use the child usage to construct the actual invocation. For a parser with a `user` positional
  before its subcommands, `owner alice -- -x` dispatches to the subcommand described by `owner -x`.
  A preceding positional can consume the end-of-options marker even when the child itself is named
  `--`. From-file expansion still happens before option parsing.
- When an argument in a child usage prefix has more than 1,000 choices, rebuild the prefix from the
  bounded display parser. Descendant usage and help then show the argument's metavar. Configure the
  formatter and its Rich console for 100 columns on the display copy. The rebuild leaves the process
  environment alone.
- Escape lone surrogate code points as printable text at the snapshot boundary. A default or alias
  containing an undecodable filesystem byte can then be returned in a UTF-8 MCP response.

On macOS, all 196 SDK-required example tests passed on Python 3.11.18 and 3.15.2. On 3.15.2 the full
suite passed with 3,426 tests and 3 skips, and both `make check` and `make docs-test` passed.

**Parser, snapshot, and server behavior at
[`db54d52d`](https://github.com/python-cmd2/cmd2/commit/db54d52d).**

- The choice limit applies only to arguments. The parser used to render help keeps its filtered
  subcommand list even when aliases take the number of names over the limit. For large or
  iterator-backed choices, `%(choices)s` renders as `(choices omitted)`. Usage keeps the metavar.
- When a summary falls back to a formatter-aware parser description, the parser's formatter renders
  it before the first line is taken. This also applies to subcommands. Argparse reserves `--` with
  every setting of `prefix_chars`, so a subcommand with that name needs a usable alias.
- Until a build succeeds, each distinct failure updates the error served to clients and advances the
  snapshot generation. After a successful build, clients keep the last good snapshot.
- The worker closes its listener on exit, including after a failure in Uvicorn's main loop. A fresh
  socket could bind the port before the application called stop or restart.
- The retry workflow counts jobs from both required matrices. A test failure in either prevents a
  retry, even if another job failed to acquire a runner. The selector was exercised locally with
  four combinations of job results. GitHub reads this workflow from the default branch.

On macOS with Python 3.15.2, `make check` and `make docs-test` passed. The full suite passed with
3420 tests and 3 skips. With the SDK required, all 190 example tests passed.

**Where the work is.** In cmd2, on the branch `mcp-server-example`, which was pushed on 2026-12-02
and opened as the draft pull request [#1855](https://github.com/python-cmd2/cmd2/pull/1855) into
`main`, at the maintainer's request. Its first commit, `0be9e03c`, is Stage 1 (Task 1). That commit
is also on the branch `public-command-category`, which has not been pushed. So, unlike the table
under "Stages, branches and pull requests", one pull request holds both stages for now, and Stage 1
has no pull request of its own. `main` had moved on to `d246881c` by then, with work for 4.4.5, and
the branch merges into it without a conflict.

**How.** Each task had a fresh implementer, then a separate reviewer, and a round of fixes when the
review found an Important problem. After Task 11, one more review covered the whole branch.

| Task | Commits                | What its review found                                                                                                                                              |
| ---- | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1    | `0be9e03c`             | Nothing to fix                                                                                                                                                     |
| 2    | `0e2ee942`, `17df5188` | C1 control characters and 8-bit escape sequences passed `plain_text()`; fixed in the second commit                                                                 |
| 3    | `0a70e0f2`             | Nothing to fix                                                                                                                                                     |
| 4    | `cb7c6957`             | Nothing to fix                                                                                                                                                     |
| 5    | `5b87e771`             | Nothing to fix                                                                                                                                                     |
| 6    | `75645a0f`             | Nothing to fix                                                                                                                                                     |
| 7    | `79273523`             | Nothing to fix; four small faults were carried into Task 8, which fixed them                                                                                       |
| 8    | `72b0e1b7`, `e86ffc69` | One test left a malformed log record which broke another test run after it; fixed in the second commit                                                             |
| 9    | `da4296a3`             | Nothing to fix                                                                                                                                                     |
| 10   | `b1c7b922`             | Nothing to fix                                                                                                                                                     |
| 11   | `c27bfe27`             | Nothing to fix                                                                                                                                                     |
| 12   | `1db209a4`             | The code is right on every path the reviewer traced. One test gave its short join to the ordinary stop of a second run too, and could fail under load; being fixed |

Task 12 was added. It is the revision of 2026-12-02, below.

**Where the work departed from the plan.** Each departure was decided while the plan was carried
out, for the reason given.

- Every commit was preceded by `make check`, `make test` and `make docs-test`, though Stage 2's
  commit steps name only `make check`. cmd2's `CLAUDE.md` asks for all three.
- `uv.lock` is not committed, though Task 7 says to commit it. cmd2's `.gitignore` ignores it.
  Sections 6.2 and 6.7 of the spec are wrong to say that it is updated.
- The start checks for the SDK by importing `mcp.server.mcpserver`, which only version 2 has, and
  `uvicorn`. It does not use the unused imports which Task 7 gives, since ruff's F401 refuses them.
- Steps 4 to 9 of the start are in a helper, `_mcp_start_serving(run)`. Ruff's TRY301 refuses a
  `raise` inside the `try` which catches it.
- Each broad `except` which the design requires carries `# noqa: BLE001` with its reason. The
  maintainer chose this on 2026-12-02, over an ignore in `ruff.toml`.
- Part 1 reads argparse's `_choices_actions` and a parser's `_mutually_exclusive_groups`. argparse
  has no public way to read the help a subcommand was added with, or a parser's exclusive groups.
  The rule of public names only is taken to be about cmd2's names.
- `_Run.serving()` also requires that no stop was requested. The revision of 2026-12-02 then made
  this the rule.
- Most of Task 8's tests of a slow start start and stop their own application in a `finally`, and do
  not use the `given_up_on` fixture. pytest 9.2 adds its capture handlers at each phase of a test,
  so a comparison of logging which spans a fixture's setup and the test's body cannot be relied on.
- The checks by hand of Task 11 (steps 1 and 5) were done by the session which carried out the plan,
  with a script which drives a real terminal, since an implementer cannot do them. The page was
  written from what they recorded, which is in the
  [stage notes](2026-12-01-mcp-server-example-stage-notes/2026-12-02-stage2-example.md).
- The MCP Inspector's command line is
  `npx @modelcontextprotocol/inspector@latest --cli http://127.0.0.1:8765/mcp --method tools/list`.
  Version 2.17.0 refuses the form which spec section 3 and Task 11 give
  (`--transport http --server-url ...`) with `missing required argument 'target'`.
- Claude Desktop through `mcp-remote` (check 8) was not tried, since that means changing the Desktop
  application's configuration. The page says that it was not tried, in place of the plan's sentence
  about why Desktop cannot reach the server directly.
- Task 9's two small findings on the module's docstring were fixed in Task 11, which rewrote those
  lines anyway.
- In Task 12, `test_an_exception_which_escapes_the_loop_still_stops_once` keeps the fixture which
  puts back the signal handlers that cmd2 installs, and is not moved into a subprocess as the
  revised Task 5 says. Both exist for the same reason, and Task 5's reviewer found the fixture
  enough.

**The revision of 2026-12-02.** The spec and this plan were revised (commit `d15b99e` of this
repository) after Tasks 1 to 11 were built. It was built as Task 12, in one commit, `1db209a4`:

- An infinite or NaN default is described by its `repr`, not sent as JSON `null`.
- `mcp_start()` undoes a start which Ctrl-C interrupts, then raises the interrupt again, also when
  an application calls it directly.
- SIGINT is deferred while a start takes its hold on the logging, binds its socket, and starts and
  records its worker.
- The worker records its outcome and its detail under the run's lock. A stop marks a worker
  abandoned only if its outcome is still pending, under the same lock.
- A run serves only while its outcome is pending. The status gives, in this order, the problem at
  the start, a failure of the worker with its detail, a stop, and the worker's own outcome.
- The four orderings which the revised Task 8 tests, with its three mutation checks.

Four things were already as the revision asks: `_mcp_rebuild()` held `sigint_protection` itself; a
new start undid a run which was neither serving nor stopped; `mcp_stop()` had a `finally` round its
join; and `serving()` checked for a stop request. The run's lock became `_Run.lock`, an `RLock`,
because the mixin takes it as well as the run.

As built, the example's 146 tests pass with the SDK, none skipped. They passed 40 times in a row, 5
times with every processor kept busy, and on Python 3.11 and on free-threaded 3.15. Each of 16
mutations was caught. Two things remain open. A second Ctrl-C can still land in a gap of one
instruction outside the three deferred steps; those gaps were there before, and one of them, in
`mcp_stop()`, could leave the socket and the hold on the logging behind. The tests which send a real
SIGINT have not yet run on Windows.

**The review of the whole branch** covered `c76a5014..c27bfe27`, before Task 12, and found nothing
critical. Four of its findings are to be fixed in one more commit:

- The page will warn that each argument's default and each command's help text are served as they
  are, so an argument of a command which is described must not default to a secret.
- A subcommand added with `help=argparse.SUPPRESS` is described with the summary `==SUPPRESS==`. It
  will be left out, as a hidden command is, and `describe_command` for it will be an error.
  argparse's own help leaves such a subcommand out.
- The page will say not to define a method whose name begins `mcp_` or `_mcp_`. A handler for an
  `mcp status` subcommand, named in the usual way, would be `mcp_status`, and replace the mixin's.
- The page will say which clients were tried where. On Linux only the behavior checks were run, with
  the SDK's own client.

The review also found the two errors in the spec named above: the Inspector's command line in
section 3, and `uv.lock` in sections 6.2 and 6.7.

**Still to do:**

- The fix of Task 12's test, with its review; then the commit for the four findings above, with its
  own review.
- Checks 5 to 7 of Task 11 by hand again, on macOS and on Linux, since Task 12 changes how a run
  starts and stops.
- Reading the `example-tests` job on Linux and on Windows. It is the first run of the SIGINT tests
  on Windows.
- Windows by hand, and Claude Desktop through `mcp-remote`.
- A pull request of its own for Stage 1, if the stages are to be split as the table under "Stages,
  branches and pull requests" says. Stage 1 is merged only after 4.4.5 is released.

**Smaller findings which were not fixed,** for the maintainer to decide:

- `choices` are listed in full: `choices=range(1, 65536)` makes one answer of `describe_command` 514
  KB, and adds about 22 ms to each rebuild.
- An alias of a subcommand in the middle of a path does not resolve (`server t add`), only as the
  last word.
- The rebuild after each outermost command costs about 10 ms even when no server was started,
  against 0.7 ms without the mixin. The page's note on cost mentions only terminal sessions, but an
  application's own test suite pays it too.
- `_format_at_help_width()` sets `COLUMNS` in the environment of the whole process during each
  build.
- The hint to install the SDK (`uv sync --group examples`) is right only in a cmd2 checkout.
- The fleet console does not pass `mcp_name`, so clients see the server named "cmd2 application".
- The status reads "No MCP server: MCP server not started on port ..." and "1 categories".
- `default == argparse.SUPPRESS` calls the default's own `__eq__`; an `isinstance(default, str)`
  check first would avoid that.
- The mixin sets its attributes after `super().__init__()`, so a class below it which runs a command
  in its own `__init__` would fail.
- A failure message is made with `f"{error}"`, so an exception whose `__str__` raises would leave
  the rebuild. Failures are reported once each, by their exact text, so a message which differs each
  time is reported after every command.
- `ToolAnnotations` and `ToolError` are first imported after the bind, so an SDK which moved them
  would fail without the hint to install it; the cleanup still happens.
- The status includes log records kept from every run in the process, and a comment says a status
  never raises although its fallback for a malformed record could.
- `Description.path` and the keys of `descriptions` are made from raw command and subcommand names,
  not through `plain_text()`. An unterminated OSC sequence loses only its introducer. A renderable's
  summary keeps a trailing newline, which `_first_line()` strips.
- The Inspector warns that `Argument.default` has no validation keyword in the output schema, which
  is by design.
- The checkouts of the `example-tests` job and of the `tests` job lack `persist-credentials: false`,
  which zizmor reports; that is a change of its own.
- Tests: none has an escape sequence in a docstring or a category; none has an exclusive group with
  a suppressed member; none calls `preloop()` directly in the case of a command disabled there; the
  test of two threads releasing the logging would not fail on an exception inside a thread;
  `can_bind()` after a stop can race with another process given the same port; one test uses
  `RLock._is_owned()`, which is private; and the helper which runs the example in a subprocess
  repeats lines of `run_without_sdk()`.
- The page: two sentences in `docs/features/help.md` could end its section rather than sit before
  the `help -v` example; the page explains Claude Code's default "local" scope; and the Inspector's
  subsection does not say in words how to see that it connected.

**Later on 2026-12-02.**

- **Task 12's test.** Its fix is `d29c7b10`: the abandonment test gives only the first stop the
  short wait, and its cleanup also waits for the second run's worker. A second review found it
  addressed.
- **The first CI run of #1855, at `1db209a4`.** It failed in two ways, and neither is a fault of the
  example:
    - **Python 3.11, all three systems.** cmd2's coverage settings (`patch = ["subprocess"]`,
      `core = "sysmon"`) start coverage in every Python subprocess. On 3.11, coverage then writes a
      warning to the subprocess's stderr, which two tests check exactly. Earlier runs on 3.11 had
      coverage off.
    - **Windows.** asyncio's event loop on Windows closes a listening socket when the loop closes.
      The loop on Unix does not. So after a failure after readiness, the old port is free on Windows
      at once, and one test asserted that it was not.
- **The fixes, in one commit, `8e83ba00`.** It covers the four findings of the whole-branch review
  and the two failures of CI:
    - The example's subprocesses in the tests now run without coverage.
    - The check of the port is made only where the event loop leaves the listener open.
    - A subcommand which help hides (`help=argparse.SUPPRESS`) is left out, together with its
      aliases. `describe_command` for it is the same error as for a hidden command.
    - The page has the new sentences.

    A second review found all six addressed. The example's tests pass with the SDK (148), and on
    Python 3.11 with coverage on, both with the SDK and without it. Checks 5 to 7 by hand passed
    again on macOS and on Linux at `8e83ba00`; they are in the
    [stage notes](2026-12-01-mcp-server-example-stage-notes/2026-12-02-stage2-example.md).

Still to do:

- Pushing `d29c7b10` and `8e83ba00`, and reading CI again. It is the first run of the Windows fix on
  Windows.
- Windows by hand, and Claude Desktop through `mcp-remote`.
- A pull request of its own for Stage 1, if the stages are to be split.

Then, at the maintainer's request, the two commits were pushed and the stages were split as the
table under "Stages, branches and pull requests" says:

- Stage 1 is the draft pull request [#1856](https://github.com/python-cmd2/cmd2/pull/1856), from
  `public-command-category` into `main`. It is merged only after 4.4.5 is released.
- [#1855](https://github.com/python-cmd2/cmd2/pull/1855) now has `public-command-category` as its
  base, so it shows Stage 2 alone. Its base changes to `main` once #1856 is merged.
- With that base, the CodeQL workflow, which runs only on pull requests into `main`, does not run on
  #1855's later pushes.

Two more small findings were not fixed:

- The page's new rule says an application defines no method or attribute whose name starts with
  `mcp_` or `_mcp_`. The fleet console itself defines `mcp_parser`, `mcp_status_parser` and
  `mcp_show_status`. They do not clash with the mixin's names, but a clause such as "which is one of
  the mixin's" would make the rule match the example.
- "How It Works" says that hidden and disabled commands are left out. It does not mention a
  subcommand which help hides.

The review of Task 12 also left smaller points:

- the docstring of `_sigint_deferred()` does not mention a handler which was not installed from
  Python (`None`)
- a test program run in a subprocess has no `finally`, so one which failed early would wait up to 30
  s to exit

**After 4.4.5, on 2026-12-02.**

- **The review of #1856.** It found one low-priority point, in the documentation. The help guide
  said to pass `get_command_func("name")` to `get_command_category()`. While a command is disabled,
  `get_command_func()` returns the function which reports that, so a `CommandSet` command's category
  came out as `Cmd2 Commands` instead of its set's. An unknown name gives `None`, which the method
  does not accept. Both were confirmed by running them. The fix is `95b62be6`: the guide takes the
  names from `get_visible_commands()`, as `help` does, skips a name with no function, and says that
  a disabled command's category may not be its own. The method's docstring says the same.
- **CI was late.** GitHub Actions had an outage from 16:26 UTC, and the pushes of that afternoon got
  no runs while it lasted.
- **After 4.4.5 was released,** `main` was merged into `public-command-category` (`5f056e38`). The
  one conflict was at the top of `CHANGELOG.md`, where Stage 1 had put 4.5.0 above the heading of
  4.4.5 and `main` had dated that heading. That branch was then merged into `mcp-server-example`
  (`9c431d2a`) without a conflict. CI passed on both. It was the first run of the Windows fix on
  Windows, and the example's tests passed there on 3.11 and 3.15. One macOS job on #1855 stopped
  while it set up Python 3.15, before any test ran, and passed when it was run again.
- **#1856 was merged** into `main` by a squash, as `9963c787`, for 4.5.0. Deleting its branch moved
  #1855's base to `main`. Because of the squash, `mcp-server-example` did not have that commit, and
  merging `main` into it (`ec9104f0`) conflicted in `CHANGELOG.md` alone, where both sides add to
  4.5.0. Both entries are kept. #1855 again shows Stage 2 alone, and all 32 of its checks pass,
  among them CodeQL's first run on the example.

Still to do, for #1855, which is still a draft:

- Windows by hand, and Claude Desktop through `mcp-remote`.

Later, check 8, Claude Desktop through `mcp-remote`, passed on macOS at `ec9104f0`. The
[stage notes](2026-12-01-mcp-server-example-stage-notes/2026-12-02-stage2-example.md) have it. The
page has a section for Desktop since `7777733b`. Windows by hand is all that is left.

Later still, checks 1 to 7 by hand passed on Windows 11 at `7777733b`, run from a Claude Code
session on the maintainer's Windows machine. Its report is in the
[Windows stage notes](2026-12-01-mcp-server-example-stage-notes/2026-12-02-stage2-windows.md). It
found one cosmetic point on every platform: the served usage and help kept the newlines which
argparse ends them with. That is fixed in `2664dcda`, and the page says that the example was tried
on Windows since `23706fd0`. Nothing on the plan's list is left.

**After review, on 2026-12-02.** #1855 was marked ready for review. A review of it gave eight
findings, six of priority 2 and two of priority 3. All eight were real: five were confirmed by
running them, and three by reading the code. Each was fixed with a test which failed first, in
`a1526d36`:

- **An alias at any depth.** If `tag` had the alias `t`, argparse takes `server t add`, but
  `describe_command` said that there was no `add`. Task 3 made an alias a second key for its
  subcommand's own description, and not for the descriptions under it. Now each subcommand is
  described once, under its name, and `answer_describe_command()` walks the path, matching each word
  to its parent's subcommand names and aliases.
- **An unknown line.** Given a whole script in place of a command, the lookup tried every shorter
  prefix of it, which is quadratic in its length. The same walk stops at the first word which is not
  there.
- **A subcommand which help hides.** It was left out of the list of subcommands, but not out of the
  usage and help served, where argparse lists it among the choices and with `==SUPPRESS==` for its
  help. `help` in `cmd2` shows it in the same way. The usage and help served are now rendered from a
  shallow copy of the parser which leaves such subcommands out. The parser is not changed.
- **Exclusive groups.** They named their arguments by destination, which two options can share. They
  now name an option by its first flag and a positional by its name.
- **A stop which Ctrl-C cut short.** If the interrupt came after the stop was recorded and before
  the server was told, every later `mcp_stop()` returned at once, and the worker could run on. A run
  now records when a stop has finished, and until then the next stop does it all again.
- **The plugin.** `plugin load`, given twice, reached `cmd2`'s error handler, since registering
  raises `CommandSetRegistrationError` and not `ValueError`. `plugin unload` said that it had
  unloaded a plugin which was not loaded. Both now ask whether it is loaded first.
- **`nargs=argparse.PARSER`.** It fell through to `int()`, and the whole command's description
  failed. It is now one value or more, which take the rest of the line.
- **Version 1 of the SDK.** It has `mcp` but not `mcp.server.mcpserver`, so the tests which need the
  SDK ran where it was installed, and failed instead of being skipped. They ask for
  `mcp.server.mcpserver` now.

After the fixes, `make test` gives 3376 passed and 3 skipped, and the example's tests 156 passed
with the SDK. All 32 of #1855's checks pass at `a1526d36`. The checks by hand were done before these
changes.

**A second review, on 2026-12-03,** at `a1526d36`, found that the eight points have tests, and six
more points, four of priority 2 and two of priority 3. All six were real. Four were confirmed by
running them; the tests of the other two showed them, failing before their fixes. Each was fixed
with a test which failed first, in `8e9c438b`:

- **An interrupted wait on Python 3.11 and 3.12.** Task 7's stop asked the worker's thread whether
  it was alive. On 3.11.18 and 3.12.16, a `join()` which Ctrl-C interrupts leaves `is_alive()` false
  while the thread runs on, so the stop let go of the logging, and did not give up on a worker which
  went on to log; 3.13 and 3.15 do not do this. The stop now judges by the outcome which the worker
  records under the run's lock, and a worker which started always lets go of the logging itself, as
  its last act. `mcp status` said whether a cancelled worker had ended by the same question, and now
  follows the same rule. The test makes `join()` and `is_alive()` behave as on 3.11, so that it
  checks the rule on every version.
- **Letting go of the logging.** `release_logging()` forgot the run's hold before it let go of the
  shared one. Ctrl-C between the two left the libraries' logging changed for good, and a later stop
  could not tell. It now holds off Ctrl-C until both are done, as the start does while it takes the
  hold.
- **A subcommand whose name has a space in it.** argparse takes `add_parser("list all")`, and the
  prompt takes it quoted, as `report "list all"`. `describe_command` split the path at every space.
  It now splits it as the prompt splits a command line, with `cmd2`'s `shlex_split()` and
  `strip_quotes()`, and such a subcommand's path is served quoted, as it is typed.
- **A required exclusive group with one visible member.** With its other members hidden, the group
  was left out, and its visible member was described as optional, though argparse requires it. Such
  a group is now kept, with that member alone.
- **`main()` and version 1 of the SDK.** `main()` asked for `mcp` alone, so with version 1 the
  console started without a server, where the spec asks for an installation hint and a nonzero exit.
  It now asks for `mcp.server.mcpserver`.
- **An argument's name.** It was its destination as it is, escape sequences and all. It now goes
  through `plain_text()`, as the flags, metavar and help did.

The stop test of the first review had a bare thread for its worker, which neither records an outcome
nor lets go of the logging. Since the stop now relies on both, that test runs the real worker's
function against its stand-in server.

After those fixes, `make test` gave 3381 passed and 3 skipped, and the example's tests 161 passed
with the SDK, on Python 3.15, 3.11 and 3.12. The reviewer then sent a real SIGINT during the stop on
3.11 and 3.12, and the worker kept its hold on the logging until it ended.

**A third review, on 2026-12-03,** at `8e9c438b`, found three points in how a path with quotes in it
was handled, all of them from the quoting which the second review's fix added. All three were real,
and each was confirmed at the prompt. Each was fixed with a test which failed first, in `857f0bcb`:

- **Usage and help.** `report "list all"` was served with `Usage: report list all [-h]`, which is
  also the usage of `report list all`, the subcommand `all` of `list`, and at the prompt those words
  run that one. argparse makes a subcommand's prog without quotes. Usage and help are now rendered
  from a copy of the parser whose prog names each subcommand as its path does. That prog is made as
  `cmd2`'s `update_prog()` makes one, from the parent's prog, the positionals before the
  subcommands, and the name, so a positional before a subcommand stays where argparse puts it. The
  parser itself is not changed.
- **Names which the prompt reads as syntax.** The quoting asked only whether a name had a space in
  it. The prompt also splits a line at a tab, and reads `|`, `>` and the application's terminators
  as syntax, so `report "per|site"` was served as `report per|site`, which is `report per` piped to
  `site`. A name with whitespace, a quotation mark, a redirection character or one of the
  terminators is now quoted, `describe_parser()` takes the application's terminators, and such a
  name is found only when it is typed quoted, as at the prompt.
- **The first word.** It was looked up among all the paths, so `"report list" all` was taken as
  `report list all`, and a quoted `"report"` as `report`. The prompt refuses both. The first word
  must now be the name of a listed command, unquoted.

**CI at `8e9c438b`.** The macOS 3.11 job ran past its 10-minute limit while its tests ran, and
GitHub kept no log of it. The same command passed three times on 3.11 on an Apple silicon Mac. At
`a1526d36`, the same job had taken 8 minutes, on a runner on which everything ran about 25 times
slower than on that Mac: its log has three tests past 60 seconds, two of them in `test_history.py`.
The third was the snapshot stress test, which is the slowest of the suite, since each rebuild
describes every command. `69128dc5` makes it 20 rounds instead of 100. With 20, the reader still saw
37 to 41 of the 41 generations, every core kept busy or not.

After these, `make test` gives 3384 passed and 3 skipped, and the example's tests 164 passed with
the SDK, on Python 3.15, 3.11 and 3.12. All 32 of #1855's checks pass at `69128dc5`, where the macOS
3.11 job's tests took about 2 minutes.

**A fourth review, on 2026-12-03,** at `69128dc5`, found three more points in how names were typed.
All three were real, and each was confirmed at the prompt. Each was fixed with a test which failed
first, in `1c1bc048`:

- **Quotation marks inside a name.** The third review's fix quoted every name with a quotation mark
  in it. At the prompt, a quotation mark inside a word is part of the word, so `report today's` and
  `report a'b"c` run as they are, and `'a'b"c'`, which the example served, is the word `'a'` and the
  word `b"c'`. A name is now served as it is where the prompt passes it to argparse unchanged, and
  quoted otherwise. That is decided by `cmd2`'s `StatementParser`, which is documented API, built
  with the application's terminators: the example no longer keeps its own list of the characters the
  prompt reads as syntax. A word typed in a path is matched the same way, by the argument argparse
  would be given for it.
- **Tabs.** Help makes a tab spaces, up to the next tab stop, so `report "tab<TAB>here"` had the
  usage of a sibling with six spaces, and typing that usage ran the sibling. A tab in the prog is
  now rendered as U+FDD0, a noncharacter, and put back. Of the 50,609 characters which the example's
  `plain_text()` keeps, the tab was the only one which help changed in a prog, and help never splits
  a prog across lines, however long it is.
- **The empty name.** argparse takes `add_parser("")`, and the prompt runs `report ""`. The example
  served it as `report `, which is the parent. It is now `report ""`, in its path and its usage.

Two decisions which the review did not ask for came with the fix. A name which no spelling gets
through the prompt whole, such as one with both quotation marks and a space, is left out, as a
hidden subcommand is, since a path served for it could not be asked for. A new test runs every path
served at the prompt and checks that it runs the subcommand it describes. And on Python 3.11 and
3.12, argparse fails an assertion wrapping a usage line whose choices have a tab or a run of spaces
in them, which the test app's longer list of names reached; its `report` command now has a metavar
for its subcommands. An application with such names would fail its own `help` there in the same way,
and the example records that command as one which could not be described.

After these, `make test` gives 3387 passed and 3 skipped, and the example's tests 167 passed with
the SDK, on Python 3.15, 3.11 and 3.12. All 32 of #1855's checks pass at `1c1bc048`.

**A fifth review, on 2026-12-03,** at `d2e68f1f`, the merge of `main` into the branch, found three
points. All three were real, and each was fixed with a test which failed first:

- **A name which cannot be typed, with an alias which can.** The fourth review's fix left out a
  subcommand whose name no spelling gets through the prompt whole, even when it had an alias which
  does. Such a subcommand is now reached by that alias, which stands for it in its path, its usage
  and its parent's list, and its own subcommands are described under that path (`41dc36f4`).
- **Usage and help.** A name left out of the structured list of subcommands was still in its
  parent's usage and help, which argparse renders with every name of every subcommand. They are now
  rendered from a copy of the parser which names each subcommand only by the names which can be
  typed (`41dc36f4`).
- **`preserve_quotes`.** A command made with `preserve_quotes=True` gives argparse each word with
  its quotation marks, so its subcommand named `"list all"`, quotes and all, is typed `"list all"`,
  and no word reaches one named `list all`. The example read every command as if it took its quotes
  off: it served `kept '"list all"'`, which runs nothing, and gave `"list all"` to the other
  subcommand.

The third point needed to know whether a command keeps its quotes, which `cmd2` recorded only in a
private attribute of the command's function. The user chose to add a public method to `cmd2` first,
rather than read the private attribute in the example. #1859 added
`Cmd.get_argparse_command_spec(func)`, which returns the `ArgparseCommandSpec` which
`@with_argparser` or `@with_annotated` recorded, or None. Three reviews of #1859 changed it before
the user merged it into `main` (`3a5a2ff0`):

- `ArgparseCommandSpec` is now frozen. Through the getter, one application could have changed the
  spec which every application shares, so that it and completion reported what the command did not
  do.
- The getter is given only bound methods, as its docstring says. `CommandParsers.get()` reads the
  attribute directly again: the argparse decorators call it with their own function, which is not
  bound, and calling the getter from there also called a subclass's override of it during
  `Cmd.__init__()`.
- The changelog entry and the docstring say that freezing the spec does not freeze its
  `parser_source`. For `@with_argparser`, that is the parser or factory the decorator was given,
  which every application shares; for `@with_annotated`, it is a factory which `cmd2` made from the
  command's type hints, not the command's function. One application's parser is the one
  `self.command_parsers.get(func)` returns.

`main` was then merged into the branch (`e7622e66`), and the example's fix is `3b84d452`. The
example asks each command for its `preserve_quotes`, and reads the words after the command as that
command's parser is given them, both when it describes the command and when it finds a path. The
snapshot records which commands keep their quotes, for the lookup, and does not serve it.

After these, `make test` gives 3399 passed and 3 skipped, and the example's tests 170 passed with
the SDK, on Python 3.15, 3.11 and 3.12. All 32 of #1855's checks pass at `3b84d452`.

**A sixth review, on 2026-12-03,** at `3b84d452`, found five points. All five were real, and each
was reproduced before it was fixed in `a560c7d9`, with a test which failed first:

- **The first description came before `preloop()`.** `mcp_start()` built it when the server started,
  before `cmdloop()` ran the preloop hooks and `preloop()`, so a command which `preloop()` hides, or
  adds to `mcp_leave_out`, was described. `cmd2` calls `pre_prompt()` only when input is a terminal,
  so with input from a pipe that description stayed until a command had run. `cmd2` has no public
  method between `preloop()` returning and the first line being read. The user chose to override
  `cmd2`'s private `Cmd._cmdloop()`, which `cmdloop()` calls then, over two other ways: publishing
  first at a prompt or the end of a command, which describes nothing from a pipe until a command has
  run, and publishes during `preloop()` if it runs a command; and a public `cmd2` hook first, as
  with #1859. Until the first description, the server answers that it has not been built yet.
  Commands run from inside `preloop()` publish nothing, and a second `cmdloop()` replaces the first
  one's description with that answer while its own `preloop()` runs. The docs page says that the
  mixin overrides a private method.
- **Choices which are an iterator.** Listing them used them up, and argparse, which reads them again
  to check each value given, then rejected a value which it had accepted before. They are no longer
  listed, and usage and help are rendered from a copy of the argument without them, since help reads
  them to expand `%(choices)s`. argparse itself reads them when the argument is added where it has
  no metavar, and, on Python 3.14 and later, where its help has `%(choices)s` in it.
- **Synonyms.** `cmd2` gives a command which is another's function under a second name, such as
  `do_orate = do_speak` in `examples/cmd_as_argument.py`, the other's parser, prog and all, and
  `orate` was described as `Usage: speak ...`. A command is now described by the name it was asked
  for, and so are its subcommands.
- **Names which argparse reads as an option.** A subcommand named `-h`, with the alias `expand`, was
  served as `report -h`, which prints the parent's help. A name is now served only where argparse
  takes it for the subcommand, not for an option or a file of arguments. argparse decides that in
  `_parse_optional()`, which is private, and which on Python 3.11 reports an ambiguous abbreviation
  by printing an error and exiting, so it is asked of a shallow copy of the parser whose `error()`
  raises. For `-h`, `-x`, `--`, `--ver` beside `--verbose` and `--version`, `-1`, `-` and `- x`, its
  answer matched what the prompt dispatched on Python 3.11, 3.12 and 3.15.
- **Names which `plain_text()` changes.** Sibling subcommands `a\rb` and `ab` were both served as
  `ab`, and one hid the other under the same path. A name which `plain_text()` changes is now left
  out, as a name which cannot be typed is.

After these, `make test` gives 3408 passed and 3 skipped, and the example's tests 179 passed with
the SDK, on Python 3.15, 3.11 and 3.12. All 32 of #1855's checks pass at `a560c7d9`.

**A seventh review, on 2026-12-03,** at `b0bc11ad`, the merge of `main` with the macro fix (#1860)
into the branch, found five points. All five were real, and each was reproduced before it was fixed
in `a4f1a788`, with a test which failed first:

- **A suppressed list of subcommands.** `add_subparsers(help=argparse.SUPPRESS)` leaves every
  subcommand out of help and usage, but the example checked only each subcommand's own help, and
  served them all, arguments and defaults included. They are now all left out.
- **Choices too many to list.** argparse checks a value against `choices=range(2**32)` at once, and
  with a metavar its help never lists them, but the example listed all of them on the main thread
  before the first prompt: `range(2**22)` took 8.8 seconds and 256 MiB. No more than the first 1000
  are now read and listed, and each argument's new `more_choices` says when some are not, which is
  also so of choices which are an iterator. Usage and help are rendered from a copy of such an
  argument without its choices, since help would read them all to expand `%(choices)s`. The test
  uses choices which never end, and which fail if far more are read than are ever listed, so that a
  regression fails rather than hangs.
- **A loop run inside `preloop()`.** The sixth review's guard was a flag, which the `_cmdloop()` of
  a `cmdloop()` run from inside the outer `preloop()` cleared, so the description was published
  before that `preloop()` had returned. The mixin now counts the calls of `cmdloop()` in progress,
  in place of a flag for whether one is, and only the outermost loop's `_cmdloop()` ends the start.
- **No description to answer from.** Before the first description, and after a build which fails as
  a whole, `list_commands` gave the error, but `describe_command` answered that the command did not
  exist, and `list_shortcuts_aliases_macros` gave empty tables. `describe_command` now raises
  `DescriptionUnavailableError`, which the tool reports as an error saying why, and the tables have
  an `error`, as the list of commands has.
- **From-file prefixes above.** Each parser reads files of arguments, by its own from-file prefixes,
  in every word it is given, before it passes on the words after its subcommand's name. The sixth
  review's check used only the parent's prefixes, so `@all`, under a parser with none but below a
  root with `@`, was served, and at the prompt the root opened the file `all`. A name is now checked
  against the prefixes of every parser above it.

After these, `make test` gives 3415 passed and 3 skipped, and the example's tests 185 passed with
the SDK, on Python 3.15, 3.11 and 3.12. All 32 of #1855's checks pass at `a4f1a788`.
