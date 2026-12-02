"""All recovery-capable controllers share one action space.

For every observed condition, the memory policies propose exactly the
reactive policy's actions and parameters (only the order may differ),
whatever their memory says.
"""

import random

import pytest
from memory_helpers import context, observation

from cnc_tending.failures.symptoms import SymptomKind as S
from cnc_tending.memory.action import represent
from cnc_tending.memory.compatibility import PARAMETER_BOUNDS
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.hybrid_policy import HybridMemoryPolicy
from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.outcome import ActionLevel, ActionOutcome
from cnc_tending.memory.snapshot import after_action, snapshot
from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.fixture import ENTRY_RAISES_M
from cnc_tending.recovery.reactive import ReactivePolicy, variant
from cnc_tending.recovery.safety import PartControl

CONTEXTS = {
    "failed_acquisition": context("acquire_workpiece", "grasp failed",
                                  (S.FINGER_CONTACT_MISSING,),
                                  observation(finger_forces_n=(0.0, 0.0),
                                              part_supports=("input_tray",)),
                                  part_control=PartControl.SUPPORTED),
    "unstable_grasp": context("transport_to_machine", "slipped", (S.IN_HAND_SLIP,)),
    "blocked_motion": context(),
    "insufficient_clamp": context("clamp", "jaw forces low", (S.CLAMP_FORCE_LOW,),
                                  observation(vise_state="clamped",
                                              machine_state="loaded"),
                                  seated=True, part_control=PartControl.CLAMPED),
    "machine_unavailable": context("prepare_machine", "machine not ready",
                                   (S.MACHINE_REJECTED,),
                                   observation(machine_state="fault")),
}


def memory_for(ctx: RecoveryContext, seed: int) -> list[RecoveryExperience]:
    """Random outcomes for every action on offer, recorded in ``ctx``."""
    rng = random.Random(seed)
    before = snapshot(ctx)
    out = []
    for i in range(30):
        proposal = rng.choice(list(ReactivePolicy().propose(ctx)))
        ok = rng.random() < 0.5
        out.append(RecoveryExperience(
            ExperienceIdentity.create(f"ep-{seed}-{i}", 0, "fixture", "cfg", 1.0),
            before, represent(proposal),
            ActionOutcome(ActionLevel.VERIFIED if ok else ActionLevel.COMPLETED, ok,
                          "x" if ok else "", "fixture", 1.0),
            after_action(ctx.stage, ctx.observation, ctx.safety)))  # type: ignore[arg-type]
    return out


@pytest.mark.parametrize("name", sorted(CONTEXTS))
@pytest.mark.parametrize("policy", [StructuredMemoryPolicy, HybridMemoryPolicy])
def test_memory_policies_offer_exactly_the_reactive_actions(name: str,
                                                            policy: type) -> None:
    ctx = CONTEXTS[name]
    reactive = sorted(variant(p) for p in ReactivePolicy().propose(ctx))
    assert reactive, name
    for seed in range(5):
        proposals = policy(memory_for(ctx, seed)).propose(ctx)
        assert sorted(variant(p) for p in proposals) == reactive


def test_parameter_ranges_are_the_validated_ones() -> None:
    assert PARAMETER_BOUNDS["raise_m"] == (min(ENTRY_RAISES_M), max(ENTRY_RAISES_M))
