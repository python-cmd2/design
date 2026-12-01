# Bottom Toolbar Flicker — Design (revision 3)

**Status:** stage 1 is **merged** (PR #1750, `dee4c9bb`). Stage 0 (measurement gate) is built;
sign-off pending review. Stage 2 may proceed as an exploratory prototype, but candidate selection
and validation stay gated on stage-0 sign-off. Stages 3 and 3b are not authorized. **Branch to build
on:** `consolidated_toolbar` (`dee4c9bb`). **Prior art:** PR #1748 (`continuous-toolbar-app`,
`3e85853b`) — necessary but not sufficient. **Reviews incorporated:** r1, r2, r3 and three r3
follow-up rounds. All findings accepted. **Harness:** `./toolbar-flicker-harness/` — 23 controls,
mutation-checked in fresh processes with bytecode caches removed, including a systematic
audit-vs-pyte boundary differential. Superseded scripts are marked in its README.

## Problem

With `enable_bottom_toolbar=True`, the bottom toolbar visibly disappears and returns when the user
presses Enter. Users report it immediately. Reproduced on macOS and Linux.

## Goal and non-goals

**Goal:** the toolbar does not disappear when a command produces no output.

**Explicitly outside the guarantee** (each is a separate erasing path, not a bug in this work):

- Commands that print. The screen is changing anyway.
- Genuine terminal handovers — `suspend_bottom_toolbar()` for shells, external pagers, nested
  prompts.
- **Terminal resize.** `_output_screen_diff` takes a full-redraw branch when
  `previous_width != width`, calling `output.erase_down()` with no run boundary and no command
  output (`renderer.py:180-184`). Either resize is tested and included later, or it stays excluded —
  this revision excludes it and says so.
- **Intervals containing asynchronous alerts or hooks that emit output or request handover.** These
  can appear around an otherwise silent command.

## Evidence

### What has been measured, and how much it supports

Two harnesses, answering different questions. Both are retained; neither is sufficient alone.

**Byte-level marker counting** (`~/.superpowers/toolbar_review_probe.py`,
`~/.superpowers/toolbar_review_echo_controls.py`). Counts writes of a unique toolbar string. Answers
_"was the bar's text emitted?"_. Answers CPR with a fixed `\x1b[24;1R`, which perturbs rendering: it
reports the cursor on the last row when it is not, so the renderer never pads to the bottom. Its
counts describe that artificial environment and are not independent quantitative confirmation of
accurate-CPR results.

**Terminal-state emulation** (`./toolbar-flicker-harness/flicker.py`). Feeds PTY output into a
`pyte` screen and records which row the marker occupies. Answers _"was the bar present in the states
sampled?"_.

**Stage 0 is complete.** The revision-2 harness's three defects (r2 §1) are fixed in
`./toolbar-flicker-harness/obs.py`, along with two further false negatives found by review r3: inner
helper calls credited with the outer operation's effect, and a batched draw observed against a later
screen than the one it produced. Twenty-three controls pass, each mutation-checked. The r3 contract
is met: text is normalized to decoded code points, the instrumented screen is proven equivalent to a
plain one across wrapping, wide and combining characters, unrecognized sequences are recorded and
mark a run inconclusive, every run writes a reproducible record, and an Enter window is bounded by
an observable command-completed signal whose timeout fails the run. The matrix below supersedes
revision 2's provisional table.

### Results (re-measured with the stage-0 gate)

Conditions: `consolidated_toolbar` `dee4c9bb` (stage 1 merged), continuous branch `3e85853b`,
CPython 3.14.7, prompt_toolkit 3.0.53, pyte 0.8.2, terminal 24x100, `refresh_interval=0.5`, 6 Enters
on an empty line. Visibility carried across windows.

| Variant                                                | Disappearances (6 Enters) | Causing op         | Bar after                              |
| ------------------------------------------------------ | ------------------------: | ------------------ | -------------------------------------- |
| `consolidated_toolbar`                                 |           6 (1 per Enter) | `erase_in_display` | present                                |
| `continuous-toolbar-app`                               |           6 (1 per Enter) | `erase_in_display` | present                                |
| continuous + finalization bypassed                     |               **1 total** | `erase_in_display` | **absent from the first Enter onward** |
| continuous + echo disabled, finalization intact        |           6 (1 per Enter) | `erase_in_display` | present                                |
| **continuous + finalization bypassed + echo disabled** |                     **0** | —                  | present, row 23                        |

