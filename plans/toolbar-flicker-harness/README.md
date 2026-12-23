# Toolbar flicker measurement harness

Current API (updated 2026-09-11): `cmd2.ToolbarMode` controls both enablement and rendering. `OFF`
is the default; there is no `enable_bottom_toolbar` argument. Active apps use explicit enum members.
`reserved_app.py` is the integrated Stage 3 acceptance candidate, `auto_app.py` checks qualified
selection/fallback, and `legacy_app.py` is the erase-and-redraw control. Prototype apps use `OFF`
because they drive the reservation machinery themselves. `tbapp.py` uses `LEGACY`. Immutable `runs/`
captures and `historical/` sources retain their original APIs.

The harness measures the cmd2 of one checkout, so it is run from this directory in that checkout's
environment. Say which checkout once:

```sh
export CMD2_REPO=~/src/python/cmd2   # the cmd2 checkout to measure, on the branch to measure
```

```sh
uv run --project "$CMD2_REPO" python controls.py
uv run --project "$CMD2_REPO" python mutations.py
uv run --project "$CMD2_REPO" python acceptance.py --self-test
uv run --project "$CMD2_REPO" python acceptance.py reserved_app.py --label stage3-current --cmd2-repo "$CMD2_REPO"
uv run --project "$CMD2_REPO" python dynamic_gate.py reserved_app.py --label stage3-current-dynamic --cmd2-repo "$CMD2_REPO"
```

`--cmd2-repo` can be left out. Each script takes the checkout from `cmd2_checkout.py`, which uses
`CMD2_REPO` if it is set, else the checkout which cmd2 was imported from (the one named to
`uv run --project`), else a checkout named `cmd2` beside this repository. No script names a path on
anybody's machine.

Each run writes its record to `runs/`, which git ignores. The only records kept in this repository
are the `result.json` files which a document links to.

The project now includes `pyte` as a test dependency. Set `HARNESS_ROWS` to 12, 24, or 40 to select
the viewport (`HARNESS_COLS` defaults to 100). Use unique labels; new captures record the current
sources and do not update historical results. Use `measure.py legacy_app.py` for the legacy control:
reserved continuity is expected to fail there. For `auto_app.py`, inspect margin operations to
confirm which rendering path was selected.

Set `HARNESS_RESERVED` to the number of rows `reserved_app.py` is to reserve, 1 if it is not set.
With 2 or 3, every row has a marker of its own, and both gates ask every question of every row. With
0 the application has no toolbar, and `dynamic_gate.py` is the control which checks that: nothing is
painted, no scroll region is installed, and the toolbar's content is never asked for.

```sh
HARNESS_RESERVED=3 HARNESS_ROWS=40 uv run --project "$CMD2_REPO" python dynamic_gate.py reserved_app.py --label three-rows
```

`controls.py` is the harness's own test suite. **The measurements mean nothing if the controls are
not passing.** Every control is mutation-checked: the mutation that should kill it has been applied
and observed to kill it.

## Checks on the harness itself

The repository this harness is kept in checks its code on every change, without a cmd2 checkout.
From the top of the repository:

```sh
make check   # ruff (format and lint) and ty, with the document checks
make test    # pytest: the controls, the mutation checks, the history self-test, cmd2_checkout.py
```

`tests/` here runs the 25 controls one by one, runs `mutations.py` and requires every control to
fail under its own mutation, and checks first that each mutation's target text is still in `obs.py`.
That last check matters because the formatter owns the layout of `obs.py`: when the code was first
formatted, one target moved to another line and its mutation stopped applying. The tests do not
drive a terminal or a cmd2 application. The gates and `functional.py` do that, against a checkout,
by hand.

`historical/` is not checked or formatted: it is kept as it was.

## Files

- `cmd2_checkout.py` — which cmd2 checkout and interpreter a run uses when it is not told.
- `obs.py` — observation layer over pyte, plus the sequence auditor.
- `controls.py` — 25 controls, including a systematic audit-vs-pyte boundary differential.
- `mutations.py` — control-to-mutation mapping. For each control: what it claims, the mutation that
  breaks that claim, and the requirement that _that_ control fails. Run it after changing `obs.py`
  or any control: `uv run --with 'pyte==0.8.2' python mutations.py` (expects 26/26 discriminating,
  with one non-applicable sentinel control).
- `measure.py` — PTY driver; writes a reproducible record per run to `runs/`.
- `tbapp.py` — minimal cmd2 app; signals command completion out of band.
- `consolidated_app.py` — the legacy control on PR #1745's API (`enable_bottom_toolbar=True`), for
  `consolidated_toolbar` and for `main` once that branch has merged. Same expectations as
  `legacy_app.py`: history and settled visibility must hold, continuity fails by design.
- `functional.py`, `functional_app.py` — behavioral checks rather than measurements. See "Functional
  checks" below.
