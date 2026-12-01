"""The acceptance gate's check of committed history must reject damaged history.

`acceptance.py --self-test` applies each kind of damage to a sound transcript and requires the check to fail. The
gate drives a pseudo-terminal, so the module can only be imported where there is one.
"""

import sys

import pytest

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="the gate drives a pseudo-terminal, which Windows does not have"
)


def test_history_check_rejects_each_kind_of_damage(capsys: pytest.CaptureFixture[str]) -> None:
    import acceptance

    assert acceptance.self_test() == 0
    assert "WRONG" not in capsys.readouterr().out
