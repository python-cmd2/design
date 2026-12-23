# Stage 7 — zero to three reserved toolbar lines

Started 2026-12-22 on `stage7-reserved-lines`, created from `reserved_row_toolbar` at `b7e60b35`. It
is in PR #1912 into `reserved_row_toolbar`. The stage's steps and its gate are in
[the implementation plan](../2026-09-07-reserved-row-implementation-plan.md), and the contract is in
sections 5.3, 7.1 and 12.2 of
[the design](../../specs/2026-09-06-reserved-row-toolbar-design-spec.md).

Everything in sections 1 to 7 was run on macOS (Apple silicon) at `67515539` or `2973cf56`, which
differ only in tests, unless it says otherwise. Section 8 is about the fixes which were added to the
PR on 2026-12-23, and replaces parts of sections 6 and 7.

## 1. The review of the modes

The plan asks for a review, before any code, of whether `AUTO` with a count could replace the
explicit modes. They are kept, which is the plan's baseline. `RESERVED` refuses to start where rows
cannot be reserved, and `LEGACY` is the way back if reserved rendering misbehaves on a terminal it
was thought to work on. A count says neither. Removing either is still the maintainer's to decide.

## 2. What was added

`Cmd` takes `bottom_toolbar_reserved_lines`, an integer from 0 to 3, 1 by default. A `bool` or
anything else which is not an integer raises `TypeError`, and a number out of range `ValueError`, at
construction and with the toolbar off too. `Cmd.bottom_toolbar_reserved_lines` reads it back.

- **Zero is `OFF`.** With no lines `Cmd.bottom_toolbar_mode` is `ToolbarMode.OFF`, whatever mode was
  asked for. The mode alone then says whether there is a toolbar, as it did before, and no place
  which asks has to know about the count. `RESERVED` with no lines therefore does not raise. The
  built-in pager is not turned on by such a toolbar; on Windows it is on anyway.
- **The count goes to `ReservedToolbar`, and nothing else changed there.** The display, the adapter,
  the painter and the bridge took a number of rows already, from Stages 2 and 3. Clipping each line
  by itself, the `…` for lines left out, and the floor of two usable rows are theirs.
- `LEGACY` rendering, and the fallback on a short terminal, do not use the count. They take the rows
  the content needs, as before.

## 3. A defect found on the way

The check for whether text fits above the toolbar, which decides whether `ppaged()` opens the
built-in pager, took at least one row off for the toolbar until the terminal had reported where its
cursor was. In reserved rendering the size leaves those rows out already. Text of exactly the usable
height then opened a pager. It failed in CI on #1911 and not on the maintainer's machine, being a
matter of timing. Fixed on `reserved_row_toolbar` itself as `0545600f`, before this stage's branch
was made, and tested at every count.

## 4. Tests

`tests/toolbar/test_reserved_lines.py` runs at one, two and three rows: prompts and commands,
unfinished output, `read_input()`, `read_secret()` and `select()`, the pager, text which just fits,
another program with the terminal, Ctrl-Z with a resize while stopped, and the end of the loop by
return, `KeyboardInterrupt` and `SystemExit`; startup and resizes at H = R + 1, R + 2 and R + 3; a
change of width alone; and content which is empty, short, too long, too wide, and wide or combining.
With no lines, in every mode, the callback is not called and nothing is sent to the terminal but the
command's output. `test_cpr_in_reserved_band_is_rejected`,
`test_cpr_uses_row_one_coordinate_contract` and the tests of the two-row floor, named in section
13.1 of the design, now run at every count.

They passed when first written, since the layers below took a count already, so faults were put into
copies of the tree to see whether they can fail. Each of these is caught: the count not passed on,
zero not disabling, a floor of one row, only the last row cleared on release, room made for one row
only, the rows taken off twice, the band painted a row high, fewer rows reserved when three do not
fit, nothing erased after a resize, and only one row erased after a resize. The last two were not
caught at first, and got a test of their own.

Repeated 80 times with the processors busy (49 on 3.11, 31 on free-threaded 3.15) without a failure,
after two races in the new tests were corrected.

| Check                                       | Result                  |
| ------------------------------------------- | ----------------------- |
| `make check`, `make docs-test`              | pass                    |
| `make test`, Python 3.15, at `2973cf56`     | 5,284 passed, 9 skipped |
| The suite on Python 3.11, at `67515539`     | 5,265 passed            |
| The suite on free-threaded 3.15, `67515539` | 5,211 passed            |

## 5. The harness

