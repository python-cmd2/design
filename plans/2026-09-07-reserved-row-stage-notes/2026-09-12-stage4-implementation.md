# Stage 4 implementation record

Date: 2026-09-12. Status: initial implementation ready for review; stage gate open. Branch:
`stage4-handoffs-integration`, based on `f32770b0` (Stage 3 merge). Changes are uncommitted. No
dependency or default-mode changes.

## Implemented

- `ReservedToolbar.prompt_session()` / `prompt_application()` bind temporary renderer bridges to the
  same physical display and transaction lock. Command input is stopped first; temporary
  output/filter/job-control bindings are restored on success, interruption, exceptions, and
  reservation abandonment.
- `read_input` and `read_secret` retain the band and inherit the main content and styling. `select`
  pauses the command reader and binds its choice application. The choice application is created
  through prompt-toolkit 3.0.53's private `ChoiceInput._create_application()` before running; its
  construction/layout contract must be rechecked during dependency qualification.
- Ctrl-Z retains upstream support checks, process-group semantics, input detach, CPR settling, and
  cooked-mode restoration. The scheduled `run_in_terminal` callback releases rows before SIGTSTP and
  reacquires after continuation. Signal dispatch does not take terminal locks. Suspending an already
  handed-off pager does not install a reservation in its alternate screen.
- Built-in pager layout sees physical geometry on its first frame. Output fitting the usable region
  does not subtract the toolbar reservation a second time. Adapter buffer switches only reacquire
  handoffs they own. A failed exit erase attempts upstream mode/buffer reset before returning the
  main-screen band.
- Failed reacquisition abandons the reservation and restores bindings. A guest's exception remains
  primary when cleanup also fails; the cleanup error is retained for diagnostics.

## Tests and evidence

Environment: macOS 26.6.2 arm64, CPython 3.15.0rc2, prompt-toolkit 3.0.53. Terminal tests use the
real VT backend, pipe input, and the existing pyte emulator.

- `TestNestedPrompts`: completion with asynchronous selection, secret masking, choice selection,
  trailing typeahead, sole input ownership, no margin release, Ctrl-C/EOF, resize plus failure, and
  fallback restoring both prompt owners.
- `test_ctrl_z_releases_before_signaling_and_reacquires_after_resume` drives the actual key-binding
  path for command, prompt, and pager. The stop syscall is mocked; physical margins and geometry are
  observed at that boundary, then the terminal is resized before returning. This is not real OS
  job-control proof.
- `TestPager`: first-frame full geometry, exact usable-height fit, and extended failure tests
  proving alternate-screen exit and partial-output preservation.
- Termination-handler unwinding stops the command thread and restores outputs and margins.
  Failed-resume tests cover successful and failing guest bodies.
- Full suite: 2647 passed, 6 skipped. `make check` and `make docs-test` pass.
- Three in-memory mutations are rejected: disable managed nested acquisition, omit the job-control
  wrapper, and omit pre-layout pager release. Logs are under
  `/private/tmp/cmd2-stage4-mutation-*.log`.
- Observer controls: 23/23; observer mutations: 24/24 discriminate, 1 not applicable;
  acceptance-driver history self-tests: 7/7.
- Initial acceptance and dynamic captures pass at 12/24/40 rows under
  `toolbar-flicker-harness/runs/*-stage4-initial-*`. Final-code captures use labels
  `stage4-final-<rows>-acceptance` and `stage4-final-<rows>-dynamic_gate`; inspect their immutable
  result and manifest records. Final results are recorded below after the runs finish.

## Open gates and follow-up

This starts Stage 4; it does not declare its full integration matrix qualified. Review the changes
before committing. No Markdown is to be committed without maintainer approval.

- Run Windows CI and the real Windows Terminal/mintty transition matrix.
- Run real POSIX foreground job-control checks (Ctrl-Z, shell commands while stopped, resize, fg,
  repeated suspend/resume). The automated tests replace the stop syscall and do not prove foreground
  process-group or tty-mode behavior.
