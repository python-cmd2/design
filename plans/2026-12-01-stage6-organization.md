# Stage 6 — organize and simplify toolbar code and tests

Started 2026-12-01 on `stage6-toolbar-organization`, created from `reserved_row_toolbar` at
`dce9e99a` (the Stage 5 merge plus `main` through #1848). The stage's five steps and its gate are in
[the implementation plan](2026-09-07-reserved-row-implementation-plan.md). This file is the stage's
record: the inventory, the proposed arrangement, what the maintainer decided, what was changed and
the evidence.

Scripts which produced the numbers are in the session scratchpad and are short enough to rewrite;
the numbers they printed are copied here.

## 1. Inventory (step 1)

### Production modules

Twelve modules in `cmd2/` belong to the toolbar. Lines are at `dce9e99a`. "Elsewhere" is the length
of the same file on the branches which are merged into this one: `consolidated_toolbar` (#1745) and
`builtin_pager` (#1814). None of the twelve is on `main`.

| Module                     | Lines | Elsewhere                  | What it owns                                                                                                                                           |
| -------------------------- | ----- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `toolbar_mode.py`          | 202   | no                         | The public `ToolbarMode` enum, and the private choice of a rendering for this terminal and dependency version                                          |
| `command_toolbar.py`       | 1,152 | 575 on #1745, 718 on #1814 | The prompt-toolkit application kept alive while a command runs: the stdout proxy, suspension, the built-in pager's host (`page()`), in both renderings |
| `pager.py`                 | 306   | 306 on #1814               | The built-in pager. Knows nothing about toolbars                                                                                                       |
| `reserved_toolbar.py`      | 551   | no                         | One command loop's reservation: binds the session's outputs, owns the display, the bridge and the painter                                              |
| `terminal_display.py`      | 594   | no                         | The physical terminal: backend qualification, geometry, installing and releasing the scroll margins                                                    |
| `reserved_output.py`       | 344   | no                         | The `Output` adapter prompt-toolkit renders through: a view of the rows above the reservation, bounded erases                                          |
| `scroll_region.py`         | 120   | no                         | Escape sequences, as pure functions                                                                                                                    |
| `toolbar_painter.py`       | 614   | no                         | Paints the reserved rows from formatted text: clipping, changed runs, cursor and attribute restoration                                                 |
| `prompt_toolkit_bridge.py` | 1,292 | no                         | Prepare, validate and commit of prompt-toolkit frames; recovery when a frame is stale or fails                                                         |
| `output_recorder.py`       | 419   | no                         | Records a frame's `Output` calls without touching the terminal                                                                                         |
| `terminal_transaction.py`  | 244   | no                         | The terminal lock, and the guards which catch a blocking call made while it is held                                                                    |
| `managed_output.py`        | 115   | no                         | The writer which puts command output on the terminal under that lock                                                                                   |

So nine modules, 4,293 lines, exist only for reserved rendering and only on this line of branches.
Two are shared with the branches below, and `toolbar_mode.py` is the one public module.

### Who imports what

Imports at module level unless marked. T is an import for type checking only, F one made inside a
function.

| Module                  | Imports from the toolbar modules                                                                                                                              | From the rest of cmd2 |
| ----------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- |
| `scroll_region`         | none                                                                                                                                                          | none                  |
| `terminal_transaction`  | none                                                                                                                                                          | none                  |
| `output_recorder`       | none                                                                                                                                                          | none                  |
| `managed_output`        | `terminal_transaction`                                                                                                                                        | none                  |
| `terminal_display`      | `scroll_region`; F `reserved_output`                                                                                                                          | none                  |
| `reserved_output`       | `scroll_region`; T `terminal_display`                                                                                                                         | none                  |
| `toolbar_painter`       | `scroll_region`, `terminal_transaction`; T `terminal_display`                                                                                                 | none                  |
| `prompt_toolkit_bridge` | `output_recorder`, `terminal_transaction`; T `terminal_display`                                                                                               | none                  |
| `reserved_toolbar`      | `prompt_toolkit_bridge`, `reserved_output`, `terminal_display`, `terminal_transaction`, `toolbar_painter`, and `suspend_process_group` from `command_toolbar` | `theme`               |
| `command_toolbar`       | `managed_output`, `reserved_output`, `pager`                                                                                                                  | T `cmd2.Cmd`          |
| `toolbar_mode`          | `PhysicalTerminal` from `terminal_display`                                                                                                                    | none                  |
| `pager`                 | none                                                                                                                                                          | none                  |

From outside the twelve, only two modules import any of them: `cmd2/__init__.py` takes
`ToolbarMode`, and `cmd2/cmd2.py` takes `command_toolbar`, `ReservedToolbar`,
`native_toolbar_container`, `ToolbarMode` and the two private selection functions.

The direction is already a clean stack with three things worth naming:

- `terminal_display` and `reserved_output` need each other. The display creates the adapter inside a
  function and the adapter names the display only for type checking, so there is no import cycle at
  load.
- `reserved_toolbar` takes one function, `suspend_process_group`, from `command_toolbar`, which is
  otherwise above it. That function is also on #1745 and #1814.
- `toolbar_mode`, the public module, imports the backend qualification from `terminal_display`.

### Public and private

- **Public:** `cmd2.ToolbarMode`, and the module `cmd2.toolbar_mode`, which has a page in
  `docs/api/`. Nothing else among the twelve is documented there, and by the project's rule what is
  not documented there is not public API.
- **No path outside `cmd2/` and `tests/` names the other eleven**, with one exception:
  `scripts/toolbar_inventory.py` imports `cmd2.scroll_region` (it is loose end L2, to be removed
  before `main`). No example, and no page under `docs/`, imports any of them. `CLAUDE.md` names
  `cmd2/command_toolbar.py` and `cmd2/pager.py`.
- **None of the eleven has been in a release or on `main`.** So no old module path needs a
  compatibility shim.
- `Cmd.reserved_toolbar` is a property without an underscore which returns the internal
  `ReservedToolbar`. It is not in `docs/api/`; `examples/stage5_pager_check.py` uses it. Whether it
  should be public is a Stage 8 documentation question, noted here so it is not lost.
- `pyproject.toml` lists the packages to ship as `["cmd2"]`. A subpackage has to be added to that
  list or it is left out of the wheel.

### The external harness

The drivers used since Stage 3 (`reserved_app.py`, `auto_app.py`, `legacy_app.py`, `functional.py`,
`functional_app.py`) use only the public API. `functional.py` reads `cmd2/command_toolbar.py` by
path, and `pager_spike_app.py` imports `cmd2.command_toolbar`. The Stage 2 static scripts
(`pinned.py`, `pinned_negctl.py`, `pinned_negctl2.py`, `pinned_dynamic.py`) import
`terminal_display`, `reserved_output`, `scroll_region`, `terminal_transaction` and `toolbar_painter`
by module path. The mutation driver changes the observer, not cmd2's source, so it has no paths into
cmd2.

### Tests

Sixteen test modules exercise the twelve. Fourteen already carry the name of the one production
module they test. The other two are integration tests under names which do not say so.

| Test module                        | Lines | Tests | Elsewhere                      | Exercises                                                                                       |
| ---------------------------------- | ----- | ----- | ------------------------------ | ----------------------------------------------------------------------------------------------- |
| `test_scroll_region.py`            | 45    | 7     | no                             | `scroll_region`                                                                                 |
| `test_terminal_transaction.py`     | 318   | 21    | no                             | `terminal_transaction`                                                                          |
| `test_output_recorder.py`          | 317   | 24    | no                             | `output_recorder`                                                                               |
| `test_managed_output.py`           | 444   | 31    | no                             | `managed_output`, and `ToolbarStream` from `command_toolbar`                                    |
| `test_terminal_display.py`         | 884   | 67    | no                             | `terminal_display`                                                                              |
| `test_reserved_output.py`          | 484   | 39    | no                             | `reserved_output`                                                                               |
| `test_toolbar_painter.py`          | 843   | 68    | no                             | `toolbar_painter`                                                                               |
| `test_prompt_toolkit_bridge.py`    | 2,173 | 146   | no                             | `prompt_toolkit_bridge`                                                                         |
| `test_prompt_toolkit_contracts.py` | 223   | 16    | no                             | What the bridge relies on in prompt-toolkit 3.0.53                                              |
| `test_reserved_toolbar.py`         | 955   | 60    | no                             | `reserved_toolbar`                                                                              |
| `test_toolbar_mode.py`             | 227   | 33    | no                             | `toolbar_mode`                                                                                  |
| `test_reserved_lifecycle.py`       | 792   | 44    | no                             | Integration: a whole `Cmd` through prompts, commands and shutdown in reserved rendering         |
| `test_reserved_terminal.py`        | 1,534 | 47    | no                             | Integration: the same, drawn on an emulated terminal (pyte) and judged by what is on its screen |
| `test_command_toolbar.py`          | 1,959 |       | 1,075 on #1745, 1,389 on #1814 | `command_toolbar`, both renderings                                                              |
| `test_pager.py`                    | 466   |       | 458 on #1814                   | `pager`                                                                                         |
| `test_pipeline_job_control.py`     | 1,571 |       | on `main`                      | Real-pty job control; not toolbar-specific                                                      |

Helpers shared between test modules today:

- `tests/conftest.py` has `Terminal`, `RecordingOutput` and the `toolbar_app` fixture, which are
  also on the branches below, and `ContendedLock` and `neutral_terminal_environment`, which are only
  here (45 lines).
- `test_reserved_terminal.py` imports `Harness` from `test_reserved_lifecycle.py`: one test module
  importing another.
- `test_command_toolbar.py` imports `send_keys` from `test_pager.py`, as it does on #1814.

Helpers defined more than once, under the same name:

| Name                 | Where                                                                            | Same?                                                                             |
| -------------------- | -------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `make_output()`      | `test_terminal_display`, `test_reserved_output`, `test_output_recorder`          | Equivalent, 3 to 6 lines each                                                     |
| `Screen`             | `test_terminal_display`, `test_reserved_output`                                  | Equivalent, 9 lines of code                                                       |
| `TtyStringIO`        | `test_prompt_toolkit_bridge`, `test_reserved_toolbar`, `test_reserved_lifecycle` | Two identical; the lifecycle one also answers cursor requests                     |
| `RecordingStream`    | `test_managed_output`, `test_toolbar_painter`                                    | Same behavior, different attribute name                                           |
| `PartialWriteStream` | `test_toolbar_painter`, `test_reserved_toolbar`                                  | Different on purpose: one fails the n-th write, the other the next one when armed |
| `Harness`            | four modules                                                                     | Four different classes: each builds the part its module tests                     |

So the duplication is about 40 lines in three small helpers. The four `Harness` classes are not
duplicates and should not be merged.

## 2. What moving files costs in later merges

`builtin_pager` is merged into this line whenever `main` moves, and will be until both #1745 and
#1814 are on `main`; after that `main` itself is. Git can only carry a change into a moved file if
it recognizes the move, which it does when the file at the merge base and the moved file are at
least 50% alike.

Measured in a throwaway clone, moving the four shared files and then merging a later one-line change
made to each on `builtin_pager`:

| File                            | Alike, against #1814's version | The later change         |
| ------------------------------- | ------------------------------ | ------------------------ |
| `cmd2/pager.py`                 | 100%                           | followed the move        |
| `tests/test_pager.py`           | 97%                            | followed the move        |
| `tests/test_command_toolbar.py` | 69%                            | followed the move        |
| `cmd2/command_toolbar.py`       | **53%**                        | followed the move, today |

`command_toolbar.py` is three points above the line. It is 1,152 lines here against 718 there, and
Stage 7 adds reserved-only code to it. Once it drops below 50%, every later change to that file on
#1745, #1814 or `main` arrives as "deleted here, changed there" and has to be carried over by hand.
The nine reserved-only modules have no such cost: nothing below this branch has them.

## 3. Rehearsal of the move

In the same throwaway clone, the nine reserved-only modules were moved into `cmd2/toolbar/` with
their names unchanged, by a script which only rewrites lines naming a moved module:

- 27 files changed, 41 lines added and 40 removed, of which the nine moves are recorded by git as
  renames with between 0 and 4 changed lines each.
- The project's lint rule TID252 asks for absolute imports from a parent package, so the two imports
  `reserved_toolbar` makes from outside the package become `from cmd2.theme import ...` and
  `from cmd2.command_toolbar import ...`.
- `mypy` and `ty` pass; the whole suite passes (4,153 passed, 7 skipped); a wheel built from it has
  the ten files under `cmd2/toolbar/` once `pyproject.toml` lists `cmd2.toolbar`.

Then the thirteen test modules which exist only for those nine were moved into `tests/toolbar/`,
with the two integration modules renamed:

- 13 files, 3 changed lines. The whole suite passes from the new places (4,153 passed, 7 skipped),
  and the two integration modules pass when run alone by path.
- The lint exemptions for `tests/` apply in the subdirectory without a change to `ruff.toml`.
- TID252 again: a test in `tests/toolbar/` may not write `from ..conftest import ...`. Two modules
  do, for `ContendedLock`, which is one more reason for that helper to live in a support module
  beside them.

## 4. Proposed arrangement (for the maintainer's review before any file moves)

### Production

```text
cmd2/
    toolbar_mode.py            public, stays: ToolbarMode
    command_toolbar.py         stays for now: shared with #1745 and #1814
    pager.py                   stays: not a toolbar module, shared with #1814
    toolbar/                   new, internal: reserved rendering
        __init__.py            a documentation string naming the layers; exports nothing
        scroll_region.py           escape sequences
        terminal_transaction.py    the terminal lock and its guards
        output_recorder.py         records a frame's Output calls
        managed_output.py          command output under the lock
        terminal_display.py        physical terminal, geometry, margins
        reserved_output.py         the Output adapter above the reservation
        toolbar_painter.py         paints the reserved rows
        prompt_toolkit_bridge.py   prepare, validate, commit, recover
        reserved_toolbar.py        one command loop's ownership of all of it
```

- **Names do not change.** The move is then a pure rename which git records as such and a reviewer
  can check by the diffstat; and the module names used in five stages of records, PR descriptions
  and commit messages still find their files.
- **Dependency rule:** inside the package, a module imports only from modules listed above it. The
  one pair which needs each other, `terminal_display` and `reserved_output`, stays as it is. The
  package imports two things from outside itself: `cmd2.theme`, and `suspend_process_group` from
  `cmd2.command_toolbar`. Outside the package, only `cmd2.cmd2`, `cmd2.command_toolbar` and
  `cmd2.toolbar_mode` import from it.
- **`command_toolbar.py` does not move in this stage.** By responsibility it is the package's
  "command display" and belongs there. But it is 53% like its counterpart on #1814, three points
  above where git stops following a move, and Stage 7 widens the gap. The move is one `git mv` and
  four import lines whenever it is made; the time to make it is when #1745 and #1814 are on `main`
  and nothing merges into this line except `main`, or as the last commit before the reserved line
  itself goes to `main`.
- **`pager.py` stays in `cmd2/`.** The plan asks for a retained pager to keep its natural boundary,
  and it imports nothing from the toolbar.
- **`toolbar_mode.py` stays where it is, as the public module.** Whether its private half (the
  choice of rendering) should become `cmd2/toolbar/selection.py` is decided with the audit below, as
  a separate commit after the mechanical move.
- **No compatibility shims,** since no moved path was ever released or documented.
- **Also in the mechanical patch:** `cmd2.toolbar` added to the packages in `pyproject.toml`; the
  import in `scripts/toolbar_inventory.py`; and, outside the repository, the four Stage 2 harness
  scripts, which will try the new path and fall back to the old one so that they still run against
  older commits.

### Tests

```text
tests/
    conftest.py                stays; ContendedLock moves out to the support module
    test_toolbar_mode.py       stays with cmd2/toolbar_mode.py
    test_command_toolbar.py    stays: shared with #1745 and #1814
    test_pager.py              stays: shared with #1814
    toolbar/                   new: mirrors cmd2/toolbar/
        __init__.py
        support.py             helpers used by more than one module here
        test_<module>.py       one per module of cmd2/toolbar/, names unchanged (nine)
        test_prompt_toolkit_contracts.py   what the bridge relies on in prompt-toolkit
        test_integration_lifecycle.py      was test_reserved_lifecycle.py
        test_integration_terminal.py       was test_reserved_terminal.py
```

- **`support.py` gets** `ContendedLock` (from `conftest.py`), one `make_output()`, one `Screen`, one
  `TtyStringIO`, and the lifecycle `Harness` with `serialize_pipe_input()`, so that no test module
  imports another. The four per-module `Harness` classes, and the two `PartialWriteStream` classes
  which differ on purpose, stay where they are.
- **The two integration modules say so in their names.** `test_pipeline_job_control.py`, the
  real-pty test, is on `main` and is not toolbar-specific; it stays.
- Assertions are not edited in the moves. Test counts before and after are the check.

### Alternatives considered

- **Everything into the package now, including `command_toolbar.py`, `pager.py` and their tests.**
  One complete arrangement instead of two steps. Costs the merge risk measured in section 2 for as
  long as the branches below exist, and it would move the pager into a toolbar package against the
  plan's own advice.
- **No package.** Leaves nine internal modules, 4,293 lines, beside the public ones in `cmd2/`,
  where the only sign that they are internal is their absence from `docs/api/`. The stack of imports
  is already clean, so a package adds a boundary more than it fixes a tangle; that is a fair
  argument for doing nothing. Against it: the move is 41 lines, it costs no later merge anything,
  and it is the cheapest moment there will be, since Stage 7 adds to these files.

## 5. Simplification audit (step 4)

Three read-only audits, one per group of modules, each read its modules in full with their tests and
reported candidates, what should stay, and where a module reaches into something it does not own.
Their "unused" claims which matter below were checked again by search before being written here.
Line numbers are at `dce9e99a`, before any move.

### A. Behavior-preserving, with a concrete benefit: to do in this stage

Each is its own small commit after the mechanical move.

| #   | Where                                                                                   | What                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | What it protects, and why the change is safe                                                                                                                                                                                                                                             |
| --- | --------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------- |
| A1  | `prompt_toolkit_bridge.py:140, 920` and `:169, 512, 549`                                | `_committed` and `_bound_app` are assigned and never read, in `cmd2/` or `tests/`                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Nothing. Delete                                                                                                                                                                                                                                                                          |
| A2  | `toolbar_painter.py:332, 350-352, 361, 490, 533`                                        | `autowrap_after_paint` is a constructor argument nobody passes; its `False` branch has no test, and the bridge policy its documentation names does not exist                                                                                                                                                                                                                                                                                                                                                                                     | Autowrap is restored after a paint (`test_autowrap_is_disabled_during_the_paint_and_restored`, `test_a_partial_paint_restores_wrap_and_cursor_state`): both stay, on the path which becomes unconditional                                                                                |
| A3  | `prompt_toolkit_bridge.py:756-760, 783-786`                                             | Erase and clear each repeat the same four invalidations in a `finally`                                                                                                                                                                                                                                                                                                                                                                                                                                                                           | "An erase that raised part-way has still moved the cursor" (`test_a_failed_erase_still_invalidates`, `test_a_failed_clear_still_invalidates` and three more). One private helper called from both `finally` blocks keeps the list in one place; it has already drifted once in a comment |
| A4  | `terminal_display.py:346, 374, 429-436`                                                 | The display holds its adapter as `Any`, with a `type: ignore` and an import inside a function, to avoid a cycle which does not exist at load (the adapter imports the display only for type checking)                                                                                                                                                                                                                                                                                                                                            | Nothing. A real import and a real type; `mypy` then checks the calls                                                                                                                                                                                                                     |
| A5  | `command_toolbar.py:429-430, 493-501, 598, 611, 739-740, 754-769` (reserved-only lines) | "Is there a bridge" is spelled four ways, and `_reserved_bridge()` returns `Any`, so `mypy` skips the calls made on it. One documentation string describes a behavior it no longer has                                                                                                                                                                                                                                                                                                                                                           | Suppression must clear below the two-row floor (`test_suppression_is_cleared_even_when_the_reservation_went_inactive`). One spelling, a real return type                                                                                                                                 |
| A6  | `command_toolbar.py:479, 609-610`; its test `:1551`                                     | `_after_render` was renamed `_display_started` here. The three lines otherwise match #1745 and #1814, inside `_resume`, where merges conflict most                                                                                                                                                                                                                                                                                                                                                                                               | Nothing: same behavior under either name. Renaming back removes a difference from the branches below. To check first: why it was renamed                                                                                                                                                 |
| A7  | Documentation strings and comments which no longer match the code                       | `prompt_toolkit_bridge.py:273-275` names a method which does not exist (`set_preserve_cursor`); `:379-388` and `:173-174` say "committed" for something which also happens for a suppressed frame; `:180-183`; `output_recorder.py:408-415`; `reserved_output.py:23-25, 68-77, 89-90`; `reserved_toolbar.py:141, 146`; `terminal_transaction.py:13-20, 27` (see B1); references to "the earlier spike", "Stage 2b" and "design §11", which a reader of the repository cannot follow; `terminal_display.py:65`, a table key which can never match | Text only                                                                                                                                                                                                                                                                                |
| A8  | `prompt_toolkit_bridge.py:102, 107, 307`                                                | `PreparedRender` is built in one place with every field, yet two fields have defaults and one is `                                                                                                                                                                                                                                                                                                                                                                                                                                               | None`with a branch for`None`                                                                                                                                                                                                                                                             | Nothing. Required fields, no dead branch |

### B. Needs the maintainer's decision: not changed in this stage without one

| #   | Finding                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | Why it is not a cleanup                                                                                                                                                                                                                                                                           |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| B1  | **The lock-order guard is never armed in production.** `HigherLevelLock`, `guarded_call`, `held_higher_level_locks` and `TerminalLock.active` (`terminal_transaction.py`) are used only by tests; the routing locks in `command_toolbar.py` are plain locks, so the list of higher-level locks held is always empty. `TestLockOrder` and `TestWaitContract` test the mechanism. What protects production is `test_the_routing_lock_is_released_before_the_terminal_is_taken` and the five `assert_no_terminal_transaction()` calls | Arming it changes behavior; deleting it (about 60 lines, and 110 of tests) removes something the design named as a safety mechanism. Proposed for now: say in the module's documentation that it is a test instrument, and decide between arming and removing before `main`                       |
| B2  | **Errors of reserved rendering are recorded and never shown.** `ReservedToolbar.take_pending_error()` has no caller outside tests. A reservation which is abandoned after a failed paint or write falls back to legacy rendering without a word, though the code's own comment says "An error the user never sees is the same as no error handling at all"                                                                                                                                                                         | Showing it is a behavior change (one `perror` at the fallback). Not showing it means the tests named "is reported" assert on a channel nobody reads. Recommended: show it once at the fallback, in its own PR                                                                                     |
| B3  | **Members with tests and no production reader:** the content-generation counter (`content_generation`, `note_content_change`, three tests) and `can_dispatch_input` (two tests which carry the names of a design requirement and a review finding); `Geometry.virtual_size`; the default of `bounded_erase_down_sequence()`; `note_managed_write(prompt_anchor=...)`                                                                                                                                                               | Removing them deletes tests. For the two with named requirements the question is whether the requirement is met some other way (the audit says yes: the generation record has no content field, and after-render is gated by another flag)                                                        |
| B4  | **One adapter per display.** After the terminal shrinks below the floor and grows back, the display makes a new adapter while the application and its renderer keep the first. The two differ only in one flag, set when the adapter itself gave the rows up for the alternate screen. No path in cmd2 reaches that today: the pager gives the rows up before its first frame, and nothing else is full-screen. Checked by reading, not by a test                                                                                  | Keeping one adapter for the display's life would close it and remove a branch, but it changes an identity the bridge's generation record uses. Recommended: its own commit with a test, in this stage or the next                                                                                 |
| B5  | **`SerializedTerminalWriter` is wider than its one caller:** a reflective call to the bridge which exists for a test double, a `stream` path which only tests construct, attribute forwarding only tests use                                                                                                                                                                                                                                                                                                                       | The benefit is real but most of `test_managed_output.py` is written against the path production does not use; changing it rebuilds that module's helper. Worth doing, not mechanically                                                                                                            |
| B6  | **Main and nested binding are two implementations** of "bind, and restore only what is still ours" in `reserved_toolbar.py`                                                                                                                                                                                                                                                                                                                                                                                                        | Medium risk: the order of restoration differs between the two today, and three ownership tests pin it. Only in small steps, and not obviously worth it                                                                                                                                            |
| B7  | **Reserved-only code which could leave `command_toolbar.py`:** the resize watcher (36 lines), the construction of the serializer, and the two repeated `finish_command_output()` calls in `cmd2.py` which could move into `ReservedToolbar`                                                                                                                                                                                                                                                                                        | Each shrinks the difference from #1814 (which is what section 2 measures) and narrows what `command_toolbar.py` and `cmd2.py` know about the reservation. They move code between modules, so they follow the mechanical patch as separate commits; listed here because they are more than tidying |
| B8  | **What `docs/api/` shows:** `Cmd.reserved_toolbar` and `QUALIFIED_PROMPT_TOOLKIT_VERSIONS` are rendered as public                                                                                                                                                                                                                                                                                                                                                                                                                  | A documentation decision for Stage 8                                                                                                                                                                                                                                                              |

### C. Looked at and left alone

The audits listed about fifty mechanisms which look redundant and are not, each with the test which
names the terminal behavior it exists for. The ones a later reader is most likely to try again:

- `ReservedOutput`'s 27 written-out delegations, and the recorder's refusal of `__getattr__`
  (`test_every_abstract_method_is_implemented_explicitly`).
- The height floor checked in three places, and capability checked again in `acquire()` and
  `reconfigure()`: each is reachable on its own and tested.
- The three similar sequences which drop the region (teardown, shrink, handoff): they differ in the
  band erase, the adapter and the handoff flag, and byte-exact tests pin each.
- `_request_redraw` against `_retry_frame`, and the two patch records in the bridge: deliberately
  different.
- `_forget_screen_switch` at six call sites: six different ways out without emitting.
- `_committed_screen` beside the renderer's `_last_screen`: they look like one value kept twice and
  are not equivalent. (The audit could not rule out that a write just after a recovery puts back a
  screen from before it. Unconfirmed; not a simplification.)
- Splitting the bridge. It is 538 lines of code, 423 of documentation strings and 225 of comments,
  and one state machine: every flag is read on both sides of any line one could draw.
- The four `Harness` classes in the tests.
- `suspend_process_group` in `command_toolbar.py`. Its natural home is `cmd2/utils.py` beside the
  other job-control code, but it is on #1745 and #1814 and a shared test patches it by module, so a
  move has to start on `consolidated_toolbar`. Not from here.

### Reaches into prompt-toolkit's private state

For Stage 8's dependency contract, not for this stage. The bridge uses eleven private attributes of
`Renderer`. `test_prompt_toolkit_contracts.py` pins four (`_last_screen`, `_cursor_pos` indirectly,
`_min_available_height`, `_bracketed_paste_enabled`); five are covered only by a `hasattr` test;
**`_in_alternate_screen` and `_waiting_for_cpr_futures` are covered by neither.**
`command_toolbar.py` uses `_current_app_session` and overrides three private members of
`StdoutProxy`, as it does on #1745. The six rendering-core modules reach into nothing private.

## 6. The two decisions Stage 5 handed to this stage

### Output from another thread while the built-in pager is open

Traced by reading, not measured.

- **Reserved rendering:** the write goes through `ToolbarStream.write` to the serialized writer,
  which takes the terminal lock and writes to the physical terminal. The pager owns the alternate
  screen at that moment, so the text lands on the pager's screen, and the pager does not repaint
  over it. When the pager closes the text goes with the alternate screen. **It never reaches the
  main screen or its history: it is lost.**
- **Legacy rendering:** the write is queued to the stdout proxy, which runs it through
  prompt-toolkit's `run_in_terminal`: leave the alternate screen, write on the main screen, redraw
  the pager. The text is kept. The cost is a flash of the main screen for each write.
- **What a fix needs:** hold such writes while the pager is open and write them when it has closed
  and the rows are reserved again, before the command's own next output; cover stderr; write or drop
  them if the display dies while paging; and take no routing lock into the terminal lock. The
  natural place is `ToolbarStream.write`, as a third destination while paging.
- **Recommendation:** hold and write afterwards. It keeps the text, which is what matters, and
  avoids the flash, which reserved paging exists to avoid. It is a behavior change with its own
  tests, so it is its own PR after this stage, and until then a known defect: D2 in the plan.

### Can `AUTO` tell conhost from Windows Terminal

- Selection sees the output object. prompt-toolkit gives `Windows10_Output` to any console which
  accepts virtual-terminal processing, which Windows 10's conhost and Windows Terminal both do. The
  class cannot tell them apart.
- `WT_SESSION` is read by nothing in the environment (prompt-toolkit 3.0.53, Rich 15.0.0, Textual
  8.2.8: no occurrence). It is inherited by child processes, so a conhost window started from a
  Windows Terminal tab has it, and it is absent when Windows Terminal hosts a console by default
  handoff or over ssh. It is wrong in both directions. (From general knowledge of Windows, not
  measured here.)
- The screen buffer is reachable from the output object: classic conhost usually has a buffer much
  taller than its window. That would prove conhost when it is taller, and prove nothing when a user
  has set the two equal. (Also not measured.)
- **Recommendation:** no detection. `AUTO` keeps qualifying by the output's class, conhost is
  documented in Stage 8 as unsupported for reserved rendering, and `LEGACY` is the documented way
  out there. A guess which is wrong in both directions is worse than a stated limit, and the
  module's own rule is that the backend is qualified by identity. If a measured signal is wanted
  later, the buffer-taller-than-window test is the one to try on the Windows machine, since it can
  only err towards keeping reserved rendering.

## 7. Decisions, what was done, and the evidence (2026-12-01)

### The maintainer's decisions

- **Arrangement:** the nine reserved-only modules into `cmd2/toolbar/`, their tests into
  `tests/toolbar/`; `command_toolbar.py`, `pager.py` and their tests stay (section 4 as proposed).
- **`toolbar_mode.py`:** split. The public module keeps the enum; selection is
  `cmd2/toolbar/selection.py`.
- **Errors of reserved rendering which are never shown (B2):** show once at the fallback, in its own
  PR. Now D3 in the plan.
- **Output from another thread while the pager is open:** hold it and write it when the pager has
  closed, in its own PR. Now D2 in the plan.
- **conhost under `AUTO`:** no detection. Documented as unsupported in Stage 8.
- **Pushing:** the branch was pushed and draft PR #1849 opened into `reserved_row_toolbar`.

Not yet decided: B1 (the lock-order guard which only tests arm), B3 (members only tests read), B4
(one adapter per display), B5 to B7 (larger tidying), B8 (what `docs/api/` shows).

### Commits on `stage6-toolbar-organization`

| Commit     | What                                                                                                                                            | Step |
| ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | ---- |
| `3ba322d6` | Nine modules into `cmd2/toolbar/`, names unchanged; `cmd2.toolbar` added to the shipped packages                                                | 2    |
| `32fd820a` | Thirteen test modules into `tests/toolbar/`; the two integration modules renamed; `ContendedLock` out of `tests/conftest.py`                    | 3    |
| `fbafc7a7` | `make_output()`, `Screen`, `TtyStringIO` and the application harness defined once in `tests/toolbar/support.py`; no test module imports another | 3    |
| `4ffaa0fc` | `cmd2/toolbar/selection.py` split from the public `cmd2/toolbar_mode.py`, with its tests                                                        | 2    |
| `f302a583` | A1, A8, A3: unread bridge attributes, `PreparedRender` defaults, one `_screen_was_wiped()`                                                      | 4    |
| `143d8e5c` | A2: the painter's unused `autowrap_after_paint`                                                                                                 | 4    |
| `62b78938` | A4: the display's adapter typed and imported at module level                                                                                    | 4    |
| `e60e63ff` | A5: `_reserved_bridge()` typed and used throughout                                                                                              | 4    |
| `ba37a35e` | A7: documentation which no longer described the code                                                                                            | 4    |

Two candidates from section 5 were not done:

- **A6, renaming `_display_started` back to `_after_render`.** It was renamed in the Stage 3 review
  (`471095dd`), beside `_display_started_without_app`, and the pair reads together. Three lines
  closer to #1814 is not worth losing that.
- **The `terminal_transaction.py` part of A7.** Its documentation says the lock-order guard is
  always on. That is true of the mechanism and not of production's locks, which is B1; the text
  waits for that decision.

Lint rule TID252 shaped two details: a module in the package imports from the rest of cmd2 by
absolute name (`from cmd2.theme import ...`), and tests in `tests/toolbar/` take shared helpers from
`support.py` beside them, not from `tests/conftest.py` above.

Outside the repository, the four Stage 2 harness scripts (`pinned.py`, `pinned_negctl.py`,
`pinned_negctl2.py`, `pinned_dynamic.py`) now import the moved modules from `cmd2.toolbar` and fall
back to the old paths, so they still run against older commits.

### Evidence at `ba37a35e`

- `make check`, `make test` (4,153 passed, 7 skipped; the same count after every commit) and
  `make docs-test` on macOS. A wheel built from the branch has the package's files.
- Observer gates against the branch: static acceptance and the dynamic gate with `reserved_app.py`,
  each at 12, 24 and 40 rows, all PASS (records under `runs/`, `20261201T1439*` to
  `20261201T1440*`). The dynamic gate with `pinned_dynamic.py`, which imports the moved modules
  directly, passes from the new paths.
- Functional driver against the branch: reserved 126 passed, 4 known limits, the same four as at the
  end of Stage 5; legacy 129 passed, 1 known limit, none failed.
- **That one legacy limit is not a change.** It is "toolbar on the bottom row at every sample during
  a command", which the driver marks as known for legacy rendering, and which showed on this branch
  twice and not on the base once. Repeating the `basic` scenario alone, alternating the two
  checkouts: absent in a sample in 14 of 20 runs on this branch and 12 of 20 on the base
  (`dce9e99a`). It is sampling, on both.
- CI on #1849: see the PR. Every Linux and Windows job passed on the first run, including Windows
  with free-threaded 3.15, which is the first time Windows ran this line since the last two merges
  into `reserved_row_toolbar`.

Not done: Linux other than CI, Windows other than CI, and real terminals. No behavior changed, so
none of the real-terminal transitions was repeated by hand.

### Gate

"Package/test ownership is understandable, public compatibility is preserved, selected
simplifications have evidence, and current integration/observer gates pass."

- Ownership: sections 1 and 4, and the package's `__init__.py`.
- Public compatibility: `cmd2.ToolbarMode` and `cmd2.toolbar_mode` are where they were; nothing else
  was public (section 1).
- Simplifications: the table above, each with the test which covers what it touched (section 5).
- Gates: above.

Open before the stage closes: the two macOS CI jobs, the maintainer's review of #1849, and the
merge.

A7 was done in part. Left as they are: the references in comments to documents outside the
repository ("the earlier spike", "Stage 2b", "design §11"), which are a sweep of their own across
every toolbar module, and the table key in `terminal_display.py` which can never match
(`"prompt_toolkit.output.DummyOutput"`; the class is defined in `prompt_toolkit.output.base`, which
the next key covers).

### Review of the branch, and `57492142`

A fresh read-only review of the nine commits looked for any change of behavior or lost test and
found none: the number of tests and of assertions is the same in every file before and after, the
moved functions are the same text apart from the two renames, and the removed members are read
nowhere. It found three inaccurate statements in documentation strings, two of them written in this
stage (the bridge and painter are also `None` after `stop()`; the package takes four names from the
rest of cmd2, not three) and one stale path in a test module. Corrected in `57492142`, pushed;
`make check`, `make test` (4,153 passed) and `make docs-test` pass there.

### The maintainer's merge, the reviewer's two comments, and `0cf96815`

The maintainer merged `reserved_row_toolbar` into the branch (`abd037a4`) after #1850 and #1851
reached it: two workflow files and four lines of `tests/test_completion_keys.py`, nothing under
`cmd2/`. All 26 CI checks passed on it, both macOS jobs included, and the PR left draft.

A reviewer then found two things, both right:

- **P2, `978b9c82`.** The three imports out of the package were absolute
  (`from cmd2.theme import ...`), as section 7 records, because TID252 forbids the parent-relative
  form. An application which vendors cmd2 as `vendor.cmd2` could then not import it. They are now
  `from ..x import`, and `ruff.toml` turns TID252 off for `cmd2/*/*.py`. This supersedes what
  sections 3 and 7 say about absolute imports. `tests/test_vendored_import.py` copies the package to
  `vendor/cmd2`, imports every module in a subprocess and fails if any module named `cmd2` or
  `cmd2.*` was loaded. It failed before the change (a second copy began to load and raised on
  argparse's already-registered accessors) and passes after. The reviewer's exact case, no cmd2
  installed, was also run by hand and imports.
- **P3, `0cf96815`.** `tests/*` in `CODEOWNERS` matches direct children only. `tests/toolbar/*` now
  has a rule with the same two owners. (`tests/pyscript/` and `tests/scripts/` were already outside
  the rule and are left as they were.) `cmd2/toolbar/` needs no rule: like `command_toolbar.py` it
  falls to the default owner.

`make check`, `make test` (4,154 passed, 7 skipped) and `make docs-test` pass at `0cf96815` on
macOS. The gates and the functional driver were not run again: three import lines changed.

### Closure

After `0cf96815` was pushed, two of the six Windows jobs failed in
`test_run_script_with_invalid_file` (Python 3.12 and 3.14) and passed when run again on the same
commit. It is not a Stage 6 change: `run_script` takes a path of size zero for an empty script, and
Windows reported that size for the `tests` directory in those two jobs. Why it did there and not in
the others is not known; none of the 29 failed runs before it had failed in this test, and the push
had added one file to `tests/`. The fix is #1853 into `main` (a directory is looked for first), not
part of this stage.

The maintainer reviewed #1849 and it was merged into `reserved_row_toolbar` on 2026-12-01 as
`ebdc2afa`, with a merge commit, all checks passing at `0cf96815`. The gate is met; Stage 6 is
closed. The "B" items of section 5 remain open for a decision before `main`.
