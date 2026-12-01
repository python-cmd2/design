# Stage 2a — adapter and geometry: complete, awaiting independent review

2026-09-09 · branch `stage2a-adapter-geometry` off `reserved_row_toolbar` · commit `612af359`

Stage 2a's gate is met. The plan requires this patch be reviewed independently before Stage 2b
begins, so nothing further has been started.

## What shipped

| File                                   | Role                                                                                                   |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `cmd2/terminal_display.py` (new)       | `Geometry`, `PhysicalTerminal`, `TerminalDisplay`                                                      |
| `cmd2/reserved_output.py` (new)        | `ReservedOutput(Output)`, the concrete adapter                                                         |
| `cmd2/scroll_region.py`                | `ReservedBottomRows` deleted (R1); pure helpers kept; the unconditional ED-equivalence claim corrected |
| `tests/test_terminal_display.py` (new) | 56 tests                                                                                               |
| `tests/test_reserved_output.py` (new)  | 56 tests                                                                                               |
| `tests/test_scroll_region.py`          | reduced to the pure sequence builders                                                                  |

Both new modules are at 100% line coverage. Full suite 2067 passed / 6 skipped; `make check` (ruff,
prettier, typos, ty, mypy --strict) and `make docs-test` clean.

## Gate evidence

**Static-marker gate, through the production adapter, at three geometries.** The harness no longer
drives a spike, so a pass is evidence about shipped code.

| Rows | Commands | Disappearances | Committed lines | Marker in history |
| ---- | -------- | -------------- | --------------- | ----------------- |
| 12   | 22       | 0              | 20/20           | 0                 |
| 24   | 34       | 0              | 32/32           | 0                 |
| 40   | 50       | 0              | 48/48           | 0                 |

**Both negative controls fail, for the right reason.** Confirmed from the raw pty stream, not just
the verdict — each starts the app cleanly (prompt present, no traceback) and then loses the marker:

- `pinned_negctl.py` (margins, no bounded erase) emits `\x1b[J` — ED ignores the margins.
- `pinned_negctl2.py` (bounded erase, no margins) emits `\x1b[r` then `\x1b[23M` — DL against the
  full screen.
- `pinned.py` emits `\x1b7\x1b[1;23r\x1b8` then `\x1b[23M`, and the marker survives.

**Seven designated mutations, each killed.**

| Mutation                                                 | Tests failed |
| -------------------------------------------------------- | ------------ |
| `usable_rows` subtracts the reservation twice            | 22           |
| Region sized from the already-shortened height           | 6            |
| One usable row clamped to `1;1r` instead of released     | 5            |
| Region anchored at row 2 with no coordinate translation  | 9            |
| `erase_down` uses ED instead of bounded DL               | 3            |
| `get_rows_below_cursor_position` forgets the reservation | 1            |
| Adapter reports the physical size to the application     | 7            |

Named §13.1 regressions present: `test_one_usable_row_releases_reservation`,
`test_reserved_output_preserves_existing_backend_methods`,
`test_windows_outer_output_owns_geometry_and_flush`, `test_cpr_uses_row_one_coordinate_contract`.

## Decisions a reviewer should look at

**Capability is exact class identity.** `Vt100_Output` and `Windows10_Output` are qualified by
fully-qualified name; everything else, including a subclass of a qualified backend, gets
compatibility rendering. This is the strict reading of §11 ("qualify explicitly or compatibility
mode") and it matches what the three qualified terminals actually select. The cost is that a
downstream subclass silently loses the feature.

**Alternate-screen handling is minimal, not the §9 handoff.** Entering restores full margins and
leaves the lease held; leaving re-measures and re-installs. Full buffer handoff is Stage 4.
Re-measuring rather than restoring the pre-handoff snapshot is deliberate: a program that resized
the window in between would otherwise pin the toolbar to a row that is no longer the bottom one.

**CPR validation is not here.** The adapter emits requests and the coordinate contract is tested,
but rejecting a reply from inside the reserved band belongs to the bridge in Stage 2b, as the plan
directs. `test_cpr_request_cannot_interleave_with_paint` is therefore absent — Stage 2a contains no
painter and no serialization to prove.

## Harness

`toolbar-flicker-harness/pinned.py` and both negative controls now drive
`TerminalDisplay`/`ReservedOutput`. Frozen copies of the deleted helper and the Stage 0 prototype
are in `toolbar-flicker-harness/historical/` with a README saying they are records, not a second
mechanism.

Notably shorter: the prototype had to assign over `get_size` by hand and had to do it _after_ sizing
the region from the true height, or prompt-toolkit drew over the pinned row. The adapter owns that
ordering, so the harness can no longer get it wrong.

## Not done, deliberately

- Stage 2b (painter, serializer, prepare/commit bridge, recovery) — gated on this review plus the
  focused recovery review.
- First placement over a populated terminal (§5.4) — needs the integrated implementation.
- Nothing is wired into toolbar rendering; there is still no user-visible change.
