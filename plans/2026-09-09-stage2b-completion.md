# Stage 2b — serialization, painter and recovery: complete, awaiting independent review

2026-09-09 · branch `stage2b-serialization-painter` off `reserved_row_toolbar` at `d67e9c00` ·
twelve commits, `05ac44e5` … `0dc711e7` · PR #1757

**Review round 1 (668294a7):** eight findings, all real, all fixed with a failing test each. Facts
and generations are now captured in one transaction and the frame's own recorded size is checked at
commit; preparation is marked active before the renderer is invoked, so a recursive render or an
input dispatch from a layout callback is refused; a managed write between frames invalidates the
committed baseline rather than only bumping a generation; the painter takes the display instead of a
geometry snapshot and re-reads geometry inside the transaction; recovery refuses an anchor a resize
has invalidated and re-establishes the available height from the origin instead of zeroing it;
resolved attributes rather than style strings decide whether a cell changed; a combining mark after
a wide character attaches to the half carrying the text. A commit-time guard that could not fail was
removed in favour of asserting the retirement that actually enforces it.

**Review round 2 (66dfd22c):** three findings, all real. A managed write with no supplied origin now
forgets the remembered one rather than keeping a row the cursor has left; preparation refuses to
publish a frame when reserved emission was abandoned mid-render, not only when a recovery is owed;
and the retirement check moved inside the commit transaction -- read before the lock it answers a
question about a terminal another writer still held, which is the condition the round-one guard
removal rested on.

**Review round 3 (7407dd72):** two findings, both real and both the same shape as round two's third.
Recovery read its prompt origin before acquiring the terminal, so a writer holding the lock could
move the prompt underneath it; the origin is now read inside the transaction and recovery is
published there too. Pending cursor-position requests carried only the geometry generation, so
managed output written after a request could not invalidate its reply; they carry the whole
generation tuple now, and the queue is popped whatever the outcome so FIFO correlation survives a
rejection.

**Review round 4 (c8a8b327):** two findings, the same shape again. `report_cursor_row()` never took
the terminal lock at all -- my round-three summary was wrong to say otherwise -- so validating a
reply and publishing the origin it establishes were two steps a managed write could land between;
the whole body is now one transaction, and the request stamps its generations after acquiring rather
than before. Recovery's abandoned-emission check moved inside its transaction, since rendering can
be given up while recovery queues.

Four rounds found the same class of defect four times: shared state read before the lock that the
lock exists to protect. What remains read outside a transaction is `prepare()` -- whose batch is
revalidated at commit, which is the design's answer -- and the invalidation notes, which the
emitting caller is expected to make inside its own write transaction. **That expectation belongs in
the Stage 3 contract explicitly rather than being assumed.**

**Review round 5 (320b440d):** one finding. Recovery without a known origin gives the terminal back
and asks for it again to send the cursor request, and emission can be abandoned in between; the
request now rechecks that inside its own transaction. All six transaction entry points were then
audited in the PR thread: `preflight` (covered by the post-render check), `commit` (covered by the
retirement identity check), `resynchronize`, `cursor position request`, `cursor position report`
(emits nothing; a stopped check there would be unkillable) and `paint` (revalidates live geometry; a
released reservation refuses it).

**Review round 6 (0dc711e7):** one finding, which invalidated that audit and overturned a round-one
decision. Checking whether the terminal was still ours and publishing the prepared frame were two
steps, so a concurrent abandonment had its retirement overwritten by the publication that followed;
they are one transaction now. The commit-side stopped/recovery guard removed in round one is back:
it was unkillable only because nothing else could publish a frame, and a preparation racing a
retirement produces one that matches on identity and on every generation. **Identity answers
"superseded batch"; only the terminal's own state answers "still ours to emit to".** Its two
regressions build the inconsistent state directly, because a test that could reach it only through
today's sequence would go quiet the moment a new sequence appeared -- which is what happened here.

Stage 2a's review gate closed with PR #1756, and the focused recovery review (Review 3, 2026-09-07)
answered the §7.2.1 question, so both of Stage 2b's preconditions were met before this work started.
Nothing from Stage 3 has been begun.

## What shipped

