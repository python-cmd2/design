# Stage 5 — embedded pager investigation: evidence and recommendation

Date: 2026-11-14. Branch: `stage5-pager-investigation`, cut from `reserved_row_toolbar` at
`54c3366f` (Stage 4 merged). Plan:
[Stage 5 of the implementation plan](../2026-09-07-reserved-row-implementation-plan.md).

**Status (2026-12-01): F1, F2 and F3 are done and Windows is measured. PR #1815 is at `19e6e9df`
with CI green, its evidence refreshed on macOS and Linux, three checks passed on Windows at that
head, and a disposition recorded for every open item. The maintainer has since reviewed it, and the
fix that review asked for is `ae6fcf40`, with `2182f598` and `038b5891` for its tests; the head is
now `038b5891`. What is left before the stage closes is at the end of this record. The sections from
"Windows checks after the resize commits" onwards were added on 2026-12-01.**

**Status (2026-11-15): the maintainer accepted "keep and repair" and asked for F3 as its own PR to
`main`, and for the pager to be split out of #1745. F1, F2 and F3 are implemented. Windows is still
not measured. See "Disposition and what followed" below; the sections after it are the spike's
evidence as written on 2026-11-14.**

## Disposition and what followed (2026-11-15)

Decisions, all the maintainer's:

1. **Keep the built-in pager and repair it.**
2. **F3 independently, in its own PR to `main`.**
3. **The pager becomes its own PR**, removed from `consolidated_toolbar` (#1745) and stacked on it.
   It is not removed from the reserved-row line, which takes the toolbar's changes by way of the
   pager's branch from now on.

Branch structure after that, each containing the one before:

| Branch                       | PR            | Base                   | What it holds                                                   |
| ---------------------------- | ------------- | ---------------------- | --------------------------------------------------------------- |
| `fix-ppaged-missing-pager`   | #1813         | `main`                 | F3 only; independent of the rest                                |
| `consolidated_toolbar`       | #1745         | `main`                 | Persistent toolbar, no pager: 702 source lines, down from 1,052 |
| `builtin_pager`              | #1814         | `consolidated_toolbar` | The pager restored unchanged, then F1                           |
| `reserved_row_toolbar`       | none          | integration            | Merges `builtin_pager`, never `consolidated_toolbar` directly   |
| `stage5-pager-investigation` | #1815 (draft) | `reserved_row_toolbar` | The manual-check example and F2                                 |

**Never merge `consolidated_toolbar` straight into the reserved-row line again.** It carries the
commit which removes the pager (`ead92b02`); `builtin_pager` carries that and its revert.

What was done:

- **F3, #1813 (`a25e60a7`).** `ppaged()` prints its output when the shell could not run the pager:
  status 127 or 126 from a POSIX shell; on Windows a nonzero status and no such program, because
  `cmd.exe` exits with 1 either way. Two of its tests run a real shell, and they pass on the Windows
  CI runners, which is the only Windows evidence for that rule.
- **The split.** `77472147` first added a real-pty test of Ctrl-Z during an ordinary command, since
  the only one used the pager; on Linux it fails with the Ctrl-Z fix disabled. `ead92b02` then
  removed `pager.py`, `CommandToolbar.page()`, `_call_in_ui()`, `_check_running()`,
  `use_builtin_pager`, their tests and docs. `builtin_pager` reverts that removal (`66cffb22`), so
  its diff against `consolidated_toolbar` is the pager and nothing else.
- **F1, on `builtin_pager` (`0fac70a4`).** A line is parsed when the lexer is asked for it. The
  searchable text is made with a regular expression. Other escapes the parser would remove are
  removed beforehand the same way, and the styles still in effect at the start of a line (those
  since the last full reset) are put in front of it. Tests compare with parsing the whole text on a
  list of awkward inputs and 3,000 random ones; a one-off 200,000 random inputs found no difference.
  Intended difference: readline's zero-width markers are left out.

    |           Lines | First page before (s) | After (s) | cmd2 memory before (MB) | After (MB) |
    | --------------: | --------------------: | --------: | ----------------------: | ---------: |
    |    10,000 plain |                  0.18 |      0.01 |                     149 |         63 |
    |   100,000 plain |                  1.94 |      0.03 |                   1,052 |        160 |
    | 1,000,000 plain |          20.7 to 22.5 |      0.17 |                   9,931 |      1,113 |
    |   100,000 color |                  1.90 |      0.08 |                     797 |        401 |
    | 1,000,000 color |          18.3 to 18.5 |      0.74 |          6,069 to 7,014 |      3,556 |

    The memory after is the same as with the external pager: what Rich's rendering leaves.

- **F2, on `stage5-pager-investigation` (`9993b724`).** The frame recorder now records entering the
  alternate screen, so the switch is emitted with the frame drawn after it; a frame which is not
  emitted puts the renderer back to believing it has not switched, and drops the screen it laid out.
  Leaving stays unrecordable. In tmux, reserved rendering now matches legacy: on the alternate
  screen, nothing of the pager in the scrollback, one enter and one leave. A test also covers the
  pager coming back after the terminal was lent (what Ctrl-Z does): two enters and two leaves.
- **Checks.** Each branch passed `make check`, `make test` and `make docs-test` before its commits:
  3,038 tests on `consolidated_toolbar`, 3,097 on `builtin_pager`, 3,854 on the Stage 5 branch. CI:
  #1813 32/32, #1745 32/32, #1814 30/30.

- **After F2, on macOS:** the continuity and dynamic gates pass at 12, 24 and 40 rows
  (`runs/*-stage5-f2-*`); the functional driver gives reserved 126 passed with 4 known (two-line
  toolbars and pyte's pending wrap) and legacy 130 passed. The alternate-screen check is no longer a
  known limitation in the driver, so an older checkout fails it.
- **After F2, in a Linux container:** the suite passes (3,853), the tmux checks match macOS
  (alternate screen, nothing left behind, in both modes), and the functional driver gives reserved
  126 passed with the same 4 known and legacy 129 passed with 1 known. CI on #1815 is 30/30.

Found on the way, not acted on:

- **A managed write which lands while a frame is being prepared** leaves the renderer's
  `_last_screen` at the frame which was dropped (`prepare()`, the generation-mismatch branch). For
  the empty command display that is harmless. For a prompt or the pager, the next frame would be
  diffed against a screen the terminal never received. F2 clears that baseline only when the dropped
  frame had switched screens. The general case is a Stage 6 question.
- **`_committed_screen` is never cleared** by an erase or a resynchronization, and a managed write
  restores the renderer to it. Not looked into.
- **The 170 s outlier** recurred (163 s) on a different configuration, the last run of a long
  session, with the pager's memory use gone. So it is not memory pressure from the pager. It is in
  `ppaged()`'s Rich rendering of a million colored lines; cause unknown, possibly the machine
  throttling a long-running background job.

## Recommendation

**Keep the built-in pager and its default, and repair two things. Do not replace it and do not
remove it.**

1. Its reason for existing survives reserved rendering. An external pager hides the toolbar for as
   long as it is open in every mode, reserved included, because it has to be given the whole
   terminal. The built-in pager is the only way cmd2 has to keep the toolbar visible and refreshing
   while the user reads paged output. Measured, both platforms.
2. It is the only pager cmd2 can count on being there. In a stock Debian slim container, which ships
   no `less`, `ppaged()` with the default external pager shows **none** of the output: the only
   thing on the screen is `/bin/sh: 1: less: not found`. The built-in pager works there. On Windows
   the external default is `more`; what that costs users is the open Windows evidence.
3. Its two real weaknesses are repairable at a small, known cost:
    - **Slow start and heavy memory on large output**: 2 to 3 s and about 0.9 GB for 100,000 lines,
      20 s and about 9 GB for a million. A prototype which parses a line when it is displayed starts
      in 0.01 s and 0.07 s for the same inputs.
    - **In reserved rendering it never enters the alternate screen** (found in the Stage 4 review,
      confirmed here in tmux): it paints over the main screen and leaves a page of paged rows, its
      own key summary and a second toolbar row in the scrollback.
4. The alternatives do not reduce the cost that matters. Nearly all of the pager's maintenance cost
   is the handoff of a live prompt-toolkit application and the reserved-row special cases around it,
   not the 229 lines of `pager.py`. A replacement library would need the same handoff; removal
   trades it for the loss in points 1 and 2.

Proposed follow-up, each its own implementation step with its own tests, none started:

| Step | What                                                                                                                                       | Acceptance                                                                                                                                      |
| ---- | ------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| F1   | Parse ANSI a line at a time on demand, and decide "does it fit" without parsing when the text has more lines than the screen               | Same rendering as today on the existing pager tests; first page under 0.1 s for 100,000 lines; a style left open across a newline still renders |
| F2   | Enter the alternate screen in reserved rendering                                                                                           | Harness: one enter and one leave; tmux: nothing of the pager left in the scrollback; real terminals on macOS and Windows                        |
| F3   | Independent of the pager decision, and present on `main`: when the external pager cannot be started, print the output instead of losing it | Missing pager program shows all the output and one notice                                                                                       |

## Decisions needed from the maintainer

1. Accept "keep and repair", or choose another disposition from the options below.
2. Do F1 and F2 now, inside Stage 5 and before the Stage 6 reorganization, or defer either. The plan
   says deferred changes must not silently become prerequisites for Stage 8; F2 is a visible defect
   in reserved rendering, so deferring it should be a recorded choice.
3. Should F3 go to `main` as its own small PR? It does not depend on any toolbar branch.
4. The plan asks for "the original mintty reproduction". It is not written down in the spec, the
   plans, the PRs or the commit messages (the nearest trace is `c77e08ad`/`b1fb5ee5` of 2026-09-06,
   a diagnostic example added and removed within 14 minutes). Either supply it, or accept the mintty
   run of the manual check below in its place.

## Why the pager exists

- Issue #1743 said the toolbar could acceptably disappear "when using a pager". The first
  implementation (`76dcc784`, 2026-09-05) did exactly that: pagers suspended the toolbar.
- `aac8a4e7` the same day replaced the second prompt-toolkit application with one application and
  interchangeable layouts, and added the pager as one of those layouts: "The toolbar continues
  refreshing during scrolling, searching, and resizing." Its message also says "the embedded pager
  adds code".
- PR #1745's description gives the second reason: chopped lines with horizontal scrolling "including
  on Windows, which the external `more` never did".
- `use_builtin_pager` defaults to whether a toolbar is enabled, and can only turn the built-in pager
  off: it shares the toolbar's display, so it cannot run where no toolbar is running.

## What was compared, and how

Five configurations, driven in a pseudo-terminal under pyte by a new harness driver,
`toolbar-flicker-harness/pager_spike.py` with `pager_spike_app.py`:

- built-in pager with legacy rendering, and with reserved rendering;
- external pager (`less -RXF`, or `less -SRXF` for chopping, cmd2's POSIX defaults) with no toolbar,
  with legacy rendering, and with reserved rendering.

pyte has no alternate screen, so what is left behind after paging is judged in a detached tmux pane,
which has one and has scrollback, and the switch itself is also counted in the bytes.

Environments: macOS (Darwin 27.2, arm64), Python 3.15.2, less 668, tmux 3.8; and a Linux container
(`bookworm-slim`, kernel 7.0.14), Python 3.13.11, less 590, tmux 3.3a. prompt-toolkit 3.0.53.

A simpler supported implementation was looked for and not found worth prototyping:

- **pypager** (by prompt-toolkit's author): 3.0.1, last released 2023-02-21, needs prompt-toolkit
  `<3.1.0` and pygments. It runs its own application, so keeping the toolbar visible would need the
  same handoff the built-in pager has today, plus a new dependency.
- **An external pager confined above the reserved rows**: `less` takes the terminal's size from the
  terminal itself in preference to `LINES`, so it draws on the reserved row. Not tried; this is from
  its manual.
- **Rich's `Console.pager()`** hands the text to the system pager: the external path again.

## Behavior

macOS and Linux gave the same result for every row.

| Check                                            | Built-in, legacy             | Built-in, reserved           | External, no toolbar       | External, legacy | External, reserved |
| ------------------------------------------------ | ---------------------------- | ---------------------------- | -------------------------- | ---------------- | ------------------ |
| Toolbar visible while paging                     | yes, refreshing              | yes, refreshing              | no                         | no               | no                 |
| Toolbar back on the bottom row afterwards        | yes                          | yes                          | -                          | yes              | yes                |
| Space, `b`, `G`, `g`, `j`                        | yes                          | yes                          | yes                        | yes              | yes                |
| Search and next match                            | yes                          | yes                          | yes                        | yes              | yes                |
| Regular expression search                        | no                           | no                           | yes                        | yes              | yes                |
| Search ignores case (by default)                 | no                           | no                           | no                         | no               | no                 |
| Keys typed after `q` run as the next command     | yes                          | yes                          | yes                        | yes              | yes                |
| Wide characters wrap on cell boundaries          | yes                          | yes                          | yes                        | yes              | yes                |
| Chopped lines scroll sideways                    | yes                          | yes                          | yes                        | yes              | yes                |
| Colors kept                                      | yes                          | yes                          | yes                        | yes              | yes                |
| Output which fits is printed without paging      | yes                          | yes                          | yes                        | yes              | yes                |
| Resize while paging, then quit                   | yes                          | yes                          | yes                        | yes              | yes                |
| Ctrl-C in the pager                              | closes it, command continues | closes it, command continues | ignored                    | ignored          | ignored            |
| Ctrl-Z, a shell command, then `fg`               | yes                          | yes                          | yes                        | yes              | yes                |
| First page without a refresh timer               | yes                          | yes                          | yes                        | yes              | yes                |
| Alternate screen sequences sent: enter, leave    | 1, 1                         | **0, 1**                     | 0, 0                       | 0, 0             | 0, 0               |
| tmux: pager is on the alternate screen           | yes                          | **no**                       | no                         | no               | no                 |
| tmux: earlier output intact after paging         | yes                          | yes                          | yes                        | yes              | yes                |
| tmux: paged rows left in the scrollback          | 0                            | **22**                       | 69                         | 69               | 69                 |
| tmux: pager's key summary left in the scrollback | 0                            | **1**                        | 0                          | 0                | 0                  |
| tmux: toolbar rows added to the scrollback       | 0                            | **1**                        | 0                          | 0                | 0                  |
| Pager program not installed                      | n/a                          | n/a                          | **0 of 2,000 lines shown** | **0 of 2,000**   | **0 of 2,000**     |

Reading it:

- The external pager leaving the pages it showed (69 rows for three pages) is `less -X`, which cmd2
  asks for on purpose. That is a difference of style, not a fault.
- The built-in pager in reserved rendering leaving 22 rows, its key summary and a toolbar row is the
  defect. In legacy rendering it leaves nothing.
- "Pager program not installed" used a made-up program name; the stock Debian container with the
  real default (`less -RXF`, no `less` installed) gave the same result.
- In a window narrower than its key summary (about 67 columns), the built-in pager's summary is cut
  off. Cosmetic.

## Latency and memory

Time from the command starting. "Rich" is `ppaged()` rendering the text, which both pagers pay for.
"Pager" is from the text reaching the pager to the first page being on the screen. Reserved and
legacy rendering gave the same times for the built-in pager, so one is shown.

macOS, plain text:

|     Lines | Rich (s) | Built-in pager (s) | External pager (s) | cmd2 memory, built-in (MB) | cmd2 memory, external (MB) |
| --------: | -------: | -----------------: | -----------------: | -------------------------: | -------------------------: |
|     1,000 |     0.00 |               0.03 |               0.01 |                         62 |                         54 |
|    10,000 |     0.03 |               0.18 |               0.02 |                        149 |                         63 |
|   100,000 |     0.22 |               1.94 |               0.01 |                      1,052 |                        162 |
| 1,000,000 |      2.7 |       20.7 to 22.5 |               0.02 |                      9,931 |                      1,116 |

macOS, colored text (three styled spans per line):

|     Lines | Rich (s) | Built-in pager (s) | External pager (s) | cmd2 memory, built-in (MB) | cmd2 memory, external (MB) |
| --------: | -------: | -----------------: | -----------------: | -------------------------: | -------------------------: |
|     1,000 |     0.03 |               0.03 |               0.01 |                         61 |                         57 |
|    10,000 |     0.17 |               0.19 |               0.01 |                        117 |                         86 |
|   100,000 |      1.9 |               1.90 |               0.01 |                        797 |                        399 |
| 1,000,000 |       21 |       18.3 to 18.5 |               0.01 |             6,069 to 7,014 |                      3,556 |

Linux gave the same shape: 0.25 s at 10,000 lines and 2.4 to 2.7 s at 100,000 for the built-in
pager, 0.01 s for the external one. Once open, both are instant for a jump to the end, a search and
quitting (0.01 to 0.09 s built-in; up to 0.6 s for `less` on a million lines). `less` itself used 2
to 79 MB on macOS; the Linux figure for it is not usable (the child's peak includes the forked
shell).

- Up to a few thousand lines, which is what `help -v`, `history` and tables produce, the built-in
  pager costs 0.03 s. The cost is at 100,000 lines and beyond.
- For colored text Rich's own rendering is as slow as the pager, whichever pager is used: 21 s for a
  million styled lines. That is outside the pager and outside this stage.
- One outlier: a million colored lines in legacy rendering took 170 s to render, against 21 s in the
  three other runs of the same input. It followed runs which had used 6 to 10 GB, and a smoke test
  was running at the time; I take it for memory pressure and have not rerun it.

### Where the built-in pager's time goes

`_fragments()` turns the whole text into prompt-toolkit fragments, and prompt-toolkit's ANSI parser
produces **one fragment for each character**: 5.4 million of them for 100,000 lines (5.4 MB of
text), about 150 bytes of memory for each character. It is done twice: once by `output_fits()` to
decide whether to page at all (0.56 s), and once to build the view (1.6 s).

Prototype, evidence only (`toolbar-flicker-harness/runs/20261114-stage5-pager-prototype/`), using
the same prompt-toolkit widgets: keep the raw lines, strip SGR sequences with one regular expression
for the searchable text, parse a line when the lexer is asked for it, and answer "does it fit" from
the line count when there are more lines than rows.

|     Lines | Text  | Current: usable after (s) | Prototype (s) | Current memory (MB) | Prototype (MB) |
| --------: | ----- | ------------------------: | ------------: | ------------------: | -------------: |
|   100,000 | plain |                      2.10 |          0.01 |                 974 |   not isolated |
| 1,000,000 | plain |                      23.9 |          0.11 |               9,113 |            113 |
|   100,000 | color |                      2.01 |          0.04 |                 679 |   not isolated |
| 1,000,000 | color |                      22.1 |          0.38 |               6,931 |            351 |

The prototype's lines carry the same text and styles as the current lexer's; they differ only in the
empty fragments `split_lines()` leaves at line ends. It assumes each line carries its own styles,
which is how Rich writes them. A style left open across a newline would need its state carried
forward, and a real change must test that. The 100,000-line memory figures for the prototype include
the comparison against the current lexer, so they are not reported.

## Maintenance cost

| Item                                         | Size                                                                                                                                                                                                                                                                                            |
| -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `cmd2/pager.py`                              | 229 lines, public prompt-toolkit API except `Window.vertical_scroll_2` and assigning `always_hide_cursor`                                                                                                                                                                                       |
| `CommandToolbar.page()`                      | 129 lines: the live swap of layout, key bindings, editing mode and `full_screen` on a running application; `renderer.erase()`, `renderer.reset()`, `renderer.full_screen`, `request_absolute_cursor_position()`                                                                                 |
| Reserved-row code which exists for the pager | the deferred band (`defer_band_clear`, `clear_deferred_band`, `_deferred_band`), the alternate-screen handoff in `ReservedOutput`, the recorder's refusal of the switch, the bridge's retry of a frame which cannot be prepared, `_paging` and the deferred legacy fallback in `CommandToolbar` |
| Tests                                        | 48: 22 in `test_pager.py`, 16 in `TestPager` (`test_reserved_terminal.py`), 8 in `test_command_toolbar.py`, 2 real-pty                                                                                                                                                                          |
| Docs                                         | `prompt.md`, `os.md`, `initialization.md`, the `ppaged()` docstring                                                                                                                                                                                                                             |

Defects found in it in ten weeks, all but the last fixed: OSC hyperlinks shown as text; the column
lost when paging chopped lines; Ctrl-Z then `fg` leaving the terminal cooked on Linux; exit failures
leaving the display in pager state; the fallback layout lost when the pager closed; the first page
not appearing in reserved rendering without a refresh timer; a line of output left unfinished being
deleted in reserved rendering; and the alternate screen never entered in reserved rendering (open).
Six of the eight are in the handoff, not in `pager.py`.

## Options

| Option                                  | Gains                                                                   | Loses                                                                                            | Verdict                                                          |
| --------------------------------------- | ----------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ | ---------------------------------------------------------------- |
| Keep as it is                           | Nothing to do                                                           | Large output stays slow; reserved rendering keeps the scrollback defect                          | Not enough                                                       |
| **Keep and repair (F1, F2)**            | Fast on any size; reserved rendering as clean as legacy                 | Two changes to write and qualify                                                                 | **Recommended**                                                  |
| Simplify by dropping search or chopping | Under 60 lines                                                          | Parity with `less` for tables, and chopping on Windows                                           | Saves little; the cost is in the handoff                         |
| Replace with pypager                    | Regular-expression search, more keys                                    | A dependency last released in 2023; the same handoff still needed                                | No                                                               |
| Remove; external pager only             | `pager.py`, `page()`, 48 tests and the reserved-row special cases above | Toolbar while paging; any pager at all where `less` is missing; whatever `more` lacks on Windows | Only if the toolbar while paging is judged not worth the handoff |

If the disposition were "remove", the migration impact would be: `use_builtin_pager` becomes a
deprecated no-op; applications with a toolbar see it disappear during `ppaged()`; Windows users go
back to `more`; F3 becomes necessary rather than optional.

## Unresolved evidence

- **Windows: nothing measured.** Whether the built-in pager engages in Windows Terminal, conhost and
  mintty; what `more` does with color, backward movement, search, chopping and wide characters; the
  first-page times; and what is left in the scrollback in both rendering modes.
  `examples/stage5_pager_check.py` on the branch is the manual check for this, with the list of what
  to record in its docstring. The harness cannot run on Windows.
- **The original mintty reproduction** is not recorded anywhere I could find (decision 4).
- **Real terminals for the reserved-rendering defect.** tmux shows it; iTerm2 and Windows Terminal
  have not been looked at. `ESC[?1049l` without a matching enter also restores a saved cursor
  position on real terminals, which tmux and pyte do not make visible.
- **The 170 s outlier** above.
- **F1's assumption** that each line carries its own styles has been checked for the generated test
  text only, not for arbitrary application output.

## Artifacts

- Harness driver and application: `toolbar-flicker-harness/pager_spike.py`, `pager_spike_app.py`.
  `functional.py`'s `Term.close()` now reads while a killed child exits, after a hang on macOS where
  the child waited for the terminal to take its pending output.
- Reports: `toolbar-flicker-harness/runs/20261114-213648-stage5-pager-macos` (behavior),
  `runs/20261114-214321-stage5-pager-macos` (latency), `runs/20261115-024921-stage5-pager-linux`
  (both, named by the container's UTC clock), and `runs/20261114-stage5-pager-prototype/` (the
  prototype, the container script, and the check of a container without `less`).
- `runs/20261114-210758-stage5-pager-macos` and `runs/20261114-211137-stage5-pager-macos` were made
  while the driver still had mistakes of its own (a key which closed the pager, wrong wrap
  arithmetic, the wrong arrow-key sequence for `less`). They are superseded; do not cite them.
- Branch: `stage5-pager-investigation` at `da8491b0`, pushed, no PR yet. `make check`, `make test`
  (3,822 passed, 7 skipped) and `make docs-test` pass.

## After the Windows check (2026-11-15)

This supersedes "Windows: nothing measured" under Unresolved evidence above.

- **Windows check done** on the maintainer's VM: Windows Terminal, conhost and mintty, each in
  reserved and in legacy rendering. The built-in pager passed the whole checklist in all six.
  Results are in a comment on #1815 (`issuecomment-6900780643`); scripts, logs and screenshots are
  in `toolbar-flicker-harness/runs/20261115-stage5-windows-pager/` on the VM side.
- **Branch head `8e37a0b1`.** Four commits followed F2 (`9993b724`), none specific to the pager:
    - `dc84f6c6` (from the VM): on Windows, command output wider than the terminal was cut off in
      reserved rendering. `SerializedTerminalWriter` now turns autowrap on before each write to
      prompt-toolkit's Windows backend, as upstream's stdout proxy does.
    - `3f349136` (from the VM): a managed write landing while a frame is prepared left the
      renderer's baseline at the dropped frame. This was the "found, not fixed" item.
    - `fb041f6b`: the same for a write landing after the frame is prepared and before it is emitted,
      where the screen was put back but the cursor was not. A prepared frame now carries the cursor
      from before it.
    - `8e37a0b1`: the reserved toolbar was plain text since Stage 3; legacy draws a reverse-video
      bar. The painter now resolves styles over prompt-toolkit's default style and gives text the
      classes the native toolbar window gives it.
- **Verification at `8e37a0b1` (macOS):** `make check`, `make test` (3,874 passed, 7 skipped),
  `make docs-test`; functional harness reserved 126 passed / 4 known; continuity and dynamic gates
  at 24 rows PASS (`runs/20261115T205549Z-stage5-bar-cursor`,
  `runs/20261115T205614Z-stage5-bar-cursor-dynamic`). Not rerun at this head: tmux checks, gates at
  12 and 40 rows, legacy functional harness, the Linux container, Windows.
- **Open, not fixed:** conhost resize while the pager is open (prompt too high in both modes; stale
  toolbar row in reserved, because `Geometry.buffer_id` includes the window's position); output from
  another thread onto the pager's screen in reserved rendering; `more` under code page 65001 losing
  long non-ASCII lines (from `main`, wants its own issue); one unexplained conhost run which died;
  the reserved toolbar reads cmd2's theme and so does not see a style set on the session, which
  legacy does; nobody has yet watched the pager by eye in Windows Terminal or iTerm2; `Win32Output`
  not run.
- The main branches took `main` at `0047276a` (#1809) on 2026-11-15: #1813 `5abe3a49`, #1745
  `87c3b8ae`, #1814 `49d3b4df`, `reserved_row_toolbar` `1fe8889f`.

## iTerm2 check (2026-11-15)

Run in iTerm2 3.7.7 at `8e37a0b1`, in a real window driven by AppleScript (`write text`, `contents`,
which includes the scrollback, and `set rows`/`set columns` for real resizes), with screenshots once
the maintainer granted iTerm2 screen recording. Scripts, logs, saved terminal contents and
screenshots: `toolbar-flicker-harness/runs/20261115-stage5-iterm2/`. Screenshots stopped being saved
part-way through, so the legacy pager and legacy toolbar runs have logs only. The maintainer also
tested the built-in pager by hand in Windows Terminal with `rows`: looked good.

- **Passes:** the pager checklist in reserved and legacy (identical behavior); the reserved toolbar
  during output, at prompt resizes, unfinished lines, Rich progress, `read_input`, `select`,
  `!less`, Ctrl-Z during a command, typeahead, quit; the scroll region is the shell's again while
  stopped and after quitting (`region_iterm.py`); the toolbar is a reverse bar in both.
- **Finding 1, both renderings, not fixed:** iTerm2 with default settings saves a screen erased from
  its top row into the scrollback, the alternate screen included (`ed_probe.py`: `CSI J` from the
  top row or `CSI 2 J` saves it; leaving without erasing, or erasing from row 2, does not).
  prompt-toolkit's `Renderer.erase()` does that before leaving and at each resize, so the pager's
  last page, key summary and a toolbar row are left there. A plain prompt-toolkit full-screen app
  does the same (`ptk_probe.py`); `less` does not. Experiment, not committed: in
  `CommandToolbar.page()`'s `leave()`, call `renderer.reset()` (under the reserved lock where there
  is one) before `renderer.erase()`. iTerm2's scrollback was then clean in both modes and
  `make test` passed (3,874). Resize and Ctrl-Z while paging go through prompt-toolkit's own erase
  and are not covered by that. The pager lives in #1814.
- **Finding 2, reserved only, not fixed:** resizing the window while a command prints
  (`resize_iterm.py`). Output is printed over the old toolbar row (`line 8R n=75`) and the rest of
  that row stays in the output; growing taller also blanks a line of output. Taller 2/2, narrower
  2/2, wider 1/2, shorter 0/2; legacy 0/4; reserved resized at the prompt 0/4. The command display
  learns of a resize from the 0.5 s size poll, and the pattern says output reaches the old toolbar
  row before then; what iTerm2 does to the scroll region on resize was not established
  (`margin_probe.py` did not work).
- Driver mistakes found and corrected along the way, so they are not mistaken for defects: waiting
  for text with a trailing space, which `contents` strips, and assuming the shell's prompt uses the
  bottom row, which this zsh setup does not even in a fresh window.

## After the iTerm2 check: both findings acted on (2026-11-15)

- **Finding 1 fixed on `builtin_pager` (#1814), `242d9d96` and `9dc18808`.** While the pager has its
  screen, a `Vt100_Output`'s `erase_down` is replaced with `ESC[K ESC[C ESC[J ESC[D`
  (`erasing_from_the_second_column()` in `command_toolbar.py`): iTerm2 only saves a screen erased
  from exactly its top-left corner (`ed_probe2.py`), and prompt-toolkit's renderer only erases from
  column one. Covers quit, resize and Ctrl-Z. One session with three resizes and a Ctrl-Z: 226 paged
  rows left before, 0 after (`leftover2.py`). Merged up: `reserved_row_toolbar` `e1d4d3c7`, Stage 5
  `42081612` plus a reserved-mode test `d181692c`; on the reserved line the helper looks through
  `ReservedOutput` to the backend. Control: iTerm2 itself drops main-screen lines when resized under
  `less` too (`less_control.py`), so "27 of 30 lines" is not ours.
- **Finding 2 investigated and largely fixed on Stage 5, `79c44604` and `6eeecab6`.** Causes: iTerm2
  drops the scroll region on resize and keeps the band directly below the cursor line
  (`region_probe.py`); the display learned of a resize only from the 0.5 s poll or its next frame;
  `reconfigure()` erased the old band by its old row numbers, which is only right for a terminal
  that adds rows at the bottom (pyte), not one that pulls scrollback down. Changes: erase everything
  below the cursor's row after any resize; also the cursor's row when the last managed write ended a
  line and a command owns the terminal; a `SIGWINCH` handler on the main thread calls
  `app.invalidate()` while a display with a reservation runs. Measured in iTerm2 (`resize_iterm.py`,
  `burst_resize_iterm.py` with `burst_app.py`): at 4 lines/s, 5 of 8 runs damaged before, 0 of 4
  after; at 200 lines/s, 8 of 8 resizes before, 2 of 16 after; legacy 0 of 8. Reconfiguring inside
  the signal handler was tried and was no better (2 of 16), so it was not kept. Gates and the
  functional harness pass.
- **Still open:** the residual at high output rates; Windows needs the Stage 4 resize checks again
  because `79c44604` changes every platform's resize path; no terminal other than iTerm2 and pyte
  has been tried for the resize change.
- **Driving iTerm2:** `runs/20261115-stage5-iterm2/iterm.py` creates a window and types, reads
  `contents` (which includes scrollback, lines right-stripped) and resizes via AppleScript;
  screenshots need Screen Recording for iTerm2 and stopped working part-way through a session. This
  user's zsh leaves the bottom row blank, so never assert on the shell's last row.

## Other terminals (2026-11-15)

Run at `6eeecab6`, with `8e37a0b1` as "before" (a worktree with its own venv; `PYTHONPATH` does not
beat the editable install). Driver and scenarios: `toolbar-flicker-harness/terminals/` (`term.py`
has backends for iTerm2, Terminal.app, tmux and xterm, chosen by `TERMINAL_BACKEND`;
`pager_leftover.py`, `resize_cmd.py`, `toolbar_scenario.py`, `resize_at_submit.py`). Logs:
`runs/20261115-stage5-terminals/`. Linux ran in a container from `terminals/docker/Dockerfile`
(image `cmd2-terminals:local`: tmux 3.3a, xterm 379 on Xvfb, xdotool), with the repo and harness
mounted read-only and copied in.

- **Resize while a command prints, runs damaged** (before / after / legacy): 4 lines/s: iTerm2 5 of
  8 / 0 of 4 / 0 of 4; Terminal.app 3/4, 0/4, 0/4; tmux macOS 2/4, 0/4, 0/4; tmux Linux 2/4, 0/4,
  0/4; xterm 3/4, 0/4, 0/4. 200 lines/s: iTerm2 4/4, 2/8, 0/4; the other four 4/4, 0/8, 0/4. So
  every terminal drops the scroll region on resize, and only iTerm2 has a residual.
- **Reserved toolbar scenario:** 43 of 43 in Terminal.app and tmux macOS; 42 of 43 in tmux Linux and
  xterm, the one being the check's own wording (bash says "Stopped", zsh "suspended"; fixed in the
  script, not rerun).
- **Pager pages in scrollback:** only iTerm2 ever kept them. xterm and iTerm2 themselves drop
  main-screen lines when resized while the alternate screen is up (18 of 30 left in xterm).
- **New, not fixed: resize at the instant a command line is submitted, reserved only.** The typed
  line is not left on screen and output starts on the prompt's row (`burst> burst 0`). tmux Linux 4
  of 4 before and after; legacy 0 of 4; tmux macOS 0 of 4 (the resize lands a little later there).
  Before `79c44604` a cursor report (`^[[15;8R`) sometimes printed too. Found by a mistake in the
  scenario (waiting on text the earlier command had already printed).
- **Seen, legacy only, tmux only:** a prompt at the top-left of a cleared screen leaves one toolbar
  row in tmux's scrollback when the first command is submitted. tmux scrolls a screen erased from
  its corner into its history ("scroll-on-clear"), and prompt-toolkit erases from there. Not cmd2's
  code; relevant to #1745 if anything.
- **Driver pitfalls:** `tell application "Terminal"` reaches a Parallels stub named Terminal on this
  Mac, so use `application id "com.apple.Terminal"`; Terminal.app's `contents` misreports the
  screen, use `history`; its scripting cannot send a key without a newline; xdotool needs
  `allowSendEvents`, and xterm's whole buffer comes out through `CSI ? 11 i` and a printer command;
  a `python -c` run from a source directory imports that directory's cmd2.

## Windows checks after the resize commits (2026-11-15 to 17)

This record stopped before these. Both are comments on #1815, and what they found is listed under
"Found, not fixed here" in the PR's description.

- **Resize checks at `6eeecab6`** (`issuecomment-6904312072`), in Windows Terminal, conhost and
  mintty, in reserved rendering before and after `79c44604` and in legacy rendering. Resizing at a
  prompt, with text typed, in `read_input()`, `read_secret()` and `select()`, around a handoff and
  in the pager passes in all three, apart from the conhost items. Resizing while a command prints 4
  or 20 lines a second damaged its output in 13 of 18 runs before the changes and in 0 of 18 after.
  Making the window shorter at 200 lines a second still damages it, 4 of 4 in each terminal: Windows
  has no window-change signal, so `6eeecab6` does nothing there.
- **The remaining checks at `49c18d0c`** (`issuecomment-6954604009`): a real pointer moved by
  program; the application started in windows of 3 and of 2 rows in Windows Terminal, Windows
  Terminal Preview 1.26, conhost and mintty, in both renderings, passing in all sixteen; and the
  legacy console, where `auto` selects legacy rendering and asking for `reserved` raises the
  `ValueError` meant for it.

## The hang on Windows under free-threaded Python (2026-12-01)

**What was seen.** The CI job `tests (windows-latest, 3.15t)` hung on #1815 at `42804413`, the first
run after `main` at 4.4.4 was merged down the chain: 99% of the suite in 40 seconds, then two tests
short of the end until it was cancelled 26 minutes later. It passed on 11 re-runs of that commit and
had passed on all 24 earlier runs of the branch. The log could not say which test.

**Making it say.** #1844 gave the test jobs a ten-minute limit, and `faulthandler_timeout = 60` is
now in `pyproject.toml`, so a test which runs for a minute has the stack of every thread printed, in
CI and locally. A throwaway branch then replaced the Tests workflow with 20 parallel
`windows-latest` jobs on 3.15t, each running the suite five times: 92 runs finished and 2 hung, both
in
`tests/test_reserved_terminal.py::TestPager::test_the_pager_never_erases_its_screen_from_the_corner`,
with the main thread at `while not pager.closed.wait(0.1)` in `CommandToolbar.page()`, the test's
helper thread already finished, and the display's loop and input reader idle. With the earlier runs
that is 3 hangs in 114, about one in 40, so it is older than the 4.4.4 merge: the test is from
`d181692c` of 2026-11-15, and 24 clean runs before the merge were unremarkable.

**Cause: a race in the test harness, not in cmd2.** On Windows a prompt-toolkit pipe input parses
what it is sent in the sender's thread, with a generator (`win32_pipe.py`, `send_text()`); a POSIX
one only writes to an OS pipe. The harness's terminal answers a cursor request with
`harness.pipe.send_text` on the display's thread, and `run_pager()`'s helper sends the quit key with
the same call from its own. This test's helper triggers a resize and sends `q` the moment the erase
appears, which is when the renderer asks for the cursor position. Under free threading the two meet
in the parser and the second raises `ValueError: generator already executing`. Raised in the helper,
it leaves the `finally` block before the lines which close a pager that has not closed, so `page()`
waits forever. Raised in the display's thread, it fails the test.

**Confirmed where it happens.** An instrumented copy of the test, 400 repetitions in each of ten
jobs on GitHub's Windows 3.15t runners: the helper's call raised 4 times, each followed by the hang;
the terminal's reply raised 6 times, each a failed test; no round trip to the display's loop took
over half a second, and the helper never finished before the pager existed. The Windows VM session
measured the rest: forced overlaps of two senders raised in about half of 20,000 tries on both 3.15t
builds and in none with the GIL; single-test loops on python.org 3.15t gave 2 hangs and 1 failure in
8 sessions of 300, each recorded as this error; 900 repetitions with the GIL gave none; and
whole-suite runs never hung on that machine in 123 runs (x64 emulated on ARM64, and native ARM64).
Injecting the error in the helper, or a six-second stall before the pager exists, each gave CI's
stacks exactly, so the dump alone could not tell the two apart.

**Fix, tests only: `19e6e9df`.** `serialize_pipe_input()` in `tests/test_reserved_lifecycle.py`,
called from `Harness.__init__`, puts one lock around the pipe's `send_text`, `send_bytes`,
`read_keys` and `flush_keys`. The last two are there because prompt-toolkit flushes the same parser
from the display's loop half a second after each read, and because `read_keys()` takes the keys and
then clears the pipe's event, so a key sent between those steps would wait unseen. `run_pager()`
closes the pager in a `finally` of its own, and closes one created after its helper has gone, which
is the stall path.

**After it.** On GitHub's Windows 3.15t runners at `19e6e9df`: 4,000 repetitions of the test alone
and 50 runs of the whole suite, each with the test 400 times, all passed. Both injected faults now
end in a failed assertion within seconds instead of a hang.

**Two things learnt about method.** Only GitHub's runners reproduced the hang in whole-suite runs,
so a throwaway branch with many parallel jobs was the quick way to catch it: 100 suite runs in ten
minutes. And comparing where the skipped tests fall in the progress dots of a hung and a passing log
does not locate a hung test: it pointed at `test_window_title.py`, 700 tests away, and gives the
same pattern for a hang whose test is known.

Logs and scripts: `toolbar-flicker-harness/runs/20261201-stage5-windows-free-threaded-hang/`.

**Not covered.** `test_command_toolbar.py` and `test_pager.py` create their own pipe input and send
keys from the test thread while a display thread runs. They are on `consolidated_toolbar` and
`builtin_pager` too, are not serialized, and have not been seen to fail.

## Evidence at `19e6e9df` (2026-12-01)

The branch has `main` at 4.4.4 merged in (the completion changes of #1831 and the window-title
change of #1837 among them) and the fix above.

- macOS: `make check`, `make test` (4,129 passed, 7 skipped), `make docs-test`. CI on #1815 is 26
  of 26.
- Harness controls 23 of 23 and the acceptance self-test 7 of 7.
- Continuity gate PASS at 24, 12 and 40 rows: `runs/20261201T041039Z-stage5-19e6e9df-rows24`,
  `runs/20261201T041109Z-stage5-19e6e9df-rows12`, `runs/20261201T041128Z-stage5-19e6e9df-rows40`.
- Dynamic gate PASS at 24, 12 and 40 rows: `runs/20261201T041204Z-stage5-19e6e9df-dynamic-rows24`,
  `runs/20261201T041219Z-stage5-19e6e9df-dynamic-rows12`,
  `runs/20261201T041228Z-stage5-19e6e9df-dynamic-rows40`.
- Functional driver on macOS: reserved 126 passed with 4 known, legacy 129 passed with 1 known (the
  legacy flicker), and the same two results with `TBREFRESH=0`.
- tmux on macOS, `pager_spike.py behavior`: the built-in pager in reserved rendering is on the
  alternate screen, one enter and one leave, earlier output intact, nothing of the pager or the
  toolbar in the scrollback, as in legacy:
  `runs/20261130-233833-stage5-pager-stage5-19e6e9df-pager-macos`.
- Linux container (`cmd2-terminals:local`, Python 3.13.11, tmux 3.3a): the suite passes (4,128
  passed, 8 skipped), the functional driver gives reserved 126 passed with the same 4 known and
  legacy 130 passed, and the tmux pager rows match macOS:
  `runs/20261201-045304-stage5-pager-stage5-19e6e9df-pager-linux`, script in
  `runs/20261201-stage5-linux-container/`.
- Windows: three checks in Windows Terminal and mintty, in the next section.
- Not rerun at this head: the real-terminal runs in iTerm2, Terminal.app and xterm, and on Windows
  the resize, mouse and small-window checks and everything in conhost.

## Windows checks at `19e6e9df` (2026-12-01)

Run by the Windows VM session and relayed by the maintainer; all three pass, with no product problem
found. Nothing was committed, pushed or posted from there.

**Environment.** Windows 11 Pro 10.0.26300 on ARM64 in a VM. Windows Terminal 1.25.3131.0 and mintty
3.8.3 as Git Bash starts it, each 120 by 30, each in reserved and in legacy rendering. Python 3.15.2
x64 with the GIL from the repository's `.venv`; the title check also on python.org 3.15.2t. Keys
were injected through the console API, not typed.

**1. Pager checklist**, compared value by value with the run of 2026-11-15 at `6eeecab6`, which is
the baseline the 2026-11-17 note used. Read by program.

- Windows Terminal reserved, Windows Terminal legacy and mintty reserved: nothing differs.
- mintty legacy: one recorded value differs. The console output mode during the built-in pager's
  Ctrl-C step reads 7 and read 5 in November. Every other sample of it in the eight old and new runs
  is 7, so the November 5 is the odd one; the session's reading is that it was sampled while
  prompt-toolkit was in the middle of a flush.
- Each run still has the baseline's one error: `more` shows nothing for rows 2,000 wide.
- Both mintty drivers exited 130 after writing complete results. That is the driver being ended when
  the application quits and mintty closes its console, not the application.

**2. Tab completion with the toolbar showing**, the 4.4.4 behavior of #1831. Passes in all four
combinations, once with the prompt near the top of the window and once near the bottom.

- `sp` and Tab gives `"sp` and a menu of `sp ace.txt` and `spare.txt`.
- Choosing `sp ace.txt` gives `"sp ace.txt" `, quote closed and a space after it.
- `my` and Tab gives `"my dir\` with the quote left open; another Tab completes `inner.txt` inside
  it.
- At all 14 steps the toolbar was on the bottom row exactly once, and no row of the menu was left
  after it closed, in the scrollback either.
- Read by program from the console buffer, Windows Terminal's own text and a replay of mintty's log.
  Four screenshots (Windows Terminal and mintty, reserved), judged by eye, agree. With the prompt at
  the bottom, the prompt moves up to make room for the menu. In mintty the bar at the main prompt is
  only as wide as its text, the item already listed in November.

**3. Window title from another thread**, the change of #1837. Passes in all four combinations and on
both interpreters. The thread reported 61 titles in 3.00 s with 0 errors every time.

- The title changes during a command, at an idle prompt and in `read_input()`, in order, ending on
  the last title set, in both renderings.
- Lines 000 to 059 each appear once, in order, with no stray text, in both renderings.
- The toolbar was on the bottom row in every sample in reserved rendering, with 0 gaps. Legacy
  rendering had 0 to 2 samples without a toolbar in each phase. Those are not from the titles: a
  control command which prints the same lines with no title thread shows the same (0 to 5 of about
  93 samples), and reserved rendering shows none either way. One mintty legacy screenshot caught
  such a gap at the instant of a sample without a toolbar.
- Text typed at the idle prompt and in `read_input()` while titles were being set came through
  intact, and the screen did not change.
- The free-threaded run gave the same results. One oddity, not looked into: in mintty legacy, 62
  `CMD` titles reached the terminal where the thread set 61.
- Judged by program, from window-title samples about 25 times a second, console screen samples,
  Windows Terminal's own text and the replayed mintty log. Five screenshots, judged by eye, agree.

**Limits.** One run of each combination, and nobody watched the terminals live. Windows Terminal
showed 13 to 26 distinct titles in each phase out of 61 set and mintty 37 to 47, and the sampling
cannot say which of the rest were displayed. Python was an emulated x64 build in a VM.

**Not in this report.** The session's probe of `reserved_row_toolbar`, `builtin_pager` and `main`
for the two-thread collision in the pipe input's parser.

## Dispositions (2026-12-01)

Every item the PR leaves open has a recorded disposition, in
[the disposition record](2026-12-01-stage5-dispositions-draft.md) and in the PR's description. The
maintainer decided that VT conhost is not a supported target for reserved rendering, which closes
its three items, and accepted the proposal for every other row. Two things follow as work of their
own: what `AUTO` does in conhost (document in Stage 8; in Stage 6 find out whether it can be told
apart from Windows Terminal), and two stated Stage 8 entry criteria, the Windows shrink while a
command prints fast and the line lost to a resize just after it is submitted.

## The maintainer's review, and the fix it asked for (2026-12-01)

The maintainer marked #1815 ready and answered its five review questions: 1, 3, 4 and 5 stand, and 2
needed a fix before merging.

1. **Recording the switch in the first frame: keep.** `page()` releases the reservation before the
   pager's layout measures the terminal, which is the ownership decision that matters. The guarantee
   is ordering: validation before anything is sent, the switch before the content.
2. **A frame which fails part-way through being emitted: fix recovery.** See below.
3. **The wider clear after a resize: keep, and document its boundary.** A command which draws below
   the cursor and moves back up must redraw after a resize; a child which writes straight to the
   terminal should run inside `suspend_bottom_toolbar()`.
4. **The scoped `SIGWINCH` handler: keep.** To state in the documentation: an application which had
   set the signal to be ignored gets toolbar redraws during the scope, and its own disposition is
   restored afterwards.
5. **The reverse-video bar as the default: keep.** Session-only style overrides stay the Stage 7
   decision.

The two documentation items are Stage 8's, with the other limits it documents. That placement is
mine and the maintainer has not confirmed it.

**Question 2, reproduced by the maintainer and here.** The PR had said a renderer which wrongly
believes it is on the alternate screen "only costs one extra switch back". That was a reading of the
code. Run through the terminal harness with the backend's first `enter_alternate_screen()` raising
once, the pager showed its text with no switch in and one out: the retry painted the page on the
main screen. The same when clearing the retained toolbar failed, before replay began. Reproduced
here as a test on an emulator given an alternate screen of its own
(`TerminalScreen.models_alternate_screen`, since pyte has none): the command's earlier output was
gone from the screen afterwards in both cases.

**Fix: `ae6fcf40`, in `PromptToolkitBridge.commit()` and `_attempt_cleanup()`.**

- A failure before replay begins calls `_forget_screen_switch()`, as a retired frame does.
- A frame partly emitted while the renderer believes it is on the alternate screen leaves it in
  doubt which screen the terminal is on. Cleanup sends the terminal back to the main screen, through
  the renderer's own output so that the adapter takes back a region it gave up for the switch, and
  tells the renderer it is on the main screen whether or not that could be sent. The next frame
  switches again. This covers a later page too, which has no switch of its own.
- Sent to a terminal already on the main screen, the switch back only restores the cursor to where
  the main screen last saved it. The last save before a first page is the one around clearing the
  retained toolbar, at the cursor, so nothing moves.
- The partly emitted frame is still never replayed.

Fifteen new tests, nine of which fail without the change: five in
`tests/test_prompt_toolkit_bridge.py` and five cases of one test in
`tests/test_reserved_terminal.py`, each under two rules for the cursor (see below). `make check`,
`make test` (4,144 passed, 7 skipped) and `make docs-test` pass on macOS at `038b5891`.

**A test of mine failed in CI, and was corrected in `2182f598`.** The first run of `ae6fcf40` failed
on macOS with Python 3.11: the later-page case read the top rows of the emulated screen as soon as
the first was no longer the first page's, while the display's thread was still drawing the page
(`['row 021', '', '']`). It did not reproduce in 65 local runs, 25 of them with every CPU busy. With
the emulator slowed to draw a row every 2 ms the test as committed fails 5 times in 5 with the same
assertion, and the corrected one, which waits for the rows to be in order, passes 5 in 5. CI on
`2182f598` is 26 of 26.

**What leaving does on the main screen: `038b5891`, tests only.** Recovery tells the terminal to
leave the alternate screen without knowing whether it is on it. I had written that this only
restores the cursor to where the main screen last saved it, which is xterm's rule and what my
emulator model did. tmux 3.8 does otherwise: sent `CSI ? 1049 l` on the main screen after an
earlier, complete visit to the alternate screen, it put the cursor where it was at that earlier
switch, and the next output was written over an older line (`tmux_unpaired_leave.sh`). Entering and
then leaving is right in tmux whichever screen it is on (`tmux_pair_in_alternate.sh`), but would be
wrong on a terminal with one saved-cursor slot when the switch had landed, so the code was left as
it is and the hazard tested instead. The emulator now has both rules
(`cursor_after_a_leave_on_the_main_screen`), the pager cases make an earlier visit first, and all
ten pass: after the leave, recovery puts the cursor on the row it already knew the prompt to be on
(`_establish()` with the remembered anchor), which undoes the displacement. Where no anchor is
remembered, recovery asks the terminal for the cursor and would be given the displaced row; that
needs a managed write to land between the first page's recovery and its failure, and is not covered.

**In tmux 3.8 itself** (`fault_app.py`, `drive.py`): a reserved-toolbar application pages once,
prints, has its next switch made to fail once, and pages again. With the failure in the switch,
after it, or in clearing the kept toolbar, the main screen and its history afterwards are those of
the run with no failure, with no paged rows. With the bridge as it was before `ae6fcf40`, the second
page is drawn while tmux reports the main screen. Scripts:
`toolbar-flicker-harness/runs/20261201-stage5-alternate-screen-recovery/`. The functional driver at
`ae6fcf40`: reserved 126 passed with the same 4 known, legacy 130 passed. CI on `038b5891` is 26
of 26. The gates were not repeated for these three commits.

## Issues from the dispositions (2026-12-01)

The maintainer approved the four drafts, with this rule: what affects `main` is a GitHub issue, and
what does not is filed in the implementation plan.

- #1845: `more` shows nothing, or garbage, for long lines of non-ASCII text under code page 65001.
- #1846: in the Windows legacy console, `ppaged()` output in `more` shows escape sequences.
- #1847: `read_secret()` keeps the newline of a pasted secret. Confirmed on macOS on `main` with a
  real bracketed paste while drafting, so it is not only the legacy console's.
- The resize just after a command line is submitted is not on `main`: it is D1 under "Open defects
  in reserved rendering" in the plan, and a Stage 8 entry criterion.

## Two loose ends from the Windows checks, answered (2026-12-01)

- **62 titles where 61 were expected.** Explained by the Windows session from the logs it had: cmd2
  coalesces titles set in quick succession, so 61 is what usually reaches the terminal, and the one
  phase with 62 was timing. No title was extra.
- **The probe for two threads in the pipe input's parser,** on python.org 3.15.2t with 4 workers. No
  collision on `main` (`db9869f8`), `builtin_pager` (`9b88f97e`) or `reserved_row_toolbar`
  (`0c881d41`), and none in the ten earlier whole-suite runs of each. Two threads did reach the
  parser:

    | Branch                 | `test_command_toolbar.py` | `test_pager.py`  |
    | ---------------------- | ------------------------- | ---------------- |
    | `main`                 | not there                 | not there        |
    | `builtin_pager`        | 4 of 1,300 runs           | 5 of 312 runs    |
    | `reserved_row_toolbar` | 1 of 1,300 runs           | none in 164 runs |

    The second thread is prompt-toolkit's own `flush_keys()`, half a second after a key, on the
    application's loop, while a helper thread calls `pipe.send_text()`. Every such run of
    `test_command_toolbar.py` was `test_builtin_pager_keeps_toolbar_live`. `test_pager.py` has sent
    its keys on the application's loop since `11c36884` (2026-09-20), which `builtin_pager` does not
    have. The closest approach was 0.64 ms. The `test_pager.py` counts are partial: the runs were
    cut off at 280 s. `consolidated_toolbar` was not run.

    The Windows session's reading, which I share: `test_builtin_pager_keeps_toolbar_live` should
    send its keys the way `test_pager.py`'s `send_keys()` does, and `builtin_pager` needs
    `11c36884`'s change only if it is to reach `main` before `reserved_row_toolbar` does. Row 20 of
    the dispositions asked for a fix "if it records a collision". None was recorded, so this is the
    maintainer's to decide.

## Stage 5 closed (2026-12-01)

- #1815 was merged into `reserved_row_toolbar` with a merge commit, `129b3413`, as #1761 was.
- The test-only change from the Windows probe is done, at the maintainer's request, on
  `builtin_pager`, since that branch reaches `main` first: `13a15d68` is `11c36884` cherry-picked
  (`test_pager.py`'s `send_keys()`), and `96e1f699` makes `test_builtin_pager_keeps_toolbar_live`
  send its three keys through it. A plugin which records the sending thread shows them coming from a
  helper thread before and from the application's thread after (`sender_threads_plugin.py` in the
  session's scratch area; not kept). CI on #1814 is 26 of 26.
  `test_builtin_pager_never_erases_its_screen_from_the_corner` still sends one `q` from a helper
  thread and was left: one key has no earlier flush to meet, and the probe saw no second thread
  there.
- `builtin_pager` was then merged into `reserved_row_toolbar`, `27c39f41`. One conflict, in the
  imports of `tests/test_command_toolbar.py`, kept both sides. `make check`, `make test` (4,144
  passed, 7 skipped) and `make docs-test` pass on macOS. No CI runs on a push to
  `reserved_row_toolbar`, so Windows will first see it in Stage 6's PR.
- Not rerun on Windows: the thread probe, on `builtin_pager` and `reserved_row_toolbar` after the
  change.
- Next: Stage 6 on a new branch off `reserved_row_toolbar` at `27c39f41`.