The observer follows a toolbar of several rows, each with a marker of its own, and takes it for
present only while all of them are, in order. What it measures for one row is unchanged. Two
controls and two mutations were added: 25 of 25 controls pass and 26 of 26 mutations are caught. The
gates take the count from `HARNESS_RESERVED` and ask every question of every row. Four faulty
applications were each refused: a row which is never updated, a row missing, rows of which all the
text changes, and a toolbar where none was to be.

| Run                                           | Counts     | Heights       | Result                      |
| --------------------------------------------- | ---------- | ------------- | --------------------------- |
| `acceptance.py` (static marker, history)      | 1, 2, 3    | 12, 24 and 40 | 9 of 9 pass                 |
| `dynamic_gate.py`                             | 0, 1, 2, 3 | 12, 24 and 40 | 12 of 12 pass               |
| `functional.py`, all but `tall` and `latency` | 1, 2, 3    | 24 and others | 99 passed, 2 known, at each |
| `functional.py tall`                          | 1, 2, 3    | 24            | 28 passed at each           |
| `functional.py latency`                       | 1, 3       | 24            | 8 ms and 5 ms               |
| `terminals/reserved_lines_tmux.py`, tmux 3.8a | 1, 2, 3    | R + 1 to 40   | 27 of 27 at each            |

The two known limitations are the same at each count: a line exactly as wide as the screen.

## 6. Seen, and left as it is

The first two were worked on the next day, see section 8.

- **Output which runs ahead of a resize is written over the old rows.** A terminal sets its scroll
  region back to the whole screen when it is resized. If a command writes two or more lines before
  cmd2 has installed it again, those after the first land on the old toolbar's rows and keep the
  rest of its text. In the emulator that is one line with one reserved row and up to three with
  three. It is not new in this stage. It appears to be the defect of Windows Terminal which already
  has a PR of its own ahead of it, "making the window shorter while a command prints fast", which
  that PR should measure at three rows as well.
- **A window resized and put back before cmd2 looks.** The size is then the one it knew, and the
  region is not installed again, with any count. In a pseudo-terminal it takes two resizes with
  nothing between them: 16 of 16 runs, and 0 of 64 with 1 ms or more between. Not worth code on
  POSIX. Windows has no signal and is looked at twice a second, so the same PR should try it there.
- **Below the floor, some of the toolbar is left in tmux's scrollback.** prompt-toolkit draws it
  there with the prompt, and `LEGACY` rendering leaves the same rows at the same step.

## 7. Not verified

As of 2026-12-22. Section 8 has what was run since.

- Windows and Linux, when this was written. The new tests run there in the CI of #1912. No Windows
  terminal has been driven with two or three rows.
- iTerm2, Terminal.app and xterm with two or three rows. Stage 8 has every count in every terminal.

## 8. Added on 2026-12-23: D1, D2, D3 and the Windows shrink fix

The plan had these four as PRs of their own. At the maintainer's request they went into PR #1912,
which was then reviewed and tested on all three systems. Its head is `5459941d`. D1, D2 and D3 are
described, each with its cause and its fix, under "Open defects in reserved rendering" in
[the plan](../2026-09-07-reserved-row-implementation-plan.md).

### What was changed

| Commit                 | Change                                                                                                 |
| ---------------------- | ------------------------------------------------------------------------------------------------------ |
| `b2137b45`             | D1: the last frame of a prompt is drawn after a resize, so the line which was typed stays              |
| `b5a2975b`             | Windows shrink: the size of the terminal is looked at before each write of command output              |
| `65cb2cbc`             | D2: what other threads write while the pager is open is kept, and written when it has closed           |
| `d7f2777a`             | D3: errors of reserved rendering, and of the toolbar's callback, are told to the user                  |
| `d5804fc3`             | What is left of the toolbar is cleared when the terminal becomes too short for its rows                |
| `d5804fc3`             | The toolbar is drawn with the application's own style, so a style set on the session counts            |
| `6e69f503`             | From the review: a prompt which raises every time ends with its error, and does not trap the user      |
| `116e2c30`, `2d28c719` | The rows are taken again, and the toolbar written once in full, as each prompt begins: the **renewal** |

`6ce95f40` only moves the renewal's code. `3973b7e1`, `1616498c` and `5459941d` change only tests.

**The Windows shrink fix.** A terminal sets its scroll region back to the whole screen when it is
resized. On Windows nothing signals that, and the size was looked at twice a second. The writer now
looks at the size within the transaction of each write, and installs the region for a new size
before it writes. What the terminal has taken and not yet shown when it is resized is still at its
mercy.

