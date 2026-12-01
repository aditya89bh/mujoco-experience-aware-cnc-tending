"""Machine-side faults (F11, F13, F15, F16) and their detection."""

import numpy as np
from failure_helpers import armed, cell

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.fixtures.vise import clamp_threshold_n, rated_clamp_force_n


def test_rated_clamp_force_comes_from_the_configuration() -> None:
    c = cell()
    assert rated_clamp_force_n(c.model) == 200.0
    assert c.machine.rated_clamp_force_n == 200.0


def test_f11_weakens_the_actuator_but_not_the_rating() -> None:
    c, injector, _ = armed(FailureId.F11, Severity.MEDIUM)
    jaw = c.model.actuator("jaw_position").id
    assert np.allclose(c.model.actuator_forcerange[jaw], (-100.0, 100.0))
    # The controller keeps judging the clamp against the vise's rating.
    assert c.machine.rated_clamp_force_n == 200.0
    assert clamp_threshold_n(c.model, c.machine.rated_clamp_force_n) == 100.0
    record = injector.log.injections[0]
    assert record.measurements["available_force_n"] == 100.0
    injector.finish()
    assert np.allclose(c.model.actuator_forcerange[jaw], (-200.0, 200.0))
