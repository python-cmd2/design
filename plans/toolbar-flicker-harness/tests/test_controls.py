"""The observer's own controls, run by pytest.

`controls.py` is the harness's test suite for `obs.py`: each control feeds the observer a byte stream and returns
"pass" or a reason. A measurement means nothing unless they all pass, so they run on every change.
"""

import controls
import pytest


@pytest.mark.parametrize("control", controls.CONTROLS, ids=lambda control: control.__name__)
def test_control_passes(control) -> None:
    assert control() == "pass"


def test_every_control_is_registered() -> None:
    """A control which is defined and left out of CONTROLS would never run, here or from the command line."""
    defined = {name for name, value in vars(controls).items() if name.startswith("control_") and callable(value)}
    registered = {control.__name__ for control in controls.CONTROLS}
    assert defined == registered