- `flicker.py`, `scrollback.py` — **superseded**, do not quote. See "History".

## What the gate does

- **CPR** is answered by pyte's `report_device_status` during parsing, from the cursor at that
  moment. Transport reads are never rescanned.
- **Text** is normalized to decoded code points, applied and observed one at a time, so the
  observation sequence is independent of chunking and each draw is observed against the screen it
  produced.
- **Only outermost operations record.** `erase_in_display()` calls `erase_in_line()` internally;
  recording the inner call credits a display erase to a line erase.
- **All dispatch tables** are instrumented (`csi`, `escape`, `basic`, `sharp`, `percent`), not just
  the common ones. `ESC # 8` reaches the screen via `sharp`.
- **Unapplied sequences** are reported two ways: pyte's `debug` endpoint, plus an audit of the raw
  stream for sequences pyte silently skips (CSI with intermediate bytes, such as DECERA) and modes
  it dispatches without semantics (such as the alternate screen). Layout-affecting omissions mark a
  run `inconclusive`; input-encoding and presentation-only omissions (mouse, bracketed paste,
  DECCKM, synchronized output, OSC titles) are reported but do not gate.
- **Windows end on an observed command-completed signal**, written by a `cmdfinalization` hook to
  `CMD2_DONE_FILE` — never on a sleep. A missing signal fails the run with `incomplete-window`.
- **The dynamic gate allows one repaint of the whole band in a window.** It requires that a paint
  starts at the first cell which differs. The exception is the renewal, with which cmd2 takes the
  rows again as a prompt begins: a paint of every row from its first column, straight after the
  scroll region is installed. A second one in the same window fails, and so does a paint of the
  whole band anywhere else. The record lists them as `renewals`.
- **Each run records** the immutable cmd2 commit, uncommitted modifications and their diff, the
  imported cmd2 path, interpreter and dependency versions, geometry, input schedule, raw PTY output,
  CPR replies, per-window observations, and a copy of the harness and app sources used.

## Functional checks

`functional.py` drives `functional_app.py` in a pseudo-terminal under pyte and asserts on the
settled screen a user would see. It covers what the continuity gates deliberately leave out: output
ordering, typeahead, nested prompts, the built-in pager, editors, shell commands, pipes,
redirection, Ctrl-C, resizing, multiline toolbars, output left unfinished in the middle of a line
(including a Rich progress bar and lines as tall as the screen), and a toolbar callback which raises
or blocks.

```sh
uv run --project "$CMD2_REPO" python functional.py                   # legacy rendering
uv run --project "$CMD2_REPO" python functional.py --render reserved  # reserved-row branches
uv run --project "$CMD2_REPO" python functional.py --render off       # reference: no toolbar
uv run --project "$CMD2_REPO" python functional.py unfinished pager   # selected scenarios
```

`--reserved-lines 2` or `3`, with `--render reserved`, runs the same scenarios with that many rows,
each of which has to be in its place. `terminals/reserved_lines_tmux.py` drives the same application
with one, two and three rows in a real tmux.

The application adapts to the checkout: `enable_bottom_toolbar` where `cmd2.ToolbarMode` does not
exist, `bottom_toolbar_mode` where it does. `--render off` is the reference run; a plain cmd2
application must pass every check that does not mention the toolbar. Checks expected to fail in a
rendering mode are reported as `KNOWN` and do not fail the run. It samples the screen on a timer, so
it says nothing about flicker: a toolbar erased and redrawn between samples passes. Use the gates
for that.

Added 2026-11-14 while preparing PR #1745. Against `consolidated_toolbar` at `809a1d55`: 70 passed,
1 known limitation (a toolbar callback blocked on a lock the command holds across a pause), 0 failed
on macOS, and the same in a Linux container. It found three defects on that branch, since fixed
there: Ctrl-Z then `fg` in the pager left the terminal cooked on Linux, a raising toolbar callback
printed hundreds of tracebacks per second, and unfinished lines of output were erased by the
toolbar's redraw. The last one also affects `ToolbarMode.LEGACY` on the reserved-row branches until
this fix is merged into them.

Against `stage4-handoffs-integration` at `91463a27` (macOS): reserved rendering 97 passed, 5 known,
0 failed; legacy rendering 102 passed. There it found two more defects, both fixed on that branch:
the built-in pager did not appear in reserved mode without a refresh timer, and a line left
unfinished before the pager was deleted. It also showed that in reserved mode the pager never enters
the alternate screen, which is reported as `KNOWN` until Stage 5 settles it.

