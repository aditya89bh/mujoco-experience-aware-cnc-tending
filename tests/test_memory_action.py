"""Recovery action representation."""

import pytest

from cnc_tending.memory.action import ActionRepresentation, represent
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import variant


def test_reroute_representation() -> None:
    proposal = Proposal(A.REPLAN, "blocked", {"mode": "reroute", "raise_m": 0.05})
    action = represent(proposal)
    assert action.variant == variant(proposal)        # same key as Phase 5 history
    assert action.target == "machine_entry"
    assert dict(action.settings)["planner"].startswith("rrt-connect")
    assert ActionRepresentation.from_dict(action.to_dict()) == action
    again = action.proposal("from memory")
    assert again.action is A.REPLAN and again.parameters == proposal.parameters


def test_settings_record_speed_and_force() -> None:
    assert dict(represent(Proposal(A.RETRY_GRASP, "")).settings)[
        "gripper_force_n"] == 20.0
    assert dict(represent(Proposal(A.RETRY_CLAMP, "")).settings)[
        "clamp_force_n"] == 200.0
    careful = represent(Proposal(A.REPLAN, "", {"mode": "transport"}))
    assert dict(careful.settings)["max_tcp_speed_m_s"] < 0.5


@pytest.mark.parametrize("value", [object(), [1], float("nan"), True])
def test_non_data_parameters_rejected(value: object) -> None:
    with pytest.raises(ValueError):
        represent(Proposal(A.REPLAN, "", {"x": value}))  # type: ignore[dict-item]


def test_unknown_action_rejected() -> None:
    with pytest.raises(ValueError):
        ActionRepresentation("teleport", "motion", "teleport()", (), (), "part", ())
