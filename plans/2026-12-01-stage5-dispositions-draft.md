# Stage 5: dispositions for what PR #1815 leaves open

Drafted 2026-12-01 from the "Still open for the stage" section of PR #1815, and decided by the
maintainer the same day: D1 as written below, and every other row as proposed, including row 22,
which follows from D1. No row is waiting for a decision.

The Stage 5 gate asks that anything not done is deferred explicitly, so that it does not silently
become a prerequisite for Stage 8. Counts are as reported in the PR; nothing here was re-measured
for this record.

None of these is a regression from #1815: each was measured the same or better after its commits,
or comes from `main`.

Stages, for reference: 6 is organizing and simplifying the toolbar code and tests, 7 is the
configurable zero to three reserved lines, 8 is qualification of the integrated feature, including
a person at each supported terminal.

## D1: VT conhost

**Is VT conhost a supported target for reserved rendering?** The plan says it is a qualification
target only "if advertised as supported". Rows 3, 6 and 7 are all conhost-only.

**Decision (maintainer, 2026-12-01): no. VT conhost is not a supported target.** Windows Terminal
and mintty are the required Windows targets. Rows 3, 6 and 7 close as not supported, and row 11
needs nothing. What `AUTO` should do in conhost follows from this and is row 22.

## The table

| # | Item | Seen | From | Proposed | Decision |
| --- | --- | --- | --- | --- | --- |
| 1 | iTerm2: resizing while a command prints very fast can leave one line over the old toolbar | 2 of 16 resizes at 200 lines/s; legacy 0 of 8; not in Terminal.app, tmux or xterm | Reserved line, older than this PR | Accept and document as a known limit in Stage 8. The terminal has taken the output before the application can know of the resize | As proposed |
| 2 | Windows: making the window shorter while a command prints fast prints a line over the old toolbar | 4 of 4 at 200 lines/s in Windows Terminal, conhost and mintty; a mouse drag does it at 4 lines/s; legacy 0 | Reserved line, older than this PR | Fix in its own PR after Stage 6, and make it a stated Stage 8 entry criterion for Windows Terminal. An experiment which checks the size before each write helped; it has not been through the test suite | As proposed |
| 3 | conhost: output lost when the window grows while a command prints | 44 of 201 lines; legacy none | Reserved line | Per D1 | Closed: conhost is not a supported target |
| 4 | Old toolbar row stays when a window grows from 2 rows to 3 during a quiet command | Windows Terminal and mintty; not tried elsewhere | Reserved line; cause known (`reconfigure()` has no previous geometry coming back from below the floor) | Stage 7, which reworks the floor and the resize boundaries for every height | As proposed |
| 5 | Resizing just after a command line is submitted loses the typed line | tmux on Linux 4 of 4; Windows Terminal 14 of 60 between 2 and 35 ms after Enter; legacy keeps it | Reserved line, before and after this PR; not investigated | Investigate in its own issue before Stage 8. It is on two required targets, so it should be a stated Stage 8 entry criterion | As proposed |
| 6 | conhost: resize while the pager is open leaves the prompt too high, and in reserved rendering a stale toolbar row | conhost only | Second half traced to `Geometry.buffer_id` including the window's position | Per D1 | Closed: conhost is not a supported target |
| 7 | conhost: a burst of resizes at a prompt near the top repeats the prompt and leaves a second toolbar row | conhost only; a corner drag does it in legacy too | Partly prompt-toolkit's | Per D1 | Closed: conhost is not a supported target |
| 8 | mintty: the toolbar's bar shrinks to its text once output has scrolled | Both renderings | The Windows pseudo console, not this PR | Accept and document in Stage 8 | As proposed |
| 9 | Output from another thread while the pager is open goes onto the pager's screen in reserved rendering | Not measured; legacy puts it on the main screen | Design question | Decide in Stage 6, with the output-routing review there | As proposed |
| 10 | `more` under the UTF-8 code page prints nothing or garbage for long non-ASCII lines | Windows | `main`; affects every branch | Open an issue against `main`. Not part of this feature | As proposed |
| 11 | One conhost run died at the external pager's wide-character step | Once; not repeated in three more runs | Unexplained | No action unless it recurs. Per D1 it may not matter | No action: conhost is not a supported target |
| 12 | A toolbar style set on the session is not seen by the reserved toolbar, which reads cmd2's theme | Noticed while fixing the bar | Reserved line | Decide in Stage 7, with the painter's content rules: either honor the session's style or document the difference | As proposed |
| 13 | A traceback once on Windows: `RuntimeError: Executor shutdown has been called` | Once in about 470 tries; not with prompt-toolkit alone | Unexplained; a reading of prompt-toolkit's Win32 input reader | No action unless it recurs. Record it in the Stage 8 notes as something to watch for | As proposed |
| 14 | In the legacy console the external pager prints escape sequences | Legacy console only | `main` | Open an issue against `main` | As proposed |
| 15 | `read_secret()` keeps the newline of a paste | Legacy console; not tried with bracketed paste | `main` | Open an issue against `main` | As proposed |
| 16 | Windows Terminal Preview shows the new size over the toolbar for 0.8 s; selecting text stops the view following output | Both renderings | The terminal's own behavior | No action | As proposed |
| 17 | Not yet looked at by a person on Windows: how a drag looks, whether the view comes back after a selection, paste by right-click | The earlier runs moved a real pointer by program | Evidence gap | Stage 8, whose manual procedure is a person at each terminal | As proposed |
| 18 | Not yet looked at: a mouse in the legacy console, and mintty while an edge is moving | Evidence gap | Evidence gap | Stage 8 for mintty. Skip the legacy console: it uses legacy rendering | As proposed |