Idle reference (4 s): **0 events**. An earlier version reported one `reset_mode` event, which was
startup observations leaking into the idle window and being judged against startup's ending
visibility. With idle measured on its own window and its ending visibility carried into the first
Enter, idle is clean — which makes the per-Enter event unambiguous rather than something to
distinguish from background noise.

**Findings.**

1. **The mechanism is a display erase reaching the toolbar**, as revisions 1-3 described. (`CSI J`
   defaults to erasing from the cursor through the end of the viewport, so "full-display wipe"
   overstates the extent unless the cursor and parameters establish it.) An earlier draft of this
   section briefly claimed it was a row erase (`erase_in_line`) with no display erases anywhere;
   that was an instrumentation artifact and is **retracted**. pyte's `Screen.erase_in_display()`
   clears the rows itself and _then_ calls `self.erase_in_line()`. Because the harness wrapped
   instance methods, the inner call recorded the transition — after the outer call had already
   cleared the screen — so a full-display erase was credited to a line erase. Review r3 named this
   defect ("avoid counting internal helper calls as separate parser operations") before the claim
   left the working documents. The harness now suppresses re-entrant calls, and a control asserts
   that feeding `\x1b[J` attributes the disappearance to `erase_in_display`.
2. **The `startup_ok` artifact is confirmed** exactly as r2 §1 predicted. The finalization-bypassed
   variant records one disappearance in total, after which the bar stays absent — not one per Enter.
   That variant is broken, not partially improved.
3. **The zero survives the corrected gate.** Variant 5 records no disappearance in any observed
   operation across six Enters, bar on row 23 throughout. It remains unshippable: with the echo
   disabled, accepted lines are not committed to the scrollback.

**What the gate claims.** It is deliberately conservative about transient erasure: it flags the bar
being erased even when the redraw follows in the same write batch, which a physical terminal may
never present. It does not model presentation timing, so "0 disappearances" means "no observed
terminal operation removed the bar", not "no human could perceive a flicker". Settled visibility,
transient erasure, and emission counts stay three separate observations.

### Three identified erasing mechanisms in these implementations

Not a completeness proof, and architecture-dependent — the accepted-line echo is the _continuous_
implementation's commitment path, while the baseline commits via the done frame. The matrix does not
exercise all pairs across independent switches.

1. **The prompt's run ending.** `PromptSession` filters its bottom-toolbar container with
   `~is_done`, so the final frame omits the bar and the next run repaints from scratch.
2. **`_run_cmdfinalization_hooks`**, decorated `@command_toolbar.suspend_toolbar`, stopping and
   restarting the display every command.
3. **The accepted-line echo.** `_echo_accepted()` writes through `StdoutProxy`, whose write path
   calls `run_in_terminal()`, which erases, writes, resets and redraws (`patch_stdout.py:225`,
   `run_in_terminal.py:93`). Fires even on an empty Enter.

A fourth path exists and is excluded from the guarantee above rather than solved: the width-change
full redraw (`renderer.py:180-184`).

**Run boundaries and disappearances are not interchangeable.** `run_in_terminal()` erases without
ending a run; the width-change branch erases without a run boundary or command output; the baseline
has more than two boundaries. Counting boundaries is not a proxy.

**Withdrawn:** "there is no partial credit." Narrowed to _the individual changes tested did not meet
the target_. Whether they reduce the duration of absence under other workloads is an open
measurement question (see stage 0). The finalization-bypassed variant must not be described as an
improvement — it leaves the bar absent.

### Corrections to previously recorded claims

- **"Continuous application plus finalization removal achieves 0.0" — false.** It was counting
  marker rewrites of a bar erased and never restored.
- **"PR #1748's echo is not a problem" — false.** It is mechanism 3.
- **"PR #1748 was measurably worse" — false**, withdrawn earlier; it counted `\x1b[J` on ordinary
  frames with no toolbar rendered.
- **"Reserving the bottom row outside the scroll region means no erase can touch it" — false.** See
  stage 2.
- **Deferred display start** remains rejected as insufficient.

The recurring cause: accepting a proxy metric without checking it could distinguish the outcomes it
was being used to distinguish.

## Stage 0 — Correct the measurement gate

**Nothing that measures flicker may cite numbers until this is done.** Stage 1 is _not_ blocked by
it: adding toolbars to nested prompts is verified by presence, styling and idle refresh, none of
which need the flicker gate.

