# Stage 8 — qualification

Begun 2026-12-24. The stage is on `stage8-qualification`, in cmd2 PR #1914 into
`reserved_row_toolbar`. Its steps and its gate are in
[the implementation plan](../2026-09-07-reserved-row-implementation-plan.md). The PR's description
has the rest of what is in it: the pinned prompt-toolkit, the lane for an upgrade candidate, the
test of the rollback, and the documentation.

**The stage is closed, 2026-12-26.** Sections 1 to 5 have the checks which a program can make, the
fix of D4 and the fix for dragging a window, as they were written on 2026-12-24. Section 6 has what
came after: the reviews, the tests by hand, and what was not tested.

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

## 5. Update, later on 2026-12-24: dragging the window

The checks which section 4 lists as not run were run, except for a person's look. VTE was the new
terminal, and it had a fault which the others had hidden. It is fixed in `4e30ebf3`, in PR #1914.

### What happened

Dragging the edge of the window at an idle prompt erased the last 1 to 8 lines of output, or painted
the toolbar over them. In VTE, up and down at 8 to 50 ms a row, it did so nearly every time, and at
100 ms a row never. iTerm2 had it too, and Terminal.app, tmux and xterm did not. Legacy rendering
does not have it, nor does an application with no toolbar.

### The cause

After a resize cmd2 asks where the cursor is, goes to that row by its number, and erases from there
down to draw the prompt. The toolbar was painted at rows named by number too. A terminal takes on
its new size at once, but reads what it was sent in batches, 10 to 15 ms apart in VTE. In a drag it
has been resized again by then. A window which grows brings lines back from the scrollback and moves
everything down, so the row of that number holds output.

### The fix

- The prompt is drawn on the row the cursor is on, with a carriage return, where the terminal has
  just reported that row and nothing has been drawn since. The number is still used where the cursor
  is known to be somewhere else, and on Windows, which does not report it.
- The toolbar's rows are counted from the terminal's last row, which a row number past the end goes
  to.
- A full paint of the toolbar takes its rows again first, as a new prompt already did. A window made
  shorter drops rows from the bottom, so output can be on the toolbar's rows by the time it is
  painted. Taking them again makes room below the cursor.
- The rows are also taken again as the prompt is erased, and when the cursor is reported to be on
  one of them. A window resized and put back before cmd2 looked at its size seemed not to have
  changed. The terminal had dropped the scroll region, and could have moved the prompt on to the
  toolbar's row. The report of that row was refused, and the prompt was not drawn again until the
  next key.

A test replays drags on an emulated terminal which reads late. Each part of the fix was taken out of
a copy of the tree in turn, and the tests caught each.

### Before and after

The window was resized a row at a time by a program, after numbered lines were printed. The screen
and the scrollback were read afterwards, and every line ever printed was looked for. The script is
not in this repository. These are the sessions in which output, the prompt or the toolbar was
damaged or missing.

| Terminal and movement                                                                       | `c508fd2b` | `4e30ebf3` |
| ------------------------------------------------------------------------------------------- | ---------- | ---------- |
| VTE, taller and back, and back and forth, 8, 16 and 30 ms a row, 3 rows of toolbar          | 18 of 18   | 0 of 18    |
| iTerm2, back and forth, 8 and 16 ms a row, 1 and 3 rows                                     | 18 of 24   | 1 of 24    |
| VTE, resized and put back at once, 1 row                                                    | 6 of 72    | 0 of 72    |
| VTE, shorter and back, 16 and 50 ms a row, while a command prints 20 lines a second, 3 rows | 4 of 8     | 0 of 8     |

Further movements with `4e30ebf3`: 0 of 60 in VTE with 1, 2 and 3 rows, 0 of 40 in tmux and xterm
with 3, and 3 of 54 in iTerm2 with 1 and 3.

### The rest of section 4

With the code of `4e30ebf3`, unless it says otherwise:

- **VTE** 0.70.6 (Debian 12): the scenario is 43 of 43. Resized as Enter was pressed, put back at
  once, and cleared or reset, nothing was lost.
- **byobu**, and iTerm2, Terminal.app and xterm with 2 or 3 rows, with a clear and a reset: clean.
  The scenario is 43 of 43 in Terminal.app too.
- **Windows**, with everything but the last item of the fix's list as it concerns the cursor's
  report, which Windows does not send: 5,354 passed and 354 skipped in the suite. 125 of 128 checks
  passed in the console host and Windows Terminal, resized and put back among them. The other 3 are
  the window made shorter and put back at once at an idle prompt, as in section 2. In Windows
  Terminal that failed in 6 of 8 without the fix.
- **Legacy rendering in the console host** still has the fault of #1815 after a drag of the corner,
  in 3 of 3.
- **mintty** loses 8 lines when its window grows during output, with no toolbar too.
- `make test` on macOS: 5,647 passed, 66 skipped. The harness passes as in section 2.
  `dynamic_gate.py` had looked for the toolbar by the number of its row, found none, and now knows
  both forms.

### What is left

- iTerm2 at 8 ms a row can still lose 1 to 3 lines above the prompt, now and then.
- VTE, and now and then iTerm2, can mix a line or two with the text of the old toolbar if the window
  is resized while a command prints some 200 lines a second.
- In both cases the terminal has been sent the text and has not drawn it yet, which cmd2 cannot take
  back. The documentation says so, under "Resizing the Terminal".
- A person has not looked at any of this, nor dragged a window by hand.

## 6. Update 2026-12-26: reviews, the tests by hand, and the end of the stage

PR #1914 was merged on 2026-12-24 as `d99a4939`, after a second review whose six findings were fixed
in `3953d814`. They were in the code of earlier stages: output which is not text, several threads
which suspend the toolbar, a toolbar which does not come back in ten seconds, a prompt of several
lines drawn twice after a resize, a terminal which refuses to give the rows back, and the style of
the choice in `select()`.

### Reviews of the whole feature

- **#1919** (`0bd7dc68`). With rows reserved, the first frame of a prompt deleted a line which a
  thread, or a command without its display, had left there without a newline. A cursor report which
  was refused also made prompt-toolkit take the terminal for one which does not reply.
- **#1921** (`2c9dfae9`). A toolbar callback which does not return held up the end of a command for
  20 seconds and not 10. Taking the toolbar away left an empty bar. The check of the lock order,
  which only tests used, was removed.

### By hand

The maintainer used a small application with `AUTO` in each terminal, with prompt-toolkit 3.0.53 and
one reserved row. These steps were the same in all but Ptyxis:

1. Print 50 lines a second for ten seconds, and type a command and Enter meanwhile.
2. Print 100 lines and scroll back through them.
3. Leave a line unfinished, during a command and at the end of one, and show a progress bar.
4. Page through 500 lines.
5. Run a full-screen program.
6. Print 20 lines a second for 15 seconds, and drag the window's edge and then its corner. In tmux
   the border between two panes was dragged too, and in VS Code the edge of the terminal's panel.
7. Quit, and print in the shell.

More was done in some of them. iTerm2 also had text selected with the mouse, the prompts of a
command (`read_input()`, `read_secret()` and `select()`), Ctrl-C, Ctrl-Z and `fg`, messages above
the prompt while typing, a drag at the idle prompt, a run with three rows, and legacy rendering for
comparison. GNOME Terminal also had Ctrl-Z and `fg`, and a drag at the idle prompt. The console host
also had a drag at the idle prompt. Ptyxis had steps 1 and 6 and a drag at the idle prompt.

A result of "fine" is the maintainer's word for the whole list, and not a measurement.