- Verify pager buffer/margin behavior and scrollback in real terminals; pyte does not model
  alternate screens. Wire assertions and layout tests do not close that gate. Recheck
  standalone/external pagers and inherited subprocesses, editors, pipelines, and embedded
  interpreters on the required backends.
- Existing Stage 3 resize tests remain active, including quiet-command polling, height-floor
  recovery, and displaced partial output. New tests add resize during nested input and job-control
  handoff. A broader real-terminal transition matrix remains necessary.
- Reservation height remains one line under the current public API. Multiline configurable
  reservations and default promotion remain separately scoped.

## Final-code capture results

All six runs exited successfully and reported PASS. Acceptance confirms zero toolbar disappearances,
exactly-once complete history, and no toolbar leakage. Dynamic gates confirm 8/8 content advances
and partial paints, zero erases, and no cursor reports in the band at each height. These remain
ordinary-command gates, separate from intentional handoffs and manual transition qualification.

- [20260912T150012Z-stage4-final-12-acceptance](../toolbar-flicker-harness/runs/20260912T150012Z-stage4-final-12-acceptance/result.json)
- [20260912T150031Z-stage4-final-12-dynamic_gate](../toolbar-flicker-harness/runs/20260912T150031Z-stage4-final-12-dynamic_gate/result.json)
- [20260912T150040Z-stage4-final-24-acceptance](../toolbar-flicker-harness/runs/20260912T150040Z-stage4-final-24-acceptance/result.json)
- [20260912T150105Z-stage4-final-24-dynamic_gate](../toolbar-flicker-harness/runs/20260912T150105Z-stage4-final-24-dynamic_gate/result.json)
- [20260912T150114Z-stage4-final-40-acceptance](../toolbar-flicker-harness/runs/20260912T150114Z-stage4-final-40-acceptance/result.json)
- [20260912T150146Z-stage4-final-40-dynamic_gate](../toolbar-flicker-harness/runs/20260912T150146Z-stage4-final-40-dynamic_gate/result.json)

Final full-suite rerun: 2647 passed, 6 skipped (4.11 seconds).

## Closure evidence — 2026-11-14

Head `16d24282` on `stage4-handoffs-integration`: this branch with `main` through 4.4.2 and
`consolidated_toolbar` through `809a1d55` merged in by way of `reserved_row_toolbar` (`32e6cec5`).
The sections above describe the initial implementation of 2026-09-12 and are kept as written; where
they disagree with this one about counts or status, this one is current.

Environment: macOS 27.2.0 arm64, CPython 3.15.2, prompt-toolkit 3.0.53, pyte for emulation. Linux
runs used `ghcr.io/astral-sh/uv:python3.13-bookworm-slim` (kernel 7.0.14-linuxkit, CPython 3.13.11)
with `procps`, `vim-tiny` and `less` installed.

### What changed since the 2026-09-12 record

- Job control for terminal pipelines and the display thread's Ctrl-Z stop (`66513f6c` and the
  commits of 2026-09-12 to 2026-09-26 listed in the PR).
- Bounded display shutdown at the next prompt (`06608b0c`, `80ce6a29`, `7f6b8dc8`).
- From `main`: 4.4.0 window titles, 4.4.2 `run_editor()`. The latter bypassed `@suspend_toolbar`,
  which now sits on `_run_shell_command()`.
- From `consolidated_toolbar` (PR #1745): the display stops on its first event-loop error instead of
  logging a traceback per redraw, and the legacy stdout proxy keeps lines of output left unfinished.
  Both were defects in this branch's `LEGACY` mode, and the first also in `RESERVED` (478 tracebacks
  from one raising callback in a 1.5 second command before the merge, one notice after).

### Automated results at `16d24282`

- `make check`, `make test` (3,804 passed, 7 skipped) and `make docs-test` pass on macOS.
- Linux container: 3,803 passed, 8 skipped, none failed.
- GitHub CI on PR #1761: 30 of 30 checks pass, including Windows and the free-threaded lanes.
- Observer: 23/23 controls, 24/24 mutations discriminate (1 not applicable), 7/7 history self-tests.
- Acceptance, `reserved_app.py`, at 12, 24 and 40 rows: PASS. Zero toolbar disappearances, toolbar
  present after every window, complete exactly-once history, wrapped input once, no toolbar rows in
  history.