## Added on 2026-12-01

| # | Item | Seen | From | Proposed | Decision |
| --- | --- | --- | --- | --- | --- |
| 19 | The suite hung about once in 40 runs on Windows under free-threaded Python | 3 hangs in 114 CI runs, all in one pager test | A race in the test harness, not in cmd2 | Done: fixed in `19e6e9df` on this PR. 4,000 repetitions and 50 full-suite runs passed on GitHub's Windows runners afterwards | As proposed |
| 20 | Other test modules create their own pipe input and send keys from the test thread while a display thread runs (`test_command_toolbar.py`, `test_pager.py`) | Not seen to hang or fail | Same class of race as row 19, on `consolidated_toolbar` and `builtin_pager` as well | Wait for the Windows session's probe of those branches. If it records a collision, give those harnesses the same serialization in a small test-only PR | As proposed |
| 21 | `examples/stage5_pager_check.py` is still on the branch | By design | This PR | Already recorded in the PR: remove before `main`, like `stage4_manual.py` | As proposed |
| 22 | What `AUTO` does in VT conhost, now that conhost is not a supported target. Today `AUTO` selects reserved rendering there | Windows check of 2026-11-15: conhost `auto` ran as reserved | Follows from D1 | Two parts. Document conhost as unsupported for reserved rendering in Stage 8. And find out in Stage 6, with the mode-selection code, whether conhost can be told apart from Windows Terminal reliably: if it can, `AUTO` selects legacy there; if it cannot, the documentation is the whole answer | As proposed |

## What this record does not cover

The PR's "What to review" section asks five questions of its own (recording the screen switch
inside a frame, a frame which fails part-way, the wider clearing after a resize, the window-change
signal handler during commands, and the toolbar now being a bar). Those are review questions about
what the PR changes, not deferrals, so they are not in the table.

## What became of these (2026-12-01, later the same day)

- The three items against `main` are issues #1845 (`more` under the UTF-8 code page), #1846
  (escape sequences from `more` in the legacy console) and #1847 (`read_secret()` and a pasted
  newline).
- The resize just after a command line is submitted is not on `main`, so by the maintainer's
  rule it is in the implementation plan and not a GitHub issue: D1 under "Open defects in
  reserved rendering".
- Row 20, the other test modules: the Windows probe recorded no collision, and did record two
  threads reaching the parser in `test_builtin_pager_keeps_toolbar_live` on `builtin_pager` and
  `reserved_row_toolbar`, and in `test_pager.py` on `builtin_pager` only. A test-only change is
  proposed and waits for the maintainer. Details in the Stage 5 record.
- Row 20, decided and done: the maintainer asked for the test-only change on `builtin_pager`.
  `13a15d68` and `96e1f699` there, merged into `reserved_row_toolbar` as `27c39f41`.
- #1815 was merged into `reserved_row_toolbar` (`129b3413`). Stage 5 is closed.
