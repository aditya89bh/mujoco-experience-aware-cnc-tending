"""No ground truth leaks from the failure framework into the controller.

The controller (task sequencing, motion, the machine controller and the
observation layer) must decide only from what a real cell could sense.
These tests check that structurally: no controller module imports the
failure package, observations carry no injection labels, and no
injection changes the controller's own world model, calibration or
ratings, only the simulated plant.
"""

import ast
from dataclasses import fields
from pathlib import Path

import numpy as np
import pytest
from failure_helpers import armed, cell

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.tending.observations import Observation, observe

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "cnc_tending"
CONTROLLER_PACKAGES = ("tending", "manipulation", "machine", "robot", "fixtures",
                       "environment")
SETUP_SCENARIOS = (FailureId.F01, FailureId.F02, FailureId.F03, FailureId.F04,
                   FailureId.F07, FailureId.F08, FailureId.F09, FailureId.F11,
                   FailureId.F13)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_the_import_scan_sees_failure_imports() -> None:
    # Control for the scan below: a module that does import the framework.
    found = _imports(PACKAGE / "failures" / "scenarios" / "__init__.py")
    assert "cnc_tending.failures.engine" in found


@pytest.mark.parametrize("package", CONTROLLER_PACKAGES)
def test_controller_code_never_imports_the_failure_framework(package: str) -> None:
    modules = sorted((PACKAGE / package).rglob("*.py"))
    assert modules
    for module in modules:
        leaked = {name for name in _imports(module)
                  if name.startswith("cnc_tending.failures")}
        assert not leaked, f"{module.relative_to(PACKAGE)} imports {leaked}"


def test_observations_carry_no_injection_labels() -> None:
    names = {f.name for f in fields(Observation)}
    assert not {n for n in names
                if any(word in n for word in ("inject", "failure", "scenario",
                                              "severity", "cause"))}
    c, _, _ = armed(FailureId.F05, Severity.HIGH)
    summary = observe(c).summary()
    assert set(summary) == names - {"arm_q"}
    assert "F05" not in repr(summary)


@pytest.mark.parametrize("failure", SETUP_SCENARIOS)
def test_injections_change_the_plant_not_the_controller_world_model(
        failure: FailureId) -> None:
    part = "billet"
    nominal = cell(part)
    c, injector, _ = armed(failure, Severity.HIGH, part)
    assert injector.log.injections[0].activated
    checker, reference = c.robot.checker.model, nominal.robot.checker.model
    for name in ("geom_pos", "geom_size", "geom_friction", "body_pos",
                 "actuator_forcerange", "bvh_aabb"):
        assert np.array_equal(getattr(checker, name), getattr(reference, name)), name
    assert c.vise == nominal.vise
    assert c.machine._fixture == nominal.machine._fixture
    assert c.machine.rated_clamp_force_n == nominal.machine.rated_clamp_force_n
    assert c.machine.settings == nominal.machine.settings
    injector.finish()