- Dynamic gate, `reserved_app.py`, at 12, 24 and 40 rows: PASS. 8/8 content advances and partial
  paints, zero erases addressed to the band, zero cursor reports in the band.
- Controls at 24 rows: `legacy_app.py` fails continuity as designed (33 erase-caused disappearances,
  history ok); `auto_app.py` passes, confirming reserved selection.
- Captures: `toolbar-flicker-harness/runs/20261114T23*-stage4-close-*`.

### Functional driver (`toolbar-flicker-harness/functional.py`, new on 2026-11-14)

Settled-screen checks under pyte of output ordering, typeahead, `read_input`, `read_secret`,
`select`, the built-in pager, editor, shell, pipes, redirection, Ctrl-C, resize during a command,
unfinished lines, failing and blocked toolbar callbacks.

- `--render reserved`: 67 passed, 4 known, 0 failed on macOS and on Linux. The known four are the
  two-line toolbar (Stage 7) and a line exactly as wide as the screen, twice each. The latter is the
  emulator: pyte clamps the cursor on DECRC and so drops the pending wrap that DECSC saved, shown
  with pyte alone and no cmd2 involved. **Verify once in a real terminal** at 80 columns:
  `printf '%80s' | tr ' ' y; printf '\0337\0338Z\n'` must put `Z` on the next line.
- `--render legacy`: 71 passed on macOS; 70 passed and 1 known (the legacy flicker sample) on Linux.
- `minheight` scenario, both modes, macOS: 28/28. Idle prompt resized 24 → 2 → 3 → 4 → 24 → 3 → 24,
  empty and with partly typed input: at every height of 3 or more the toolbar is painted on the
  bottom row with the prompt above it, nothing stale is left after growing back, and the prompt
  takes a command. This is emulated POSIX evidence for the sequence behind the Windows defect below.
  It is not Windows evidence.

### Gates

| Gate from the plan                                          | Status                                                                                                                               |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Integration matrix and cleanup failures (design §13.2)      | Automated coverage passes on macOS, Linux and in CI                                                                                  |
| Refreshed final evidence                                    | Done, this section                                                                                                                   |
| Final review                                                | Source diff against `reserved_row_toolbar` read and reviewed 2026-11-14; outcome recorded in PR #1761                                |
| PR CI                                                       | 30/30                                                                                                                                |
| Windows Terminal idle-prompt 2 → 3 row repaint              | **Closed 2026-11-14** at `91463a27`, in Windows Terminal 1.25 and Preview 1.26. See the last addendum                                |
| Real POSIX job control, pager and alternate-screen behavior | Maintainer-reported passes in Mac iTerm2 at earlier heads (see the PR); real-pty tests pass in CI. Not repeated by hand at this head |

The one gate automation cannot close is the Windows row. Everything else needed to merge #1761 into
`reserved_row_toolbar` is in place.

### Addendum: final review and head `91463a27` (later on 2026-11-14)

A review of the diff against `reserved_row_toolbar`, with each finding checked in a pseudo-terminal,
led to three more commits. The evidence above was taken at `16d24282`; the following was repeated at
`91463a27`.

- `9e19d17f`: **the built-in pager did not appear in reserved mode until the next toolbar refresh,
  or a key press when no `refresh_interval` is set.** Its first frame cannot be prepared (alternate
  screen entry is unrecordable) and needs a retry, which `_request_redraw()` dropped as a duplicate
  of a request left pending by command output. Only a committed frame cleared that flag and the
  command display's suppressed frames never commit. Present since Stage 3. Measured before: 0.24 s
  at a 0.2 s interval, 1.04 s at 1.0 s, never at 0. After: 0.02 s in every case.
