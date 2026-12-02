"""Selectable controllers on identical episode specifications."""

import json

from cnc_tending.failures.benchmark import FailureEpisodeSpec, run_episode
from cnc_tending.recovery.controller import controller


def test_fixed_and_reactive_controllers_run_the_same_episode() -> None:
    fixed = run_episode(FailureEpisodeSpec("F02", "medium", "billet", 0))
    reactive = run_episode(FailureEpisodeSpec("F02", "medium", "billet", 0,
                                              controller="reactive"))
    json.dumps(fixed), json.dumps(reactive)
    # Identical scenario activation; only recovery differs.
    assert fixed["evaluation"]["injection"] == reactive["evaluation"]["injection"]
    assert not fixed["success"] and fixed["recovery_events"] == []
    assert fixed["terminal"]["category"] == "safe_stop"
    assert reactive["success"] and reactive["resumed_from"] == ["acquire_workpiece"]
    assert reactive["terminal"]["category"] == "completed"
    assert [e["action"] for e in reactive["recovery_events"]] == ["retry_grasp"]


def test_the_fixed_controller_has_no_recovery_handler() -> None:
    assert controller("fixed") is None
    assert controller("reactive") is not None
