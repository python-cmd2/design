# Reserved-row toolbar implementation plan

Date: 2026-09-07. Updated: 2026-12-26.

**Status: all the stages are complete.** The feature is on `reserved_row_toolbar`, which is in
[cmd2 PR #1911](https://github.com/python-cmd2/cmd2/pull/1911) into `main`, in review. No release
has it yet. "Current state" below says what is left.

The sections of the stages are as they were written before the work, with dated updates. What each
stage did and found is in its record, in the [stage notes](2026-09-07-reserved-row-stage-notes/).

Authority: the [design specification](../specs/2026-09-06-reserved-row-toolbar-design-spec.md),
whose revision 6 describes the finished feature.
[Review 2](2026-09-07-reserved-row-spec-review-2.md) and the
[review response](2026-09-07-reserved-row-spec-review-response.md) are what the plan began from.
Reviews and captures from before 2026-09-12 have the original numbering, in which Stage 5 is the
qualification which is Stage 8 here.

Original planning baseline inspected: `~/src/python/cmd2`, commit
`4740af4a86f1866de4fea1d36d9142870a282b24`; working tree clean when this plan was prepared.
Installed prompt-toolkit source inspected at 3.0.53. Historical harness passes are evidence for the
approach, not qualification of future code.

## Product decisions and remaining inputs

- The maintainer approved legacy/non-VT Win32 fallback for this release. Preserve current rendering
  there; possible flicker remains. Native flicker-free legacy support is separately scoped future
  work.
- Current API: `bottom_toolbar_mode: ToolbarMode = ToolbarMode.OFF`, with `ToolbarMode` exported
  from `cmd2`. This replaces the separate `enable_bottom_toolbar` flag. `OFF` disables the toolbar;
  `LEGACY`, `RESERVED`, and `AUTO` enable it at the main prompt and during commands. Lowercase
  string values (`"off"`, `"legacy"`, `"reserved"`, `"auto"`) are also accepted and normalized to
  enum members.
- `AUTO` selects reserved rendering only for qualified backend/dependency combinations and otherwise
  falls back to legacy. Forced `RESERVED` raises `ValueError` for unmet prerequisites. `LEGACY`
  explicitly selects the previous rendering behavior. Mode selection occurs at command-loop entry
  against the current main session, before bridge binding; constructor validation rejects unknown
  modes.
- `get_bottom_toolbar()` supplies content; dynamic `main_session.bottom_toolbar` assignments remain
  supported. Reserved rendering is experimental, and the user documentation says so. An enabled
  toolbar also selects the built-in pager by default. Stage 5 kept that pager and repaired it.
- `bottom_toolbar_reserved_lines`, 0 to 3 with a default of 1, says how many rows are reserved.
- Exactly prompt-toolkit 3.0.53 is qualified. Retain the general `>=3.0.53` package requirement. Do
  not impose a global exact pin or silently qualify later versions.
- Windows validation sequence: GitHub CI, then the maintainer's coworker performs real-machine
  probes. This was done for the primitives in Stage 1 and again in Stages 4 and 5. In Stage 8 the
  maintainer did it.
- Before manual qualification, record Windows build, terminal versions, Python
  distribution/executable, actual selected input/output classes, launch command, and the original
  mintty pager reproduction. The maintainer coordinates the tester; the implementer supplies capture
  commands and the result template.
- Modern Windows Terminal and the original mintty configuration remain required targets. Fallback
  approval does not exempt these configurations from the specified qualification. VT conhost was not
  to be supported at first. It is since D4 was fixed.

Changing the default from `ToolbarMode.OFF` to `ToolbarMode.AUTO` is still a separate explicit
decision of the maintainer.

The maintainer has added three stages before release qualification: a pager investigation, code/test
organization and simplification, and configurable zero-to-three reserved lines. The first two are
investigations followed by reviewed, justified changes; neither presumes pager removal or a
wholesale rewrite. Stage 7 is required implementation work, not an optional investigation. Its
fixed-height content contract is specified in design §§5.3, 7.1 and 12.2. Existing one-row behavior
is the compatibility baseline.

## Patch sequence and gates

| Stage | Reviewable deliverable                                              | Exit evidence                                                                                                                      |
| ----- | ------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| 0     | Scope recorded, recovery revision, this plan, environment inventory | Scope resolved; inventory available before manual probes; focused recovery review before Stage 2b                                  |
| 1     | Reproducible primitive probes and backend qualification record      | Required CI and real-terminal primitive results pass; unknown or missing evidence stays open                                       |
| 2a    | Adapter and geometry replacement, static harness migration          | Static-marker gate and adapter/geometry/erase/CPR regressions pass                                                                 |
| 2b    | Painter, serializer, prepare/commit bridge and recovery             | Dynamic-marker/history gate, deterministic races, state recovery and free-threaded tests pass                                      |
| 3     | Ordinary prompt/command lifecycle integration                       | Continuous reservation across ordinary commands; input and exactly-once output preserved                                           |
| 4     | Nested prompts, pagers, external handoffs, resize and signals       | Integration matrix and cleanup failures pass                                                                                       |
| 5     | Embedded-pager spike and disposition                                | Evidence-based keep/simplify/replace/remove decision, maintainer review, and accepted follow-up completed or explicitly deferred   |
| 6     | Toolbar package organization, aligned tests, and simplification     | Reviewed module/test mapping; justified refactors preserve behavior, dependency contracts and regression evidence                  |
| 7     | Configurable 0–3 reserved toolbar lines                             | Public setting, fixed-height newline/clipping semantics, all-height lifecycle and geometry gates pass                              |
| 8     | Backend/dependency qualification and opt-in release readiness       | Required integrated real-terminal results for the final code; documented support and rollback; separate default-promotion decision |

All of them are complete. Each was merged into `reserved_row_toolbar`:

| Stage | Pull request | Merged     | Commit     |
| ----- | ------------ | ---------- | ---------- |
| 1     | #1751        | 2026-09-09 | `cf2c2e6b` |
| 2a    | #1756        | 2026-09-09 | `d67e9c00` |
| 2b    | #1757        | 2026-09-10 | `cf008d14` |
| 3     | #1758        | 2026-09-12 | `f32770b0` |
| 4     | #1761        | 2026-11-14 | `54c3366f` |
| 5     | #1815        | 2026-12-01 | `129b3413` |
| 6     | #1849        | 2026-12-01 | `ebdc2afa` |
| 7     | #1912        | 2026-12-23 | `45a740ea` |
| 8     | #1914        | 2026-12-24 | `d99a4939` |

The sequence and gates below record the original staged requirements. Stage 1 qualified primitives
before Stage 2a production work; Stage 2b added the recovery and concurrency gates beyond Stage 2a
geometry and adapter coverage. Each patch leaves legacy behavior usable, and intermediate patches do
not expose an incomplete reserved mode as a supported public feature.

## Stage 1 — qualify primitives

**Files and artifacts:** existing `cmd2/scroll_region.py` and `tests/test_scroll_region.py` as
reference; qualification probes alongside the external `toolbar-flicker-harness/`;
`.github/workflows/tests.yml` for automated Windows/backend evidence if needed. Keep test results
and this plan outside git unless the maintainer approves committing Markdown. No product adapter or
replacement helper in this stage.

1. Record the current commit, dirty diff if any, interpreter and dependency version, OS,
   terminal/multiplexer versions, physical viewport and backing-buffer geometry, backend classes,
   and exact launch command per run. Prepare a Windows result template including original mintty
   reproduction steps and expected pager behavior.
2. Probe row-1-anchored margins, two-usable-row eligibility, first placement, ordinary long-output
   scrolling and history, cursor preservation, shrink/grow and margin reset. Keep the row-2 and
   one-usable-row controls as recorded failures, not accepted configurations.
3. Choose and prove the bounded erase contract. At column zero, test DL within margins. For a
   nonzero column, prove a suffix-preserving backend routine or prove that all supported callers
   normalize safely before it; never advertise a whole-line deletion as a general ED replacement.
   Cover `erase_down`, `erase_screen`/Ctrl-L, attributes, cursor outside the region, and cells
   above/below the target.
4. On Windows, exercise the actual outer `Windows10_Output` geometry, available-height entry points
   and flush/console-mode restoration. Its inner VT output has a zero-size geometry stub. Legacy
   `Win32Output` remains on compatibility rendering; do not inject DECSTBM into it. Backend
   classification must not rely on shell name, `TERM`, or `isinstance(Output)` alone.
5. Verify CPR requests are emitted while the cursor is in the usable region, including a request
   scheduled during a paint. Record physical replies and test zero/negative available-height cases.
   Preserve pending-request correlation: a local generation number is not a wire token.
6. Run automated probes in the relevant OS/backend CI environments, explicitly identify unavailable
   interactive tests, then hand the same primitive procedure to the Windows tester. Perform required
   POSIX real-terminal probes as well; a tmux result does not qualify bare host-terminal scrollback.

**Gate:** a result table names each required environment, primitive result, artifact, and unresolved
item. CI mocks alone cannot close it. If a required modern backend fails, narrow/fix its mechanism
and rerun affected probes; do not use legacy scope approval to silently remove a release target.
Stage 1 does not require the future integrated implementation to exist.

## Stage 2a — adapter and geometry

**Proposed files:** retain pure sequence helpers in `cmd2/scroll_region.py`; add internal
`cmd2/terminal_display.py` for physical backend, geometry and reservation ownership, and
`cmd2/reserved_output.py` for the concrete adapter. Extend `tests/test_scroll_region.py`; add
`tests/test_reserved_output.py` and `tests/test_terminal_display.py`. Names may be adjusted to
repository conventions without changing responsibilities.

1. Implement immutable `Geometry` with physical height, width, reservation, usable height, buffer
   identity and generation. Read physical size from the original backend at
   activation/reconfiguration; install margins before exposing the matching virtual view. Release
   for `U < 2` and reacquire when eligible.
2. Implement every abstract `Output` method explicitly through supported delegation or the qualified
   bounded operation. Preserve outer Windows flush and native geometry. Do not mutate wrapped
   methods or obtain physical size from the adapter.
3. Implement acquisition, nested leases, idempotent release, exception cleanup and original binding
   restoration. Cover startup placement, initial scroll/history, changed size since construction,
   cursor restoration and failed acquisition.
4. Delete `ReservedBottomRows` in this same patch, as required by R1. Preserve pure sequence helpers
   and meaningful tests; correct the module's unconditional ED-equivalence/safety claims. The
   defects in method restoration, frozen construction geometry and backend assumptions are addressed
   by replacement, together with the missing `erase_screen` bound.
5. Preserve copies of the old helper and prototype in immutable historical harness records before
   updating active `pinned.py`/related harness imports to the adapter. Keep the static marker; do
   not introduce the live timer prototype as production serialization.
6. Exercise first, full, final and Ctrl-L renders against the static reservation. Implement the
   adapter-side available-height contract; leave application-level CPR ownership integration for the
   bridge while keeping the named geometry/CPR regressions executable through its test harness.

**Gate:** design §13.1 regressions pass, including existing method identity, fresh size, two-row
floor, Windows outer geometry, row-one CPR arithmetic and malformed band reply handling. At 12/24/40
rows the static marker survives all bounded clears and scrolling, with complete history. Removing
either margins or bounded erase must fail. Changing size ordering or subtracting twice must fail the
designated tests. Review this patch independently before Stage 2b.

## Stage 2b — serialization, painter and renderer recovery

**Proposed files:** extend `cmd2/terminal_display.py`; add internal `cmd2/toolbar_painter.py` and
`cmd2/prompt_toolkit_bridge.py`; add matching focused tests. Reuse prompt-toolkit formatting
support. No new runtime dependency.

1. Implement the terminal transaction lock, generation validation and debug lock/wait guards from
   design §7.3. Route physical output to the original sink. Keep proxy drains, joins, UI waits,
   callback evaluation and routing/lifecycle locks outside the transaction. Native calls and sink
   write/flush remain serialized leaf I/O.
2. Implement an operation recorder that captures semantic output calls and flush boundaries without
   touching the real backend or its caches. Preflight immutable geometry and native facts in short
   serialized calls. Resolve styles and callbacks off-lock. Restrict one preparation to the active
   UI owner; prohibit recursive render/input consumption of provisional state.
3. Add committed-state accounting separate from upstream renderer caches:
   geometry/output/owner/content generations, buffer, prompt anchor/cursor relationship and required
   terminal-state facts. All managed mutations either update these facts or explicitly invalidate
   them. Revalidate before replay; commit only after all operations and final flush succeed.
4. Implement design §7.2.1 recovery before adding ordinary lifecycle integration. Discard a stale
   batch and `_last_screen`; do not restore a snapshot of fifteen upstream fields. Establish the
   current prompt origin and current owner's mode policy, synchronize backend caches and the narrow
   renderer initialization contract, invalidate provisional metadata, and retry a full repaint from
   a fresh generation. Explicitly test bracketed paste, mouse/cursor-key modes, cursor shape,
   attributes, wrapping and cursor position. Verify available-height state is recovered too; a
   visible marker does not prove prompt geometry.
5. Audit all upstream state touched by preparation and classify it as reusable pure cache,
   explicitly invalidated cache, current-owner policy, committed terminal fact, or provisional UI
   metadata. Record the concrete bridge initialization operations in code and version-contract
   tests. This audit defines the narrow reset; it must not become a generic snapshot/restore
   implementation. A bare `Renderer.reset()` is not accepted without proving its emitted operations
   and CPR/height consequences.
6. Distinguish preparation failure, pre-emission invalidation and partial commit failure. The first
   two emit no prepared batch. Partial replay/flush failure makes physical state unknown: quiesce,
   perform safe bounded cleanup/reacquisition, and never replay potentially emitted output. If
   cleanup fails, stop reserved emission; compatibility starts only after safe release. Gate
   final-frame completion and after-render notifications on actual commit.
7. Coalesce repeated invalidations, yield through the UI scheduler, and avoid recursive/busy retry
   loops. Managed command output must keep progressing. Keep provisional input/mouse/layout metadata
   unavailable until recovery or successful commit establishes consistency.
8. Implement the independent painter using the current UI context, existing refresh cadence and
   explicit invalidation. Evaluate formatted content once per requested refresh; support multiline,
   wide/combining characters, style changes, shorter tails and empty content. Resolve
   mouse/zero-width fragments against the existing contract. Paint changed runs and padding without
   erase-before-paint; restore physical and cached cursor/attribute/wrap state. Preserve the last
   good frame on callback error and report once off-lock.

**Gate:** all named design §13.2 tests pass, including baseline-only recovery mutation failure,
scrolling-origin recovery, uncommitted metadata/completion isolation, partial commit failure,
repeated invalidation, callback/lock violations and a blocked physical sink. Drive races with
barriers outside production transactions, not timing sleeps. Run on ordinary and free-threaded
CPython using the repository's existing 3.14t CI lane. Dynamic-marker captures separately verify
changed cells, uninterrupted stable content, prompt geometry and history. Unproven recovery blocks
Stage 3.

## Stage 3 — ordinary lifecycle and mode selection

**Implemented files:** `cmd2/toolbar_mode.py` owns the enum, validation and qualification;
`cmd2/reserved_toolbar.py` owns one loop's reservation, bindings, bridge and painter;
`cmd2/managed_output.py` serializes terminal writes. Integration lives in `cmd2/cmd2.py`,
`cmd2/command_toolbar.py` and the bridge/display modules. Focused coverage includes
`tests/test_toolbar_mode.py`, `tests/test_reserved_toolbar.py`, `tests/test_managed_output.py`,
`tests/test_reserved_lifecycle.py`, `tests/test_reserved_terminal.py` and the existing
toolbar/bridge tests.

1. Add mode validation and qualified-backend/dependency selection before binding any private bridge.
   Use `ToolbarMode` as the single enablement/rendering setting, defaulting to `OFF`; retain
   explicit `LEGACY` compatibility and disabled/non-TTY paths. Keep incomplete reserved behavior
   internal until the integration gates pass.
2. Own `TerminalDisplay` for the interactive loop lifetime. Bind both `Application.output` and
   renderer output before emission, including a caller-replaced main session. Restore original
   objects on teardown.
3. Suppress native toolbar layout only in reserved mode while retaining the content provider and
   dynamic `main_session.bottom_toolbar` assignments. Main and command display share the
   reservation; retain the established alternating application lifecycle.
4. Separate internal renderer/input pause from physical release. `_run_cmdfinalization_hooks()` must
   retain input-mode restoration and hooks while preserving ordinary-command reservation. Audit each
   suspension site individually; do not replace the public decorator wholesale.
5. Route toolbar streams/stdout proxy output through the serializer, preserving wrapper identity,
   byte decoding, ordering, late writes and errors. Keep redirected files/pipes independent.
   Drain/close/join off-lock and revalidate ownership at the terminal boundary.
6. Preserve one input reader, typeahead/CPR bookkeeping, continuation prompts, completion, alerts,
   empty Enter and exact command finalization. Do not add the retired accepted-line echo/commit
   machinery.

**Gate:** full corrected ordinary-command observer gate passes with stable toolbar at startup and
every completed window, zero removal operations, valid completion signals,
complete/ordered/exactly-once history and no toolbar leakage. Exercise finalization failures,
repeated loops, shutdown and all mode-selection paths. Legacy compatibility remains functional.

## Stage 4 — handoffs, nested input and resize

**Files:** `cmd2/cmd2.py` (`read_input`, `read_secret`, `select`, `ppaged`, external command paths
and signals), `cmd2/command_toolbar.py` (`page`, suspension and pause/resume), `cmd2/pager.py`,
display/bridge modules; existing toolbar/pager tests plus transition tests.

1. Managed nested prompts acquire the same reservation and transfer input ownership without a second
   reader. Preserve style/content inheritance, secret masking, completion, temporary-session cleanup
   and trailing typeahead.
2. Cover both built-in pager paths and alternate-screen transitions. Release physical reservation
   and expose full geometry before the handoff; restore main-screen reservation and current prompt
   accounting afterwards. Exercise search, quit and exceptions.
3. Preserve physical release for public `suspend_bottom_toolbar()`, external
   pagers/subprocesses/editors, inherited-terminal pipelines and embedded `py`/`run_pyscript`/`ipy`,
   which can bypass managed output. Make nested release/reacquisition idempotent.
4. Implement resize and content-height changes as coordinated geometry transitions: quiesce, settle
   pending cursor reports, preserve output moving into the band, rebuild margins, publish one
   consistent geometry, repaint and reinitialize prompt accounting. Retry stale size snapshots.
   Cover shrinking below the two-row floor and growing back.
5. Handle suspend/resume, Ctrl-C, termination and exceptions using the ownership cleanup protocol.
   Signal callbacks enqueue work; they do not acquire terminal locks. Verify shell
   cursor/modes/margins after cleanup and on repeated sessions.

**Gate:** design §13.2 behavior matrix passes; real-terminal runs cover unsupported emulator
semantics rather than relabeling them as success. Keep resize, intentional hiding and external
handoffs separately labeled; ordinary commands remain covered by the no-flicker invariant.

## Stage 5 — investigate the embedded pager

1. Time-box a spike comparing the current embedded pager with external paging and a simpler
   supported implementation, if one is practical. Record why it exists and which user-facing
   benefits it still provides now that reserved rendering is available.
2. Compare large-file startup latency, toolbar visibility, search/navigation, Unicode and wrapping,
   typeahead, resize, Ctrl-C, POSIX Ctrl-Z/fg, screen/history restoration, Windows availability and
   out-of-the-box behavior. Include the original mintty reproduction; passing on Mac alone is
   insufficient.
3. Assess maintenance cost: private prompt-toolkit contracts, duplicate pager paths,
   alternate-screen ownership, tests, dependencies and platform-specific recovery. Preserve the
   current pager while the spike runs; isolated prototypes are evidence, not shipping replacements.
4. Write a recommendation to keep, simplify, replace, or remove it, with measurements, lost
   capabilities, compatibility/migration impact, and unresolved evidence. Review the disposition
   with the maintainer before removing functionality or changing pager defaults. Turn an accepted
   change into a separate implementation step with focused regression and real-terminal acceptance;
   if retained, document why.

**Gate:** an explicit disposition and evidence record exist. Complete the accepted implementation
before structural moves; explicitly deferred changes must not silently become prerequisites for
Stage 8. Existing paging behavior remains the baseline until that decision.

## Stage 6 — organize and simplify toolbar code and tests

1. Inventory toolbar responsibilities and imports after the pager decision. Investigate an internal
   `cmd2/toolbar/` package for mode/configuration, command display, reservation ownership,
   geometry/backend adapter, painter, bridge and serialized output. Keep generic helpers and any
   retained pager in their natural ownership boundaries. Record the proposed dependency direction
   and public versus private imports before moving files.
2. Implement the reviewed package arrangement in a mechanical patch first. Preserve public exports
   such as `cmd2.ToolbarMode` and existing documented APIs; decide whether old module paths require
   compatibility shims from an actual public-import audit. Update imports, packaging,
   coverage/type-check configuration, active harness drivers and documentation references. Do not
   rewrite immutable historical captures.
3. Align focused test module names with the production modules they exercise, preferably mirroring
   the toolbar package. Move shared terminal fixtures to an explicit support module or scoped
   conftest. Keep cross-module lifecycle, real-PTY job-control and terminal integration tests
   clearly labeled as integration coverage rather than forcing them under a misleading single-module
   name. Update test selection, mutation targets and evidence mappings; preserve assertions and
   coverage during moves.
4. Separately investigate simplification of the reserved-toolbar additions: duplicated state and
   restoration paths, scattered ownership decisions, redundant wrappers, overly broad interfaces,
   callback/output routing and dependency coupling. Record the invariant each candidate protects
   before deleting or consolidating it. Implement only changes with a concrete readability or
   maintenance benefit in small behavior-preserving patches; do not replace the accepted
   architecture solely to reduce line count.
5. Re-run meaningful regression/mutation tests after each behavioral refactor, plus the full checks
   and ordinary-command harness after the stage. Preserve sole input ownership, lock order, partial
   output, fallback, Windows outer-backend semantics and cleanup. Recheck affected real-terminal
   transitions; coverage percentage alone is insufficient.

**Gate:** package/test ownership is understandable, public compatibility is preserved, selected
simplifications have evidence, and current integration/observer gates pass. A documented finding
that a proposed cleanup offers no benefit is a valid investigation result; unreviewed removal of
safety mechanisms is not.

## Stage 7 — configurable zero-to-three reserved toolbar lines

1. Implement and document `bottom_toolbar_reserved_lines` accepting integer values 0, 1, 2, or 3;
   reject booleans, non-integers and out-of-range values. Zero disables the toolbar and installs no
   reservation or native fallback toolbar; one preserves current behavior; two and three reserve
   exactly that many rows when eligible. Preserve opt-in defaults. Baseline API: retain
   `ToolbarMode` and default the new count to 1, with either mode OFF or count 0 disabling the
   toolbar. Before implementation, review whether AUTO can safely replace explicit LEGACY/RESERVED
   controls; removing them requires an explicit compatibility/rollback decision, not an incidental
   cleanup.
2. Thread the configured count through selection, loop ownership, physical geometry, adapter,
   painter and all handoffs. Do not infer reservation height from content or soft wrapping. Require
   two usable rows: a count R needs H >= R + 2. Below that threshold release the entire reservation
   and use the existing compatibility fallback; retain the configured count and retry the complete
   reservation after growth. Never silently shrink a requested three-row reservation to one row.
3. Split formatted content at explicit newlines only, placing successive logical lines on successive
   reserved rows. Clip each line independently at terminal cell width with the existing right-edge
   ellipsis for visibly omitted content; horizontal overflow never flows into another row. Mark
   visibly omitted extra lines on the last reserved row. Preserve current whitespace-only overflow
   behavior, Unicode cell boundaries, styles, tab/control handling and blank-row background padding.
   Content changes repaint within the fixed band without changing geometry.
4. Cover 0/1/2/3 settings, invalid values, empty and trailing-newline content, excess lines, long
   individual lines, wide/combining characters, style-only changes and empty rows. Verify zero does
   not evaluate/paint toolbar content or activate the pager merely through toolbar enablement.
   Native legacy/fallback rendering keeps its existing layout semantics for positive counts;
   document that reserved-line guarantees apply to active reserved rendering only.
5. Exercise every positive count through main/command/nested prompts, retained paging paths,
   external handoffs, pipeline job control, partial output, fallback and clean shutdown. Test
   startup and resize around H = R + 1, R + 2 and R + 3, width-only resize, quiet commands and
   repeated reacquisition on POSIX and Windows. Include the Stage 4 Windows three-row regression for
   R=1 and the equivalent boundaries for R=2/3.
6. Extend active harness inputs and observers to understand the configured band height. Keep zero as
   a disabled control; run static/dynamic/history gates for every positive count at 12/24/40 rows
   and separate tiny-terminal transitions. Qualify changed observer controls/mutations before
   accepting results. Update public docs/examples and the implementation record with exact clipping,
   floor and fallback behavior.

**Gate:** the documented 0–3 contract works across ownership transitions and supported backends, old
one-row regressions remain covered, and no hidden wrapping or content-driven height remains. This
stage must finish before final qualification; it does not promote defaults.

## Stage 8 — qualify the integrated feature

**Files:** existing CI workflows, dependency contract tests, appropriate public API documentation
(starting with `docs/features/prompt.md`), release notes following repository convention. Ask before
committing Markdown; the user has authorized writing this external plan, not committing
documentation.

1. Run the complete automated repository checks and backend tests. Maintain exact-version
   qualification at 3.0.53, plus an exact recorded dependency-upgrade candidate lane. No candidate
   joins the qualified set until all relevant contract/integration gates pass.
2. Run the corrected observer controls, mutations and candidate captures against the actual
   integrated application. Preserve raw bytes, parsed operations, completion signals, geometry,
   dependency versions and immutable source copies for each result.
3. Complete integrated manual validation on bare iTerm2, tmux/byobu in iTerm2, a Linux VT terminal,
   Windows Terminal, the original mintty environment, and VT conhost if claimed. For Windows, run CI
   first, then the coworker's manual procedure. Test short/tall viewports, each supported
   reservation count (including disabled), multiline/Unicode, long output, nested prompts, pagers,
   resize, suspend/resume and clean shell return. Inspect tmux history in copy mode and
   bare-terminal history in the terminal itself.
4. Record visible flicker assessment separately from mechanical continuity and history. A marker
   PASS cannot override broken prompt geometry or objectionable flicker; unsupported layout
   semantics make a capture inconclusive until verified appropriately.
5. Document opt-in use, supported combinations, forced-mode errors and `legacy` rollback. Explicitly
   state that legacy Win32 may still flicker and the default remains `ToolbarMode.OFF`. All release
   requirements must pass before claiming completion for this release; promote the default only by a
   later explicit maintainer decision.

**Gate:** each advertised backend/dependency combination has linked integrated acceptance evidence,
all required release targets pass, and legacy rollback is tested. This plan does not authorize
publishing or promote the default.

**Entry criteria added 2026-12-01** (maintainer's dispositions for Stage 5, in
[the disposition record](2026-09-07-reserved-row-stage-notes/2026-12-01-stage5-dispositions-draft.md)).
Stage 8 does not start until both are closed, by a fix or by an accepted and documented limit:

- **D1, below under "Defects in reserved rendering":** resizing just after a command line is
  submitted loses the typed line.
- **Windows Terminal: making the window shorter while a command prints fast** still prints a line
  over the old toolbar. Its own PR after Stage 6. Measurements are under "Found, not fixed here" in
  #1815.

VT conhost is not a supported target for reserved rendering (maintainer, 2026-12-01), so step 3's
"VT conhost if claimed" is settled: it is not claimed. Stage 8 documents it as unsupported.

**Update 2026-12-23.** Both entry criteria are fixed in cmd2 PR #1912, together with D2 and D3, and
are closed when it is merged. What was measured is in section 8 of
[the Stage 7 record](2026-09-07-reserved-row-stage-notes/2026-12-22-stage7-reserved-lines.md). It
leaves these for step 3:

- **Repeat the measurements of #1815 in Windows Terminal and mintty**, with the window made shorter
  while a command prints 200 lines a second and while its edge is dragged. The fix has tests, but no
  before and after in a real Windows terminal, and mintty was not driven.
- **Repeat D1's measurement in Windows Terminal**, with the resize 2 to 35 ms after Enter. The line
  was lost in 14 of 60 runs there, so the four runs made since are too few to show that it is gone.
- **Have a command clear the screen and reset the terminal** (`clear`, `tput reset`), in every
  terminal. The toolbar has to be back at the next prompt. So far this was done in tmux.

**Update 2026-12-24.** The automated checks were run on macOS, Linux and Windows at `f94903ae` and
with the fix of D4, and are in
[the Stage 8 record](2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md). Of the
three items above, Windows Terminal is clean in all three, mintty was looked at and its scrollback
not read, and clearing and resetting is still to be done in iTerm2, Terminal.app and xterm. The
maintainer asked for D4 to be fixed if that took little code, and it did. So the documentation no
longer calls VT conhost unsupported, which replaces the paragraph on it above. What a person has to
look at, in step 3 and step 4, is still open.

**Update 2026-12-26: Stage 8 is closed.** The maintainer did step 3 and step 4 by hand in ten
terminals on macOS, Windows 11 and Ubuntu. It found two faults, which are fixed (#1924 and #1925),
and one limit, which was accepted and is documented. Reviews of the whole feature led to #1919 and
#1921. The results are in section 6 of
[the Stage 8 record](2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md).

## Execution commands and evidence discipline

From the repository, before creating or modifying any Python files (including external Python
probes), run:

```sh
make check
```

It can auto-format files; inspect its diff and preserve unrelated user work. Use `uv` for Python
execution and project environment management. Run meaningful focused tests while implementing a
patch, then the required full checks before any code commit:

```sh
make check
make test
make docs-test
git diff --check
```

Run the three required Make targets again after further changes when needed to validate the final
code being committed. The original 2026-09-07 planning task ran no checks; subsequent validation
belongs to its dated implementation or harness records. Do not commit plans/specifications/Markdown
without asking. The approved scope does not require any new runtime dependency.

Existing external harness commands, run from `~/.superpowers/plans/toolbar-flicker-harness/` using
the project environment (for example with `uv run --project ~/src/python/cmd2 ...`):

```sh
uv run --project ~/src/python/cmd2 python controls.py
uv run --project ~/src/python/cmd2 python mutations.py
uv run --project ~/src/python/cmd2 python acceptance.py --self-test
```

The current project includes `pyte` as a test dependency. Use `reserved_app.py` for forced-reserved
acceptance, `auto_app.py` for selection/fallback, and `legacy_app.py` for the legacy control. Set
`HARNESS_ROWS` to 12, 24, or 40; use `dynamic_gate.py reserved_app.py` for live content checks. Keep
`runs/` and `historical/` sources immutable.

Use the acceptance driver's inspected interface for candidate runs:
`acceptance.py <candidate-script> --label <unique-label> --cmd2-repo ~/src/python/cmd2`. Select the
migrated static harness at Stage 2a and integrated driver at Stages 3–8; record the actual script
and parameters. Do not invent a result by substituting an old prototype run. Qualify the observer
itself before judging captures and rerun designated mutations after changing its controls.

For each patch, record changed files, requirement/test mapping, commands and results,
interpreter/backend details, artifact paths, unresolved failures and gate status. Missing Windows or
real-terminal evidence is an open gate, not a skipped PASS. If a gate fails, correct that stage and
rerun affected evidence before proceeding.

## Current state

**2026-12-26.** All the stages, D1 to D4 and the loose ends L1 to L4 are closed.
`reserved_row_toolbar` is at `eb5fe516`, with `main` merged in up to #1918. It has had, since Stage
8 was merged:

| Change     | What it is                                                                                                           |
| ---------- | -------------------------------------------------------------------------------------------------------------------- |
| #1919      | Lines left unfinished above a prompt are kept, and a refused cursor report counts as an answer                       |
| #1921      | Six findings of a review of the library code, among them an empty bar where the toolbar was taken away               |
| #1924      | Output is kept apart from the toolbar while a window is dragged                                                      |
| #1925      | The toolbar is highlighted over its whole width in mintty on Windows                                                 |
| `91bcc52f` | The limit of a very fast drag in iTerm2 is documented                                                                |
| `06c1efb7` | Three tests which failed now and then on a busy computer have the time they need                                     |
| `cad0b0bc` | The temporary scripts for tests by hand are gone, `scripts/toolbar_inventory.py` among them (L2)                     |
| `2bd2915a` | The changelog is shorter                                                                                             |
| `eb5fe516` | The tests' comments no longer cite this repository's documents, which a reader of the code does not have beside them |

At `cad0b0bc` all 34 checks of CI pass, and `make test` has 5,821 passed and 66 skipped on macOS.
The two commits after it change only the changelog, and comments and class names in the tests.

What is left:

- The review of PR #1911, and its merge into `main`.
- Whether `AUTO` becomes the default. That is the maintainer's decision, for a later release.
- The qualification of each new prompt-toolkit release, when there is one. Until then `AUTO` renders
  as `LEGACY` with it.

The limits which are accepted are in §10 and §11 of the design. What was not tested is in section 6
of [the Stage 8 record](2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md).

### How it got here

These are the earlier states, the newest first, each as it was written on its day.

**Update 2026-12-24, dragging the window.** The checks which the Stage 8 record had listed as not
run were run, and found a fault: dragging the window's edge at the prompt erased output in GNOME
Terminal's engine (VTE) and in iTerm2. It is fixed in PR #1914, whose head is `4e30ebf3`. What was
wrong, what was changed and what is left is in section 5 of
[the Stage 8 record](2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md). The
order from here is one more automated review of PR #1914, its merge, a review of the whole feature
in PR #1911, and then a person's look at it in real terminals.

**Update 2026-12-24, Stage 8.** The first part of the stage is in PR #1914 into
`reserved_row_toolbar`, whose head is `c508fd2b`, and waits for the maintainer's review. D4 is fixed
there. The checks which a program can make have been run on all three systems, and
[the Stage 8 record](2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md) has
them with what was not verified. Left before the stage closes: a person's look at it in real
terminals, and the few automated checks which that record lists as not run.

**Update 2026-12-23, D1, D2, D3 and the Windows shrink fix.** At the maintainer's request all four
went into PR #1912 with Stage 7, and not into PRs of their own. The PR was then reviewed and tested
on macOS, Linux and Windows, which led to four further fixes. Its head is `5459941d`, all 30 checks
pass, and it waits for the maintainer's review and for a merge commit into `reserved_row_toolbar`.
Section 8 of
[the Stage 7 record](2026-09-07-reserved-row-stage-notes/2026-12-22-stage7-reserved-lines.md) says
what was done and what was seen, and revision 5 of the design has the behavior which changed. Next
is Stage 8, whose section above has what these fixes add to it. D4, at the end of this plan, is new
and open.

**Update 2026-12-22, Stage 7.** `reserved_row_toolbar` is in draft PR #1911 into `main`, which had
its first run of CI on Windows and Linux since Stage 6 and needed three small fixes (`8cf2563a`,
`0545600f`, `b7e60b35`). All 32 checks pass at `b7e60b35`. Stage 7 is on `stage7-reserved-lines`,
from that commit, in PR #1912 into `reserved_row_toolbar`, and waits for review. Its record is
[the Stage 7 record](2026-09-07-reserved-row-stage-notes/2026-12-22-stage7-reserved-lines.md).
`ToolbarMode` is kept as it was. Stage 7 went ahead of D2, D3, the Windows-shrink PR and D1, none of
which it depends on. The last two are still entry criteria of Stage 8.

**Update 2026-12-01, Stage 6.** Stage 6 is on `stage6-toolbar-organization`, draft PR #1849 into
`reserved_row_toolbar` (which is at `dce9e99a`, with `main` through #1848). Its record is
[the Stage 6 record](2026-09-07-reserved-row-stage-notes/2026-12-01-stage6-organization.md): the
inventory, the arrangement the maintainer chose, the audit, and the evidence. Done on the branch:
the nine reserved-only modules are in an internal package `cmd2/toolbar/` with their tests in
`tests/toolbar/`; `cmd2/toolbar_mode.py` keeps only the public enum and the choice of rendering is
`cmd2/toolbar/selection.py`; five behavior-preserving cleanups. `cmd2/command_toolbar.py` and
`cmd2/pager.py` did not move, because they are shared with #1745 and #1814; moving
`command_toolbar.py` waits until nothing but `main` merges into this line. The maintainer decided
the two questions Stage 5 handed over (no detection of conhost under `AUTO`; hold another thread's
output while the pager is open, which is D2 below) and one finding of the audit (show reserved
rendering's errors once at the fallback, D3 below). Left for a decision before `main`, listed under
"B" in the Stage 6 record: the lock-order guard which only tests arm, members which only tests read,
one adapter per display.

**Stage 6 is closed (2026-12-01).** #1849 was merged into `reserved_row_toolbar` as `ebdc2afa`, with
a merge commit, after the maintainer's review and two fixes from a reviewer (imports out of
`cmd2/toolbar/` are parent-relative so a vendored cmd2 still imports; `tests/toolbar/*` has a
`CODEOWNERS` rule). Next, each in its own PR and not yet started: D2, D3, the Windows-shrink PR and
D1 (the last two are entry criteria of Stage 8), then Stage 7. One thing to carry: #1853, merged
into `main` as `aa329604`, fixes `run_script` taking a directory of size zero for an empty script,
which made `test_run_script_with_invalid_file` fail now and then on Windows in CI. Until it reaches
this line through the usual merges, a Windows job here can fail in that test; running it again
clears it.

**Update 2026-12-01, later: Stage 5 is closed.** #1815 was merged into `reserved_row_toolbar` with a
merge commit (`129b3413`). A test-only change from the Windows thread probe went onto
`builtin_pager` (`13a15d68`, `96e1f699`; CI on #1814 is 26 of 26) and was merged up, so
`reserved_row_toolbar` is at `27c39f41`, where `make check`, `make test` (4,144 passed) and
`make docs-test` pass on macOS. Stage 6 starts on a new branch off that commit. Carried into it: the
two decisions named below, the Stage 8 entry criteria after the Stage 8 section, and D1 at the end
of this plan. The paragraph which follows is the state earlier the same day.

**Update 2026-12-01.** Stage 5 is nearly closed. PR #1815 (`stage5-pager-investigation` into
`reserved_row_toolbar`, still a draft) is at `19e6e9df`: the alternate-screen repair and the five
defects found while checking it, with `main` at 4.4.4 merged down the whole chain, and a test-only
fix for a hang seen about once in 40 runs on Windows under free-threaded Python, which was a race in
the test harness and not in cmd2. CI is 26 of 26. Windows evidence is no longer open: the checks of
2026-11-15 to 17 are on the PR. The gates, the functional driver, the tmux pager check and a Linux
container run were repeated at `19e6e9df`, and every item the PR leaves open has a disposition; the
maintainer decided that VT conhost is not a supported target for reserved rendering. Evidence, the
account of the hang and what is left are in
[the Stage 5 record](2026-09-07-reserved-row-stage-notes/2026-11-14-stage5-pager-spike.md), from
"Windows checks after the resize commits" onwards, and the dispositions are in
[the disposition record](2026-09-07-reserved-row-stage-notes/2026-12-01-stage5-dispositions-draft.md).
Three checks at `19e6e9df` in Windows Terminal and mintty, in both renderings, came back the same
day and all pass: the pager checklist against the November baseline, Tab completion from 4.4.4 with
the toolbar showing, and the window title set from another thread. The maintainer then marked the PR
ready and answered its five review questions: four stand, and the second, a frame which fails
part-way through being emitted, needed a fix, which is `ae6fcf40` with `2182f598` and `038b5891` for
its tests. The head is `038b5891` and CI is 26 of 26. Issues #1845, #1846 and #1847 are filed
against `main`, and the defect which is not on `main` is D1 at the end of this plan. Left before the
stage closes: the maintainer's look at the three new commits, then merging the PR with a merge
commit. Stage 8 has two documentation items from the review (what a command must redraw after a
resize, and the `SIGWINCH` handler where an application ignores that signal); see "The maintainer's
review" in the Stage 5 record. Two items became stated Stage 8 entry criteria (the Windows shrink
while a command prints fast, and the line lost to a resize just after it is submitted), and Stage 6
takes two decisions with it (output from another thread while the pager is open, and whether `AUTO`
can tell conhost from Windows Terminal). `faulthandler_timeout = 60` is now in `pyproject.toml` and
test jobs in CI stop after ten minutes, so a test which hangs names itself.

**Update 2026-11-14.** `stage4-handoffs-integration` is at `16d24282` with `main` (4.4.2) and
`consolidated_toolbar` (PR #1745, `809a1d55`) merged in through `reserved_row_toolbar` (`32e6cec5`).
Final evidence was refreshed at that head and is recorded under "Closure evidence" in
[the Stage 4 implementation record](2026-09-07-reserved-row-stage-notes/2026-09-12-stage4-implementation.md):
`make check`, `make test` (3,804 passed) and `make docs-test` pass, CI is 30/30 on PR #1761, the
observer gates pass at 12, 24 and 40 rows, and the new `functional.py` driver passes in both
rendering modes on macOS and Linux. The only Stage 4 gate still open is the native Windows Terminal
check of the idle-prompt 2 → 3 row transition, which `37645b59` was reported to fix. A final review
then added three commits (head `91463a27`, PR marked ready): the built-in pager not appearing
without a refresh timer, an unfinished line deleted by the pager, and docs. It also found that in
reserved mode the pager never enters the alternate screen, which is left open as input to Stage 5;
see the record's addendum. That evening the Windows check of PR #1745 added four fixes to the legacy
proxy's unfinished-line handling, merged in through `reserved_row_toolbar` (`56d57f56`), which puts
this branch at `712f353b`. The native Windows Terminal check of the 2 → 3 row transition then passed
(results on PR #1761), which closed the last Stage 4 gate, and the PR was merged into
`reserved_row_toolbar` as `54c3366f`. **Stage 4 is complete. Stage 5, the embedded-pager spike, was
started the same night** on `stage5-pager-investigation`: its macOS and Linux measurements and a
draft recommendation (keep and repair) are in
[the Stage 5 record](2026-09-07-reserved-row-stage-notes/2026-11-14-stage5-pager-spike.md). On
2026-11-15 the maintainer accepted that disposition; the pager was split out of #1745 into #1814
(stacked on it, with the fix for its slow start), `reserved_row_toolbar` now merges `builtin_pager`
and must never merge `consolidated_toolbar` directly, and the alternate-screen fix is on the Stage 5
branch. Windows evidence for the stage is still open. It started with the alternate-screen defect
described in the Stage 4 record's addenda. PR #1745 is in review for `main`; see
[the wrap-up plan](2026-11-14-toolbar-wrap-up-plan.md). The paragraphs below are the handoff as
written on 2026-09-12 and are kept for the record.

Stage 3 is merged. Stage 4 is committed and pushed on `stage4-handoffs-integration`, most recently
`9649d4d8` for terminal-pipeline process-group ownership. Local validation: 2659 passed, 6 skipped;
`make check` and `make docs-test` passed. The real-PTY tests exercise repeated suspend/resume,
outer-shell input, resize and command recovery; the maintainer also verified `help -v | less`,
Ctrl-Z, fg and q in Mac iTerm2.

Maintainer-reported manual passes include nested prompts on Mac/Windows, embedded paging, external
tools/interpreters, Mac job-control checks and final shell cleanup. The Windows
Terminal/PowerShell/Python 3.14.7 idle-prompt transition 2 → 3 rows still has corrupted reserved
painting; 4 rows recovers. That defect, final review/CI and refreshing final evidence keep Stage 4
open. Do not infer exact Mac three-row qualification from visually counted rows or mark Windows
fixed from pyte results.

See
[the Stage 4 implementation record](2026-09-07-reserved-row-stage-notes/2026-09-12-stage4-implementation.md)
for initial implementation details and captures; its initial status/counts predate the latest fixes
and manual results above. Refresh that record as part of Stage 4 closure. After Stage 4 closes,
execute the pager spike (5), organization/simplification (6), 0–3-line implementation (7), and final
qualification (8) in that order. The current one-row implementation remains the baseline until Stage
7; default promotion stays separate. Historical one-row captures do not qualify the later multiline
code.

## Loose ends

**All closed, 2026-12-26.** Each item says how.

Work this body of changes has surfaced but deliberately not folded into a stage. None of it gates a
stage; all of it should be closed before the feature reaches `main`. Each item says who found it and
why it was left out, so a later reader does not have to reconstruct that.

### L1 — `test_send_to_paste_buffer` depends on the host clipboard

**Fixed on 2026-09-11, commit `75e53343`.** The test has a clipboard of its own in memory. The rest
is as it was written before.

**Pre-existing defect, not caused by this work.** Found by the Stage 2a reviewer on 2026-09-09,
whose run reported the test reading empty contents and failing again when rerun alone. It passes on
`reserved_row_toolbar` before any Stage 2a commit exists, and nothing in this work touches that
path, so it was kept out of the review rather than folded into it.

`tests/test_cmd2.py::test_send_to_paste_buffer` drives `print_output >` and `print_output >>` and
then reads the result back through `cmd2.clipboard.get_paste_buffer()`, which is `pyperclip.paste()`
against the real system clipboard. That makes the assertion depend on the machine: a headless Linux
box with no `xclip`/`xsel`, a locked or unattended session, a container, or simply another process
writing the clipboard mid-test all produce a failure that says nothing about cmd2. It is a genuine
test bug -- the suite is meant to be environment-independent, which is the same property commit
`eeef9fa5` was fixing elsewhere.

Fix by giving the redirection-to-clipboard tests an in-memory buffer instead of the host's: patch
`cmd2.clipboard.get_paste_buffer` / `write_to_paste_buffer` (or `pyperclip.copy` /
`pyperclip.paste`) through a fixture, so what is under test is cmd2's redirection into the clipboard
rather than the platform's clipboard implementation. Note that `test_allow_clipboard` already
carries a comment about making clipboard behaviour work in the test environment; keep the two
consistent. If a real end-to-end clipboard check is still wanted, keep exactly one and skip it
explicitly when no clipboard provider is available -- an unavailable provider must skip, never fail.

Verify by running the test with the clipboard empty, with it holding unrelated content, and with
`pyperclip` unable to find a provider at all.

### L2 — remove `scripts/toolbar_inventory.py` before `main`

**Done on 2026-12-26, commit `cad0b0bc`**, with its `.gitignore` entry and the two temporary
examples `stage4_manual.py` and `stage5_pager_check.py`.

Committed as a temporary diagnostic and promised for removal once Windows qualification finished.
Qualification closed on 2026-09-09, but the remaining stages still need real-terminal runs (§5.4
first placement, Stage 4 resize), so it was kept. PR #1751's description records that it should go
before the feature reaches `main`. Remove the script, its `.gitignore` entry for
`scripts/toolbar_inventory_*.json`, and any references.

### L3 — the suite is not encoding-clean

**No longer so.** On 2026-12-26 the whole suite passed on macOS under `PYTHONUTF8=0 LC_ALL=C`
without `-Xutf8`: 5,821 passed, 66 skipped. It was not run that way on Windows.

Recorded in `2026-09-07-full-suite-failures-investigation.md`. Three tests fail under
`PYTHONUTF8=0 LC_ALL=C` without `-Xutf8`, and did so before this branch existed. `make test` and CI
both pass `-Xutf8`, so the failure only appears on a bare `pytest` invocation, and more widely on
Windows where the default encoding is a legacy code page. Worth its own issue: the suite should not
depend on the invocation's encoding.

### L4 — two Windows cases still untested

**Superseded.** The feature itself was tested in the console host, by a program and by hand, and not
the probe. A buffer taller than its window was the cause of D4, which is fixed. The measurements are
in [the Stage 8 record](2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md).

From `2026-09-09-stage1-closure.md`, neither gating Stage 1:

- **Backing buffer taller than the viewport.** `viewport_differs_from_buffer` was `False` on both
  qualifying Windows runs, so the geometry hazard the design calls out was never exercised.
  Reproduce by shrinking the Windows Terminal window below its buffer height and rerunning the
  probe.
- **Conhost on the fixed probe.** The first conhost run predates the probe's per-line flush fix and
  so qualifies nothing. Conhost is record-only under the approved compatibility fallback, but the
  run should be repeated for the record.

## Defects in reserved rendering

**All four are fixed.** What was found after Stage 8 was fixed at once, and is under "Current
state".

Defects of the feature itself which are not on `main`, and so are tracked here and not as GitHub
issues. Unlike the loose ends above, an item here can gate a stage, and says which.

### D1 — resizing just after a command line is submitted loses the typed line

**Fixed on 2026-12-23 in PR #1912, commit `b2137b45`.** See "Cause and fix" below. The rest is as it
was written before.

Filed here and not as a GitHub issue because it does not affect `main` (maintainer, 2026-12-01):
reserved rendering is on the `reserved_row_toolbar` branch only. Found while checking #1815. It is
an entry criterion for Stage 8.

#### What happens

When the terminal is resized within a few milliseconds of Enter, the command runs, but the line
which was typed is not left on the screen. The first line of output is printed on the prompt's row
instead:

```text
burst> burst 0
```

where `burst> ` is the prompt and `burst 0` is the command's first line of output. Legacy rendering
keeps the typed line.

#### Measured

Runs in which the typed line was lost:

| Terminal                      | When the resize arrives         | Reserved | Legacy  |
| ----------------------------- | ------------------------------- | -------- | ------- |
| tmux 3.3a, Linux              | within milliseconds of the keys | 4 of 4   | 0 of 4  |
| tmux 3.8, macOS               | a little later                  | 0 of 4   |         |
| Windows Terminal              | written straight after the keys | 0 of 8   | 0 of 8  |
| Windows Terminal              | 2 to 50 ms after Enter          | 14 of 60 | 0 of 60 |
| Windows Terminal Preview 1.26 | 2 to 50 ms after Enter          | 11 of 60 |         |

- On Windows it happened at every delay from 2 to 35 ms and in none of the tries at 50 ms.
- It is not from the resize changes of #1815: the tree before them (`d181692c`) gave 12 of 60 in
  Windows Terminal, and the tmux result on Linux is the same before and after them.
- With the window resized every 12 ms for 40 s while 648 short commands were typed ahead, reserved
  rendering in Windows Terminal showed 559 typed lines above their output, 26 outputs on the
  prompt's row and 63 with no typed line at all. Legacy rendering kept all 648 typed lines.
- Legacy rendering has a smaller fault of its own in the same window: in 2 of 60 runs it left four
  or five empty rows between the typed line and its output, and in 52 of the 648 above.
- Before `79c44604` a cursor position report was sometimes printed there as well (`^[[15;8R`).

#### Not known

The cause. It has not been investigated. The window of a few tens of milliseconds after Enter is
when the prompt's application is finishing and the reservation is being handed to the command's
display, and the stray cursor report seen earlier suggests a request still unanswered across that
handover. That is a lead, not a finding.

#### To reproduce

Under tmux on Linux, in reserved rendering: type a command, then send Enter and resize the window
(`tmux resize-window`) with no pause between the two. On Windows, resize the window 2 to 35 ms after
Enter.

#### Done when

The cause is known, and the typed line is kept, or the limit is accepted and documented. Either way
before Stage 8.

Measurements are from #1815: its description, and finding 1 of
https://github.com/python-cmd2/cmd2/pull/1815#issuecomment-6954604009.

#### Cause and fix

A frame which cannot be drawn is followed by another, except the one a prompt ends with. After a
resize that last frame waited for the terminal to say where the prompt starts, or was dropped
because it was laid out for the old size. The application had ended before it could be drawn again,
so the command's output went on the prompt's row.

The last frame is now drawn from where the renderer left the cursor, which a resize does not move
away from the text it is in, and is attempted again if the terminal changes while it is made. The
stray cursor report was a second fault: a request of the bridge's own was not among those a prompt
waits for as it ends, so its reply could be left unread. It is counted now.

Under tmux 3.8a on macOS, with Enter and the resize sent with no pause between them, the line was
lost in 13 of 16 runs at `2973cf56` and in none of 16 with the fix.

### D2 — output from another thread while the built-in pager is open is lost

**Fixed on 2026-12-23 in PR #1912, commit `65cb2cbc`.** See "The fix" below. The rest is as it was
written before.

Found in Stage 5 (disposition row 9), traced in Stage 6 by reading the code, not yet measured.
Decided by the maintainer on 2026-12-01: hold such writes while the pager is open and write them to
the main screen when it has closed. Its own PR after Stage 6. Not a Stage 8 entry criterion unless
the maintainer makes it one; it has to be fixed or documented before `main`.

#### What happens

In reserved rendering a write from another thread goes through `ToolbarStream.write` to the
serialized writer, which takes the terminal lock and writes to the physical terminal. While the
pager is open that is the alternate screen, so the text lands on the pager's page and goes when the
pager closes. It never reaches the main screen or its history. Legacy rendering keeps the text: its
stdout proxy runs the write through prompt-toolkit's `run_in_terminal`, which leaves the alternate
screen, writes, and draws the pager again, at the cost of a flash for each write.

#### What the fix has to do

- Hold the write while the pager is open: a third destination in `ToolbarStream.write`, beside the
  proxy and the serializer. `_paging` is changed on the display's loop today, not under the routing
  lock, so the test for "paging" needs a home which the writer can read safely.
- Write what was held after the pager has left the alternate screen and the rows are reserved again,
  and before the command's own next output, in the order it was written.
- Cover stderr and the buffered streams as well as stdout.
- Write it, not drop it, if the display dies while paging.
- Take no routing lock into the terminal lock.

#### Tests it needs

A thread which writes while the pager is open, on the emulated terminal with an alternate screen
(`TerminalScreen.models_alternate_screen`): the text is absent from the pager's screen, present on
the main screen after the pager closes, once, and before what the command prints next. The same when
the pager fails to start, and when the display is abandoned while paging. First, a measurement of
today's behavior in tmux, since the description above is from reading.

#### The fix

What is written while the pager is open is kept, without making the thread wait, and is written in
order once the last pager has closed: after the terminal is back on the main screen with its rows
reserved, and before the command goes on. The same is done if the pager fails to open, if the
reservation is given up meanwhile, and if the display stops on an error.

It is not the third destination in `ToolbarStream.write` which is described above. The writer itself
keeps the output (`OutputHold` in `cmd2/toolbar/managed_output.py`), inside the terminal
transaction. No routing lock is involved, and nothing can be written between the last piece which
was held and the first which is not. Every stream which reaches the terminal goes through that
writer.

The loss was measured in the classic Windows console at `2973cf56`, once the fix was written, and
not in tmux beforehand as asked for above: another thread printed ten lines while the pager was
open, and none of them was left when it had closed. With the fix all ten are there, in order, in
that console and in Windows Terminal. The tests are in `tests/toolbar/test_held_output.py`.

### D3 — errors of reserved rendering are recorded and never shown

**Fixed on 2026-12-23 in PR #1912, commit `d7f2777a`.** See "The fix" below. The rest is as it was
written before.

Found by the Stage 6 audit. Decided by the maintainer on 2026-12-01: show the error once when
reserved rendering falls back to legacy rendering. Its own PR after Stage 6.

`ReservedToolbar.take_pending_error()` collects an error from the painter, the bridge or its own
cleanup, and nothing outside the tests calls it. A reservation which is abandoned after a failed
paint or write therefore falls back to legacy rendering without a message, though the code's own
comment says that an error the user never sees is the same as no error handling. The tests named "is
reported" assert on that method, not on anything a user sees.

The fix is one consumer: where `Cmd` or `CommandToolbar` learns that the reservation has stopped
(`_reserved_toolbar_context()` in `cmd2.py`, `_reservation_stopped()` in `command_toolbar.py`), take
the error and print it once with `perror`, outside the terminal lock and after the rows have been
given back. Tests: a failed paint and a failed write each produce one message, on stderr, after the
fallback, and none on a second fallback.

#### The fix

A reservation which is given up after an error says so once, after the rows have been given back:
with `perror` while a command runs, and otherwise above the next main prompt.

The description above is of the errors of the terminal. Those of the application's own
`get_bottom_toolbar()` turned out to do more harm:

- They were counted as failures of the terminal. Two in a row cost the application its reserved
  rows, and one as the command loop started ended the loop. The rows and what they last showed are
  now kept, the error is reported once in each command loop, and the toolbar is updated again as
  soon as the method works.
- With a toolbar which kept failing, the built-in pager never appeared, and the command waited for
  its keys. The error now leaves the render as it does in legacy rendering, and the text is shown
  another way.

The tests are in `tests/toolbar/test_toolbar_errors.py`. The review of the PR found one more of this
kind, in the prompt itself: a prompt or right prompt which raised every time could not be left, not
even with Ctrl-C. It now ends with its error, as in legacy rendering (`6e69f503`).

### D4 — classic Windows console: the toolbar is drawn below the visible part of the window

**Fixed on 2026-12-24 in PR #1914, commit `c508fd2b`.** See "The cause" and "The fix" below. The
rest is as it was written before.

Found on 2026-12-23 while testing PR #1912. It is older than the fixes in that PR. The classic
console (conhost) is not a supported target for reserved rendering, so this does not hold up Stage 8
unless the maintainer decides that it does. `AUTO` does choose reserved rendering there, which is
the argument for a fix.

#### What happens

In a window with little in it, after the window is made taller and then shorter, the console goes on
drawing in rows of its buffer which are below the part it shows. The toolbar, and sometimes the
prompt, cannot be seen until there is enough output to fill the window. In one such session the
window showed rows 1 to 30 of the buffer, and the toolbar was on row 38.

#### Measured

Sessions in which it happened, each with five resizes, in the classic console on Windows 11:

| Rendering                                  | Sessions        |
| ------------------------------------------ | --------------- |
| Reserved, at `5459941d`, two runs          | 4 and 6 of 30   |
| Reserved, with the four fixes, and without | 2 of 12 in each |
| Legacy, in the two trees of the row above  | 0 of 24         |

Taking the rows again as each prompt begins, which is new in the PR, makes no difference: 4 of 15
sessions with it and 3 of 15 without. Neither a key, nor Enter, nor setting the window to the
rectangle it already has (`SetConsoleWindowInfo`) brings the toolbar back.

#### Not known

The cause. #1815 lists faults of the same console which may be related: the toolbar's old row left
below the window after a resize in the pager, and the toolbar below the window after its corner was
dragged, the second in legacy rendering as well.

#### Done when

The cause is known and the toolbar and the prompt stay in view, or Stage 8 documents it with the
rest of what is not supported in this console.

#### The cause

conhost keeps two places in its buffer apart: the rows its window shows, and the rows which escape
sequences address. The second ends at what its source calls the virtual bottom. When a resize
rewraps the buffer, which a change of width does, `ResizeWithReflow` in
[`src/host/screenInfo.cpp`](https://github.com/microsoft/terminal/blob/main/src/host/screenInfo.cpp)
sets the virtual bottom to no less than the last row with anything on it. That row is the old
toolbar's, on what was the last row of the taller window, and the window does not follow. Everything
which cmd2 then draws at a row of the screen lands too far down.

It was read in the console itself: the window showed rows 0 to 29 of the buffer while `ESC[H` went
to row 8, and the toolbar was on row 37. Setting the window to the rectangle it already has does
nothing, because `SetViewport` returns at once if nothing changes, before it moves the virtual
bottom.

Legacy rendering moves the cursor by steps from where it is and not to a row of the screen. The fix
does not touch it, and whether it has the fault of #1815 for the same reason was not looked into.

#### The fix

`SetConsoleCursorPosition` has the window go to the rows which escape sequences address, and brings
the two together. `PhysicalTerminal.show_drawn_part()` calls it, through prompt-toolkit's
`win32_output.cursor_goto()`, with the position the cursor already has. That is done each time the
reserved rows are measured, which is as they are first taken and after every resize, and as they are
taken again for a prompt. Nothing changes where the two are together already, and an output without
a `win32_output`, on every other system, is left alone.

Dragging the corner of the window put the prompt and the toolbar out of view in 3 of 3 sessions
without the fix, and in none of 3 with it. The measurements are in section 3 of
[the Stage 8 record](2026-09-07-reserved-row-stage-notes/2026-12-24-stage8-qualification.md). The
tests are `TestClassicConsoleWindow` in `tests/toolbar/test_terminal_display.py`, and one on
prompt-toolkit's own classes in `tests/toolbar/test_prompt_toolkit_contracts.py`.
