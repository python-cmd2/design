"""Which cmd2 checkout and interpreter the harness uses when it is not told."""

import sys
import types
from pathlib import Path

import cmd2_checkout
import pytest


@pytest.fixture
def no_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CMD2_REPO", raising=False)
    monkeypatch.delenv("CMD2_PYTHON", raising=False)


def fake_cmd2(monkeypatch: pytest.MonkeyPatch, checkout: Path, *, is_checkout: bool) -> None:
    """Make `import cmd2` give a module which claims to live in `checkout`."""
    package = checkout / "cmd2"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    if is_checkout:
        (checkout / ".git").mkdir()
    module = types.ModuleType("cmd2")
    module.__file__ = str(package / "__init__.py")
    monkeypatch.setitem(sys.modules, "cmd2", module)


def test_the_environment_variable_names_the_checkout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CMD2_REPO", str(tmp_path))
    assert cmd2_checkout.default_cmd2_repo() == str(tmp_path)


def test_a_tilde_in_the_environment_variable_is_expanded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CMD2_REPO", "~/somewhere/cmd2")
    assert cmd2_checkout.default_cmd2_repo() == str(Path.home() / "somewhere" / "cmd2")


@pytest.mark.usefixtures("no_overrides")
def test_the_checkout_cmd2_is_imported_from_is_the_one_measured(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake_cmd2(monkeypatch, tmp_path / "checkout", is_checkout=True)
    assert cmd2_checkout.default_cmd2_repo() == str((tmp_path / "checkout").resolve())


@pytest.mark.usefixtures("no_overrides")
def test_an_installed_cmd2_is_not_taken_for_a_checkout(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake_cmd2(monkeypatch, tmp_path / "site-packages", is_checkout=False)
    beside = cmd2_checkout.DESIGN_REPOSITORY.parent / "cmd2"
    assert cmd2_checkout.default_cmd2_repo() == str(beside)


def test_the_design_repository_is_two_levels_above_the_harness() -> None:
    assert (cmd2_checkout.DESIGN_REPOSITORY / "plans" / "toolbar-flicker-harness").resolve() == cmd2_checkout.HARNESS
    assert (cmd2_checkout.DESIGN_REPOSITORY / "README.md").exists()


def test_the_environment_variable_names_the_interpreter(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("CMD2_PYTHON", str(tmp_path / "python"))
    assert cmd2_checkout.default_cmd2_python(str(tmp_path)) == str(tmp_path / "python")


@pytest.mark.usefixtures("no_overrides")
@pytest.mark.parametrize("relative", [".venv/bin/python", ".venv/Scripts/python.exe"])
def test_the_checkout_s_own_environment_is_used(tmp_path: Path, relative: str) -> None:
    interpreter = tmp_path / relative
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()
    assert cmd2_checkout.default_cmd2_python(str(tmp_path)) == str(interpreter)


@pytest.mark.usefixtures("no_overrides")
def test_without_an_environment_the_running_interpreter_is_used(tmp_path: Path) -> None:
    assert cmd2_checkout.default_cmd2_python(str(tmp_path)) == sys.executable
