# Stage 8 — qualification: the automated checks, and D4

Begun 2026-12-24. The stage is on `stage8-qualification`, in cmd2 PR #1914 into
`reserved_row_toolbar`. Its steps and its gate are in
[the implementation plan](../2026-09-07-reserved-row-implementation-plan.md). The PR's description
has the rest of what is in it: the pinned prompt-toolkit, the lane for an upgrade candidate, the
test of the rollback, and the documentation.

**The stage is open.** This record has the checks which a program can make, and the fix of D4. What
is left is at the end.

## 1. Where it was run

Everything ran at `f94903ae`, except what is marked "with the fix". That ran with the code of
`c508fd2b`, which is `f94903ae` with D4 fixed. The fix does nothing on macOS and Linux.
prompt-toolkit is 3.0.53 everywhere.

- **macOS** 27.3.1 on Apple silicon, Python 3.15.3; tmux 3.8a, iTerm2 3.7.10, Terminal.app 2.15.
- **Linux** in Docker on that machine (aarch64), Python 3.11.2, 3.13.18 and free-threaded 3.15.3;
  tmux 3.3a, and xterm 379 on Xvfb.
- **Windows 11**, build 26300, in a virtual machine, Python 3.15.3 for x86-64; the console host
  (`conhost.exe`), Windows Terminal, and the mintty of Git for Windows.

## 2. What was run

| Check                                                                             | Result                                    |
| --------------------------------------------------------------------------------- | ----------------------------------------- |
| `make check`, `make docs-test`, with the fix                                      | pass                                      |
| `make test` on macOS, with the fix                                                | 5,609 passed, 66 skipped                  |
| The suite on Linux, 3.11, 3.13 and free-threaded 3.15, three times each           | 5,603, 5,604 and 5,605 passed, no failure |
| The suite on Windows, with the fix                                                | 5,321 passed, 354 skipped                 |
| The suite on Windows, without it                                                  | 5,315 passed, 1 failed, as told below     |
| `controls.py` and `mutations.py`                                                  | 25 of 25, and 26 of 26 caught             |
| `acceptance.py` in 12, 24 and 40 rows of screen, and with 3 reserved rows in 24   | pass                                      |
| `dynamic_gate.py` in 12, 24 and 40 rows of screen, and with 0, 2 and 3 rows in 24 | pass                                      |
| `functional.py`, 1, 2 and 3 rows                                                  | 128 passed, 2 known, at each              |

The failure on Windows was `test_run_script_with_utf8_file`. It is older than the toolbar's work:
tests which run at the same time share one console and its code page. It passed three times by
itself.

### In the terminals of macOS and Linux

With one reserved row. The scenario is `toolbar_scenario.py`, and the resizes are `resize_cmd.py`,
at 200 and at 4 lines a second, and `resize_at_submit.py`.

| Terminal        | Scenario | Resized during fast output | During slow output | As Enter was pressed |
| --------------- | -------- | -------------------------- | ------------------ | -------------------- |
| tmux, macOS     | 43 of 43 | 0 of 4 damaged             | 0 of 4 damaged     | 0 of 4 lost          |
| iTerm2          | 43 of 43 | 0 of 4 damaged             | 0 of 4 damaged     | 0 of 4 lost          |
| Terminal.app    | not run  | 0 of 4 damaged             | 0 of 4 damaged     | 0 of 4 lost          |
| tmux, Linux     | 43 of 43 | 0 of 4 damaged             | 0 of 4 damaged     | 0 of 4 lost          |
| xterm, on Linux | 43 of 43 | 0 of 4 damaged             | 0 of 4 damaged     | 0 of 4 lost          |

The scenario presses single keys, which Terminal.app's scripting cannot do.
`reserved_lines_tmux.py`, with 1, 2 and 3 rows, passes in both tmux versions.

### In the terminals of Windows, with the fix

Each check is a session of its own in a real window: 108 of them, of which 107 passed.