| File                                        | Role                                                                                                                   |
| ------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| `cmd2/terminal_transaction.py` (new)        | `TerminalLock` (`L_terminal`), `HigherLevelLock`, the debug guard, `guarded_call`, `TerminalTransactionViolationError` |
| `cmd2/output_recorder.py` (new)             | `PreflightFacts`, `Operation`, `OperationBatch`, `RecordingOutput`                                                     |
| `cmd2/toolbar_painter.py` (new)             | `Cell`, `ToolbarFrame`, `measure_toolbar_height`, `PreparedFrame`, `ToolbarPainter`                                    |
| `cmd2/prompt_toolkit_bridge.py` (new)       | `Generations`, `PreparedRender`, `TerminalModePolicy`, `PromptToolkitBridge`, `ReservedModeFailureError`               |
| `tests/test_terminal_transaction.py` (new)  | 35 tests                                                                                                               |
| `tests/test_output_recorder.py` (new)       | 50 tests                                                                                                               |
| `tests/test_toolbar_painter.py` (new)       | 60 tests                                                                                                               |
| `tests/test_prompt_toolkit_bridge.py` (new) | 68 tests                                                                                                               |
| `tests/test_prompt_toolkit_contracts.py`    | four recovery-contract tests added                                                                                     |

All four new modules are at 100% line coverage, measured from a cleared `.coverage` -- the
repository's `addopts` carries `--cov-append`, so a per-file run reports stale data for a file that
has changed since the last run. Full suite 2306 passed / 6 skipped; `make check` (ruff, prettier,
typos, ty, mypy --strict) and `make docs-test` clean. The new tests were also run under GIL-enabled
CPython 3.13 as well as the repository's default free-threaded 3.14t build — 193 passed on both.

## Gate evidence

**Every named §13.2 test exists and passes**, plus the two §13.1 CPR regressions Stage 2a deferred
to the bridge:

| Named test                                                 | Where                                                        |
| ---------------------------------------------------------- | ------------------------------------------------------------ |
| `test_paint_transaction_rejects_blocking_wait`             | `test_terminal_transaction.py` (8 primitives, parameterized) |
| `test_terminal_lock_order_violation_is_detected`           | `test_terminal_transaction.py`                               |
| `test_render_callbacks_run_before_terminal_commit`         | `test_prompt_toolkit_bridge.py`                              |
| `test_stale_prepared_frame_never_becomes_diff_baseline`    | `test_prompt_toolkit_bridge.py`                              |
| `test_discarded_frame_resynchronizes_terminal_modes`       | `test_prompt_toolkit_bridge.py`                              |
| `test_discarded_frame_recovers_current_prompt_origin`      | `test_prompt_toolkit_bridge.py`                              |
| `test_uncommitted_frame_metadata_is_not_dispatched`        | `test_prompt_toolkit_bridge.py`                              |
| `test_partial_commit_failure_does_not_replay_frame`        | `test_prompt_toolkit_bridge.py`                              |
| `test_repeated_invalidation_yields_to_managed_output`      | `test_prompt_toolkit_bridge.py`                              |
| `test_paint_preserves_transaction_order_with_blocked_sink` | `test_toolbar_painter.py`                                    |
| `test_cpr_in_reserved_band_is_rejected`                    | `test_prompt_toolkit_bridge.py`                              |
| `test_cpr_request_cannot_interleave_with_paint`            | `test_prompt_toolkit_bridge.py`                              |

**Thirty mutations, each killed.** Applied to production code, observed to fail, reverted. The last
nine are the review round's fixes; a sixteenth -- dropping commit's `needs_resynchronization` clause
-- killed nothing, so that unreachable guard was removed and the retirement it duplicated is
asserted directly instead.

| Mutation                                                           | Result                                          |
| ------------------------------------------------------------------ | ----------------------------------------------- |
| Stale commit clears the batch but keeps `_last_screen`             | 1 test failed                                   |
| Recovery clears the baseline only (no mode/cursor/height contract) | 5 tests failed                                  |
| CPR accepts any reported row                                       | 7 tests failed                                  |
| `TerminalLock.transaction` takes no lock                           | serialization test failed                       |
| Painter repaints the whole band every frame                        | dynamic gate FAIL (`every_paint_was_partial`)   |
| Painter erases each run before writing it                          | dynamic gate FAIL (`no_erase_touched_the_band`) |
| Commit skips the frame's own recorded size                         | 1 test failed                                   |
| Preparation marked active only after the render returns            | 2 tests failed                                  |
| A managed write only bumps a generation                            | 2 tests failed                                  |
| Recovery trusts the remembered anchor                              | 2 tests failed                                  |
| Recovery zeroes the available height                               | 1 test failed                                   |
| `require_resynchronization` stops retiring the frame in flight     | 1 test failed                                   |
| Combining mark attaches to the continuation cell                   | 1 test failed                                   |
| Cells compared by style string rather than resolved attributes     | 1 test failed                                   |
| Paint trusts the geometry the frame was prepared against           | 2 tests failed                                  |
| A managed write keeps the old anchor when none is supplied         | 1 test failed                                   |
| Preparation publishes after reserved emission stopped              | 1 test failed                                   |
| The retirement check moves back outside the commit lock            | 1 test failed                                   |
| Recovery reads its origin before taking the terminal               | 1 test failed                                   |
| Recovery is published after the terminal is released               | 2 tests failed                                  |
| Pending cursor requests track only the geometry                    | 2 tests failed                                  |
| A rejected reply is not taken off the queue                        | 2 tests failed                                  |
| Reply validation and publication leave the lock                    | 1 test failed                                   |
| A request stamps itself before taking the terminal                 | 1 test failed                                   |
| The stopped-emission check moves outside recovery's transaction    | 1 test failed                                   |
| The cursor request does not check abandoned emission               | 1 test failed                                   |
| The frame is published outside the lock                            | 1 test failed                                   |
| Commit trusts retirement alone                                     | 2 tests failed                                  |
| Commit rejects abandonment but not an owed recovery                | 1 test failed                                   |

