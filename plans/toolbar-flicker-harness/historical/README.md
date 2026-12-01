# Immutable historical records

Frozen copies of code the Stage 2a change removed. They exist so results recorded against them stay
interpretable, and so the acceptance gate is not stranded by the deletion.

**Do not edit these, and do not import them.** They are records, not a second mechanism.

| File                                              | What it is                                                                                                                                                                                                                                                                                                     |
| ------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `scroll_region_stage0_with_reservedbottomrows.py` | `cmd2/scroll_region.py` as of `reserved_row_toolbar`, including the `ReservedBottomRows` context manager Stage 2a deleted. It installed bounded erases by assigning over the backend's bound methods, froze the terminal height at construction, and claimed DL was unconditionally safe as an ED replacement. |
| `pinned_stage0_reservedbottomrows.py`             | The Stage 0 prototype driving that context manager, which paints the marker once and never repaints. Superseded by `../pinned.py`, which drives the production adapter.                                                                                                                                        |

The active `../pinned.py` runs the same scenario through `cmd2.terminal_display` and
`cmd2.reserved_output`, so a passing static-marker gate is now evidence about shipped code rather
than about a spike.
