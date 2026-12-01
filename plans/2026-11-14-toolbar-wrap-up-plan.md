# Bottom toolbar wrap-up plan (issue #1743)

Date: 2026-11-14. Status: steps 1 and 2 accepted by the maintainer the same day. Step 1 is done.
#1745 is marked ready and awaits a maintainer review; its Windows manual check is done. Step 3 is
done too: #1761 (Stage 4) is merged into `reserved_row_toolbar`. See "Progress". Steps 4 and 5 and
the choices in "Decisions needed" are still open. Supplements, and does not replace, the
[reserved-row implementation plan](2026-09-07-reserved-row-implementation-plan.md).

## Progress (2026-11-14)

- **Step 1 done.** #1744 closed with a pointer to #1745; `persistent-bottom-bar` deleted locally and
  on the remote.
- **Step 2 prepared.** `consolidated_toolbar` reached `809a1d55`, CI 32/32, and was marked ready for
  review with a reviewer guide posted on the PR. Five commits were added after driving the branch in
  a pseudo-terminal on macOS and in a Linux container, each with regression tests:
    - `189ab53c` Ctrl-Z then `fg` left the terminal cooked on Linux (port of stage 4's `66513f6c`).
    - `47308238`, `809a1d55` a raising `get_bottom_toolbar()` printed hundreds of tracebacks per
      second; the display now stops on its first error and reports it once.
    - `fb4a2d9f` unfinished lines of output (`Working...`, `\r` progress lines, a last line with no
      newline) were erased by the toolbar's redraw. The stdout proxy now ends such a line on screen
      and continues it when more output arrives.
    - `b511661d` documentation of the lock rule below, and the key-bindings cache comment.
- **Known limitation left in #1745:** a command which holds a lock that `get_bottom_toolbar()`
  takes, across anything that pauses the toolbar, hangs the application. Documented with a warning.
  `reserved_row_toolbar` bounds that wait; porting it was judged too large for this PR.
- **Found along the way, relevant to steps 3 and 4:** legacy rendering on the reserved-row branches
  has the same unfinished-line erasure that `fb4a2d9f` fixes, while reserved rendering gets every
  case right. Merging `consolidated_toolbar` into `reserved_row_toolbar` brings the fix, and will
  conflict in `cmd2/command_toolbar.py` (the Ctrl-Z fix exists on stage 4 in a slightly different
  form, and `_install_legacy_proxy()` constructs the proxy).
- **Windows manual check done (2026-11-14, evening).** The maintainer ran the check script in real
  Windows terminals from a Windows VM (Windows Terminal, conhost, mintty, and the legacy console)
  and posted the results on #1745. It found three defects in the unfinished-line fix, each fixed
  with a regression test: `ac0cc0bc` (rows counted by a width one column short of where a Windows
  console wraps), `cbfb5660` (a line reaching the last row showed its first row twice) and
  `939ce21e` (a legacy console wraps as soon as a row is full).
- **`cbfb5660` checked on macOS and Linux, one more fix.** It had only been run on Windows. A new
  harness scenario, `tall`, found that a two-row toolbar was still allowed for as one row: each run
  of the prompt-toolkit application forgets what it drew, and the toolbar is left out until the
  terminal answers a cursor position request, which is after a command's first output. `2f4b5ddb`
  remembers the rows from the last frame which drew the toolbar. Not rerun on Windows.
- **Heads after that:** `consolidated_toolbar` `2f4b5ddb`, merged into `reserved_row_toolbar`
  (`56d57f56`, conflicts in `cmd2/command_toolbar.py` and its tests) and from there into
  `stage4-handoffs-integration` (`712f353b`, clean). All three pass `make check`, `make test` and
  `make docs-test` and are pushed.
- **Step 3 status:** #1761 is marked ready and its last gate is closed: the native Windows Terminal
  check of the idle-prompt 2 → 3 row resize passed at `91463a27` (results on #1761). The maintainer
  approved the merge and #1761 was merged into `reserved_row_toolbar` as `54c3366f`; the stage
  branch is deleted. **Step 3 is done.**
- **2026-11-15: the lineage gained a branch.** The built-in pager was taken out of #1745 and
  proposed as #1814 (`builtin_pager`, stacked on `consolidated_toolbar`), so the lineage is now
  `consolidated_toolbar` ⊂ `builtin_pager` ⊂ `reserved_row_toolbar`. #1745 is 702 source lines, down
  from 1,052. `reserved_row_toolbar` merges `builtin_pager`, never `consolidated_toolbar` directly,
  because the latter carries the commit which removes the pager. #1813 (print `ppaged()` output when
  the pager program is missing) is a separate small PR to `main`. The details are in the
  [Stage 5 record](2026-09-07-reserved-row-stage-notes/2026-11-14-stage5-pager-spike.md).
- **Harness:** `consolidated_app.py`, `functional.py` and `functional_app.py` were added to
  `toolbar-flicker-harness/`; its README describes them. Acceptance captures for #1745 are under
  `runs/*-pr1745-*`.

## Where things stand

All four branches contain `main` as of `c2eef0b1` (4.4.2 plus the bracketed-path completion fix),
pass `make check`, `make test` and `make docs-test` locally, and are pushed.

| Branch                        | PR       | Base                   | Source added          | Tests added | State                           |
| ----------------------------- | -------- | ---------------------- | --------------------- | ----------- | ------------------------------- |
| `persistent-bottom-bar`       | #1744    | `main`                 | 450 lines, 3 files    | 590         | Superseded                      |
| `consolidated_toolbar`        | #1745    | `main`                 | 839 lines, 4 files    | 1,338       | Complete, validated, unreviewed |
| `reserved_row_toolbar`        | none yet | `main`                 | 5,514 lines, 15 files | 9,580       | Stages 0–3 merged               |
| `stage4-handoffs-integration` | #1761    | `reserved_row_toolbar` | 5,815 lines, 15 files | 10,466      | Stage 4 gate open               |

Line counts are each branch's whole diff against `main`, so the last two rows include everything in
the rows above them.

### The branches are one lineage, not three alternatives

Every non-merge commit of `persistent-bottom-bar` is in `consolidated_toolbar`, and every non-merge
commit of `consolidated_toolbar` is in `reserved_row_toolbar` (each branch carries its own copy of
the one window-title follow-up commit). The consolidated design is the reserved design's
`ToolbarMode.LEGACY` path: the rendering cmd2 uses on legacy Win32 consoles, dumb terminals,
terminals under three rows, and any prompt-toolkit version other than 3.0.53.

So "which branch" is really "how far along one line to go before merging to `main`, and in how many
steps". Merging #1745 is not a detour from the reserved-row work. It is its first 15%.

### What each step buys and costs

- **#1744** has nothing #1745 lacks, and has a known defect #1745 fixes by construction (a multiline
  toolbar is cut to one row during commands).
