# Stage 1 — CLOSED

2026-09-09 · branch `bounded-erase-output` · probe `scripts/toolbar_inventory.py` (`a8c60cdb`)
Evidence: PR #1751 comments, artifacts archived alongside this file.

Stage 1 was open on Windows evidence alone. W1 and W2 have now been run on the fixed probe and both
pass. **Stage 1 closes; Stage 2a is unblocked.**

## Results

| #   | Environment                             | Backend                           | Geometry               | Result   |
| --- | --------------------------------------- | --------------------------------- | ---------------------- | -------- |
| —   | iTerm2 3.6.11, bare (macOS 26.6.2)      | `Vt100_Output` / `Vt100Input`     | 66x230, region `1;65r` | **PASS** |
| W1  | Windows Terminal (Win 11 26200)         | `Windows10_Output` / `Win32Input` | 21x92, region `1;20r`  | **PASS** |
| W2  | Git Bash / mintty, `MSYSTEM=CLANGARM64` | `Windows10_Output` / `Win32Input` | 25x156, region `1;24r` | **PASS** |

Console modes match before/after on both Windows runs (`0x0007`, VT processing on) — the probe
restored everything it changed. Reported verbatim: "Everything looked fine" for both.

### Split delegation, confirmed on real hardware

Both Windows runs show the delegation the design assumed but had never observed:

```
delegate::erase_down  ->  prompt_toolkit.output.vt100.Vt100_Output
delegate::get_size    ->  prompt_toolkit.output.win32.Win32Output
delegate::flush       ->  prompt_toolkit.output.windows10.Windows10_Output
```

Geometry comes from the native Win32 side while rendering goes out over VT, on one object.
`viewport_differs_from_buffer: False` on both — the backing buffer matched the viewport, so the
taller-buffer hazard did not arise in these runs and remains untested rather than ruled out.
`rows_below_cursor_position` returned 1 (WT) and 18 (Git Bash), i.e. it _is_ implemented on Windows
where it raises `NotImplementedError` on Vt100.

### Superseded runs

The first Windows round (PR comments, earlier that morning) failed: no bar was ever visible and
scrollback was interleaved. That was the probe's own defect — it buffered the entire run and flushed
once, painting everything as a single repaint, so nothing scrolled and the bar was never drawn where
it could be seen. Fixed in `a8c60cdb` (per-line flush plus `--delay`). Those earlier artifacts
qualify nothing.

Conhost (W4) additionally showed the marker leaving the bottom row during the run. W4 is record-only
— the compatibility fallback covers it — and it has not been re-run on the fixed probe.

## Known limitation: the bar is not pinned during scrollback

Observed on every terminal, POSIX and Windows: scrolling up while the probe runs moves the bar out
of view instead of holding it at the bottom.

This is not a defect and is not fixable within the design. Scrolling up moves the _terminal's_ view
into its scrollback buffer. An application has no way to paint into that view — it is not told the
user scrolled, cannot query it, and has no escape sequence that addresses it. The reserved row is a
viewport row, and the only way it could stay visible over history is if it had been written into the
scrollback buffer — which is precisely the hard failure check 4 exists to catch. The property that
makes the design correct and the property being asked for are the same property in opposite
directions.

The alternatives, and why neither is taken:

- **Alternate screen** (what `less` and `vim` use) pins everything, because there is no scrollback
  at all — scrolling up does nothing. That destroys the history preservation this entire body of
  work exists to provide.
- **Terminal-native status lines** — the tmux status line, the iTerm2 status bar, xterm's DECSSDT —
  are owned by the terminal, so they do persist. None is portable: Windows Terminal and mintty have
  no equivalent, and each requires configuration outside the application.

Worth documenting as expected behaviour in the toolbar docs.

## What remains untested

| Item                                             | Status                                           |
| ------------------------------------------------ | ------------------------------------------------ |
| Conhost (W4) on the fixed probe                  | not re-run; record-only, fallback approved       |
| Backing buffer taller than viewport              | not exercised — both Windows runs had them equal |
| First placement over a populated terminal (§5.4) | needs the integrated implementation              |
| Resize under a live application                  | Stage 4                                          |
| Terminal.app / gnome-terminal / xterm            | unrun, not gating                                |