**Approach: instrument `pyte`'s parser callbacks with a small observation layer around the screen
operations.** A separate sequence decoder in front of the emulator is rejected — it would duplicate
parsing and create a second source of disagreement. The negative controls feed synthetic bytes
directly into the instrumented emulator, so they do not need one.

The observation layer must:

- **Answer CPR when the parser processes the query**, using the cursor position at that moment — not
  once per transport read.
- **Apply each screen operation, then record toolbar presence and position**, so an erase and its
  redraw within one read are both observed.
- **Preserve visibility state across Enter windows** instead of reseeding from `startup_ok`, so a
  persistently absent bar is not re-counted as repeated disappearances.
- **Produce identical observations _and_ identical CPR replies** when the same stream is fed whole,
  byte-by-byte, and in arbitrary chunk partitions.

**One detail needs care:** text callbacks may batch characters differently depending on input
chunking. Normalize text processing — especially around wrapping and scrolling — so callback
boundaries do not become another transport-dependent metric. Chunk-invariance is the acceptance test
for that normalization.

Six controls now exist, each mutation-checked:

| Control                                                | Mutation that kills it                                                                 |
| ------------------------------------------------------ | -------------------------------------------------------------------------------------- |
| erase-and-restore inside one read is detected          | wrapping the screen after `Stream` construction                                        |
| the disappearance is attributed to the outer operation | recording re-entrant inner calls (r3 contract item 3)                                  |
| a draw is observed against the screen it produced      | deferring a batched draw to the next operation (r3 follow-up)                          |
| CPR uses the position at query time                    | answering from the post-read cursor                                                    |
| observations are chunk-invariant                       | settling per `feed()`                                                                  |
| the instrumented screen matches a plain one            | — validates code-point normalization across wrapping, wide and combining characters    |
| unrecognized sequences are recorded                    | — pyte's endpoint for them is a noop, so an ignored layout effect would leave no trace |

**Unsupported-sequence policy.** Two mechanisms, because one is not enough. pyte routes _some_
unrecognized sequences to `listener.debug`, which is a noop by default, and the observer records
those. But pyte silently skips CSI sequences carrying intermediate bytes (DECERA) and accepts mode
parameters it does not implement (the alternate screen) without ever calling `debug` — a concrete
parser limitation, which is r3's stated condition for justifying a scan of the byte stream. The
observer therefore also audits the raw stream. Findings are classified: layout-affecting omissions
mark a run `inconclusive-unsupported-sequences`; input-encoding and presentation-only omissions
(mouse reporting, bracketed paste, DECCKM, synchronized output, OSC titles) are reported but do not
gate, since they cannot change the buffer this gate observes.

**All dispatch tables are instrumented** — `csi`, `escape`, `basic`, `sharp` and `percent`. An
earlier version omitted `sharp`, so `ESC # 8` (DECALN) wiped the screen and the bar vanished with no
disappearance reported.

**Supported input contract, enforced at the encoding layer.** UTF-8 with 7-bit, ESC-introduced
sequences. The stream is decoded as strict UTF-8; any decoded C1 control (U+0080–U+009F) is
rejected, since pyte would act on it as a sequence introducer while this audit models only ESC.
Invalid encodings, unfinished characters, and unfinished sequences gate at finalization, while still
being allowed to span `feed()` calls. Enforcing this by pattern — rejecting `ESC % @` — was
insufficient: pyte decodes `C2 9B` to U+009B and treats it as CSI, so UTF-8-encoded C1 bypassed a
Latin-1 ESC scan. The gate decision is exposed as `gate_status()` so controls assert the decision
itself, and a control asserts that valid Unicode and benign sequences remain accepted, so the class
is not closed by rejecting everything.

**Reproducibility (r3 §3).** Every run writes `runs/<timestamp>-<label>/` containing a manifest
(immutable `cmd2` commit, uncommitted modifications _and their diff_, imported `cmd2` path,
interpreter, `prompt_toolkit` and `pyte` versions, geometry, input schedule), the raw PTY output,
the CPR replies, the recorded unrecognized sequences, the per-window observations, **and a copy of
the harness and app sources used for that run** — so a run's own tooling, including a deliberately
mutated app, is preserved with it. Variants are identified by commit plus recorded diff, not by a
moving branch name.

**Completion signal (r3 §3).** An Enter window ends when the application signals command completion
through a `cmdfinalization` hook writing to a file named by `CMD2_DONE_FILE` — a diagnostic channel
that does not print into the terminal under test. A window whose signal does not arrive within the
timeout fails the run with status `incomplete-window`. Verified by mutation: with the signal
suppressed, the run reports `COMPLETION TIMEOUT` and fails.

