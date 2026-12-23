# Stage 7 — zero to three reserved toolbar lines

Started 2026-12-22 on `stage7-reserved-lines`, created from `reserved_row_toolbar` at `b7e60b35`. It
is in PR #1912 into `reserved_row_toolbar`. The stage's steps and its gate are in
[the implementation plan](../2026-09-07-reserved-row-implementation-plan.md), and the contract is in
sections 5.3, 7.1 and 12.2 of
[the design](../../specs/2026-09-06-reserved-row-toolbar-design-spec.md).

Everything below was run on macOS (Apple silicon) at `67515539` or `2973cf56`, which differ only in
tests, unless it says otherwise.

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

- Windows and Linux, when this was written. The new tests run there in the CI of #1912. No Windows
  terminal has been driven with two or three rows.
- iTerm2, Terminal.app and xterm with two or three rows. Stage 8 has every count in every terminal.