The `tall` scenario was added later on 2026-11-14, after the Windows check of #1745. It writes an
unfinished line of numbered rows about as tall as the screen, finishes it, and checks that every row
is shown exactly once, counting the rows which scrolled off the top (`Term(history=True)` uses a
`pyte.HistoryScreen` for that). It runs one-row and two-row toolbars on fresh and scrolled screens.
Against `809a1d55` it fails in 6 of 28 cases; against `cbfb5660` in 2, which led to `2f4b5ddb`; at
`2f4b5ddb` the whole driver gives 128 passed, 2 known, 0 failed on macOS and in a Linux container.

Two habits this driver exists to enforce. Run with `TBREFRESH=0` as well as the default: every
example application sets a refresh interval, and a timer that causes a frame every few hundred
milliseconds hides anything which forgot to ask for one. And judge alternate-screen behavior from
`term.raw`, not from the screen: pyte does not model the alternate screen, so the settled screen
looks the same whether or not the switch happened.

## Pager comparison (Stage 5)

`pager_spike.py` drives `pager_spike_app.py` through the built-in pager and an external one, in
legacy and reserved rendering and with no toolbar, and prints Markdown tables: a behavior matrix and
first-page, jump, search and quit times with memory, for inputs of several sizes.

```sh
uv run --project "$CMD2_REPO" python pager_spike.py behavior
uv run --project "$CMD2_REPO" python pager_spike.py latency --sizes 1000,100000
```

It needs `less`, and `tmux` for the rows about what paging leaves behind: pyte has no alternate
screen, and a detached tmux pane has one, with scrollback. A million lines needs about 10 GB for the
built-in pager as it stands. Results and their reading are in `../2026-11-14-stage5-pager-spike.md`.

Writing it found a fault in this harness: `Term.close()` killed the child and waited for it without
reading, and on macOS an exiting process waits for the terminal to take its pending output, so a
child with a refresh timer could hang the driver. It now reads while it waits.

## What it does not claim

It is conservative about transient erasure: it reports the bar being erased even when the redraw
follows in the same write batch, which a physical terminal may never present. It does not model
presentation timing. "0 disappearances" means no observed terminal operation removed the bar — not
that no human could perceive a flicker. Settled visibility, transient erasure, and emission counts
are three separate observations.

## History

The first version of this observer had five false negatives, found across reviews r2 and r3 and
their follow-ups: whole-read sampling; CPR answered from the post-read cursor; `startup_ok` reseeded
per window; inner helper calls credited with the outer operation's effect; and a batched draw
observed against a later screen. Two further gaps were found after that: the `sharp` dispatch table
was uninstrumented, and pyte's `debug` endpoint does not see every unapplied sequence. Each now has
a control.

On 2026-12-23 the dynamic gate was changed to allow for the renewal, which cmd2 PR #1912 added. A
window without one is judged as before, so the results recorded until then still compare. cmd2 at
`116e2c30`, which repainted the band three times for each command, fails under both rules, and
`6e69f503`, which had no renewal, passes under both.

## Mutation-testing hygiene

`controls.py` and `measure.py` **remove `__pycache__` and disable bytecode writing** before
importing `obs`. Restoring `obs.py` from a backup can produce a file whose size and mtime still
match a cached `.pyc`, so Python reuses the previous compile. During mutation testing that can make
a mutation look caught when it was not — the failure mode a mutation test exists to prevent.

`sys.dont_write_bytecode` alone is **not** sufficient: it stops writing caches, not reading existing
ones. Removing the cache directory before the import is the part that matters. Run each baseline and
each mutation in a fresh process. Do not remove either half of that guard.

## API migration verification — 2026-09-11

Against cmd2 `ec1cb98024cbc833a96c6d0d2ddf58a64c642d77`, `make check` passed before Python edits.
The observer passed 23/23 controls, 24/24 mutation checks (one non-applicable control), and 7/7
history self-checks. All 21 top-level Python files parse and no longer reference the removed
enablement argument.

At 24 rows and 100 columns, the updated integrated apps produced these captures:

- [Reserved acceptance](runs/20260911T215940Z-api-update-reserved/result.json): PASS; 34/34
  completed windows retained the toolbar, zero disappearances, 32/32 committed lines, wrapped input
  exactly once, no toolbar leakage.
- [Dynamic updates](runs/20260911T215940Z-api-update-dynamic/result.json): PASS; 8/8 advances and
  partial paints, zero stable-marker disappearances or band erases, zero of 36 cursor reports in the
  band.
- [AUTO control](runs/20260911T215940Z-api-update-auto/result.json): six completed Enter windows,
  zero disappearances. Raw output installed `ESC[1;23r` and reset margins once on exit, confirming
  reserved selection.
- [LEGACY control](runs/20260911T215952Z-api-update-legacy/result.json): six erase-caused
  disappearances across six completed Enter windows, with the toolbar visible after each; no margin
  sequences, as expected.

These checks validate the API migration at this geometry. They do not close Stage 3 or replace the
remaining viewport and real-terminal qualification.
