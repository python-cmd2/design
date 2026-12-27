# Persistent bottom toolbar through reserved terminal rows

Design specification — 2026-09-06; revision 4 — 2026-09-12; revision 5 — 2026-12-23; revision 6 —
2026-12-26

Status: implemented. All the stages of §14 are complete, and the feature is in
[cmd2 PR #1911](https://github.com/python-cmd2/cmd2/pull/1911) into `main`, which is in review. No
release has it yet. It is opt-in and experimental: the default is `ToolbarMode.OFF`, and to change
that is a separate decision of the maintainer. Legacy/non-VT Win32 has compatibility rendering, as
was approved, and native flicker-free legacy support remains separately scoped.

This document was written before the code, and says why the code is as it is. What turned out
differently is marked "Revision 5" or "Revision 6" where it applies, and what those say goes before
the text around them. Words such as "must", "proposed" and "Stage 7 adds" are from before the work.

The repository inspected for the first draft was `~/src/python/cmd2` at commit
`4740af4a86f1866de4fea1d36d9142870a282b24`
(`Add reserved-row scroll region with a margin-bounded erase`), with prompt-toolkit 3.0.53. Revision
3 added the recovery of discarded frames. Revision 4 added the investigation of the pager, the
organization of the code, and the configurable count of lines.

Revision 5 records behavior which changed as Stages 5 to 7 were finished and their open defects were
fixed, in cmd2 PR #1912. Each change is marked "Revision 5" where it applies: the renewal of the
toolbar as a prompt begins and the errors of the content callback (§7.1), the last frame of a prompt
(§7.2.1), the output of other threads while the pager is open (§9.1), and the size of the terminal
before each write (§10).

Revision 6 brings the document up to the finished feature, as of `cad0b0bc` on
`reserved_row_toolbar`: which module has which part (§5.1), how rows are addressed after a resize
(§5.3), lines left unfinished above a prompt (§5.4), a toolbar which is taken away, the last cell on
Windows and special fragments (§7.1), what the lock's guard checks (§7.3), a window which is being
dragged and the limits which remain (§10), what each backend turned out to do (§11), what `AUTO`
requires (§12), the decisions which §12.2 left open, the tests (§13), the terminals tested (§13.4)
and the state of every open item (§16).

Revision basis: [review dated 2026-09-07](2026-09-07-reserved-row-spec-review.md), independently
rechecked against the same checkout and installed dependency. See the
[review response](2026-09-07-reserved-row-spec-review-response.md) for dispositions and
qualifications.

## 1. Decision and intended result

Give cmd2 ownership of a physical band at the bottom of the terminal for the lifetime of an
interactive command loop. Keep ordinary prompt rendering and command output in a scrolling region
above that band. Remove the toolbar from prompt-toolkit's rendered layout while this mode is active,
and paint it independently without clearing it first.

The architecture has three inseparable parts:

1. Establish a scrolling region from physical row 1 through `H − R`, where `H` is the true terminal
   viewport height and `R` is the toolbar reservation.
2. Supply a prompt-toolkit output adapter that reports `H − R` usable rows and bounds destructive
   rendering operations to that region.
3. Paint the toolbar only in physical rows `H − R + 1` through `H`, with cursor and output state
   preserved.

Prompt-toolkit may continue resetting and repainting its own area. An unchanged toolbar must survive
those operations without needing recovery painting. This removes the demonstrated cause of flicker
without depending on a continuous prompt-toolkit application or new accepted-line commitment logic.

Success means an ordinary command, including an empty Enter, output, hooks, prompt acceptance, and
return to editing, never erases or scrolls away a nonempty, unchanged toolbar. Complete, ordered,
exactly-once command history and continuation-prompt rendering must survive. Human verification must
also find the previous objectionable flicker resolved.

## 2. Evidence, provenance, and limitations

The authoritative handoff for this draft is the complete local
[Reserved Row Handoff](2026-09-06-reserved-row-handoff.html), supplied by the user during drafting
and read in full. The private Claude artifact was inaccessible and is not needed. The local handoff
and hosted artifact are independent copies; future revisions should identify which copy changed.
This specification maps all seven constraints and five questions below and preserves all six
retractions.

The following local sources were read. Historical reports contain superseded claims; the later
stage-2 corrections take precedence over the earlier status report.

| Source                                                                                                       | What it establishes for this design                                                                                                                    |
| ------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------ |
| [Reserved Row Handoff](2026-09-06-reserved-row-handoff.html)                                                 | Primary design brief: exact C1–C7, Q1–Q5, six probes, mutation results, and six retractions                                                            |
| [Specification review](2026-09-07-reserved-row-spec-review.md)                                               | Confirmed helper defects, Ctrl-L gap, tmux one-row failure, CPR hazard, Windows delegation, and R1–R6                                                  |
| [Stage-2 findings](2026-09-06-toolbar-flicker-stage2-findings.md)                                            | Renderer instrumentation, permanent disappearance in variant 5, corrected visibility metric, history preservation, and forced-repaint positive control |
| [Scroll-region spike](2026-09-06-candidate-b-scroll-region-spike.md)                                         | tmux probes, three-part architecture, four reported prototype PASS runs and two negative controls                                                      |
| [Real-terminal procedure and results](2026-09-06-real-terminal-scrollback-procedure.md)                      | Baseline scrollback checks and three objectionable flicker ratings, distinguishing bare iTerm2 from tmux                                               |
| [Harness README](../plans/toolbar-flicker-harness/README.md), `acceptance.py`, `pinned.py`, `pinned_live.py` | Observer contract and prototype wiring; static prototype paints once, live prototype uses a background timer                                           |
| `cmd2/scroll_region.py`, `tests/test_scroll_region.py`                                                       | Existing sequence helpers, context manager, and unit-test scope                                                                                        |
| `cmd2/command_toolbar.py`, `cmd2/cmd2.py`, `cmd2/pager.py`                                                   | Current lifecycle, nested prompts, stream forwarding, finalization, and pager integration                                                              |
| Installed prompt-toolkit `renderer.py`, `output/{base,defaults,vt100,windows10,win32}.py`                    | Concrete rendering and backend interfaces at the inspected version                                                                                     |

Reported results were inspected in these documents; this design exercise did not rerun terminal
experiments, mutation tests, or Windows tests. The handoff reports 15 module tests, 100% line
coverage, five killed primitive mutations, 1,945 passing repository tests, and passing checks/docs
build at its recorded commit. Its five mutations replace DL with ED, move the region start to row 2,
remove reset, omit reservation subtraction, and zero the erase count. These are distinct from the
larger observer harness's mutation suite. Neither suite substitutes for measuring production
integration; record their exact revisions and actual results on the next run.

### 2.1 User-visible problem

The local real-terminal report records objectionable baseline flicker in two tmux/byobu panes hosted
in iTerm2 (79×215 and 24×109, using that report's geometry notation) and bare iTerm2 (24×121).
History checks passed in all three. These are observations of the baseline, not proof that the
reserved-row implementation has passed on bare iTerm2.

### 2.2 Mechanism and rejected approaches

Prompt-toolkit compares its next screen against `Renderer._last_screen`. After physical scrolling,
variant 5 continued believing the toolbar existed at the old row, so it did not redraw it. Operation
replay showed the first character overwritten, then the row erased, with no recovery for the
remainder of the session. A present-to-absent transition count scored this permanent failure only
once.

Forcing `_last_screen = None` once per command restored visibility in all 34 windows and reproduced
approximately one `erase_in_display` disappearance per command. The reset that restores the toolbar
also erases it first. The implementation must preserve necessary prompt renderer resynchronization
while keeping that resynchronization outside the toolbar band.

Retire variant 5. Do not revive candidate A's accepted-line commitment work to solve a presumed
history loss: the corrected history recorder showed that premise was false. Do not use the earlier
continuous-application branch as the implementation base; its reported input, signal, concurrency,
and terminal-mode defects are independent of this solution.

### 2.3 What the prototype proves

The spike reports static prototype passes at 12, 24, and 40 rows, with toolbar coverage 22/22,
34/34, and 50/50 respectively; a live-update prototype also passed at 24 rows with 34/34 coverage.
All reported zero disappearances and intact history. Removing either the region or bounded erase
failed before normal command execution. This supports the mechanism, within those harness
conditions.

The handoff's six raw tmux 3.7c probes establish: DECSTBM preserved the marker through 120 scrolling
lines; all 120 lines reached history; the toolbar appeared only once in the live display; starting
the region at row 2 orphaned the first line; ED destroyed the marker despite the margins; and DL
cleared within the margins while preserving the marker. These results do not establish every
terminal's scrollback semantics.

### 2.4 Retractions that remain binding on interpretation

| Retracted claim from the handoff                                   | Consequence for this specification                                                           |
| ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------- |
| Variant 5 preserves toolbar continuity                             | Require sustained visibility as well as a transition count.                                  |
| Its residual event is a benign redraw                              | Inspect the screen after the event and through the rest of the run.                          |
| Erase-caused versus other-caused counts reliably attribute failure | Record causative operation sequences; do not infer safety from zero erase-attributed events. |
| DECSTBM protects the toolbar from all erases                       | Bound destructive renderer operations separately.                                            |
| Accepted-line echo is necessary for scrollback                     | Do not add commitment machinery for the disproven history-loss premise.                      |
| Earlier PR #1748 toolbar measurements were valid                   | Exclude those measurements: missing CPR meant no toolbar was rendered.                       |

Published terminal semantics support distinguishing ED from margin-bound line operations. See
[Xterm control sequences](https://invisible-island.net/xterm/ctlseqs/ctlseqs.html). The production
design must still test cursor position, cell attributes, screen-buffer changes, and the actual
terminal implementations.

## 3. Explicit assumptions and scope

| ID  | Assumption / proposed policy                                                                                                                                                                                                                                                                                                                                       | Consequence if rejected                                                                                                                                                                     |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Modern Windows terminals, including Windows Terminal and the relevant mintty configuration, are release requirements. Retaining current behavior on legacy/non-VT Windows is **approved by the maintainer on 2026-09-07 for this release**; flicker may remain on that fallback. GitHub CI followed by coworker manual testing is the confirmed validation path.   | Native flicker-free legacy Win32 support is deferred to separately scoped work. The policy blocker is resolved; Stage 1 still requires primitive qualification and manual Windows evidence. |
| A2  | Existing multiline and formatted toolbar behavior matters. A one-row proof is an implementation milestone, not permission to silently truncate all production toolbars.                                                                                                                                                                                            | The maintainer requested an explicit 0–3-line API with newline advancement and visible per-line clipping; Stage 7 implements that contract.                                                 |
| A3  | Continuity applies while cmd2 owns the terminal and configured geometry is stable. C5 explicitly excludes resize; C6 requires release for alternate-screen use. This draft additionally treats intentional hiding, external-terminal handoffs, configured reservation-height changes, and shutdown as declared transitions. Managed nested prompts remain covered. | Review these additional transition categories explicitly; they must not become exclusions for ordinary command/finalization boundaries.                                                     |
| A4  | Application code using cursor-addressed output, raw terminal control sequences, or inherited-terminal subprocesses uses `suspend_bottom_toolbar()` unless cmd2 provides a managed integration. Ordinary text output remains supported.                                                                                                                             | Protecting against arbitrary absolute cursor writes requires broader terminal emulation or interception.                                                                                    |
| A5  | The initial rollout may keep a compatibility backend and an explicit rollback option. Unsupported backends must remain usable, but cannot be advertised as flicker-free.                                                                                                                                                                                           | Removing fallback makes every currently supported backend a blocking validation target.                                                                                                     |
| A6  | cmd2 enters from an ordinary main-screen terminal with full-screen margins and normal origin mode. Applications embedded in an already managed terminal must supply an explicit ownership contract or use compatibility mode.                                                                                                                                      | Portable discovery/restoration of arbitrary inherited margin and origin state needs separate work.                                                                                          |
| A7  | Existing synchronous command execution remains on the main thread. Callback evaluation during commands may remain on the existing background UI thread, as documented today.                                                                                                                                                                                       | Changing application thread affinity would materially expand scope.                                                                                                                         |

Do not claim protection from uncooperative raw writers, terminal reflow outside cmd2's control,
process termination that cannot execute cleanup, or unsupported backend behavior. These limits
define the implementation boundary; they do not excuse ordinary-command flicker.

## 4. Required invariants and traceability

The handoff's exact constraints map to this design as follows. The additional D requirements make
integration obligations explicit.

| Handoff constraint                                | Design response                                                                                           | Principal verification                                                                                      |
| ------------------------------------------------- | --------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| C1 — prompt-toolkit must not own the reserved row | A real `ReservedOutput(Output)` reports `U` rows; the painter owns the excluded band (§5).                | First/full/final renders never touch the band.                                                              |
| C2 — size from true height before reducing it     | Separate unwrapped provider and ordered geometry transaction (§5.3).                                      | Detect reversed sizing and double subtraction.                                                              |
| C3 — anchor at row 1                              | Emit `1..U` exclusively; `U` must equal both virtual height and final usable physical row (§5.3).         | First history line survives, row-2 control fails, and physical-CPR/virtual-height arithmetic remains valid. |
| C4 — paint with no erase                          | Cursor-preserving overwrite and tail padding (§7).                                                        | Stable marker and changing content pass without erase-before-paint.                                         |
| C5 — establish, tear down, re-establish           | Per-loop reservation, guaranteed cleanup, coordinated resize (§8–10).                                     | Resize history, restart, and exception tests.                                                               |
| C6 — release around pager and alternate screen    | Managed buffer lease for both current pager paths (§9).                                                   | Full geometry during pager; restored reservation afterwards.                                                |
| C7 — preserve existing behavior                   | Preserve complete/once/ordered history, wrapped text, continuation prompts, and no toolbar leakage (§13). | Corrected observer plus real-terminal history.                                                              |

| ID                | Requirement                                                                                    | Enforcement and evidence                                                                                    |
| ----------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| D1                | Toolbar cells do not participate in ordinary scrolling.                                        | Region is `1..U`, where `U = H − R`; first-scroll and long-output tests.                                    |
| D2 / supplied C2  | Region geometry is computed from the true physical height before exposing reduced geometry.    | Separate physical provider and immutable geometry snapshot; ordering and double-subtraction mutation tests. |
| D3                | No prompt renderer clear erases the reserved band.                                             | Adapt both `erase_down` and `erase_screen`; audit all output-interface destructive paths and Ctrl-L.        |
| D4                | Prompt-toolkit never lays out or commits the persistent toolbar.                               | Hidden native toolbar container while retaining content source; no toolbar rows in history.                 |
| D5                | Updates overwrite new content and pad shortened tails without erase-before-paint.              | Static-marker invariant and dynamic-cell update tests; no full-band blank intermediate frame.               |
| D6                | Exactly one actor owns terminal input; all cmd2-controlled output transactions are serialized. | Explicit prompt/command/nested/pager ownership and concurrency tests.                                       |
| D7                | Ordinary command boundaries do not release physical reservation.                               | Separate renderer/input suspension from external terminal suspension.                                       |
| D8                | Prompt text, command output, and history preserve established semantics.                       | Full history after scrolling, continuation prompts, redirection and input tests.                            |
| D9                | Cleanup, handoff, and resize restore consistent physical and logical geometry.                 | Fault injection, repeated sessions, nested suspension, terminal-state readback.                             |
| D10 / supplied Q1 | Backend support is demonstrated, including Windows geometry and erase paths.                   | Backend capability results and real-machine acceptance matrix.                                              |

## 5. Architecture and integration seams

### 5.1 Components

Introduce internal components with these responsibilities; names are proposed and need not become
public API.

| Component                  | Responsibility                                                                                                                                                     |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `TerminalDisplay`          | Per-cmdloop terminal ownership, geometry generations, reservation, suspension depth, screen-buffer transitions, paint scheduling, terminal output transaction lock |
| `PhysicalTerminal` backend | True viewport geometry, validated margin and cursor operations, backend capability selection, original output object and console mode restoration                  |
| `ReservedOutput(Output)`   | Explicit implementation/delegation of the Output interface, virtual size, bounded clears, available-height accounting, and managed screen transitions              |
| `ToolbarPainter`           | Evaluate formatted content in the active UI context, build cell rows, compare snapshots, write only changed runs and padded tails                                  |
| `PromptToolkitBridge`      | Bind every relevant application and renderer to the adapter, suppress its native toolbar, wrap render/erase/clear transactions, restore bindings on release        |

**Revision 6: where they are.** The components kept these names. They are in the internal package
`cmd2/toolbar/`, with their tests in `tests/toolbar/`:

| Module                     | What it has                                                                                                                    |
| -------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `terminal_display.py`      | `TerminalDisplay`, `PhysicalTerminal` and `Geometry`                                                                           |
| `terminal_transaction.py`  | `TerminalLock`, the lock of §7.2, and its guard                                                                                |
| `scroll_region.py`         | The escape sequences, as pure functions                                                                                        |
| `reserved_output.py`       | `ReservedOutput`                                                                                                               |
| `output_recorder.py`       | `RecordingOutput`, which records a frame while it is prepared                                                                  |
| `prompt_toolkit_bridge.py` | `PromptToolkitBridge`                                                                                                          |
| `toolbar_painter.py`       | `ToolbarPainter`                                                                                                               |
| `managed_output.py`        | `SerializedTerminalWriter`, through which command output goes, and `OutputHold`, which keeps it while the pager is open (§9.1) |
| `reserved_toolbar.py`      | `ReservedToolbar`, which has the parts above for one command loop                                                              |
| `selection.py`             | What `AUTO` and `RESERVED` require (§12)                                                                                       |

The public `ToolbarMode` is in `cmd2/toolbar_mode.py`. `cmd2/command_toolbar.py` and `cmd2/pager.py`
serve legacy rendering too, and stayed where they were.

Use composition around the actual output selected by prompt-toolkit. The new concrete
`ReservedOutput(Output)` subclass must explicitly implement its abstract methods; `__getattr__`
alone is not sufficient. This requirement applies to our adapter, not to inheritance by the wrapped
backend: `Windows10_Output` uses delegation and is registered as a virtual `Output` subclass (§11).
Delegate encoding, file identity, color depth, input-protocol controls, and other unaffected
operations. Preserve Windows backend `flush()` behavior rather than flushing its internal VT object
directly.

The physical provider must retain an unwrapped source of true size. It must never call the virtual
adapter to discover `H`. The adapter is installed before an application's renderer can emit output;
changing only `Application.output` after renderer creation is insufficient because the renderer
retains its own output reference.

### 5.2 Lifecycle strategy

Retain the baseline's alternating main-prompt and command-display runs initially. The
`TerminalDisplay` outlives both. `CommandToolbar` continues to handle command-time input/CPR,
typeahead, refresh scheduling, and stdout proxy integration, but does not own the persistent
toolbar's cells or reservation.

In reserved mode its command layout contains only the minimal content area needed by the existing
output/input behavior. Remove the native toolbar window from rendering in both main and command
layouts. Do not remove the stored toolbar content provider merely to hide that window: existing code
and callers use `main_session.bottom_toolbar` to indicate configuration.

A narrow compatibility bridge may add a visibility filter or replace the known native toolbar
container, checking the expected layout shape explicitly. Preserve and restore original objects.
Read the current content source dynamically so assigning a new `main_session.bottom_toolbar` still
works. Avoid changing public session attributes to `None` as an internal suppression mechanism.

The existing `_run_cmdfinalization_hooks()` decorator is particularly important. It currently
suspends command display to restore terminal input settings. In reserved mode it must quiesce the
renderer/input reader while retaining margins and toolbar cells. Keep the terminal-mode restoration
and hooks. Do not substitute the retired branch's detect-and-repair approach or drop finalization to
improve a counter.

### 5.3 Geometry model

Use one immutable snapshot per generation:

`Geometry(generation, physical_rows=H, columns=W, reserved_rows=R, usable_rows=U, buffer_id)`.

Physical row numbers in this document and emitted CUP/DECSTBM sequences are one-based.
prompt-toolkit `cursor_goto` arguments are zero-based. The backend owns this conversion.

Require at least two usable rows (`U >= 2`). This is a measured hard floor on tmux 3.7c, not merely
a defensive preference: the review's R3 probe at 24 physical rows found that `1;1r` failed to
constrain scrolling, output occupied all 22 intervening rows, and the row-24 marker was destroyed.
With `1;2r`, the marker survived and output did not spill outside the region. This is the reviewer's
reported experiment; it was not rerun for this revision.

Stage 7 makes `R` the configured positive reserved-line count (1, 2 or 3), independent of content
and width. Count 0 disables the toolbar and reservation. Reserve exactly R rows only when H >= R +
2; otherwise release the entire reservation, expose full geometry and use existing compatibility
rendering for an enabled toolbar. Keep the configured count and retry when the full reservation
fits. Do not reduce R silently or install a one-usable-row region. Test startup refusal and
shrink/grow recovery at each count. These rules replace the earlier content-measured,
wrapping-driven height proposal.

Activation ordering is mandatory:

1. Quiesce the current renderer and drain controlled output; flush the original backend.
2. Obtain true physical geometry from the unwrapped provider and apply the configured reservation
   count.
3. Preserve existing terminal contents and cursor placement as described below.
4. Emit the region for `1..U`, compensate for its cursor side effects, and flush successfully.
5. Publish the matching virtual geometry and bounded-output state before permitting any next
   renderer frame.
6. Paint the toolbar band and resume rendering; all steps run under exclusive terminal ownership.

At 24 physical rows and one reserved row the region is `1;23r`, virtual size is 23 rows, and the
toolbar begins at physical row 24. No component should see or compute 22 usable rows. Treat the
physical snapshot, installed margins, and adapter view as one transaction; construction-time sizing
alone is insufficient after resize.

For POSIX CPR, keep the reply in physical coordinates. The renderer calculates
`rows_below_cursor = U - physical_row + 1`. This mixes a virtual height with a physical coordinate
correctly **only because C3 makes `U` the final usable physical row index as well as the virtual
height**. Anchoring at row 1 supports the scrolling contract, scrollback preservation, and this
arithmetic. Any future top offset needs explicit coordinate translation and a fresh proof; merely
keeping the same subtraction is incorrect.

R5: name and reject the **CPR-in-reserved-band** failure: a reported row `r > U` produces
`U - r + 1 <= 0` (zero at `U+1`, negative below it). In the inspected POSIX renderer this leaves
`height_is_known` false without raising an error; its native toolbar filter hides the toolbar. In
the proposed backend the independent painter does not use that filter, so the pinned marker might
remain visible while prompt height accounting is invalid. Test the arithmetic and prompt behavior,
not only marker presence.

The terminal samples its cursor when it processes a CPR request; receiving a valid delayed reply
while the painter temporarily occupies the band is not itself an invalid report. Make the painter
transaction indivisible through cursor restore and emit no CPR request inside it. Before requesting
CPR, restore the prompt cursor to the usable area. In the bridge, require `1 <= r <= U` for the
active request generation before passing a reply to `report_absolute_cursor_row`. Invalid replies
must not update renderer height: record the reason, settle/cancel their pending bookkeeping, quiesce
and resynchronize, then request again from a valid cursor. Never clamp an invalid height to 1 to
make the filter pass. If recovery cannot establish valid geometry, use the defined backend-failure
path rather than silently continuing.

Quiesce/settle pending CPR before a geometry transition and request a fresh report before resuming;
do not reinterpret a late report against a different screen generation. CPR wire replies do not
carry generation IDs: the bridge must associate them through ordered outstanding requests and
drain/cancel that queue during handoff. An uncorrelated late reply must not satisfy a new request
merely because its row is in range. If the old stream cannot be settled, treat cursor accounting as
unknown and recover or fall back; do not claim a generation check alone solves that protocol
limitation.

On Windows also adapt `get_rows_below_cursor_position()`. Derive the distance to the usable viewport
bottom from the native viewport/cursor data; do not merely change `get_size()`. Audit
`scroll_buffer_to_prompt()` because it can move the viewport. A viewport-origin change invalidates
the geometry generation even if width and height are unchanged.

**Revision 6: rows after a resize.** A terminal takes on its new size at once, but reads what it was
sent in batches. While its window is dragged it has often been resized again by the time it reads a
move to a numbered row, and that row holds other text by then. So as few rows as possible are
addressed by number:

- After a resize the prompt is drawn on the row the cursor is on, with a carriage return, where the
  terminal has just reported that row and nothing has been drawn since.
- The toolbar's rows are counted up from the terminal's last row, which a row number past the end
  goes to.
- The reservation is installed again before a full paint of the toolbar, as the prompt is erased,
  and when the cursor is reported to be on one of the reserved rows. The last is how a window which
  was resized and put back between two looks at its size is noticed.

### 5.4 Initial placement and scrollback

The prototype homes the cursor at startup; production must not copy that behavior over a populated
terminal. After preloop/intro output and before the first managed prompt or startup command,
establish a clear ownership boundary with no live prompt renderer. Make room for `R` bottom rows
using normal full-screen scrolling where required, before painting any toolbar. Preserve existing
text through the terminal's history and place the next prompt in the usable area.

The backend placement routine must handle a cursor near the top, at the bottom, and within a
partially written line. It must not clear the display or overwrite earlier content to create space.
Commit a partial line only if required by existing prompt-start behavior; record that compatibility
choice in tests. Activation failure falls back before destructive layout changes. Establishing and
releasing the region moves the cursor on some terminals, so explicit cursor restoration is part of
every region transaction.

Resize or changing toolbar height needs a similar content-preserving relocation. It is a correctness
gate, not permission to overwrite the rows newly assigned to the toolbar. Backend-specific terminal
reflow prevents a single untested ANSI recipe from being assumed portable.

**Revision 6: unfinished lines.** The first frame of a prompt deletes the whole row the cursor is
on, and with it a line which something left there without a newline. A command's own output is
followed as it is written, and the prompt starts on the row below such a line. Two cases are not
seen that way: what another thread prints above the prompt, and what a command writes while its
display does not run. The terminal is then asked where the cursor is, and a cursor which is not in
the first column is in such a line. The first frame waits for the reply, but not for a terminal
which is known not to reply. A Windows console says at once.

## 6. Erase contract and Output behavior

The existing `ReservedBottomRows` helper is a mechanism spike. **This specification qualifies a
claim in handoff §4:** its statement that DL behaves exactly like ED and is safe to leave installed
at all times is broader than the demonstrated renderer use. DL affects complete lines, while ED at a
nonzero column preserves the prefix of the cursor line. DL also requires the cursor to be within the
scrolling region, and cursor-column effects need verification. Do not leave the replacement
installed unconditionally outside an active reservation. This qualification preserves the proven
primitive under its established preconditions; it does not reject the three-part approach.

For the inspected renderer, the three `erase_down()` paths move to column zero before erasing.
Confirm that physical cursor state matches that precondition through operation replay and bridge
tests. The bounded implementation may use DL for these verified calls, with a count at least as
large as the remaining usable rows. It must restore the expected cursor column if necessary and
preserve the renderer's logical cursor position.

If a supported path can erase from a nonzero column, use a backend routine that clears the
current-line suffix and following usable lines while preserving the prefix and cursor. On native
backends this can use exact coordinates; on VT backends an EL sweep or another proven sequence
requires tracked/known position. Never silently apply whole-line deletion to such a call. Stage 1
must choose and prove the routine before integration proceeds.

| Operation while reserved          | Required behavior                                                                                                                                                                              |
| --------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `erase_down()`                    | Clear only the owned area from the current position, subject to the proven column-zero fast path; preserve toolbar and committed content above the cursor.                                     |
| `erase_screen()` / Ctrl-L         | Clear the usable area and home within it; retain the toolbar. No ED2/ED3 against the physical screen. Preserve existing history-clear semantics only where explicitly requested and supported. |
| `erase_end_of_line()`             | Normal renderer operation inside usable rows. Painter uses overwrite/padding, not this method.                                                                                                 |
| Cursor moves / normal writes      | Rendered coordinates remain within usable geometry. Do not blindly clamp movements used to trigger scrolling or change accepted-line semantics. Validate bottom-boundary paths.                |
| `enter_alternate_screen()` / quit | Execute the managed buffer handoff in §9; update geometry before the next frame.                                                                                                               |
| Methods while fully released      | Delegate to the original backend with full geometry and original erase semantics.                                                                                                              |

DECSTBM does not protect against absolute cursor addressing, ED, raw full-screen clears, or a
program resetting margins. `write_raw()` is not a terminal sandbox. The bridge audits
cmd2/prompt-toolkit emitted control paths; unsupported user terminal control belongs in external
suspension.

**R1 decision: replace `ReservedBottomRows` outright.** It is internal, unexported, undocumented as
public API, and unused by product rendering. Delete the context manager in the same Stage 2a change
that introduces `ReservedOutput` and scoped geometry/reservation state. Keep the pure sequence
functions and their meaningful tests; put the two-row eligibility check at the adapter/backend
boundary before emitting a sequence. Update module documentation to state the column-zero DL
precondition and remove the unconditional-safety claim.

Do not maintain a second context-manager mechanism or separately patch it as the production
solution. Port tests to cover adapter acquisition, release, exception cleanup, and nested ownership.
The wrapped output's methods must never be overwritten: a caller's pre-existing `erase_down`
override remains identical after nested leases and exit. True size is sampled at each
activation/reconfiguration, not frozen at construction. Preserve copies of the old helper and
prototype in immutable historical harness records; update the active harness to the adapter in Stage
2a so deleting the internal class does not strand the acceptance gate. This is an implementation
decision, not a claim that the repository has been changed.

## 7. Painting and serialization

### 7.1 Rendered content

Evaluate the content callback in the current UI owner's context, preserving the documented
background-thread behavior during commands. Evaluate once per requested refresh and produce an
immutable snapshot. Use the existing formatted-text conversion, theme, style transformation, and
color-depth semantics where applicable. Preserve multiline content and effective refresh interval.
Disable periodic work when no refresh interval is configured; explicit invalidation and ordinary
render events still update content.

Lay out display cells, not Python string length. Cover wide characters, combining characters, tabs,
newlines, and style changes. Never split a wide character at the right edge. Use explicit newlines
to advance to the next reserved row; horizontal overflow never wraps. Clip each row independently at
terminal display-cell width and use the existing right-edge `…` marker when visible columns are
omitted. If visible extra logical lines exceed R, mark omission on the final reserved row. Trailing
whitespace or a trailing newline with no visible omitted content does not require a marker. Preserve
empty logical lines and pad unused rows with toolbar background styling. Compare R=1 against current
clipping behavior; do not adopt native toolbar soft wrapping. A frame with the same cells and
attributes produces no toolbar output.

**Revision 5: the renewal.** There is one exception to that. As each prompt begins, the scroll
region is installed again and the whole band is written once, whether or not its content changed. A
command can clear the screen or reset the terminal, and a window on Windows can be made shorter and
put back between two looks at its size. Either takes the toolbar or the region away with nothing to
tell cmd2 of it, and writing only what changed would leave most of the toolbar missing until the
next resize. Where the terminal has lost nothing, the same cells are written over themselves,
without an erase, and nothing is seen of it. It is done once for each prompt and not as a command
begins.

For a changed frame, overwrite changed runs and pad newly empty tails using the toolbar background
style. Do not clear a row or band before writing replacement text. Disable autowrap during a paint
transaction so writing the last physical column cannot wrap into another row; restore the prior
mode. For a height change, use the geometry transition rather than writing beyond the existing band.

Formatted text can contain special fragments, including zero-width escape fragments or mouse
handlers. Define their handling explicitly: do not pass arbitrary cursor-control escapes through the
painter. Preserve supported styling; unsupported control fragments or interactions require
compatibility rendering or an explicit documented restriction. Do not silently advertise full
`AnyFormattedText` compatibility while dropping meaningful behavior.

If a callback intentionally returns empty content, that is an intentional visibility change,
recorded separately from flicker. If evaluation raises, retain the last good frame, stop repeated
failing updates, and report once through normal output above the toolbar. Commands must continue.
Backend failure instead triggers safe release/fallback after quiescing the owner.

**Revision 5: errors.** "Stop repeated failing updates" is not what is done. The callback goes on
being called at each refresh, so that the toolbar is updated again as soon as it works. Its error is
reported once in each command loop. It never counts as a failure of the terminal, so it cannot cost
the application its reserved rows. Falling back after a failure of the backend is reported once as
well, after the rows have been released. A report goes out with `perror` while a command runs, and
otherwise above the next main prompt.

**Revision 6: a toolbar which is taken away.** If the application sets `main_session.bottom_toolbar`
to `None` while the loop runs, the rows are blank and stay reserved, and show the toolbar again when
it is given back. A callback which returns `None` has a blank bar in the toolbar's style.

**Revision 6: the last cell on Windows.** A space in the last column of the toolbar's last row is
written as a no-break space there. The reason is in §11.

**Revision 6: special fragments.** Zero-width escape fragments are dropped. The text and style of a
fragment with a mouse handler are shown and its handler is dropped, since the rows are outside
prompt-toolkit's mouse map. A control character is shown in caret notation and not sent. Carriage
returns are dropped, and tabs become spaces.

### 7.2 Atomic output transactions

A timer thread writing directly to the same output, as in `pinned_live.py`, is not production
serialization. A single `write_raw()` call is also not a guarantee against interleaving with another
renderer's buffered output.

Use one terminal transaction lock shared by all cmd2-controlled output on this terminal. The
complete emitted output of a renderer render/erase/clear call, a toolbar paint, a managed text
write, a geometry change, or a buffer handoff is a transaction. Per-method locking alone is
insufficient: a painter could otherwise land between a renderer's cursor movement and text write.

Implement renderer transaction boundaries in the narrow `PromptToolkitBridge`, with `try/finally`.
Do not rely on acquiring in `before_render` and releasing only in `after_render`, since a rendering
exception could skip the release. Test the bridge against the exact versions specified in §12. Avoid
a global monkeypatch.

One refinement is necessary to make the callback rule below achievable: upstream `Renderer.render()`
evaluates application layout, filters, and styles. Holding the terminal lock around that whole
Python call would violate the rule even if the toolbar callback were precomputed. Stage 2b must
separate preparation from physical emission. The selected approach is to record the renderer's
output operations on its UI owner with no terminal lock, then replay that ordered batch through the
real backend under one terminal transaction. Resolve application callbacks and styles during
preparation. Capture flush boundaries as operations; do not let preparation flush or mutate the real
backend. Preflight geometry/native readbacks are short serialized backend operations with no
application callbacks, and screen-buffer transitions occur through the explicit ownership boundary
before preparing a frame for that screen.

Validate the batch's geometry/owner/content generation at commit. A toolbar-only paint may occur
during preparation because it restores cursor and state. A command write, clear, resize, or buffer
handoff invalidates a prepared renderer batch; discard it and execute the explicit recovery contract
in §7.2.1 before preparing another. Renderer state advanced during an uncommitted batch must never
become the diff baseline of a later frame. Flush failure is a terminal-state failure, not permission
to mark an uncommitted screen as displayed. This preparation/commit bridge is an explicit Stage 2b
risk with its own tests, not a property proven by the static prototype.

A paint transaction flushes any prior buffered output, saves cursor and the state its operations
will change, writes the band, restores cursor/attributes/autowrap state, and flushes before
releasing the lock. Validate delayed-wrap state and SGR cache consistency: restoring the physical
terminal but leaving a backend attribute cache changed is also a bug. Backend paint operations
should leave both state models unchanged.

Do not evaluate application callbacks while holding the terminal lock. Build the snapshot on the
current UI thread, then validate its geometry/owner generation under the lock; discard or remeasure
a stale snapshot. Do not wait for another thread or a UI future while holding the lock. Draining
stdout proxies and joining threads occur outside it, followed by the exclusive transition once old
work is complete.

Background output continues through the existing stdout proxy while a prompt is active. Streams
representing the same terminal share the serializer; redirected files/pipes bypass it. Keep stable
wrapper identities, incremental byte decoding, and late-write/error handling. A physical terminal
writer must target the original stream, avoiding recursive routing back into its own proxy.

### 7.2.1 Discarded-frame recovery (revision 3)

Accept Review 2's recommendation to discard the diff baseline and perform a full prompt repaint. Do
not snapshot and restore all fields mutated by upstream rendering. A correctly bounded repaint
leaves the independent toolbar untouched, so recovery no longer carries the old erase-and-redraw
toolbar flicker cost. It still consumes output bandwidth and may redraw the prompt; this is not a
claim of zero rendering cost.

Clearing `_last_screen` is necessary but insufficient as the entire recovery operation. In the
inspected prompt-toolkit 3.0.53 `Renderer.render()`, enabling bracketed paste advances
`_bracketed_paste_enabled` during preparation; discarding that operation leaves the flag ahead of
the terminal. Mouse and cursor-key modes have similar hazards, and `_last_cursor_shape` can suppress
an operation on retry. `_output_screen_diff()` also moves from the supplied `_cursor_pos` even with
no previous screen. An uncommitted cursor position can therefore move a full repaint to the wrong
origin. `render()` publishes mouse handlers and layout visibility as well. These observations narrow
the recommendation; they do not reinstate a fifteen-field rollback scheme.

The bridge owns the following recovery contract:

1. **Prepare without physical side effects.** On the sole UI owner, record semantic output
   operations and flush boundaries against immutable preflight facts. Style resolution and
   application callbacks finish off-lock. Do not use the real output object as a recording sink:
   preparation must not advance its buffering, attributes, cursor caches, or console modes. Any
   required backend read uses the serialized preflight path. At most one renderer preparation is in
   flight per owner; input dispatch and another render cannot consume provisional renderer/layout
   state. Do not pump the UI loop or permit recursive rendering during preparation/recovery.
2. **Keep committed facts separate.** Maintain bridge-owned records of the current
   output/geometry/owner generations, buffer identity, committed prompt origin/cursor relationship,
   and terminal modes/state needed for recovery. This is a bounded terminal contract, not a copy of
   arbitrary upstream fields. Managed writes, clears, and handoffs update or explicitly invalidate
   those facts. Toolbar-only paints preserve them. Track the content generation separately so a
   content invalidation cannot authorize an otherwise stale batch.
3. **Validate and commit once.** Under `L_terminal`, revalidate all relevant generations, buffer
   identity, and owner, then replay the batch in order. Only successful completion of every
   operation and the final flush permits the bridge to mark the batch committed. Keep the UI owner
   from observing provisional state until commit or recovery completes; after-render notifications
   run off-lock and only for a successfully committed render. Successful flush is the software
   commit boundary, not evidence of physical display timing.
4. **Retire a stale batch without replay.** If validation fails before emission, discard all its
   operations and clear `_last_screen`. Mark the owner as needing resynchronization before another
   render, erase, clear, input dispatch, or completion notification can use provisional state. A
   preparation exception takes the same recovery path; report callback errors off-lock through the
   existing error path. Application callback side effects cannot be rolled back and callbacks may
   run again on retry.
5. **Reestablish a known prompt origin.** If intervening output moved or scrolled the prompt, use
   the current managed-output anchor or fresh backend geometry/cursor evidence, not the discarded
   frame's cursor. A resize or buffer change invalidates the old relationship and invokes the
   corresponding ownership/geometry protocol. Position within `1..U`, then initialize renderer
   cursor accounting to that known origin. Preserve committed command output and history; never
   replay command output or erase it merely to manufacture an anchor. If a reliable origin cannot be
   established, safely release/fall back instead of guessing. CPR follows §5.3's serialized request
   and pending-reply rules, outside any terminal-lock wait.
6. **Normalize the small state contract.** In a callback-free serialized recovery operation,
   establish the current owner's terminal-mode policy explicitly: bracketed paste, mouse mode,
   cursor-key mode, attributes, autowrap/delayed-wrap assumptions, and cursor shape/visibility.
   Bring backend caches into agreement with those operations. Evaluate desired policies on the UI
   owner before entering the transaction. The version-specific bridge then initializes the
   corresponding renderer assumptions from this known state, clears screen/size/style/cursor-shape
   diff caches as needed, and invalidates provisional mouse/layout metadata until a valid frame
   supplies it. Alternate-screen entry/exit remains an explicit ownership transition; do not replay
   it as an incidental repair for a stale frame. This narrow initialization must be contract-tested
   against 3.0.53; a bare upstream `reset()` is not a proven substitute because it emits operations
   and changes available-height bookkeeping.
7. **Retry from a fresh generation.** Prepare a full prompt frame only after resynchronization.
   Validate again at commit; another intervening writer can invalidate this attempt too. Coalesce
   redraw requests and schedule retries through the owner rather than spinning or holding
   `L_terminal` across callbacks. Do not starve managed command output to obtain a repaint. Resume
   input dispatch only with consistent renderer/layout state.

**Revision 5: the last frame.** Items 4 to 7 count on there being another frame, and after the one a
prompt ends with there is none. That frame is therefore attempted again at once if the terminal
changes while it is made. After a resize it is drawn from where the renderer left the cursor, which
a resize does not move away from the text it is in, and does not wait for a cursor report. Without
this the line which was typed is lost. A frame which was given up because its preparation raised is
not retried: the error goes to the caller, or to prompt-toolkit, as in legacy rendering.

An exception during replay or flush is different from a pre-emission discard: some bytes/native
operations may already have taken effect. Mark physical state unknown, retire the batch, quiesce the
owner, and attempt bounded cleanup/reacquisition through the ownership protocol. Do not replay the
batch, publish its screen as committed, or claim rollback of bytes. If cleanup cannot establish
known state, stop reserved rendering and report the failure through the established error path; use
compatibility rendering only after safe release. Final renders, erase/clear, cancellation, and
shutdown obey the same commit accounting; never acknowledge prompt completion from an uncommitted
final frame.

Stage 2b must prove the resynchronization routine and its version contract before lifecycle
integration. A baseline-cleared assertion alone does not satisfy acceptance: tests must inspect
emitted operations, mode/cursor state, next-frame geometry, exactly-once history, and input
metadata. The current static-marker prototype proves none of these additional recovery properties.

### 7.3 Enforceable lock and wait contract (R4)

Define `L_terminal` as the final application-level lock in the output path. Stream/proxy routing
locks, lifecycle/ownership locks, application locks, and queue locks must be released before
acquiring it. While holding `L_terminal`, acquire none of those locks and call no application
callback, stdout proxy, UI dispatch/future wait, condition/event wait, thread join, queue wait, or
sleep. The physical backend may perform its own leaf I/O and internal stream locking, provided it
cannot call back into cmd2 or wait for a worker that needs `L_terminal`. Revalidate ownership and
generation inside `L_terminal` before emission; do not carry a routing lock into it to keep an
earlier decision stable. Acquiring `L_terminal` may wait, but a paint transaction starts only after
that acquisition succeeds.

Use a debug transaction guard recording thread identity, held application-lock ranks, transaction
kind/depth, and geometry generation. `assert_no_terminal_transaction(operation)` must run **before**
every cmd2-owned blocking helper, callback-dispatch entry, proxy drain/close, and join. The terminal
acquisition wrapper asserts no higher-level lock is held; guarded acquisition of any higher-level
lock asserts the converse. Same-thread nesting of internal emission helpers may reuse the
transaction, but cannot invoke callbacks or waits. Signal callbacks only enqueue requests; they
never acquire the lock.

Tests must replace direct blocking primitives on the paint path with sentinels as well as exercising
guarded helpers, so bypassing the helper does not evade verification. The violation detector must
raise `TerminalTransactionViolation` synchronously before entering a prohibited operation. This is
an enforceable contract for code cmd2 controls, not a claim that Python can detect all blocking in
arbitrary extension code.

Terminal `write()`/`flush()` and native console calls are the unavoidable exception: they can block
on the OS. Keep them inside the serialization boundary, isolate them behind the physical backend,
and measure their duration for diagnostics. A slow-I/O diagnostic does not interrupt a syscall or
prove zero blocking. Do not turn the review's phrase “blocks on anything” into an impossible
guarantee. Named rule-violation tests and a blocked-sink test are specified in §13.2.

**Revision 6: what is enforced.** `assert_no_terminal_transaction()` is called before a frame is
prepared, committed or recovered, before the cursor's position is asked for, before the toolbar's
content is evaluated, and before the user is told of an error. It raises
`TerminalTransactionViolationError`. The other half of this section, a check that no lock is taken
while the terminal is held, was built in Stage 2b and removed in PR #1921: only tests had ever used
it, so it showed nothing about the application. That rule is kept by how the code is written.
`ToolbarStream.write` gives up its routing lock before it writes, and the docstring of
`terminal_transaction.py` says that nothing checks this.

## 8. Ownership state machine and ordinary transitions

Reservation state and input ownership are distinct. `Reserved` may have prompt, command, or
nested-prompt ownership. Pausing one application is not releasing the physical band.

```mermaid
stateDiagram-v2
    [*] --> Inactive
    Inactive --> Reserved: eligible interactive loop / acquire
    Reserved --> Reserved: prompt-command handoff / finalization / nested prompt
    Reserved --> Reconfigure: resize or toolbar-height change
    Reconfigure --> Reserved: commit matching geometry
    Reserved --> Released: external terminal lease
    Released --> Reserved: outermost lease ends / reacquire
    Reserved --> Pager: managed alternate-buffer handoff
    Pager --> Reserved: restore main buffer / reacquire
    Reserved --> Inactive: exit or safe fallback
    Released --> Inactive: exit
    Pager --> Inactive: exit / restore main buffer
```

| Transition                              | Ordering and behavior                                                                                                                                                                                                           |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Prompt → command                        | Complete accepted-line rendering through bounded output; drain prompt work and pending CPR; transfer sole input ownership to command display. Keep reservation and existing toolbar cells.                                      |
| Command → finalization → prompt         | Drain proxy; stop command input/rendering; restore existing termios behavior; run hooks with reserved output still in force; begin next prompt with the same geometry.                                                          |
| Nested `read_input()` / `read_secret()` | Pause command owner without releasing the band; bind the temporary session to the shared adapter and painter; restore owner and typeahead on exit. Password masking remains unchanged.                                          |
| Selection/completion/search UI          | Share reduced geometry where cmd2 controls the application. Integrate `choice()` only through a tested bridge; otherwise use an explicit external handoff. Do not claim timer updates merely by forwarding a toolbar parameter. |
| Repeated cmdloop calls                  | Create a fresh ownership generation and restore all session bindings when it ends. No stale adapter, filter, or thread persists.                                                                                                |

The existing public `suspend_bottom_toolbar()` retains its exclusive-terminal meaning. Add a
separate internal renderer/input pause mechanism for routine finalization and managed nested
prompts. Otherwise every finalization hook would release and repaint the band, recreating the
original flicker.

Public suspension is reference-counted: only the first entry drains and releases, and only the last
exit reacquires. Freeze publication of new paint transactions before draining; track accepted writes
so no output disappears into a closed proxy. Preserve the current input/typeahead and Ctrl-C
behavior. Test the actual signal path on Windows and POSIX, including command subprocesses, rather
than merely asserting a handler was registered.

## 9. Pager, external applications, and job control

### 9.1 Built-in pager

Current code has two paths: `CommandToolbar.page()` borrows the running application, switches
layout/keybindings/editing mode, and sets full-screen rendering; `pager.py` also provides standalone
paging. Both must use the same display ownership contract. A borrowed application is still an
alternate-screen transition even though it is not a new application object.

For the first production implementation, treat the built-in pager as a managed full-terminal
alternate-buffer lease. Preserve its current visible application toolbar within the pager's own
full-screen layout. The main-screen persistent band is suspended across this intentional screen
transition; pager internals are tested for their own redraw behavior, but the stable-main-screen
continuity guarantee does not span buffer switching.

Entry: quiesce the command renderer and drain output; erase only its prompt area while reservation
still protects the band; reset main-screen margins; expose full geometry; enter the alternate
buffer; establish full margins there before pager rendering. A transition hook must execute before
the renderer computes its first pager size. Preserve one input reader and the existing pager
quit/typeahead ordering.

Exit: stop pager rendering; restore alternate-buffer state; return to the main buffer; read current
physical geometry; reestablish main reservation; restore the persistent toolbar if needed;
invalidate/reset only the prompt area and obtain fresh cursor accounting. Do not assume the buffer
switch preserves margins or dimensions. Do not repaint a restored, unchanged marker unnecessarily if
the backend proves it survived.

**Revision 5: output of other threads.** What another thread writes while the pager is open is kept,
without making the thread wait. It is written in order once the last pager has closed, after the
reservation is back and before the command goes on. The same holds if the pager fails to open, if
the reservation is given up meanwhile, and if the display stops on an error. Written at once it
would go over the page, and be lost with the alternate screen.

When output fits, print it normally inside the reserved area. `CommandToolbar.page()` must use `U`
directly rather than subtracting toolbar height again from an already reduced size. Distinguish the
pager's own help/search rows from the main toolbar reservation.

Keeping a separately reserved toolbar inside the alternate buffer is a possible later extension. It
is not required to implement the main-screen mechanism and must not obscure the initial
Windows/buffer validation.

### 9.2 External pagers, shells, and terminal UIs

Use the public exclusive-terminal suspension around external pagers, interactive shell commands,
inherited-terminal pipelines, and application-specific full-screen UIs. Drain controlled writes,
restore normal input ownership and full-screen margins, and remove the toolbar using bounded
explicit cleanup before handing over. On return, reacquire from the terminal's current state and
size, not a saved virtual size.

External programs see the real terminal geometry. Do not modify global `LINES`, environment
variables, or terminal window size to simulate the reserved area. Redirected/noninteractive
subprocess output captured by cmd2 can remain ordinary managed output; subprocesses with direct
terminal access cannot be assumed margin-safe.

#### Inspected built-in terminal paths (review question 5)

This focused source audit used commit `4740af4a`, not an assumption that arbitrary Python output is
safe.

| Path                  | Current source behavior                                                                                                                                                                                   | Reserved-mode obligation                                                                                                                                   |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `py` / `run_pyscript` | Both call `_run_python()` (`cmd2.py:5112`), decorated with `suspend_toolbar`. Embedded Python can execute arbitrary code despite the custom `print` wrapper.                                              | Preserve **physical** release for the entire Python session/script, including exceptions and nested bridge calls.                                          |
| `ipy`                 | `do_ipy()` is similarly decorated (`cmd2.py:5324`).                                                                                                                                                       | Preserve physical release until IPython exits.                                                                                                             |
| `PyBridge.__call__`   | Uses `StdSim` to capture command stdout/stderr; echo forwards to each existing inner stream. Calls `onecmd_plus_hooks`, not the interactive toolbar context. It does not itself acquire a terminal lease. | In embedded Python, inherit the enclosing release; standalone echo must retain the managed inner writer. Test both, including nested shell/pager commands. |
| Shell/editor          | `do_shell()` is decorated; `run_editor()` invokes it.                                                                                                                                                     | Keep full terminal handoff around external access.                                                                                                         |
| Terminal pipelines    | `_redirect_output()` takes suspension when stdout or stderr is inherited; the saved suspension lasts through `_restore_output()`. Captured output uses `ProcReader`.                                      | Preserve lease duration, distinguish captured output, and drain before reactivation.                                                                       |
| Transcript machinery  | No transcript references or transcript module were found in the inspected `cmd2`, tests, docs, or project configuration.                                                                                  | Do not invent a current path or claim it has passed. Re-audit if code is reintroduced or supplied from another branch.                                     |

The read-only audit found no missing release boundary in the named embedded-Python paths. It does
not establish safety for user commands, extensions, raw writes in command output, or saved original
streams. Port each existing suspension decorator by its actual purpose: `_run_python` and shells
keep physical release; finalization uses internal pause; managed nested prompts use ownership
transfer. Blanket replacement of all decorators with pause would introduce a real gap.

### 9.3 Suspend/resume and cleanup

Route Ctrl-Z/job-control handoff through physical release before process suspension. On
continuation, refresh physical geometry, reinstall margins, restore the toolbar, and let the
established input backend restore modes. Retain prompt-toolkit's normal platform support checks.

On normal exit, EOF, Ctrl-C-related unwinding, startup/render failure, or exceptions: stop accepting
paint work; settle/stop input and output workers; flush pending text; clear only toolbar-owned
cells; reset margins and affected terminal modes; leave the cursor at the appropriate command-output
position; restore original session/output/filter/stream objects. Flush the cleanup output even if
another restoration operation fails. Cleanup must be idempotent and must not mask the original
exception.

Acquire the display inside a `try/finally` boundary that encompasses all code using it, including
startup commands. Release before postloop code receives ordinary terminal ownership. Do not broaden
this task into rewriting unrelated preloop/postloop exception semantics.

## 10. Resize and live height changes

Resize notifications request work; signal handlers must not emit escape sequences, execute
callbacks, or take the terminal lock. Integrate with the current prompt-toolkit resize path and
Windows size polling/native notifications. Use one coalescing coordinator; do not install competing
handlers that overwrite prompt-toolkit's behavior.

At the next safe boundary, freeze paints, drain/quiesce the renderer, settle pending cursor reports,
and obtain a fresh physical snapshot. Preserve visible text that will move into the new band, clear
remnants of the old toolbar without adding them to history, reestablish margins, publish virtual
size, redraw toolbar, and reset prompt cursor accounting. Check the size again before resuming;
retry a stale generation without publishing mismatched dimensions.

**Revision 5: the size before each write.** A terminal sets its scroll region back to the whole
screen when it is resized, and on Windows no signal says so. The writer of command output therefore
looks at the size of the terminal within the transaction of each write, and does the above for a new
size before it writes. Output which the terminal had taken before it was resized, and had not yet
shown, is beyond reach.

**Revision 6: a window which is being dragged.** iTerm2 changes its screen, and drops the scroll
region, at each step of a drag, but tells of the new size only about every 0.2 seconds. The size
before a write can therefore be out of date. For half a second after a resize is noticed, each write
clears the toolbar away first, has the whole screen, and has the region and the toolbar put back
after it, all in one transaction. Outside that half second nothing is different. It is not done
where the command has saved the cursor, whose place it would take, or is in the middle of an escape
sequence which it writes in pieces. The toolbar is not painted in those two cases either.

**Revision 6: limits which remain.** They come from what the terminal has been sent and has not
drawn yet when it is resized. The user documentation has them, under "Resizing the Terminal":

- A resize during very fast output, some 200 lines a second, can mix a few lines with the text of
  the old toolbar. Seen in VTE.
- A corner dragged so fast that the window gets much shorter in one step can leave a copy of the
  toolbar in the output, and lose a line or two of it. Seen in iTerm2 only. The maintainer accepted
  this one on 2026-12-26 rather than add code for it.
- A very fast drag can erase the last lines above the prompt. Rare, and seen in iTerm2 only.
- A display of several progress bars can leave copies of its bars when the window gets much shorter.
- On Windows, a window made shorter and put back almost at once at an idle prompt can be without its
  toolbar until the next prompt.

Width-only changes require a new generation and reclipping, but do not change configured `R`. Handle
resize while commands are silent, while writes are queued, during a nested prompt, inside the pager,
and while externally suspended. While suspended, record invalidation and wait to reacquire; do not
send terminal commands into another UI.

A callback gaining or losing logical lines repaints inside the fixed reservation; it never changes
`R`. If runtime configuration changes are exposed, changing the configured count must use this same
coordinated transition, and changing to zero must release rows and disable all toolbar rendering.
Constructor configuration is the required Stage 7 API; a live setter is not required. Any transient
during a declared resize/height transition is reported separately, while settled geometry, history
integrity, and recovery are mandatory. Excluding such transitions from the steady-state flicker gate
must not exclude them from correctness tests.

## 11. Windows and backend qualification

Windows is the first implementation gate because it could change the backend design.

R6: the installed `Windows10_Output` is declared as a plain class, with no `Output` base in its
inheritance list. `Output.register(Windows10_Output)` makes it a **virtual** subclass: it can
satisfy `isinstance(..., Output)` without implementing the abstract interface through inheritance.
Its `__getattr__` sends a whitelist (`get_size`, `get_rows_below_cursor_position`,
`scroll_buffer_to_prompt`, `get_win32_screen_buffer_info`) to `win32_output`, and other delegated
operations, including `erase_down`, to `vt100_output`. The concrete-subclass rule in §5.1 is for our
new adapter and does not disqualify this existing backend.

The inner `Vt100_Output` is constructed with `lambda: Size(0, 0)`. **Never obtain physical geometry
from `Windows10_Output.vt100_output.get_size()`: it is a stub that returns zeros.** Wrap the outer
object; use its native-backed geometry/readback methods and its `flush()`, which temporarily enables
VT processing and restores console mode. Legacy `Win32Output.erase_down()` directly fills
console-buffer cells and does not use the VT sequence replacement. The adapter must handle both
native available-height entry points used by the inspected renderer (`height_is_known` and
`request_absolute_cursor_position`), not only its total-size query.

Microsoft documents DECSTBM and margin-bound IL/DL behavior when VT processing is enabled, as well
as separate margin state for the main and alternate buffers. This is documentation evidence, not a
successful cmd2 run on conhost. See
[Console virtual terminal sequences](https://learn.microsoft.com/en-us/windows/console/console-virtual-terminal-sequences).

| Backend family                                             | Proposed handling                                                                      | Required evidence                                                                                          |
| ---------------------------------------------------------- | -------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- |
| POSIX `Vt100_Output` on approved terminals                 | Reserved VT adapter                                                                    | Region, bounded clears, wrapping, cursor state, real scrollback, resize and buffer handoff                 |
| `Windows10_Output` / Windows Terminal / VT-capable conhost | Preserve outer output object and its flush; adapt native geometry as well as VT erases | Real-machine probes with viewport distinct from backing buffer, console mode restoration, pager and resize |
| mintty / MSYS configurations                               | Classify actual selected input/output backend; do not infer from shell name            | Reproduce original pager scenario; inspect real scrollback and process launch configuration                |
| Legacy `Win32Output` without usable VT scrolling           | Compatibility mode initially                                                           | Verify unchanged behavior; do not inject raw DECSTBM into this backend                                     |
| ConEmu or custom Output                                    | Qualify explicitly or compatibility mode                                               | No broad `hasattr(write_raw)` or `TERM`-only support decision                                              |
| Dummy/plain-text/non-TTY                                   | Existing non-toolbar path                                                              | No control sequences, worker, or changed redirected output                                                 |

**Revision 6: what they turned out to do.**

| Backend family                               | Outcome                                                                                                        |
| -------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| POSIX `Vt100_Output`                         | Reserved. The exception is a `TERM` of `dumb` or `unknown`, which has compatibility rendering.                 |
| `Windows10_Output`, in every terminal        | Reserved: Windows Terminal, the console host and mintty. It is one backend, and cmd2 does not tell them apart. |
| Legacy `Win32Output`, ConEmu, custom outputs | Compatibility rendering. None of them was qualified.                                                           |
| Dummy, plain text, not a terminal            | No toolbar and no control sequences, as before.                                                                |

- **The console host** keeps the rows which its window shows apart from those which escape sequences
  address, and a resize which rewraps its buffer can part the two. cmd2 sets the cursor's position
  with the console's own call, to where it already is, and the window follows. This is D4 in the
  implementation plan.
- **mintty** shows a program through the pseudo console of Windows, which does not pass the scroll
  region on. It scrolls the whole window for each line of output and sends the window's last row
  again. It skips the spaces which that row ends in, even in reverse video, so the bar ended after
  its text. The no-break space of §7.1 is what it does not skip. It still sends the toolbar again
  for each line, so the toolbar can flicker there while a command prints, and cmd2 cannot prevent
  that.

For a native implementation, bounded erase is only half the problem: ordinary scrolling must also
avoid the toolbar while maintaining native history. A native rectangular clear alone does not
satisfy D1. The maintainer approved compatibility fallback for this release on 2026-09-07. A future
flicker-free legacy Windows guarantee requires separately designed and tested native scroll
ownership.

Capability selection uses backend identity, negotiated/known VT support, and a recorded
qualification policy. Do not run destructive terminal probes automatically in a user's session.
Provide diagnostic backend/mode/reason information through an explicit diagnostic path, without
repeatedly printing warnings during normal commands.

### 11.1 Windows validation ownership and gates

The maintainer confirmed on 2026-09-07: GitHub CI runs automated Windows tests; after CI passes, a
coworker with access to a Windows machine performs manual validation. The maintainer coordinates
that handoff. This resolves who supplies validation capacity; the coworker's identity/contact,
Windows version/build, terminal versions, and original mintty/Python launch configuration must be
recorded with the test results. No credentials or remote-machine access are required to complete
this specification.

CI must record which backend and console environment its Windows jobs actually exercise. Passing
tests using `DummyOutput`, mocks, or noninteractive runners proves those contracts only; it does not
qualify a terminal for DECSTBM, real scrollback, or visible flicker. Add native Windows backend
tests where the runner supports them, and mark unavailable interactive cases explicitly instead of
silently treating them as passed.

Stage 1 uses CI for primitive/backend contract tests and then the coworker's manual primitive probes
on the required real terminal configurations. Stage 8 repeats CI and manual validation on the
complete integrated implementation. Initial machine access does not require that Stage 8 pass before
code exists. **Legacy Win32 scope is resolved by the maintainer’s 2026-09-07 fallback approval.
Stage 1 primitive qualification has since closed; see the implementation plan and its Stage 1
closure record.** That historical qualification does not close the final integrated Stage 8 gate.

## 12. Compatibility and rollout

The implemented API is `bottom_toolbar_mode: ToolbarMode = ToolbarMode.OFF`, exported from `cmd2`,
with OFF, LEGACY, RESERVED and AUTO values; matching lowercase strings are normalized. It replaces
the older separate enablement flag. Preserve `get_bottom_toolbar()`, refresh configuration, styles,
dynamic callback content and `suspend_bottom_toolbar()`. Support replaced main sessions by binding
and validating at ownership acquisition.

AUTO uses reserved rendering only for qualified backend/dependency combinations and otherwise uses
legacy. RESERVED reports unmet backend/dependency prerequisites as an initialization error. LEGACY
explicitly selects compatibility behavior. Temporarily insufficient geometry uses safe
release/fallback and later reacquisition, not a permanent qualification failure. Default OFF remains
unchanged; default promotion requires a separate maintainer decision after Stage 8. This supersedes
the original proposed legacy default.

**Revision 6: what `AUTO` requires.** All of these, or it renders as `LEGACY`: a qualified
prompt-toolkit (§12.1); an output of the first two rows of the table of outcomes in §11; input and
output which are a terminal; a terminal which can be asked for its cursor; a configured toolbar,
with prompt-toolkit's own in the session's layout; and no other cmd2 application in the process
which has rows reserved and whose command started this one. `RESERVED` raises a `ValueError` which
names the one that is not met. All four modes were kept.

Stage 7 adds the count contract in §12.2. Keep explicit mode selection as the baseline until an
evidence-based decision establishes whether AUTO alone provides sufficient diagnostics and rollback.
The request to investigate simplification does not authorize silently deleting compatibility
controls. Do not use the legacy fallback to describe a universal flicker fix. Release notes must
state which backend/dependency combinations use reserved mode. No public opt-in release qualifies a
backend merely from the old prototype's PASS; the applicable integration acceptance gate must pass
first.

### 12.1 Exact dependency qualification policy

The initial reserved bridge targets **prompt-toolkit 3.0.53 only**: minimum and maximum initially
qualified versions are both 3.0.53. No later version has been contract-tested by this design
exercise. Keep the package's general `>=3.0.53` requirement; do not impose an exact global pin on
users of legacy rendering merely to scope a new optional bridge.

Maintain an explicit set of qualified versions in the bridge. Before binding any private
integration, `auto` on an unqualified version selects legacy; `reserved` raises an actionable
compatibility error; `legacy` uses no reserved bridge. A version match is necessary but backend
qualification is also required. Tests, not source-line numbers or a broad `3.x` check, establish
compatibility.

Required CI lanes: (1) exactly 3.0.53, (2) each additional version currently in the qualified set,
and (3) a dependency-upgrade candidate lane resolved to an exact version and recorded in its
artifacts. Initially lanes 1 and 2 collapse to one version; do not duplicate it or invent a later
maximum. A candidate only joins the set after renderer/layout, output delegation, CPR,
preparation/commit, clear, and lifecycle contract tests pass, the continuity/history gate passes,
and backend-sensitive changes receive the required Windows/manual qualification. Failed candidate
qualification leaves the current supported set intact; it cannot silently expand reserved-mode
support.

**Revision 6.** The set is still exactly `{3.0.53}`, and the newest release is still 3.0.53. The
main CI jobs install the newest qualified version. The `prompt-toolkit-lanes` job tests any other
qualified version, and the newest release as a candidate if it is not in the set.

No new runtime dependency is proposed. Existing prompt-toolkit supplies formatting and terminal
interfaces. The existing `pyte` harness remains development-only; use `uv run --with 'pyte==0.8.2'`
for it where appropriate.

### 12.2 Configured reservation and pre-qualification design work

Required Stage 7 constructor setting: `bottom_toolbar_reserved_lines`, integer 0–3. Reject booleans,
non-integers and out-of-range values. Baseline default is 1 alongside mode OFF; either mode OFF or
count 0 disables the toolbar. Zero binds no reservation, paints no native fallback toolbar and must
not enable the pager through toolbar configuration. Positive counts preserve explicit mode
selection: reserved geometry uses exactly the requested count when eligible; legacy/fallback
rendering retains its own existing layout semantics. The fixed-line guarantee applies to active
reserved rendering. Content rules and eligibility are specified in §§5.3 and 7.1.

Before coding this setting, review whether to consolidate mode selection into an AUTO-based
count-only API. Retaining modes is the baseline. Any consolidation must explicitly resolve
migration, unsupported backends, forced-mode diagnostics, rollback and default behavior; it must not
bypass qualification or promote defaults.

Stage 5 investigates whether the embedded pager still justifies its maintenance cost. Compare
existing and alternative behavior on large input, search/navigation, Unicode, toolbar visibility,
screen/history restoration, resize, job control and Windows availability, including original mintty
evidence. Keep current §9.1 behavior until the maintainer reviews a keep/simplify/replace/remove
recommendation. Complete accepted follow-up separately; no pager removal is assumed here.

Stage 6 investigates and implements a reviewed internal toolbar package, aligned module/test naming
and evidence-backed simplifications. Use `cmd2/toolbar/` as the candidate namespace; keep generic
utilities outside it where appropriate. Preserve public exports, dependency boundaries and
private-contract tests. Separate mechanical moves from behavioral refactors; retain dedicated
integration suites for cross-module behavior. Paths in earlier sections describe historical
responsibilities, not an obligation to retain the original flat module layout. Update active harness
imports and evidence mappings without rewriting historical captures.

**Revision 6: how these were decided.** The modes stayed beside the count, and `ToolbarMode` was not
changed. The embedded pager was kept and repaired: it uses the alternate screen in reserved
rendering as in legacy rendering. The toolbar's internal code moved to `cmd2/toolbar/`, as §5.1
says. The setting is `bottom_toolbar_reserved_lines`, with the contract above.

## 13. Verification and acceptance

Stage 7 repeats the following geometry, painter and lifecycle gates at R=1, 2 and 3; R=0 is a
disabled control. Include invalid settings, empty/extra logical lines, independent width clipping,
visible ellipses, wide/combining characters, fixed geometry across content changes, fallback and
reacquisition. Stage 8 qualifies the final organized/refactored multiline implementation; earlier
one-row results remain historical evidence only.

### 13.1 Sequence and geometry tests

Test the 0–3 public count contract, physical/virtual size separation, every positive reservation
count, H=R+1/R+2/R+3 boundary geometries, width changes, and true-size changes between construction
and activation. Mutations that size from the virtual output or subtract reservation twice must fail.
Test the two-usable-row minimum, exact cursor restoration after margins change, and
nested/idempotent restoration of adapter state without mutating the wrapped output's methods.

Specify these named regressions (future test names, not tests run in this revision):

| Test                                                      | Required failure detection / result                                                                                                                                                                                                                                                   |
| --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test_one_usable_row_releases_reservation`                | At startup and on shrink, `U=1` never installs/retains `1;1r`; full size, ordinary erases, and released state agree. Recover at `U=2`. Record the real-tmux R3 probe separately; a sequence mock alone cannot prove terminal semantics.                                               |
| `test_cpr_in_reserved_band_is_rejected`                   | For `H=24,R=1,r=24` prove the upstream formula gives zero; for `R=2,r=24` prove it gives a negative value. The bridge rejects both before updating height, settles pending bookkeeping, and recovers or falls back explicitly. A pinned marker alone must not make this test pass.    |
| `test_cpr_request_cannot_interleave_with_paint`           | Request emission occurs after cursor restore. A delayed valid response arriving during a paint remains associated with its original request; a stale-generation reply cannot satisfy a newer request. Removing serialization or queue correlation must fail the designated assertion. |
| `test_cpr_uses_row_one_coordinate_contract`               | Valid row `r` yields exactly `U-r+1`; a top-offset mutation without translation fails.                                                                                                                                                                                                |
| `test_windows_outer_output_owns_geometry_and_flush`       | A test double with native positive geometry and inner `Size(0,0)` verifies only outer geometry/flush are used. Verify delegation and native available-height calls on real Windows in its CI lane.                                                                                    |
| `test_reserved_output_preserves_existing_backend_methods` | Prior method identities survive nested acquisition/release and exceptions; size refresh occurs on reactivation.                                                                                                                                                                       |

**Revision 6.** The tests of the CPR rows have these names. The other three rules are covered by
tests named otherwise:

| Rule above                                                | Tests                                                                                                                                                                |
| --------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test_one_usable_row_releases_reservation`                | `test_a_resize_below_the_floor_and_back_reacquires_the_reservation`, `test_a_terminal_too_short_to_reserve_still_runs`, `test_accepts_the_two_usable_row_floor`      |
| `test_windows_outer_output_owns_geometry_and_flush`       | `test_geometry_comes_from_the_outer_object_not_the_inner_stub`, `test_flush_goes_through_the_outer_object`; on Windows itself, `test_geometry_is_delegated_natively` |
| `test_reserved_output_preserves_existing_backend_methods` | `test_the_backend_is_the_same_object_with_the_same_methods_afterwards`                                                                                               |

For erase-down, verify cell contents and attributes above, inside, and below the target region,
including nonzero-column prefixes and cursor-outside-region behavior. Test every renderer erase
path, first render, final render, full reset, and Ctrl-L. Prove that margins alone and bounded erase
alone both fail the static-marker scenario.

### 13.2 Lifecycle and behavioral integration

Extend existing toolbar, pager, and cmd2 tests around meaningful outcomes: one input reader; exact
output/order across proxy shutdown; late writes not discarded; callbacks failing without command
loss; temporary session inheritance; secret masking; completion and continuation prompts; pager
search/quit with trailing typeahead; stdout/stderr redirection; nested public suspension;
finalization preserving modes and reservation; Ctrl-C and Ctrl-Z actual behavior; exceptions at each
transition; repeated loops and clean teardown.

Exercise CPython with and without the GIL, including the repository's free-threaded configuration.
Use barriers to force the painter between renderer operations and during proxy closure; assert
serialization and lack of deadlock. A timing sleep is not evidence that the race was exercised.

| Named test                                                 | Rule or failure it must detect                                                                                                                                                                                                                                                                             |
| ---------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `test_paint_transaction_rejects_blocking_wait`             | Parameterize UI future waits, event/condition/queue waits, join, sleep, and proxy drain/close. Attempt each inside a debug paint transaction. Require synchronous `TerminalTransactionViolation` before the primitive's sentinel is entered; disabling the guard must fail this assertion without hanging. |
| `test_terminal_lock_order_violation_is_detected`           | Attempt both acquisition directions between a higher-level routing/lifecycle lock and `L_terminal`. Reject the forbidden nesting before a real blocking acquire; verify normal release-then-acquire succeeds.                                                                                              |
| `test_render_callbacks_run_before_terminal_commit`         | Use toolbar, layout/filter, and style callbacks that assert no terminal transaction is active. Preparing the frame passes; wrapping upstream `Renderer.render()` in the terminal lock must fail.                                                                                                           |
| `test_stale_prepared_frame_never_becomes_diff_baseline`    | Insert command output or a resize between prepare and commit. The stale batch emits nothing, `_last_screen` is discarded, and §7.2.1 resynchronizes cursor/modes before retry. Inspect the next full frame, prompt geometry and exactly-once history; a baseline-only assertion is insufficient.           |
| `test_discarded_frame_resynchronizes_terminal_modes`       | Discard first render and a later mode/style/cursor-shape change. Retry must physically establish the desired state even when preparation advanced upstream flags. A baseline-only recovery mutation must fail.                                                                                             |
| `test_discarded_frame_recovers_current_prompt_origin`      | Intervening managed output scrolls; separately resize/change buffers. Recovery uses current origin/geometry, preserves committed output, and never uses the stale cursor or leaks into the band.                                                                                                           |
| `test_uncommitted_frame_metadata_is_not_dispatched`        | Mouse/input dispatch and after-render/completion notifications cannot consume provisional handlers, visible windows, or an uncommitted final frame.                                                                                                                                                        |
| `test_partial_commit_failure_does_not_replay_frame`        | Fail after selected replay operations and at final flush. No stale baseline publication, duplicated output, or blind retry; unknown-state cleanup occurs and failed cleanup prevents further reserved emission.                                                                                            |
| `test_repeated_invalidation_yields_to_managed_output`      | Deterministic repeated generation changes coalesce redraws, allow managed output to progress, and eventually render after contention ends without recursion or a busy retry loop.                                                                                                                          |
| `test_paint_preserves_transaction_order_with_blocked_sink` | Deliberately block a fake physical sink, then schedule command output and a paint. No second transaction interleaves, no higher-level lock is held by the blocked writer, and external test control can release the sink. This verifies ordering under real I/O backpressure, not a zero-blocking claim.   |

**Revision 6.** All but the first two exist under these names. Of the first,
`test_assert_no_terminal_transaction_names_the_operation` covers the guard, and there is no test for
each kind of wait. The second went with the check it was for (§7.3).

Barriers and watchdogs belong in the test driver outside the production transaction; injecting a
test barrier _inside_ production paint code would itself violate the rule. Capture which mutation
each detector kills. The broader race tests remain necessary even when all violation-detector tests
pass.

### 13.3 Corrected observer acceptance

Run the current harness controls and designated mutations before judging candidate captures. Use
immutable build identifiers, interpreter/dependency versions, geometry, input schedule, raw bytes,
parsed operations, CPR replies, completion signals, and copied harness/app sources in the result
record.

For stable nonempty toolbar content at 12, 24, and 40 rows, require all of:

1. Toolbar present at startup and after every completed command window.
2. Zero operations that remove the unchanged marker during ordinary command transitions, including
   the first scroll and repeated long output.
3. Clean idle reference, valid completion markers, and observer `gate_status()` equal to `ok`.
4. Full committed history complete, exactly once, in order, with wrapped content reconstructed and
   continuation-prompt behavior checked separately.
5. No toolbar leakage into live output/history after the wrapped input has scrolled out and at a
   second pre-exit snapshot; additionally inspect post-cleanup history.

Keep transition count, sustained absence, cause attribution, and settled visibility as separate
measures. A missing toolbar cannot pass by accumulating only one transition. Preserve the
forced-repaint positive control and both missing-half negative controls. Use baseline and candidate
recordings with the same actual backend and workload.

For dynamic content, retain a stable marker and inspect the changing cells independently. A
legitimate value replacement is not disappearance. Test growing/shrinking strings, style-only
changes, Unicode, and multiline frames. Require no clear-before-paint sequence and no intermediate
wholly blank band for a nonempty replacement.

The current observer conservatively measures terminal operations, not display timing.
Alternate-screen or other unsupported layout semantics make that capture inconclusive until modeled
or verified with a suitable real-terminal recorder; do not reclassify unsupported sequences to
obtain PASS.

### 13.4 Real-terminal matrix and human acceptance

Required before enabling the new default: bare iTerm2, tmux/byobu hosted in iTerm2, a Linux VT
terminal, Windows Terminal, the original mintty environment, and VT conhost if claimed as supported.
Include both short and tall viewports, multiline and wide-character toolbars, long output, nested
prompts, paging, resize, suspend/resume, and clean shell return.

**Revision 6: what was done.** The maintainer used `AUTO` by hand on 2026-12-26 in iTerm2,
Terminal.app, tmux, VS Code and Warp on macOS, in Windows Terminal, the console host and mintty on
Windows 11, and in GNOME Terminal and Ptyxis on Ubuntu. Flicker was reported in none but mintty,
where some was seen and Windows causes it (§11). byobu and xterm were driven by a program and not by
hand. Whether this mintty is set up as the one of the original report is not known. Versions, steps
and results are in
[the Stage 8 record](../plans/2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md).

For Windows the confirmed sequence is GitHub CI, then manual validation by the maintainer's coworker
(§11.1), first for primitive qualification and later for the complete integration. Record unresolved
machine/terminal/launch details before the applicable run. CI green and an assigned coworker are
prerequisites for that manual pass, not substitutes for it.

For tmux, inspect history in tmux copy mode; inspect the terminal's own scrollback on bare
terminals. A tmux PASS does not establish host-terminal partial-region history behavior. Record
terminal and multiplexer versions, OS, backend class, viewport/buffer geometry, cmd2 commit, and
prompt-toolkit version.

Repeat the real-terminal procedure with the actual reserved implementation rather than its baseline
driver configuration. Record history results and the user's flicker rating separately. Acceptance
requires no objectionable flicker during the ordinary-command scenarios that motivated the work;
mechanical PASS alone cannot overrule visible failure. Store all excluded handoff/resize events with
their labels and recovery results.

Repository requirements for the eventual implementation: run `make check` before creating or
modifying Python files; use `uv` for Python execution and package management. Before committing code
run `make check`, `make test`, and `make docs-test`. These commands were not needed to author this
external Markdown specification, and no code or documentation-build success is claimed here.

## 14. Implementation sequence and decision gates

**Revision 6: all of these are complete.** Stage 1 is cmd2 PR #1751, 2a is #1756, 2b is #1757, 3 is
#1758, 4 is #1761, 5 is #1815, 6 is #1849, 7 is #1912 and 8 is #1914, each merged into
`reserved_row_toolbar`. The table is as it was written before the work.

| Stage                               | Deliverable                                                                                                                                                     | Exit criterion                                                                                                                                                                                           |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0 — confirm decisions               | Review the C1–C7/Q1–Q5 mapping and R1–R6 response; confirm Windows legacy policy and representative environments                                                | Acknowledge fixed design choices. Maintainer approved legacy Win32 fallback for this release on 2026-09-07. Windows validation path is assigned; environment inventory is pending.                       |
| 1 — qualify primitives              | Windows/POSIX probes; physical geometry provider; cursor/erase contracts; initial-placement and resize experiments                                              | Required primitive CI passes, then coworker manual Windows probes pass; legacy policy settled. Unavailable evidence keeps the gate open.                                                                 |
| 2a — adapter and geometry           | Replace `ReservedBottomRows`; retain sequence helpers; add scoped output/geometry, bounded clears, acquire/release cleanup; migrate the active static prototype | Static marker survives all renderer clears, both missing-half negative controls fail, and geometry/CPR/Ctrl-L/restoration tests pass. No timer painter or concurrent renderer integration in this patch. |
| 2b — painter and serialization      | Formatted painter, output preparation/commit bridge, transaction guard, lock ordering, and concurrent cleanup                                                   | Dynamic-marker/history gate and all named violation/stale-frame/blocked-sink tests pass, including free-threaded execution. No uncommitted renderer baseline or interleaved output.                      |
| 3 — ordinary lifecycle              | Main prompt, command display, finalization, streams, callback updates                                                                                           | Corrected continuity/history harness passes without continuous-application changes                                                                                                                       |
| 4 — integrations                    | Nested prompts, pager/alternate buffers, external suspension, job control and resize at current one-row configuration                                           | Behavioral matrix passes, no duplicate reader or stale geometry                                                                                                                                          |
| 5 — pager spike                     | Investigate embedded-pager value and alternatives                                                                                                               | Reviewed disposition with evidence; accepted follow-up completed or explicitly deferred                                                                                                                  |
| 6 — organization and simplification | Internal toolbar package, aligned focused tests, evidence-backed cleanup                                                                                        | Public compatibility and integration/mutation gates preserved                                                                                                                                            |
| 7 — configurable reserved lines     | Integer 0–3 API, fixed-height newline layout and per-line clipping                                                                                              | All-count geometry, painter, lifecycle and terminal gates pass                                                                                                                                           |
| 8 — release qualification           | Final real-terminal evidence, compatibility mode and diagnostics, dependency contract tests                                                                     | Required user-visible and history results pass on each backend advertised as fixed                                                                                                                       |

Stage boundaries are reviewable patches; each must leave the compatibility path usable. Do not merge
a primitive-only change and call the architecture complete. Do not ship a one-row proof as a silent
multiline regression.

R2: Stage 2a is independently reviewable after Stage 1 and uses the existing static-marker
methodology. Historical prototype evidence justifies its scope; it does not pre-approve new adapter
code. Stage 2b carries the unproven concurrency/renderer-bridge work and has its own acceptance
decision. The reviewer may review both documents now; neither document claims that implementation
gates have already passed.

## 15. Answers to the handoff's five questions

| Question                              | Proposed answer                                                                                                                                                                                                                      | Remaining decision or experiment                                                                                  |
| ------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------- |
| Q1 — Windows                          | Qualify VT-capable Windows using the outer backend's flush and native geometry; retain legacy compatibility where the full mechanism is unproven (§11).                                                                              | Legacy fallback approved for this release on 2026-09-07; run Windows tests before integration commitment.         |
| Q2 — content ownership                | Keep the existing application API/content source; `ToolbarPainter` owns formatted-cell layout, styling, newline layout, clipping, and padding (§5.2, §7).                                                                            | Resolve unusual formatted fragments and any interactive toolbar behavior through compatibility tests.             |
| Q3 — repaint cadence                  | Use both existing refresh cadence and invalidation on the current UI owner; serialize paint with output, and emit nothing for unchanged cells, except for the renewal as each prompt begins (§7).                                    | Prove ordering under output contention and free-threaded execution.                                               |
| Q4 — removed prompt-toolkit machinery | Add an alternative backend behind the existing API. Suppress native toolbar rendering only in reserved mode; retain baseline application lifecycle and input behavior. Split internal pause from public physical release (§5.2, §8). | Local bridge details must pass dependency-version contracts. No wholesale deletion of suspension or finalization. |
| Q5 — multiple rows                    | Implement configured 0–3 lines in Stage 7; explicit newlines advance rows, excess width is clipped (§5.3, §7.1, §12.2).                                                                                                              | Validate each fixed count, tiny-terminal fallback/recovery and content-preserving relocation.                     |

## 16. Remaining decisions and recorded resolutions

| Item                                                                            | Status / owner                                                                                                   | Consequence                                                                                         |
| ------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| Legacy Win32 fallback versus a universal Windows guarantee                      | **Resolved by the maintainer on 2026-09-07:** compatibility fallback accepted for this release.                  | Legacy/non-VT Win32 can flicker. Native flicker-free support there would be separately scoped work. |
| Windows validation execution                                                    | **Done.** GitHub CI, then tests by hand, first by a coworker of the maintainer and at the end by the maintainer. | None.                                                                                               |
| Windows environment inventory                                                   | **Recorded** with the results of each stage.                                                                     | The original mintty launch configuration was not compared with the one tested.                      |
| Helper fate, stage split, two-row floor, lock rule, CPR hazard, Windows wrapper | **Done.** R1–R6 are implemented (§§5–7, 11, 13–14).                                                              | The lock rule is only partly checked by code (§7.3).                                                |
| Dependency contract versions                                                    | **Decided in §12.1:** exactly `{3.0.53}`.                                                                        | Each new prompt-toolkit release needs its own qualification before `AUTO` reserves rows with it.    |
| Initial release default                                                         | **`ToolbarMode.OFF`.** To promote `AUTO` is open, and the maintainer's decision.                                 | Existing applications do not get reserved rendering by upgrading.                                   |
| Formatted/multiline edge behavior                                               | **Resolved** (§7.1): zero-width escapes and mouse handlers are dropped, and lines are clipped.                   | A toolbar with mouse handlers shows its text, and clicking it does nothing.                         |
| Discarded-frame recovery                                                        | **Done** in Stage 2b: full repaint with explicit cursor and mode resynchronization (§7.2.1).                     | None.                                                                                               |
| Backend and commit primitives                                                   | **Done**, and tested in Stages 1, 2a, 2b, 4 and 8.                                                               | What cannot be prevented is under the limits in §10.                                                |

The architecture review, the product policy, the qualification of the primitives and that of the
release were separate decisions, and each has been made. What is left is the review and the merge of
PR #1911.

[The implementation plan](../plans/2026-09-07-reserved-row-implementation-plan.md) has the stages in
detail, what each found, and the current state.