- `3e958a57`: a line of output left unfinished before `ppaged()` was deleted by the pager's first
  erase (`ESC[23M` on the cursor's row). The line is now finished first. Also pre-existing.
- `91463a27`: docs and changelog for Stage 4 behavior.

At `91463a27`: `make check`, `make test` (3,807 passed, 7 skipped), `make docs-test`; CI 30/30;
acceptance and dynamic gates PASS at 12, 24 and 40 rows (`runs/*-stage4-close2-*`); functional
driver 97 passed, 5 known, 0 failed in reserved mode and 102 passed in legacy mode on macOS.

**Open defect, carried to Stage 5.** In reserved mode the built-in pager never enters the alternate
screen: one pager session sends zero `ESC[?1049h` and one `ESC[?1049l`, against one of each in
legacy mode. The recorder raises on the switch, upstream has already set `_in_alternate_screen`, and
the retried frame is painted on the main screen. The pager draws over visible history. Present back
to Stage 3 (`32a47e35`). Not fixed here because the fix must make the switch outside a frame without
losing "keep the bar visible while the first page prepares", and needs real terminals to verify.
`functional.py` reports it as KNOWN in reserved mode.

Review findings not acted on are listed in the PR #1761 comment of 2026-11-14: Ctrl-Z after the
reservation is abandoned mid-command, a repeated `enter_alternate_screen`, a resize while a large
pager prepares, `select()` passing style and `enable_suspend` only on the managed path, a session
with its own `bottom_toolbar` being managed, and three cleanups.

PR #1761 was marked ready for review at `91463a27`. The Windows row in the gate table above is
unchanged: open until a native result is attached.

### Addendum: Windows fixes from #1745 merged in, head `712f353b` (evening of 2026-11-14)

The maintainer's Windows manual check of #1745 produced three fixes to the legacy stdout proxy's
handling of unfinished lines (`ac0cc0bc`, `cbfb5660`, `939ce21e`), and checking the second of them
on macOS and Linux produced a fourth (`2f4b5ddb`). All four reached this branch by way of
`reserved_row_toolbar` (`56d57f56`). They change `_ContextStdoutProxy` and how `CommandToolbar`
reports its toolbar's rows to it, which is legacy rendering only. On this branch
`_display_started()` is the frame handler which records the rows.

At `712f353b`: `make check`, `make test` (3,822 passed, 7 skipped), `make docs-test`. Harness
scenarios `tall`, `unfinished` and `multiline` on macOS: legacy 54 passed; reserved 50 passed and 4
known (the two-line toolbar until Stage 7, and pyte's pending-wrap artifact). The full harness and
the Linux container were not rerun at this head; the reserved-rendering code is unchanged from
`91463a27`.

### Addendum: native Windows check, the last Stage 4 gate (night of 2026-11-14)

The maintainer ran the "Exact minimum-height recovery" sequence from a Windows VM at `91463a27` and
posted the results on PR #1761. Windows 11 Pro build 26300.9974 (ARM64), Windows Terminal
1.25.3131.0 and Preview 1.26.3133.0, PowerShell 5.1, Python 3.14.10, prompt-toolkit 3.0.53. A script
resized real Terminal windows a row at a time and screenshots were inspected; it was not dragged
with a mouse.

- Every step as expected in both Terminal versions, empty and with partly typed input. The 2 → 3 row
  resize settled correctly more than 20 times. The same sequence while `work 15` ran was right too.
- After a resize the old layout stays for up to 0.5 s, and the repaint passes through one blank
  frame of 10 to 60 ms. The delay is prompt-toolkit's `terminal_size_polling_interval` (0.5 s by
  default, which cmd2 does not set): Windows has no SIGWINCH, so `_poll_output_size()` is the only
  way a resize is noticed there. Confirmed by reading upstream, not by changing the value.
- Not covered, and left for Stage 8: a real mouse drag, the scrollback after shrinking, conhost and
  other terminals.

The head moved to `712f353b` after that run. That merge changes legacy rendering's stdout proxy only
(see the previous addendum), so the result stands for reserved rendering. With this, every Stage 4
gate is closed.

**Merged.** PR #1761 was merged into `reserved_row_toolbar` on 2026-11-14 as `54c3366f`, a merge
commit whose tree is identical to `712f353b`, and `stage4-handoffs-integration` was deleted. Stage 4
is complete.
