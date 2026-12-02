"""Recovery action representation for experience records.

An action is stored as data: its identifier, the proposal's parameters
(strings and numbers only), the preconditions the safety supervisor
checks for it, what it targets, and the planner, speed and force
settings its shared primitive uses. Nothing executable is stored, and a
recorded action is never replayed: a policy can only propose the same
action again, which is replanned from the current state.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from cnc_tending.recovery.actions import RecoveryAction, describe
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.transport import CAREFUL_LIMITS

A = RecoveryAction
GRIPPER_FORCE_N = 20.0     # validated gripper force (Phase 3), never raised
VISE_RATED_N = 200.0       # rated vise force (Phase 3)

PRECONDITIONS: dict[RecoveryAction, tuple[str, ...]] = {
    A.RETRY_GRASP: ("part on a known support", "part not clamped",
                    "machine not machining"),
    A.REGRASP: ("part on a known support or held", "machine not machining"),
    A.STABILISE: ("robot not in contact with the world",),
    A.REPLAN: ("part held or the approach blocked", "machine not machining"),
    A.RESEAT: ("door open", "part on the fixture", "machine not machining"),
    A.RETRY_CLAMP: ("door open", "part seated", "robot clear of the vise"),
    A.RETRY_DOOR: ("robot clear of the door", "machine transition allowed"),
    A.WAIT_AND_REASSESS: ("robot at rest",),
    A.REOBSERVE: (),
    A.RETRACT: ("collision-free retreat path",),
}


def _target(action: RecoveryAction, parameters: Mapping[str, Any]) -> str:
    if action is A.REOBSERVE:
        return "fixture" if parameters.get("target") == "fixture" else "part"
    if action is A.REPLAN:
        return "machine_entry" if parameters.get("mode") == "reroute" else "transport"
    return {A.RETRY_GRASP: "part", A.REGRASP: "part", A.STABILISE: "held_part",
            A.RESEAT: "fixture", A.RETRY_CLAMP: "vise", A.RETRY_DOOR: "door",
            A.WAIT_AND_REASSESS: "machine", A.RETRACT: "home"}.get(action, "cell")


def _settings(action: RecoveryAction, parameters: Mapping[str, Any]
              ) -> dict[str, float | str]:
    motion = describe(action).kind.value == "motion" or action is A.REPLAN
    settings: dict[str, float | str] = {
        "planner": "rrt-connect, collision-checked" if motion else "none"}
    if action is A.REPLAN and parameters.get("mode") == "transport" \
            or action is A.STABILISE:
        settings["max_tcp_speed_m_s"] = CAREFUL_LIMITS.max_tcp_speed_m_s
    if action in (A.RETRY_GRASP, A.REGRASP, A.RESEAT):
        settings["gripper_force_n"] = GRIPPER_FORCE_N
    if action is A.RETRY_CLAMP:
        settings["clamp_force_n"] = VISE_RATED_N
    return settings


def _clean(parameters: Mapping[str, Any]) -> tuple[tuple[str, float | str], ...]:
    cleaned = []
    for key, value in sorted(parameters.items()):
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            raise ValueError(f"parameter {key!r} must be a number or a string")
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"parameter {key!r} must be finite")
        cleaned.append((str(key), float(value) if isinstance(value, int) else value))
    return tuple(cleaned)


@dataclass(frozen=True)
class ActionRepresentation:
    action: str
    kind: str
    variant: str
    parameters: tuple[tuple[str, float | str], ...]
    preconditions: tuple[str, ...]
    target: str
    settings: tuple[tuple[str, float | str], ...]

    def __post_init__(self) -> None:
        RecoveryAction(self.action)          # unknown actions are rejected
        _clean(dict(self.parameters))

    @property
    def recovery_action(self) -> RecoveryAction:
        return RecoveryAction(self.action)

    def proposal(self, rationale: str) -> Proposal:
        """The same action and parameters, as a fresh proposal."""
        return Proposal(self.recovery_action, rationale, dict(self.parameters))

    def to_dict(self) -> dict[str, Any]:
        return {"action": self.action, "kind": self.kind, "variant": self.variant,
                "parameters": dict(self.parameters),
                "preconditions": list(self.preconditions), "target": self.target,
                "settings": dict(self.settings)}

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> ActionRepresentation:
        return cls(str(raw["action"]), str(raw["kind"]), str(raw["variant"]),
                   _clean(raw["parameters"]), tuple(raw["preconditions"]),
                   str(raw["target"]), _clean(raw["settings"]))


def represent(proposal: Proposal) -> ActionRepresentation:
    parameters = _clean(proposal.parameters)
    joined = ",".join(f"{k}={v}" for k, v in sorted(proposal.parameters.items()))
    return ActionRepresentation(
        proposal.action.value, describe(proposal.action).kind.value,
        f"{proposal.action.value}({joined})", parameters,
        PRECONDITIONS.get(proposal.action, ()),
        _target(proposal.action, proposal.parameters),
        _clean(_settings(proposal.action, proposal.parameters)))
