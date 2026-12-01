# AGENTS.md

Guidance for AI coding agents working in this repository. `CLAUDE.md` imports this file, so there is
one set of instructions whichever agent reads them.

## What this repository is

The design documents for [cmd2](https://github.com/python-cmd2/cmd2): design specifications in
`specs/`, implementation plans in `plans/`, and the notes written while a plan's stages were carried
out. The cmd2 code is in another repository, usually checked out beside this one at `../cmd2`.
Nothing here is shipped to users.

The one body of code here is the toolbar test harness, `plans/toolbar-flicker-harness/`. It is here
because the toolbar's plans and stage notes rest on its measurements.

Read `README.md` first. It has the layout, the naming rules and the conventions.

## The workflow: Superpowers

The documents here are written, reviewed, revised and acted on with the
[Superpowers](https://github.com/obra/superpowers) skills. Use them, and put what they produce here
and not where a skill would put it by default:

| Step                                          | Skill                                                                              | Where the result goes                                                        |
| --------------------------------------------- | ---------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Work out what is wanted, and write the design | `brainstorming`                                                                    | `specs/YYYY-MM-DD-subject-design.md`                                         |
| Turn an approved design into a plan           | `writing-plans`                                                                    | `plans/YYYY-MM-DD-subject-implementation-plan.md`                            |
| Carry the plan out, in the cmd2 repository    | `executing-plans` or `subagent-driven-development`, with `test-driven-development` | Code in cmd2; notes on each stage in `plans/YYYY-MM-DD-subject-stage-notes/` |
| Review, and answer a review                   | `requesting-code-review`, `receiving-code-review`                                  | Changes to the document reviewed                                             |
| Before saying something is done               | `verification-before-completion`                                                   |                                                                              |

- A skill's default location for a design or a plan is inside the project it is about
  (`docs/superpowers/...`). **For cmd2 work it is this repository instead.** The cmd2 repository's
  own instructions say the same.
- A design is approved by the maintainer before a plan is written from it, and a plan before it is
  carried out. Do not skip a step because the next one looks obvious.
- When a review comes back, check each point against the code or by running something before
  accepting or rejecting it, and say which you did. Then change the document. Do not keep a log of
  review rounds in the document: put the decision and its reason where it belongs.
- A document says what was actually run and what was seen, with the platform and versions, and says
  plainly what was not verified.

## Commands

Everything runs through uv. Never `pip install`.

```sh
make install   # create the environment, install the Git hooks and Prettier (one time)
make check     # lock file, prek (ruff, Prettier, typos, general checks), ty
make test      # pytest: the checks on the documents, and the harness's own tests
make format    # ruff format, then Prettier
make help      # list all targets
```

`make check` and `make test` must both pass before a commit. Run one test with
`uv run pytest tests/test_documents.py -k links`.

## Writing documents

- Markdown, wrapped at 100 characters. Prettier does the wrapping and aligns tables: run
  `make format`, do not align by hand.
- Name a file `YYYY-MM-DD-subject.md` for the day it was begun.
- Link to another document by its path relative to the file which links to it. A test fails on a
  link to a file which is not there. When you move or rename a file, fix every link to it in the
  same change.
- In a table, write a `|` inside a cell as `\|`, even inside a code span. Otherwise it divides the
  cell. A test fails on a row whose cells do not match its header.
- Never write a path which names a home directory, in a document or in code: write `~`, or take the
  path from the environment. A test fails on one. Nothing private goes in at all: no credentials, no
  personal details.
- Do not rewrite an older document to match the present. Add what changed, or say at its top what
  replaced it.

## The test harness

`plans/toolbar-flicker-harness/README.md` says what each file is. What matters when changing it:

- **It is a measuring instrument. A change which alters what it measures makes every recorded result
  incomparable.** Change behavior only when that is the task, and say so.
- After any change to `obs.py` or `controls.py`, the controls must pass and every control must still
  fail under its own mutation. `make test` checks both. `mutations.py` finds the code to mutate by
  its text, so a change of layout in `obs.py`, the formatter's included, can stop a mutation
  applying; a test fails when one's target is gone.
- `historical/` is kept as it was. Do not format, lint or fix it.
- `runs/` is where the harness writes the record of each run, and git ignores it. Only a
  `result.json` which a document links to is committed, with `git add -f`.
- No script may name a path on one machine. `cmd2_checkout.py` says which cmd2 checkout and
  interpreter a run uses: the `CMD2_REPO` and `CMD2_PYTHON` environment variables, else the checkout
  cmd2 was imported from, else `../cmd2`.
- `make test` does not drive a terminal or a cmd2 application. To check that the gates still work
  after a change, run them against a cmd2 checkout as the harness's README shows, and say that you
  did.
- The harness is type checked against the cmd2 commit recorded in `uv.lock`, from the
  `reserved_row_toolbar` branch. Move it on with `uv lock --upgrade-package cmd2`.
- Ruff holds the harness to what the cmd2 repository asks of its own tests (`ruff.toml`). Do not
  silence a finding without a reason beside it.

## Commits

- Commit or push only when asked.
- Never add "Co-Authored-By" lines. Do not put AI attribution or a session link in a commit message,
  a pull request, or any other Git metadata.
- A commit message says what changed and why, in sentences.