Keep three observations separate and never conflate them: **settled visibility**, **transient
erasure**, and **emissions**. Collect emission counts from the accurate-CPR run too, so the two
harnesses can be compared on the same footing.

Terminal-operation continuity is a useful conservative gate. It still does not measure a physical
terminal's presentation timing, and no claim should imply otherwise.

## Decisions from review r3 follow-up

Settled; not reopened without new evidence.

- **Acceptance gate (Q3).** Zero transient erasures stays the **structural gate** for stage 2's
  continuity contract, required _alongside_ confirmed command completion, settled visibility, and
  correct accepted-line history. Emission counts remain diagnostics. Presented absence duration is
  more relevant to perception, but there is no validated measurement or justified threshold for it
  yet; replacing the structural gate with a perceptual one requires revising the acceptance contract
  explicitly.
- **Variant 5 (Q4).** A useful **ablation, not evidence of a feasible solution**. Its zero is
  provisional, and removing required commitment makes it insufficient regardless. That every
  commitment path we have tried erases the bar does **not** prove every possible path must. Stage 2
  tests whether commitment can be restored while preserving both continuity and history; reject
  candidates failing either, and do not infer impossibility from the current variants.
- **Harness in the repository (Q5).** Wait. Make the observer trustworthy first and keep experiments
  reproducible outside the repo. Bring a minimal maintained harness into CI only once it supports an
  accepted regression contract, together with the implementation that needs it. Its value does not
  depend on which candidate wins.
- **Resize (Q6).** Excluding resize from the _continuity_ guarantee is accepted, but **recovery is
  still required**: after a resize the toolbar returns in the correct location, input works, and
  terminal state is coherent. Excluding continuous visibility during resize does not excuse
  incorrectness afterwards.
- **Sequencing.** Finish stage 0 before stage 2 is used to select or validate a candidate. An
  isolated stage-2 prototype may proceed alongside, but its results are exploratory until the gate
  is complete. Stages 3 and 3b remain unauthorized.

### Presentation measurement (Q2) — separate workstream

The operation-level gate does not establish what a terminal displayed, and stage 0 need not solve
human perception to be trustworthy at the operation level. A separate experiment is required:

- Record **actual producer writes** with monotonic timestamps tied to byte offsets. PTY reads do not
  establish producer write boundaries, and neither replay callback duration nor "landed in the same
  write" establishes how long a real terminal showed an absent bar.
- Reproduce the reported flicker on **named terminal versions**, correlating command acceptance with
  captured frames, and record the capture's limitations.
- Terminal buffer state and presentation are distinct. Synchronized-output semantics explicitly
  permit processing updates while retaining the previously rendered frame (Contour's specification:
  https://contour-terminal.org/vt-extensions/synchronized-output/), so a buffer-level erase need not
  correspond to a displayed one.

## Stage 1 — Persistent toolbar during nested prompts (ship independently)

Independent of everything else here, **including stage 0**. Its verification is presence, styling
and idle refresh; it does not depend on the flicker measurement gate.

`read_input()` and `read_secret()` each build a `PromptSession` passing no `bottom_toolbar`, then
call `_read_raw_input`, which is `@suspend_toolbar`. The main display stops and the nested prompt
has no bar of its own, so it vanishes entirely.

**Changes:**

- Pass
  `bottom_toolbar=self.get_bottom_toolbar if self.main_session.bottom_toolbar is not None else None`
  to both temporary sessions, using `main_session.bottom_toolbar is not None` as the "enabled" test.
- Propagate `refresh_interval` from the main session to both, so a clock or status toolbar stays
  live while the nested prompt waits.
- Pass the main session's `style` for parity.

**`select()` is deferred, with the correct reason this time.** `choice()` accepts `bottom_toolbar`
and `style` but **not** `refresh_interval`, and `ChoiceInput._create_application()` constructs its
`Application` without one (verified in 3.0.53). The precise limitation is **staleness while idle**,
not permanent freezing: input-driven redraws will refresh the toolbar, so it updates whenever the
user moves the selection and goes stale only while they sit still. A clock that stops until the next
keypress is still worse than no clock, so deferring remains the call. Options, to be decided before
`select()` is included: accept a toolbar that is stale while idle, or upstream a `refresh_interval`
parameter to `choice()`. The previous revision's stated reason (that `choice()` cannot show a
toolbar) was false.