**Races are driven by barriers, not sleeps.** `test_two_threads_never_hold_the_terminal_at_once`
uses a barrier both threads must reach _inside_ the transaction: satisfiable only if they are
genuinely there together. The blocked-sink test blocks a real stream on an event and asserts the
emitted byte order, and that the blocked writer held no higher-level lock.

**Dynamic-marker captures pass at 12, 24 and 40 rows.** New harness files:
`toolbar-flicker-harness/pinned_dynamic.py` (drives the production painter; toolbar content is a
stable `TOOLBARMARKER` plus a `count=N` that advances every command) and
`toolbar-flicker-harness/dynamic_gate.py`.

| Rows | Windows | Stable half disappearances | Changing half advanced | Partial paints | Erases in band | CPR rows in band |
| ---- | ------- | -------------------------- | ---------------------- | -------------- | -------------- | ---------------- |
| 12   | 8       | 0                          | 8/8                    | 8/8            | 0              | 0 of 9           |
| 24   | 8       | 0                          | 8/8                    | 8/8            | 0              | 0 of 9           |
| 40   | 8       | 0                          | 8/8                    | 8/8            | 0              | 0 of 9           |

The gate exists because `measure.py` cannot distinguish a toolbar that never disappears from one
that stopped updating: a frozen bar scores a perfect zero. Running it against `pinned.py` (the
static-marker app) fails on `changing_half_advanced_every_window`, which is the control for that.

Observer controls 23/23. `acceptance.py` against `pinned_dynamic.py`: 34 commands, 0 disappearances,
bar present after 34/34 windows, committed history 32/32 complete, exactly once, in order, wrapped
line reconstructed once, 0 toolbar rows leaked into history — PASS.

## Decisions a reviewer should look at

**The guard is always on, not a debug build.** Its cost is a thread-local attribute read. A
lock-order or wait violation surfaces as a deadlock or a corrupted screen, both far harder to
attribute after the fact than an exception at the call site.

**`guarded_call` is the only wait helper.** The design lists futures, events, conditions, queues,
joins, sleeps and proxy drains separately; one guarded call covers all of them, and the
parameterized test exercises each. Named per-primitive helpers would have been eight near-identical
wrappers.

**The recorder holds no output object at all.** Not the real backend, not a reference to it. This is
the strongest available form of "preparation has no physical side effects" — every read the renderer
makes mid-render is answered from an immutable preflight snapshot.

**Recovery clears the cursor-shape cache rather than setting it.** The shape is reset physically and
`_last_cursor_shape` is set to `None`, so the next frame re-establishes the application's own shape.
Setting the cache to a guessed value would suppress that.

**Bracketed paste is unconditional in the policy.** Upstream enables it on every render, so a
conditional branch here would have been unreachable code; the policy object carries only mouse
support, which is a real filter.

**CPR requests are bridge-owned, not routed through `Renderer.request_absolute_cursor_position`.**
That method schedules a timeout task on the event loop and keeps its own future queue. The bridge
emits the request and correlates replies by order, which is what the design requires, and settles
any renderer-owned future on a rejection so nothing is left waiting.

**`resynchronize()` takes no application argument.** The mode policy comes from the renderer's own
filter, evaluated on the UI owner's thread before the transaction. The parameter would have been
unused.

## Not done, deliberately

- **The bridge is not in the harness capture path.** `pinned_dynamic.py` drives the painter over the
  reserved terminal, as `pinned.py` drives the adapter. Binding a bridge to cmd2's command loop is
  Stage 3 by the plan's own sequence, so the bridge's properties are established by the
  deterministic §13.2 tests rather than by a capture.
- Stage 3 lifecycle integration and mode selection. Nothing is wired into toolbar rendering; there
  is still no user-visible change and no public API.
- First placement over a populated terminal (§5.4), resize transitions, handoffs — Stages 3 and 4.
