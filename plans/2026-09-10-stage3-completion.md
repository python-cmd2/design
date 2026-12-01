# Stage 3 — ordinary lifecycle and mode selection: complete, awaiting review

2026-09-10 · branch `stage3-lifecycle-integration` off `reserved_row_toolbar` at `cf008d14` ·
seventeen commits, `9db7236d` … `21a0041f`

Stage 2b closed with PR #1757. This stage wires that machinery into cmd2's command loop, so the
reserved toolbar is now something a user can turn on rather than something the tests can drive.

## What shipped

| File                             | Role                                                                                                                                                                    |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `cmd2/toolbar_mode.py` (new)     | Mode validation and prerequisite qualification                                                                                                                          |
| `cmd2/reserved_toolbar.py` (new) | Owns the reservation, bindings, painter and bridge for one loop                                                                                                         |
| `cmd2/managed_output.py` (new)   | Writes command output inside the terminal transaction                                                                                                                   |
| `cmd2/cmd2.py`                   | `bottom_toolbar_mode`, loop ownership, the two kinds of suspension                                                                                                      |
| `cmd2/command_toolbar.py`        | Serialized output routing, bounded startup and teardown, ownership refusal                                                                                              |
| `cmd2/prompt_toolkit_bridge.py`  | Render/erase/clear/CPR interception, committed-frame notification                                                                                                       |
| `tests/`                         | `test_toolbar_mode.py`, `test_reserved_toolbar.py`, `test_reserved_lifecycle.py`, `test_managed_output.py`, additions to the bridge, painter and command-toolbar suites |

Full suite 2514 passed / 6 skipped. `make check` and `make docs-test` clean. 100% line coverage on
`toolbar_mode.py`, `reserved_toolbar.py`, `managed_output.py`, `prompt_toolkit_bridge.py` and
`toolbar_painter.py`; 99% on `command_toolbar.py` and `cmd2.py`.

## Gate evidence

**The observer gate now runs against a real cmd2 application.**
`toolbar-flicker-harness/reserved_app.py` is
`cmd2.Cmd(enable_bottom_toolbar=True, bottom_toolbar_mode="reserved")` and nothing else -- the
toolbar, the prompt, the renderer and the output paths are cmd2's own. Earlier harness apps drove
the adapter and the painter directly, because nothing was wired to them.

| Rows | Commands | Disappearances | Bar present after | Committed history | Toolbar leaked |
| ---- | -------- | -------------- | ----------------- | ----------------- | -------------- |
| 12   | 22       | 0              | 22/22             | 20/20             | 0              |
| 24   | 34       | 0              | 34/34             | 32/32             | 0              |
| 40   | 50       | 0              | 50/50             | 48/48             | 0              |

Wrapped input reconstructed complete and exactly once at every geometry, with the continuation
prompt shown; both history snapshots pass, including the one taken after the wrapped line has
scrolled off the viewport.

**Dynamic gate, same application, all three geometries.** Stable half never disappeared, the
changing half advanced in 8/8 windows, every paint was a partial run, zero erases addressed to the
band, and 0 of 35 cursor reports came from inside it -- the first live evidence that the band-row
validation is exercised by a real terminal rather than only by tests.

**Legacy is the control, and it fails the reserved criterion for the right reason.** The same
application with `bottom_toolbar_mode="legacy"`:

| Mode     | Disappearances / 34 | Erase-caused | Bar present after | History |
| -------- | ------------------- | ------------ | ----------------- | ------- |
| reserved | 0                   | 0            | 34/34             | ok      |
| legacy   | 34                  | 33           | 34/34             | ok      |

Legacy remains functional -- the toolbar is there after every command and the history is complete --
and it flickers, which is the behaviour the reserved row exists to remove. Same observer, same
workload, same application: only the mode differs.

**Mode selection, verified from the raw capture rather than from unit tests alone:**

| Mode                        | Margins installed | Resets |
| --------------------------- | ----------------- | ------ |
| `reserved`                  | `ESC[1;23r`       | 1      |
| `auto` (qualified terminal) | `ESC[1;23r`       | 1      |
| `legacy`                    | none              | 0      |

Exactly one reset in each reserved run: the rows are given back once, at the end, so the shell gets
its terminal back as it was.

**Repeated loops, finalization failure and shutdown** are covered at the `cmdloop()` level: a loop
takes the rows and gives them back, a second loop in the same process does it again, the application
is left rendering through its own backend, and a finalization hook that raises does not cost the
toolbar -- the site the design singles out for keeping the reservation while the display is
quiesced.

## Review rounds

Ten rounds, twenty-two findings, all fixed with a failing test each and mutation-checked. The ones
worth carrying forward as patterns:

**State read before the lock is the recurring defect.** Four separate findings were the same shape:
commit's retirement check, recovery's origin, cursor-report correlation, and the request-side
generation stamp. All are now read after the terminal is acquired.

**An installation needs its removal on every path.** Startup rollback, restoring only what is still
ours (outputs, renderer methods, toolbar filter, the after-render event), and the painter putting
back wrap mode and cursor after a half-written batch.

**Bounding a wait moves the hang unless the cleanup is bounded too.** The readiness timeout, the
join, and then the ownership that a timed-out pause never relinquished -- three rounds on one thread
of consequences, ending in an application-level refusal that heals itself when the worker finally
exits.

**A test that cannot fail is worse than no test.** Several findings were about tests, not code: one
replaced `paint()` outright and so never emitted anything; one asserted inside both nested contexts
and missed the interval between them; one counted write batches that cleanup had shifted. Each was
rewritten to drive the real path.

## Not done, deliberately

- Stage 4: nested prompts sharing the reservation, pagers, alternate-screen handoffs, resize and
  signals. `_read_raw_input` gives the terminal away for any session that is not the main one, which
  is correct but conservative; Stage 4 is where managed nested prompts join the reservation instead.
- Stage 5: real-terminal matrix, Windows validation, documentation, changelog, and the separate
  decision to promote the default. `bottom_toolbar_mode` defaults to `legacy` and is documented only
  in its docstring, marked experimental.
- The observer measures terminal operations, not display timing. Zero disappearances means no
  operation removed the toolbar, not that no human could perceive a flicker; that judgement is Stage
  5's, on real terminals.