**The renewal.** A terminal can lose the region, or what the toolbar shows, with nothing to tell
cmd2 of it. A command can clear the screen or reset the terminal, as `clear` and `tput reset` do,
and a window on Windows can be made shorter and put back between two looks at its size. The toolbar
was then missing until the next resize. This also settles "a window resized and put back before cmd2
looks" in section 6. It is an exception to the rule that only changed cells are written, which the
design has in section 7.1 since its revision 5.

The review had five findings. Four were fixed. The fifth was declined: in a window of two to four
rows, a resize can erase up to three rows which a command has drawn below its cursor. It is older
than this PR.

### What was run

At `5459941d`, or at `6ce95f40` for the harness and the terminals of macOS and Linux, which differ
in one test, unless it says otherwise.

| Check                                                                         | Result                         |
| ----------------------------------------------------------------------------- | ------------------------------ |
| `make check`, `make docs-test`                                                | pass                           |
| `make test` on macOS, Python 3.15                                             | 5,497 passed, 9 skipped        |
| The suite on Linux, 3.11, 3.15 and free-threaded 3.15, at `2d28c719`          | 5,439, 5,441 and 5,441 passed  |
| The suite on Windows 11, 3.15                                                 | 5,156 passed, 350 skipped      |
| CI of the PR                                                                  | 30 of 30                       |
| The toolbar's tests with the processors busy, 12 times each on 3.11 and 3.15t | no failure                     |
| `controls.py` and `mutations.py`                                              | 25 of 25, and 26 of 26 caught  |
| `acceptance.py`                                                               | pass                           |
| `dynamic_gate.py`, 1, 2 and 3 rows, and none at `2d28c719`                    | pass, with the rule told below |
| `functional.py`, 1, 2 and 3 rows                                              | 128 passed, 2 known, at each   |

In the terminals, runs in which something was lost or damaged when the window was resized:

| Terminal                       | During fast output | During slow output | As Enter was pressed |
| ------------------------------ | ------------------ | ------------------ | -------------------- |
| tmux 3.8a, macOS               | 0 of 8             | 0 of 4             | 0 of 4               |
| iTerm2                         | 0 of 8             | 0 of 4             | 0 of 4               |
| Terminal.app                   | 0 of 8             | 0 of 4             | 0 of 4               |
| tmux and xterm, Linux          | 0 of 4 in each     | 0 of 4 in each     | 0 of 4 in each       |
| Classic Windows console, 1 row | 0 of 4             | not run            | 0 of 4               |
| Windows Terminal, 3 rows       | 0 of 4             | not run            | 0 of 4               |

- **Before and after, D1:** in tmux on macOS, with nothing between Enter and the resize, the line
  was lost in 13 of 16 runs at `2973cf56` and in 0 of 16 with the fix.
- **Before and after, D2:** in the classic console, all of the ten lines which another thread
  printed while the pager was open were lost at `2973cf56`. With the fix all ten are there, in order
  (at `116e2c30`), as they are in Windows Terminal.
- **Before and after, the renewal:** in tmux, after a command which cleared the screen or reset the
  terminal, the toolbar was missing in every case before it, and there at the next prompt in every
  case with it, with one row and with three. In the classic console with three rows, a window made
  shorter and put back at once during a command lost the toolbar at `2973cf56`. With the fix 12 of
  12 such checks pass with one row and 12 of 12 with three.
- **A failing callback** is reported once, and the rows are kept, in the classic console and in
  Windows Terminal.
- Each part of the renewal was taken out of a copy of the tree in turn, and the tests caught each.

### The harness

The dynamic gate asks that only the changed cells are written. The renewal writes all of them once,
so the gate now allows that and no more: one paint of the whole band in a window, straight after the
region is installed. An earlier form of the renewal, `116e2c30`, wrote the toolbar three times for
each command. The gate refuses it under the new rule as it did under the old one, which is how it
was found. `6e69f503`, from before the renewal, passes under both, and the final code, `5459941d`,
only under the new one. These three were compared with one row, in 24 rows of screen.

### Not verified, and known

- **The Windows shrink fix has no before and after in a real terminal.** The runs which passed above
  passed in the classic console at `2973cf56` too (4 of 4), so they do not show what the fix does.
  Its tests do, and fail without it. #1815 had measured the fault at 200 lines a second in 4 of 4
  runs in Windows Terminal, the classic console and mintty. That measurement was not repeated, and
  neither was dragging the edge.
- **mintty was not driven.**
- Windows Terminal was driven with three rows only, and the classic console's resizes during output
  with one row only. The other terminals were driven with one row, except where three are named.
- At an idle prompt on Windows, a window which is made shorter and put back within about 0.1 s is
  without its toolbar until the next prompt.
- **D4** in the plan, the toolbar drawn below the visible part of the classic console, was found
  here and is open. It is older than these fixes.
