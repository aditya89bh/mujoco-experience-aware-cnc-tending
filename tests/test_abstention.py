"""Every memory decision gets an explicit reason (decisions unchanged)."""

import json
from dataclasses import replace
from pathlib import Path

from memory_helpers import context, observation
from test_memory_policy_integration import HIGH
from test_memory_retrieval import REROUTE, stored

from cnc_tending.analysis.abstention import (
    REASONS,
    DiagnosticStructuredPolicy,
    aggregate,
)
from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.recovery.reactive import variant


def reason(memory, ctx=None) -> str:  # type: ignore[no-untyped-def]
    policy = DiagnosticStructuredPolicy(memory)
    policy.propose(ctx or context())
    return policy.explanations[-1].reason


def test_reasons_cover_the_pipeline() -> None:
    assert reason([]) == "memory_empty"
    assert reason([stored(HIGH, shape="cylinder", index=1)]) == (
        "no_compatible_experience")
    far = [stored(HIGH, index=i, part_position_m=(0.9, -0.1, 0.83)) for i in range(3)]
    assert reason(far) == "similarity_below_threshold"
    assert reason([stored(HIGH, index=1)]) == "insufficient_supporting_evidence"
    assert reason([stored(REROUTE, index=i) for i in range(3)]) == (
        "recommended_reactive_default")
    assert reason([stored(HIGH, index=i) for i in range(3)]) == (
        "recommended_alternative")
    mixed = [stored(HIGH, verified=i % 2 == 0, index=i) for i in range(4)]
    assert reason(mixed) == "conflicting_outcomes"
    assert reason([stored(REROUTE, verified=False, index=i) for i in range(3)]) == (
        "discouraged")


def test_diagnostics_do_not_change_decisions() -> None:
    memory = [stored(HIGH, index=i) for i in range(3)]
    plain = [variant(p) for p in StructuredMemoryPolicy(memory).propose(context())]
    diagnostic = DiagnosticStructuredPolicy(memory)
    assert [variant(p) for p in diagnostic.propose(context())] == plain
    explanation = diagnostic.explanations[0]
    assert explanation.compatible == 3 and explanation.admitted == 3


def test_feature_attribution_names_the_distance() -> None:
    near = stored(HIGH, index=1, seating_error_m=0.03)
    policy = DiagnosticStructuredPolicy([near])
    policy.propose(context(obs=observation(seating_error_m=0.0)))
    explanation = policy.explanations[0]
    assert explanation.dominant_features[0][0] == "fixture.seating_error_m"
    assert replace(explanation).reason in REASONS


def test_committed_reproduction() -> None:
    data = json.loads(Path("docs/data/phase6b_abstention_reasons.json").read_text())
    assert data["reproduces_original_decisions"] is True
    assert sum(data["reasons"].values()) == data["decisions"]
    assert aggregate([]) ["decisions"] == 0