- **#1745** resolves what issue #1743 asks for: the toolbar persists and refreshes while commands
  run, during `read_input()` and `read_secret()` prompts, and during paging. It leaves the flicker
  that has always existed when prompt-toolkit redraws. It makes no API change. Its coupling to
  prompt-toolkit internals is the set listed in the #1743 analysis: the `PromptSession` layout
  shape, a few renderer calls, and live mutation of the session's application.
- **Reserved rows** remove the flicker and keep the toolbar through more transitions. The cost is 7x
  the source, a bridge that reads or writes ten private `Renderer` attributes (`_last_screen`,
  `_cursor_pos`, `_waiting_for_cpr_futures`, ...), and qualification against exactly one
  prompt-toolkit version. Each prompt-toolkit release needs requalifying before `AUTO` selects
  reserved rendering on it. It also replaces `enable_bottom_toolbar` with `bottom_toolbar_mode`, a
  breaking change.

### What is still open on the reserved-row work

- Stage 4: the Windows Terminal idle-prompt 2 → 3 row repaint corruption was the recorded blocker.
  `37645b59` (repaint after minimum-height reacquisition) was committed about an hour after the
  handoff note that records it. Whether it fixes the defect on a real Windows machine is not
  recorded anywhere I could find.
- Stages 5 (pager spike), 6 (`cmd2/toolbar/` package), 7 (0–3 reserved lines) and 8 (real-terminal
  qualification, including the coworker's Windows runs) have not started.
- Until Stage 7, reserved rendering truncates a multiline toolbar to one row with an ellipsis, which
  legacy rendering does not. `AUTO` is therefore not yet a safe replacement for
  `enable_bottom_toolbar=True`, which is what the branch's changelog currently tells users to do.
- Before `main`: remove `scripts/toolbar_inventory.py` (loose end L2) and
  `examples/stage4_manual.py`.
- The last feature commit on Stage 4 is dated 2026-09-26. Since then the branches have only been
  kept current with `main`.

### Two facts that shape the plan

1. **Nothing can reach `main` without another maintainer's approval.** #1744 and #1745 report
   `REVIEW_REQUIRED`, and none of the three PRs has a review since the requests of 2026-09-06 and
   2026-09-12 (#1761 has one outside contributor's test report). An 839-line PR is a realistic ask.
   A 5,800-line one is not.
2. **Long-lived branches are already costing correctness.** This merge was textually clean except
   for the changelog, yet it silently broke the feature: 4.4.2 made `run_editor()` call the new
   `_run_shell_command()` instead of `do_shell()`, which bypassed `@suspend_toolbar` and would have
   launched the editor inside the live toolbar (and, in reserved mode, inside the scroll region).
   Fixed on all four branches by moving the decorator, with a regression test. The next merge can do
   the same thing somewhere a test does not happen to look.

## Recommendation

Land the lineage in order, in reviewable pieces, instead of choosing one branch.

### Step 1 — close #1744

Comment that #1745 contains it, close the PR, delete the branch. One fewer branch to keep current.

### Step 2 — merge #1745 and ship it as 4.5.0

This closes the user-facing ask in #1743 now, with no API break, on code that has been stable since
September.

1. Add the comment at the `key_bindings` swap in `CommandToolbar` about prompt-toolkit's
   un-invalidated merged-bindings cache (noted in the #1743 analysis, not yet in the code). The
   layout-shape guard already has a test.
2. Check the PR description against the current head, mark it ready for review, and ask for a review
   focused on `command_toolbar.py` and `pager.py`.
3. After it merges, retitle #1743 or open a follow-up issue for flicker-free rendering so the
   remaining work has an accurate home.

### Step 3 — merge `main` into `reserved_row_toolbar` and close Stage 4

After step 2 the reserved-row diff against `main` shrinks to the reserved-row layer alone.

1. Get the 2 → 3 row transition retested on Windows Terminal at the current head. That is the one
   recorded Stage 4 blocker and only a real machine can close it.
2. Refresh the Stage 4 implementation record, review #1761, merge it into `reserved_row_toolbar`.

### Step 4 — land reserved rendering in `main` as an experimental opt-in

Follow the precedent of `@with_annotated` (experimental in 4.0.0, stable in 4.3.0).

1. Remove the two leftover files. Document reserved rendering as experimental in
   `docs/features/prompt.md` and the changelog.
2. Settle the API so the upgrade is not a trap: either keep `enable_bottom_toolbar` as a deprecated
   alias, or have the changelog point existing users at `LEGACY`, with `RESERVED` and `AUTO` as the
   opt-in. Do not tell users to switch to `AUTO` before Stage 7.
3. Open `reserved_row_toolbar` → `main`. It is large however it is cut, so offer reviewers the
   merged stage PRs (#1751, #1756, #1757, #1758, #1761) as the reading order.

### Step 5 — finish Stages 5–8 as ordinary PRs against `main`

Pager disposition, package reorganization, 0–3 reserved lines, then qualification. Each is
independently reviewable. Promoting the default, or pointing users at `AUTO`, stays the separate
maintainer decision the existing plan already makes it, after Stage 8.

## Decisions needed

1. **Sequence or wait?** The alternative to steps 2–4 is the original plan: keep everything on the
   integration branch through Stage 8 and merge once. That keeps experimental code out of releases,
   at the cost of leaving #1743 open for the duration, one very large review, and more merges like
   today's.
2. **Where is the cut line for step 4?** After Stage 4 (recommended), or after Stage 6 so the code
   arrives in `main` already organized under `cmd2/toolbar/`. Later means a tidier first impression
   and a longer-lived branch.

A third option exists and is worth naming: stop at step 2 and shelve reserved rows. Nothing in steps
1 and 2 forecloses it or commits to the opposite, which is the main reason to do them first.