| System       | Terminal                       | Result                                                                             |
| ------------ | ------------------------------ | ---------------------------------------------------------------------------------- |
| macOS 27.3.1 | iTerm2                         | Lines mixed with the old toolbar in a drag. Fixed in #1924, then fine but as below |
| macOS 27.3.1 | Terminal.app                   | Fine                                                                               |
| macOS 27.3.1 | tmux                           | Fine                                                                               |
| macOS 27.3.1 | VS Code 1.151.1                | Fine                                                                               |
| macOS 27.3.1 | Warp                           | Fine                                                                               |
| Windows 11   | Windows Terminal               | Fine. The toolbar is away while the window is dragged, and back when it stops      |
| Windows 11   | Console host                   | Fine                                                                               |
| Windows 11   | mintty 3.8.3                   | The bar ended after its text, fixed in #1925. It flickers while a command prints   |
| Ubuntu 26.04 | GNOME Terminal 3.58 (VTE 0.84) | Fine                                                                               |
| Ubuntu 26.04 | Ptyxis 50.1 (VTE 0.84)         | Fine                                                                               |

Those after iTerm2 had the fix of #1924, and those on Ubuntu had #1925 as well.

**Flicker**, which step 4 wants recorded apart from the rest: none was reported but in mintty.

### The two faults

**#1924** (`ebfe65bb`): iTerm2 drops the scroll region at each step of a drag, and tells of the new
size only about every 0.2 seconds. In between, the end of a line took the cursor on to the old
toolbar's row, and the next line was written over it. The behavior since is in §10 of the design.
Measured in real iTerm2 windows:

|                                                | Before    | After    |
| ---------------------------------------------- | --------- | -------- |
| Damaged lines in a drag while a command prints | 5 to 11   | 0        |
| Lines lost when commands end during a drag     | 29 of 588 | 7 of 588 |

**#1925** (`af7629ea`): Windows sends mintty the last row again for each line of output, without the
spaces at its end. This is in §11 of the design. Pictures of the window, taken while a command
printed 20 lines a second:

|                        | Pictures | Whole row highlighted | Only the text | No toolbar |
| ---------------------- | -------- | --------------------- | ------------- | ---------- |
| Reserved, before       | 312      | 36                    | 276           | 0          |
| Reserved, after        | 277      | 277                   | 0             | 0          |
| Legacy, for comparison | 318      | 24                    | 172           | 122        |

After it was made shorter during output the bar was whole in 4 of 4, and in 0 of 4 before. This also
explains the bar which section 2 saw highlighted only in part. With two reserved rows the lower one
was missing in 22 of 126 pictures, which cmd2 cannot prevent.

### The limit which was accepted

Dragging the corner of an iTerm2 window back and forth very fast, with a toolbar of three rows and a
command which printed 20 lines a second, left a copy of the toolbar in the output. In such a drag
the window gets much shorter in a single step. If there are empty rows above the toolbar then,
iTerm2 moves the output into its history and leaves the cursor on the toolbar's last row, where the
next line is written. iTerm2 does the same without cmd2. Corners dragged by a program, much harder
than a hand would, left a copy:

| Rendering                                                     | Drags with a copy left behind |
| ------------------------------------------------------------- | ----------------------------- |
| Reserved, as it is                                            | 6 of 11                       |
| Reserved, with the toolbar hidden while the window is resized | 0 of 18                       |
| Legacy                                                        | 0 of 18                       |

The second row was tried and not kept. It would take the toolbar away on every resize, for about
half a second after it as well, to prevent something which few will ever see. The maintainer chose
to document the limit (`91bcc52f`).

### Not tested

- byobu and xterm by hand. A program drove both, as section 5 says.
- Wide characters in the toolbar, very short windows and two reserved rows by hand, and three
  outside iTerm2. Tests and programs cover these.
- The mintty configuration of the original report, if it differs from the one here.
- A version of Windows other than 11, and a Linux desktop other than GNOME.
- The fix of #1925 by a person. Its evidence is the pictures above.
