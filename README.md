# cmd2 design documents

Design specifications and implementation plans for [cmd2](https://github.com/python-cmd2/cmd2).

This repository holds the written thinking behind larger pieces of cmd2 work: what a change is for,
the approaches which were weighed, what was decided and why, how the work was staged, and what each
stage found. It holds no code. The code, the user documentation and the changelog are in the cmd2
repository.

Keeping these documents here, and not in the cmd2 repository, keeps working documents out of the
library's history and its releases, while still giving them a history of their own and a place where
they can be reviewed.

## What is here

| Directory | What it holds                                                                                                                                                                                |
| --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `specs/`  | Design specifications. One for each piece of work: the intent, the goals and non-goals, the constraints, the approaches considered, the design which was chosen, and how it is to be tested. |
| `plans/`  | Implementation plans. The notes written while a plan's stages were carried out, which say what each stage did and what evidence it left, are in a directory beside the plan.                 |

A file is named for the day it was begun and for its subject, `YYYY-MM-DD-subject.md`, so that a
directory lists in the order things happened. A specification and the plans which carry it out share
a subject and refer to each other. The notes of a plan's stages are kept together in a directory
named for the plan's day and subject, `YYYY-MM-DD-subject-stage-notes/`.

### Documents

| Work                                                                                                                   | Specifications                                                                                                                                                                              | Plans and records                                                                                                                                                                                                                                                                                                                                                                                                  |
| ---------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A bottom toolbar which stays on the screen without flickering                                                          | [Bottom toolbar flicker](specs/2026-09-06-toolbar-flicker-design.md), then [Persistent bottom toolbar through reserved terminal rows](specs/2026-09-06-reserved-row-toolbar-design-spec.md) | The [implementation plan](plans/2026-09-07-reserved-row-implementation-plan.md) and its [stage notes](plans/2026-09-07-reserved-row-stage-notes/); a [wrap-up plan](plans/2026-11-14-toolbar-wrap-up-plan.md); [notes on a prototype hosted in Textual](plans/2026-11-15-textual-toolbar-prototype.md); and a [handoff](plans/2026-12-01-windows-free-threaded-hang-handoff.md) about a test which hung on Windows |
| An example application with a built-in MCP server ([cmd2 issue 1852](https://github.com/python-cmd2/cmd2/issues/1852)) | [An example cmd2 application with a built-in MCP server](specs/2026-12-01-mcp-server-example-design.md)                                                                                     | Not yet written                                                                                                                                                                                                                                                                                                                                                                                                    |

### Reading the older documents

The documents dated up to 1 December 2026 were written before this repository existed, when they
were kept in a directory on their author's machine. They are here as they were written, apart from
formatting and three small corrections: a path which named a home directory is written with `~`, one
table cell had a `|` escaped so that its table renders, and a link from one document of this
repository to another points at where that document is now. So:

- A path such as `~/.superpowers/specs/...` or `~/.superpowers/plans/...` in one of them means
  `specs/...` or `plans/...` here. The toolbar's stage notes are one level further down, in
  `plans/2026-09-07-reserved-row-stage-notes/`.
- The plans for the toolbar refer to a test harness, `toolbar-flicker-harness`, and to the records
  of its runs. The harness is working material and not a design document, so none of it is in this
  repository.
- A path such as `~/src/python/cmd2` is a checkout of the cmd2 repository.
- A few links point to things which are not here: files of that harness, and the reviews of the
  reserved-row specification.

## Working on the documents

The only tooling is formatting and spell checking, so that a change to a document shows as a change
to its words and not to its layout.

You need [uv](https://docs.astral.sh/uv/), which runs [prek](https://github.com/j178/prek), and, to
format from an editor or with `make format`, [Node.js](https://nodejs.org/) with npm.

```sh
make install   # install the Git hooks, and Prettier for use by an editor (one time)
make check     # check the formatting and spelling of every file
make format    # format every file with Prettier
make help      # list all targets
```

`make check` runs the same hooks as the Git hooks and as the "Quality" workflow in GitHub Actions,
which runs on every pull request and on every push to `main`:

- [Prettier](https://prettier.io/) formats Markdown, YAML and JSON. Prose is wrapped at 100
  characters, as in the cmd2 repository.
- [typos](https://github.com/crate-ci/typos) checks spelling.
- A few general checks: files end with one newline, no trailing whitespace, no merge conflict
  markers, no private keys, and YAML, TOML and JSON which parse.

`make check` must pass before a change is committed.

The version of Prettier is set in two places, `.pre-commit-config.yaml` for the checks and
`package.json` for `make format` and editors. Change both together: two versions can lay the same
table out differently, and then the check and the format disagree.

In a table, write a `|` inside a cell as `\|`, even inside a code span. Otherwise it divides the
cell, and the table may not render.

## Conventions

- Markdown only. Code, test harnesses and their output belong elsewhere.
- Name a new file `YYYY-MM-DD-subject.md`, in `specs/` or in `plans/`.
- Put the notes of a plan's stages in `plans/YYYY-MM-DD-subject-stage-notes/`, beside the plan.
- Link to another document by its path from the document which links to it, so that the link works
  on GitHub.
- Nothing private goes in a document: no credentials, no personal details, and no path which names a
  person's home directory. Write `~`.

## License

The documents are under the [MIT License](LICENSE), as cmd2 is.
