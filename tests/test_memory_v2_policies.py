"""structured-memory-v2 and hybrid-memory-v2."""

from dataclasses import replace

from memory_helpers import context
from test_memory_retrieval import REROUTE, stored
from test_memory_v2_calibration import HIGH, HIGH_V, LOW_V

from cnc_tending.memory.identity import ExperienceIdentity
from cnc_tending.memory.v2.policies import (
    HybridMemoryPolicyV2,
    StructuredMemoryPolicyV2,
)
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.reactive import variant
from cnc_tending.recovery.v2.coordinator import RecoveryCoordinatorV2
from cnc_tending.recovery.v2.reactive import ReactivePolicyV2


def unit(proposal, ok: bool, n: int):  # type: ignore[no-untyped-def]
    e = stored(proposal, verified=ok)
    return replace(e, identity=ExperienceIdentity.create(f"ep-{n}", 0, "r", "c", 1.0),
                   provenance={"configuration": f"cfg-{n}"})


def corpus():  # type: ignore[no-untyped-def]
    return ([unit(REROUTE, False, n) for n in range(3)]
            + [unit(HIGH, True, n) for n in range(3, 6)])


def test_recommends_and_demotes_only_offered_actions() -> None:
    policy = StructuredMemoryPolicyV2(corpus())
    ctx = context()
    offered = [variant(p) for p in ReactivePolicyV2().propose(ctx)]
    proposed = [variant(p) for p in policy.propose(ctx)]
    assert sorted(proposed) == sorted(offered)          # reorder only
    assert proposed[0] == HIGH_V
    assert proposed.index(LOW_V) > proposed.index("replan(mode=transport)")
    assert proposed[-1] == "escalate()"
    trace = policy.decision_traces()[0]
    assert trace["recommended"] == HIGH_V and LOW_V in trace["discouraged"]


def test_abstains_with_empty_or_thin_memory() -> None:
    ctx = context()
    reactive = [variant(p) for p in ReactivePolicyV2().propose(ctx)]
    assert [variant(p) for p in StructuredMemoryPolicyV2([]).propose(ctx)] == reactive
    thin = StructuredMemoryPolicyV2([unit(HIGH, True, 9)])
    assert [variant(p) for p in thin.propose(ctx)] == reactive
    assert thin.decision_traces()[0]["abstained"]


def test_hybrid_is_lexical_plus_structured_and_registered() -> None:
    hybrid = HybridMemoryPolicyV2(corpus())
    assert [variant(p) for p in hybrid.propose(context())][0] == HIGH_V
    for policy in (hybrid, StructuredMemoryPolicyV2(corpus())):
        handler = controller(policy.name, memory=policy)  # type: ignore[arg-type]
        assert handler is not None
        assert isinstance(handler.coordinator, RecoveryCoordinatorV2)


def test_remediation_excludes_evidence_from_changed_primitives() -> None:
    from cnc_tending.memory.v2.policies import stale
    from cnc_tending.recovery.actions import RecoveryAction as A
    from cnc_tending.recovery.policy import Proposal

    retry = unit(Proposal(A.RETRY_GRASP, ""), False, 1)
    assert stale(retry)
    assert not stale(replace(retry, provenance={"capabilities": "recovery-v2"}))
    assert not stale(unit(HIGH, False, 2))
    policy = StructuredMemoryPolicyV2([retry, *corpus()], exclude_stale=True)
    assert policy.excluded_stale == 1 and policy.version == "structured-memory-v2r"
    assert StructuredMemoryPolicyV2(corpus()).version == "structured-memory-v2"
