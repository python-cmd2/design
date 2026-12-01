"""The controls are themselves checked: each must fail when the fault it exists to catch is put into `obs.py`.

`mutations.py` puts each fault in by replacing a piece of `obs.py`'s text, runs the controls in a fresh process, and
puts the file back. These tests run it, and check first that every piece of text it looks for is still there: a
formatter which re-lays-out `obs.py` can move one, and then that mutation is silently never applied.
"""

import subprocess
import sys
from pathlib import Path

import mutations
import pytest

HARNESS = Path(mutations.__file__).resolve().parent


@pytest.mark.parametrize("mutation", mutations.MUTATIONS, ids=lambda mutation: f"{mutation[0]}: {mutation[1]}")
def test_mutation_target_is_in_the_observer(mutation) -> None:
    _name, _claim, find, replace = mutation
    if find is None:
        pytest.skip("this control has no mutation; mutations.py reports it as not applicable")
    assert replace is not None
    assert find in mutations.OBS.read_text()


def test_every_control_fails_under_its_own_mutation() -> None:
    before = mutations.OBS.read_bytes()
    result = subprocess.run(
        [sys.executable, str(HARNESS / "mutations.py")], cwd=HARNESS, capture_output=True, text=True, check=False
    )
    assert mutations.OBS.read_bytes() == before, "mutations.py did not put obs.py back as it was"
    assert result.returncode == 0, result.stdout + result.stderr
    assert "NON-DISCRIMINATING" not in result.stdout
    assert "ERROR" not in result.stdout
