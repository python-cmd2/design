# Textual-hosted bottom toolbar: prototype notes (2026-11-15)

Third approach to Issue #1743, asked for by the maintainer as an exploration. Branch
`textual_toolbar_prototype` (local, off `main` at `0047276a`), one commit `67ca1c7a`.
Not pushed. Scenario and logs: `toolbar-flicker-harness/terminals/textual_scenario.py`,
`runs/20261115-textual-prototype/`.

## Shape

`cmd2.textual_toolbar.run(MyApp)` in place of `MyApp().cmdloop()`. The first process starts a
Textual app (the host) which owns the terminal: textual-tty's `Terminal` widget with a `Static`
docked below it. The host runs the same program again (`sys.orig_argv`) inside the emulator
with `CMD2_TEXTUAL_TOOLBAR=<unix socket path>` in its environment. In that child, `run()`
builds the app, cmd2 gives prompt-toolkit no toolbar, and a thread sends
`get_bottom_toolbar()` rendered to ANSI text, as JSON lines, whenever it changes (every
`refresh_interval`, and at once when a command starts or ends). The host turns it into Rich
text. A socket rather than the window title the embed example uses: a thread writing escape
sequences into the terminal's stream would interleave with command output.

Things learned building it: bittty copies `os.environ` when it is first imported, so the
variable must be set before importing textual-tty; it starts the child with `subprocess.Popen`,
which closes other descriptors, hence a socket path and not an inherited descriptor; the
variable is removed from the child's environment once read so a nested cmd2 app is not hosted.

## Measured

- Scenario (22 checks): iTerm2 22, tmux macOS 22, tmux Linux 22, xterm Linux 22, Terminal.app
  20 (the two are that driver's: no bare keys, and one early sample).
- Toolbar on the bottom row in 76 of 76 intermediate screens during a command (pty + pyte);
  its row was rewritten 5 times in 3 s, only when its text changed.
- Startup to first prompt 0.31 s against 0.11 s plain. Idle: host 2.3% of a core and 63 MB,
  child 0.5% and 50 MB.
- `burst 20000`: 0.5 s in the child, on screen within 0.5 to 1.0 s.
- Works inside the pane: `less` via `ppaged`, `read_input`, tab completion, Ctrl-C, colors,
  Rich tables, resize while a command runs, a two-row toolbar (pane shrinks by a row).

## What it gives up

- No scrollback in the pane (bittty keeps none), and Textual uses the alternate screen, so
  nothing of the session is in the terminal's own scrollback during or after it.
- Ctrl-Z does nothing (the child is an orphaned process group). Ctrl-Q kills the host.
- Mouse: Textual takes it, so the terminal's own selection needs the modifier key.
- POSIX only (textual-tty cannot pass arguments on Windows). Two more dependencies, both
  young: textual-tty 0.4.0, bittty 0.1.4. Output passes through a second terminal emulator.
- The program runs twice (host process, then child); `run()` keeps app construction to the
  child, but anything at module import runs in both.

## Size

About 290 lines in `cmd2/textual_toolbar.py`, one changed condition in `cmd2.py`.

## Scrollback in the pane (same day, commit after `67ca1c7a`)

Asked: how hard is scrollback inside the emulator? Answer: about 110 lines in the host, an
afternoon, done as a spike and it works.

- **Upstream:** textual-tty 0.4.0 has none (its only open issue, #1, asks for it; no reply).
  It pins `bittty<0.2`. bittty 0.3.1 has begun its own scrollback (`terminals/scrollback.py`,
  events for rows scrolled off), which the widget does not use yet.
- **How:** `scrollback_terminal_class()` subclasses `Terminal`. It wraps `board.blitter.scroll`
  on the instance, the one place the emulator scrolls, and keeps the rows leaving the top of
  the primary screen (`scroll_top == 0`, full width, not the alternate screen) in a deque of
  10,000. `render_line` draws kept rows when `back > 0`; `_tick` repaints everything while
  looking back; the wheel and Shift+PageUp/PageDown/Home/End move the view; any other key
  returns to the bottom; the host appends "[N of M rows back]" to the toolbar. On shrink it
  moves the rows above the cursor into the scrollback, since bittty cuts from the bottom.
- **Measured:** 25-check scenario (`terminals/textual_scrollback.py`): iTerm2, tmux macOS,
  tmux Linux, xterm Linux all 25. All 200 rows of a command reachable; view holds still while
  output continues; `less -X` rows are kept (primary screen, as in any terminal), `less` on
  the alternate screen is not; keeping rows costs nothing measurable (30,000 lines in 0.75 s).
- **Not done:** selection while looking back; reflow on width change; ED 3; pulling rows back
  when the pane grows; a scrollbar. Shift+PageUp may never reach the app: iTerm2 and others
  use it for their own scrollback, so the wheel is the dependable way (keys were injected as
  escape sequences in the tests, not pressed).
- **Fragility:** uses non-public parts of both libraries (`blitter.scroll`, `current_buffer.grid`,
  `Monitor._dirty`, `_sync`, `_to_rich`, `Terminal._wheel`). A bittty upgrade would likely
  break it, and the proper home for this is upstream.
- **Still impossible in this design:** the real terminal's own scrollback. Textual owns the
  screen; nothing the program prints is ever written to the terminal as scrolling text.

## Where it is documented (2026-11-15)

- **#1816** (draft, not for merge): branch `textual_toolbar_prototype`, the in-cmd2 prototype with
  scrollback and tests, and the comparison with #1745 and the reserved-row line. To be closed
  once #1743 is settled.
- **#1817**: branch `textual-tty-toolbar-example`, `examples/textual_tty_toolbar.py`, a
  self-contained sibling of `textual_tty_embed.py` with nothing under `cmd2/` changed and no
  scrollback, plus a section in `docs/examples/embedding_in_textual.md`. The socket path is
  passed on the command line (`--cmd2-only --toolbar-socket PATH`), which avoids the
  environment-variable subtleties of the prototype. A failed application stays on screen
  until Ctrl-Q. Scenario (`TEXTUAL_EXAMPLE=examples/textual_tty_toolbar.py`): 23 of 23 in
  iTerm2, tmux macOS, tmux Linux and xterm.
- The maintainer's view: clean and flicker-free, but not to be advocated: no native
  scrollback, no Windows, two young dependencies.