**Bounds:** toolbar only, not the right prompt (#1749 deliberately removed it from committed
frames). This removes the bar's _absence_, not the repaint — `_read_raw_input` still genuinely
suspends.

**Verification:** toolbar shown when enabled and absent when disabled; **an idle-changing toolbar
actually updates while the nested prompt waits**; password masking unaffected in `read_secret()`;
styling matches the main prompt.

## Stage 2 — Non-erasing commit of the accepted line (experiment)

**The open problem. No production lifecycle work starts until it is solved.**

Clarification of that prohibition: it forbids _production integration_, not the fixture needed to
run the experiment. A stage-2 spike may use an isolated continuous-application testbed with
finalization bypassed, so that commitment can be tested independently of the two other known erasing
paths.

**Candidate A — renderer-aware accepted-line commitment (spike first).** Commit the line by
cooperating with the renderer's model rather than erasing: reconcile physical cursor position, the
previous screen, available height, and retained history. Preferred as the first spike because it
tackles the known handover directly without introducing persistent terminal margins. This is an
engineering preference, not evidence.

**Candidate B — terminal scroll region (DECSTBM).** The previous revision claimed that reserving the
bottom row outside the scroll region means no erase can touch it. **That premise is false.** DECSTBM
sets scrolling margins; `ED` (`CSI J`) erases through the end of the viewport regardless, and the
renderer calls `output.erase_down()` both in `Renderer.erase()` and in its full-redraw path. A
scroll-region candidate remains possible but must additionally provide bounded erasure/output
ownership and a coherent renderer geometry model.

Its tests are **two distinct cases** (r3 §2), which an earlier revision conflated:

- **Negative control:** margins alone plus the renderer's raw erase sequence. The marker is
  _expected to be lost_ — this is the known failing case, and its purpose is to demonstrate that the
  harness detects the loss.
- **Candidate test:** the renderer requests the same erase _through the proposed containment/output
  layer_. The marker must remain continuously present while the intended content above it is
  correctly erased. The emitted terminal bytes may legitimately differ, because the containment
  layer bounds the operation.

Reject the candidate if the candidate test fails. Do not reject a containment design because the
negative control behaves as expected.

**Acceptance criteria** — all measured with the stage-0 corrected gate:

- No toolbar disappearance in any sampled terminal operation, with presence verified after every
  transition.
- Accepted lines committed exactly once for **empty**, **nonempty**, and
  **wrapping-at-the-last-column** input.
- **Enough accepted commands to overflow the viewport**, verifying retained terminal _history_ — not
  merely lines currently visible. Insertion and deletion can discard lines, and a viewport-only
  screen cannot prove scrollback preservation.
- An input taller than the available prompt area.
- **A real-terminal scrollback check on the supported backends.** An emulator's history behavior is
  not sufficient evidence for every terminal.
- Behavior verified with the display running and with no display at all.

If neither candidate meets these, the goal is not reachable by this route and stages 3/3b are
abandoned rather than built on a broken premise.

## Stage 3 — Continuous application lifecycle (not authorized)

Conditional on stage 2 succeeding **and** on stage 3b having an implemented, verified answer.
Stage-2 success is necessary but not sufficient: stage 3 removes mechanism 2, and the safety net for
doing so lives in 3b.

**Lifecycle.** One `Application` for the whole of `cmdloop()`, with prompt, command and pager modes;
mode changes are layout and key-binding swaps. Note that `page()` calls `renderer.erase()` on both
entry and exit (`command_toolbar.py:410`), so the pager proves layout switching is feasible but not
that continuity is achieved.

**UI-thread ownership.** Mode state is read and written only on the UI event loop. The command
thread requests transitions via `call_soon_threadsafe`. `self._line`, the `accept_handler` swap, and
the layout swap all happen inside the UI-thread callback.

**Atomicity.** Acceptance and abort handlers must switch to command mode **before** publishing the
result or exception. In PR #1748 the future resolves while prompt bindings remain active, so keys
already in the same input batch can reach the old prompt instead of becoming typeahead.

**Per-prompt state resets** that `Application.run()` supplies must be reproduced explicitly:
Vi/Emacs editing state, search and focus state, pending key sequences. Resetting the buffer alone is
insufficient; `Application.reset()` is unusable because it resets the renderer.