| Check                                                                              | Console host | Windows Terminal |
| ---------------------------------------------------------------------------------- | ------------ | ---------------- |
| Resized during output at 200 lines a second, each way, 1 and 3 rows                | 8 of 8       | 8 of 8           |
| The window's lower edge moved up and down during that output, 1 and 3 rows         | 2 of 2       | 2 of 2           |
| Resized as Enter was pressed, each way, 1 and 3 rows                               | 8 of 8       | 8 of 8           |
| Made shorter or taller 2, 8, 15, 25 and 35 ms after Enter                          | 10 of 10     | 10 of 10         |
| The screen cleared (`ESC[2J`, `cls`) or the terminal reset (`ESC c`), 1 and 3 rows | 6 of 6       | 6 of 6           |
| Another thread's output while the pager is open, 1 and 3 rows                      | 2 of 2       | 2 of 2           |
| A callback which fails, 1 and 3 rows                                               | 2 of 2       | 2 of 2           |
| Resized and put back during output, after 0, 0.05 and 0.7 s, 1 and 3 rows          | 24 of 24     | not run          |
| Resized and put back at the prompt, after 0 and 0.3 s                              | 7 of 8       | not run          |

The check which failed is the window made shorter and put back at once at an idle prompt. It is
without its toolbar until the next prompt, with the fix and without it, as the Stage 7 record says.

**mintty** was made shorter while a command printed 200 lines a second, and put back. A picture of
the window showed the last lines, the prompt and the toolbar in place both times. Its scrollback was
not read. In some of the pictures only the toolbar's text was highlighted and the rest of its row
was not, until Enter was pressed. The console's own copy of that row was highlighted in full, and
what mintty was sent skips the blank cells (`ESC[94C`), so this comes from between the two. It was
seen without the fix too.

### What the plan asked to have repeated

- **#1815 in Windows Terminal and mintty.** Windows Terminal is clean in the runs above, of which
  two made the window shorter and two moved its edge. It had been damaged in 4 of 4. The edge was
  moved by a program, in 60 small steps, and not by a hand on the mouse. mintty was only looked at,
  as told above.
- **D1 in Windows Terminal.** The line was kept in all 10 runs with the resize 2 to 35 ms after
  Enter, and in the 8 with nothing between the two. It had been lost in 14 of 60. Ten clean runs
  would come up about 7 times in 100 if that rate still held.
- **Clear and reset.** Done in both Windows terminals. Still to be done in iTerm2, Terminal.app and
  xterm.

## 3. D4: the prompt and the toolbar out of view in the console host

The cause and the fix (`c508fd2b`) are in the plan, under "D4". This is what was measured. The
window was 100 columns by 30 rows with little in it, unless it says otherwise.

| What was done to the window                                       | Without the fix     | With it         |
| ----------------------------------------------------------------- | ------------------- | --------------- |
| 100x38, 70x30, 100x30, half a second apart                        | out of view, 5 of 5 | in view, 4 of 4 |
| The same after 100x30 and 100x18, and with 120x30 before the last | out of view, 5 of 5 | in view, 4 of 4 |
| 100x40, 100x20, 80x30, 100x30                                     | in view, 2 of 2     | in view, 2 of 2 |
| 70x38, 100x30                                                     | in view, 3 of 3     | in view, 2 of 2 |
| Its corner dragged in and out, the window nearly empty or full    | out of view, 3 of 3 | in view, 3 of 3 |
| Resized while the pager was open, three ways                      | in view, 3 of 3     | in view, 3 of 3 |

- "In view" means that the window shows the rows which escape sequences address, with the toolbar on
  its last rows and the cursor above them, both after the resizes and after Enter.
- A drag of the corner is enough, so this is not a rare fault. The first measurement had it in only
  4 and 6 sessions of 30. Why it was seen less often then is not known.
- Without the fix the prompt also moved down, by 15 to 33 rows. With it the prompt stayed where it
  was.
- A copy of the old toolbar can stay in the buffer below the window, with the fix and without it.
  Sixty lines printed afterwards were whole and in order, and no old toolbar line was among them, in
  6 of 6 sessions of each tree and after every drag.
- Each part of the fix was taken out of a copy of the tree in turn, and the tests caught each.

The documentation called the console host unsupported because of D4. It now names it among the
terminals which reserved rendering is meant for.

## 4. Not verified

- A person has not looked at it: step 3's list, and the assessment of flicker of step 4.
- GNOME Terminal's engine (VTE), and byobu.
- iTerm2, Terminal.app and xterm with 2 or 3 rows, and a clear or a reset in them.
- mintty beyond the pictures. Windows Terminal resized and put back.
- Legacy rendering in the console host after its corner is dragged. #1815 found its toolbar below
  the window as well, and this fix does not touch legacy rendering.
- A version of Windows other than this one. The fix rests on what `SetConsoleCursorPosition` does in
  conhost. In a version where it does not move the window, D4 would remain as it was.
