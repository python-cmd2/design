"""Checks on the documents themselves: their links, their tables, and what must not be in them.

Formatting and spelling are checked by the hooks. These are the things a formatter cannot see: a link which points at
nothing, a table which GitHub will not draw as one, and a path which names somebody's home directory.

Each check is a function which returns what it found, and is tested twice: against every document, where it must find
nothing, and against a small document with the fault in it, where it must find the fault. A check which cannot fail
establishes nothing.
"""

import re
import subprocess
from pathlib import Path

import pytest

REPOSITORY = Path(__file__).resolve().parent.parent

#: Documents which older documents link to and which were never kept. A link to one of these is known to be dead.
#: Nothing new should be added here: a document which links to another should be committed with it.
NOT_KEPT = {
    "2026-09-06-candidate-b-scroll-region-spike.md",
    "2026-09-06-real-terminal-scrollback-procedure.md",
    "2026-09-06-reserved-row-handoff.html",
    "2026-09-06-toolbar-flicker-stage2-findings.md",
    "2026-09-07-reserved-row-spec-review-2.md",
    "2026-09-07-reserved-row-spec-review-response.md",
    "2026-09-07-reserved-row-spec-review.md",
}

LINK = re.compile(r"(?<!\!)\[(?:[^\]\[]|\[[^\]]*\])*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
CODE_SPAN = re.compile(r"`[^`]*`")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
# Written in pieces so that this file does not itself contain what it looks for.
HOME_DIRECTORY = re.compile("/" + "Users/[A-Za-z]|/" + "home/(?!runner/)[a-z]|[A-Z]:" + r"\\" + "Users" + r"\\")


def tracked(*suffixes: str) -> list[Path]:
    """Return the files git tracks, or would track, which end in one of the suffixes."""
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=REPOSITORY,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    return [REPOSITORY / name for name in listed if name.endswith(suffixes) and (REPOSITORY / name).is_file()]


def lines_outside_code_blocks(document: Path) -> list[tuple[int, str]]:
    kept = []
    in_block = False
    for number, line in enumerate(document.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_block = not in_block
        elif not in_block:
            kept.append((number, line))
    return kept


def dead_links(document: Path) -> list[str]:
    """Return the relative links in a document whose target is not there."""
    dead = []
    for number, line in lines_outside_code_blocks(document):
        for match in LINK.finditer(CODE_SPAN.sub(lambda span: " " * len(span.group()), line)):
            target = match.group(1)
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#"):
                continue
            path = target.split("#", 1)[0]
            if not (document.parent / path).exists() and Path(path).name not in NOT_KEPT:
                dead.append(f"line {number}: {target}")
    return dead


def cells(row: str) -> int:
    text = row.strip().removeprefix("|")
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    return len(UNESCAPED_PIPE.split(text))


def malformed_tables(document: Path) -> list[str]:
    """Return the rows of a document's tables which have a different number of cells from their header.

    A pipe in a cell divides it unless it is written with a backslash, even inside a code span.
    """
    wrong = []
    lines = lines_outside_code_blocks(document)
    index = 0
    while index + 1 < len(lines):
        number, line = lines[index]
        rule = lines[index + 1][1]
        if "|" not in line or "-" not in rule or not TABLE_RULE.match(rule):
            index += 1
            continue
        width = cells(line)
        if cells(rule) != width:
            wrong.append(f"line {number}: the rule under the header has {cells(rule)} cells and the header {width}")
        index += 2
        while index < len(lines) and "|" in lines[index][1] and lines[index][1].strip():
            if cells(lines[index][1]) != width:
                wrong.append(f"line {lines[index][0]}: {cells(lines[index][1])} cells, and the header has {width}")
            index += 1
    return wrong


def home_directories(path: Path) -> list[str]:
    """Return the lines of a file which name somebody's home directory."""
    return [
        f"line {number}: {line.strip()[:80]}"
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
        if HOME_DIRECTORY.search(line)
    ]


DOCUMENTS = tracked(".md")
TEXT = tracked(".md", ".py", ".json", ".toml", ".yml", ".yaml", ".sh", "Dockerfile", "Makefile")


def relative(path: Path) -> str:
    return str(path.relative_to(REPOSITORY))


def test_there_are_documents_to_check() -> None:
    assert len(DOCUMENTS) > 10


@pytest.mark.parametrize("document", DOCUMENTS, ids=relative)
def test_links_to_other_files_resolve(document: Path) -> None:
    assert not dead_links(document)


@pytest.mark.parametrize("document", DOCUMENTS, ids=relative)
def test_tables_have_the_same_number_of_cells_in_every_row(document: Path) -> None:
    assert not malformed_tables(document)


@pytest.mark.parametrize("path", TEXT, ids=relative)
def test_nothing_names_a_home_directory(path: Path) -> None:
    """Write ``~``. A path under somebody's home directory is of no use to anybody else, and names them."""
    assert not home_directories(path)


# The checks themselves.


def test_a_dead_link_is_found(tmp_path: Path) -> None:
    (tmp_path / "there.md").touch()
    document = tmp_path / "document.md"
    document.write_text(
        "See [this](there.md), [a section](there.md#part), [the web](https://example.com) and [that](gone.md).\n"
        "A link in code is not one: `[x](nowhere.md)`.\n"
        "```\n[y](also-nowhere.md)\n```\n"
        "One which was never kept is known: [the review](2026-09-07-reserved-row-spec-review.md).\n"
    )
    assert dead_links(document) == ["line 1: gone.md"]


def test_a_pipe_which_is_not_escaped_is_found(tmp_path: Path) -> None:
    document = tmp_path / "document.md"
    document.write_text(
        "| Name | Type |\n"
        "| --- | --- |\n"
        "| good | `int \\| None` |\n"
        "| bad | `int | None` |\n"
        "\n"
        "| A | B |\n"
        "| --- | --- | --- |\n"
        "| 1 | 2 |\n"
    )
    assert malformed_tables(document) == [
        "line 4: 3 cells, and the header has 2",
        "line 6: the rule under the header has 3 cells and the header 2",
    ]


def test_a_home_directory_is_found(tmp_path: Path) -> None:
    listing = tmp_path / "notes.md"
    listing.write_text(
        "~/src/python/cmd2 is fine\n"
        "/"
        "Users/somebody/src/python/cmd2 is not\n"
        "/"
        "home/somebody/cmd2 is not\n"
        "/"
        "home/runner/work/design is what a GitHub runner prints\n"
        "C:"
        "\\Users\\somebody\\cmd2 is not\n"
    )
    assert [found.split(":")[0] for found in home_directories(listing)] == ["line 2", "line 3", "line 5"]