**Key semantics.** Ctrl-C aborts the line in prompt mode, keeps today's behavior in command mode.
Keys arriving after a command returns but before the prompt-mode callback are handled in command
mode, which is correct — finalization hooks are still running. Ctrl-D on an empty line raises
`EOFError`. Ctrl-Z inherits `PromptSession`'s binding.

**PR #1748's prompt-mode Ctrl-C binding was never proven to fire** — its test passed on a real
`SIGINT` from the command-mode path. The free-threaded 3.14t hang is **hypothesised** to share that
root cause; the cross-thread accesses deserve repair regardless, but their existence does not prove
they explain the hang.

**Degradation must not change.** Non-tty sessions and a failed display must behave exactly as today,
and neither may depend on the continuous application existing.

## Stage 3b — Terminal repair (mandatory gate for stage 3)

Removing mechanism 2 removes `@suspend_toolbar` from `_run_cmdfinalization_hooks`, whose purpose is:

```python
termios.tcsetattr(self.stdin.fileno(), termios.TCSANOW, self._initial_termios_settings)
```

**The repair cannot be deleted.** `raw_mode()` is entered once per `run_async`
(`application.py:731`), and captures `attrs_before` at construction, building raw flags on whatever
state exists then. A corrupt tty is inherited and restored on exit. In a continuous application raw
mode is entered once for the whole `cmdloop()`, so nothing restores known-good settings until it
exits.

The comparison-based scheme proposed in revision 1 is **not specified** here. Four questions must
have implemented, verified answers first:

1. `run_in_terminal()` temporarily enters cooked mode while writing output, so a comparison can
   observe a legitimate transient and trigger a spurious repair. How does inspection wait until
   handover and output have completed? Moving it onto the UI thread is insufficient — an
   asynchronous handover may still be in progress.
2. Baseline capture after a genuine suspension can bless corruption as the new expected state. How
   are known-good settings restored or validated _before_ a replacement baseline is captured?
3. How is existing repair behavior preserved when no toolbar is active?
4. What terminal ownership do finalization hooks receive? Today they run while the toolbar is
   suspended; removing that is a plugin-visible behavior change and must be documented as one.

**Tests are specified by outcome, not mechanism** (whether repair requires suspension depends on the
chosen mechanism): legitimate cooked-mode intervals do not trigger repair; actual corruption is
repaired before input resumes; no-display behavior is preserved; finalization hooks receive their
documented terminal ownership.

## Testing

**Regression gate — no toolbar disappearance per Enter**, using the stage-0 corrected harness,
driving a minimal cmd2 app built in `tests/` so the marker is stable. Asserts its own precondition
(bar visible at startup) before asserting anything else, and verifies presence after every
transition. POSIX-only (`pty.fork`), skipped on Windows with a reason.

**Scrollback correctness** for empty, nonempty, wrapped, and viewport-overflowing input: each
accepted line appears exactly once in retained history.

**Prompt-mode Ctrl-C proven to fire:** assert the handler was called with `KeyboardInterrupt`, not
merely that one surfaced. Same for Ctrl-D.

**Typeahead batching:** one input batch containing `first-command\nsecond-command\n` executes both
exactly once.

**Free-threaded 3.14t remains a required CI gate.**

Lifecycle instrumentation (run boundaries, pause/resume counts) stays a **separate** check, never
conflated with the visibility gate.

**Two rules:**

1. **Do not assert on byte-stream substring counts as a proxy for visibility.** Byte counting is a
   legitimate diagnostic for emissions; the gate asserts terminal state.
2. **Every new test is mutation-checked** — revert the behavior, confirm it fails for the right
   reason, restore.

## Risks

- `command_toolbar.py` is the riskiest file in the repo — threads, signals, raw mode, Windows paths.
- Windows cannot be verified locally; CI on three platforms plus a manual checklist.
- **Stage 2 may fail**, in which case stages 3 and 3b are abandoned.
- Both stage-2 candidates are unvalidated; candidate B's original premise was false.

## Open questions

1. Which stage-2 candidate delivers a non-erasing commit — renderer-aware commitment, a scroll
   region with erasure containment, or neither?
2. The four stage-3b termios questions.
3. Does the free-threaded hang share a root cause with the Ctrl-C window?
4. Does `select()` take a static toolbar, stay deferred, or wait on an upstream `refresh_interval`?
5. Do the individually-tested changes reduce the _duration_ of absence for long silent commands or
   on slow-rendering terminals, even though they miss the target? Measure duration and restoration,
   not event counts.
