"""Why does memory abstain? An explanation for every memory decision.

``DiagnosticStructuredPolicy`` makes exactly the decisions of the frozen
structured-memory policy (it inherits them unchanged) and additionally
records, for each decision, the first applicable reason in this order:

- ``no_actionable_alternative``: only stopping was on offer;
- ``memory_empty``;
- ``no_compatible_experience``: the hard filter excluded everything (the
  rules that excluded experiences are counted);
- ``missing_or_invalid_features``: compatible experiences exist, but
  share too few valid features with the query to be compared;
- ``similarity_below_threshold``: compatible and comparable, but less
  similar than the threshold (the features that dominate the distance to
  the nearest one are recorded);
- ``conflicting_outcomes``: enough similar evidence, but successes do
  not dominate and nothing is clearly discouraged;
- ``insufficient_supporting_evidence``: similar evidence below the
  minimum support;
- ``insufficient_score_margin``: two well-supported actions too close;
- not abstentions: ``recommended_reactive_default`` (memory agrees with
  the reactive first choice, so nothing changes),
  ``recommended_alternative`` and ``discouraged``.

A ``single_variant_evidence`` flag marks decisions where the admitted
evidence concerns only one action although several were offered.
Thresholds are unchanged; this only explains the original behaviour.
"""

from __future__ import annotations

import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.benchmark import FailureEpisodeSpec
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.compatibility import compatibility
from cnc_tending.memory.confidence import Confidence
from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.contracts import MemoryUnavailableError
from cnc_tending.memory.persistence import load_valid
from cnc_tending.memory.policies import settings_of
from cnc_tending.memory.ranking import TERMINAL as TERMINAL_ACTIONS
from cnc_tending.memory.similarity import MIN_COVERAGE, physical_similarity, weight
from cnc_tending.memory.structured_policy import TERMINAL, StructuredMemoryPolicy
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import variant
from cnc_tending.tending.cycle import new_cell

REASONS = ("no_actionable_alternative", "memory_empty", "no_compatible_experience",
           "missing_or_invalid_features", "similarity_below_threshold",
           "conflicting_outcomes", "insufficient_supporting_evidence",
           "insufficient_score_margin", "recommended_reactive_default",
           "recommended_alternative", "discouraged")
ABSTAINING = frozenset(REASONS[:8])


@dataclass
class Explanation:
    stage: str
    condition: str
    reason: str
    offered: list[str]
    compatible: int = 0
    excluded_by: dict[str, int] = field(default_factory=dict)
    best_similarity: float = 0.0
    best_coverage: float = 0.0
    dominant_features: list[tuple[str, float]] = field(default_factory=list)
    admitted: int = 0
    evidence_variants: list[str] = field(default_factory=list)
    single_variant_evidence: bool = False


def _rule(reason: str) -> str:
    return reason.split(" ")[0] if not reason.startswith("refused") else "refused"


def contributions(query: Any, other: Any, top: int = 5) -> list[tuple[str, float]]:
    """Each shared feature's share of the weighted squared distance."""
    parts = {}
    for name, value in query.values.items():
        w = weight(name)
        if w and query.valid.get(name) and other.valid.get(name):
            parts[name] = w * (value - other.values[name]) ** 2
    total = sum(parts.values()) or 1.0
    ranked = sorted(parts.items(), key=lambda kv: -kv[1])[:top]
    return [(name, round(share / total, 4)) for name, share in ranked]


class DiagnosticStructuredPolicy(StructuredMemoryPolicy):
    """The frozen structured-memory policy, plus an explanation per decision."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.explanations: list[Explanation] = []

    def propose(self, context: RecoveryContext) -> Sequence[Proposal]:
        proposed = super().propose(context)
        offered = list(self.fallback.propose(context))
        self.explanations.append(self.explain(context, offered))
        return proposed

    def explain(self, context: RecoveryContext,
                offered: list[Proposal]) -> Explanation:
        names = [variant(p) for p in offered]
        movable = [p for p in offered if p.action not in TERMINAL]
        query, scored, verdict = self.retrieve(context, offered) if movable and len(
            self.index) else (None, [], None)
        e = Explanation(context.stage, query.condition if query else "", "", names)
        if not movable:
            e.reason = "no_actionable_alternative"
            return e
        if not len(self.index) or query is None or verdict is None:
            e.reason = "memory_empty"
            return e
        excluded: Counter[str] = Counter()
        compatible = []
        for experience in self.index.experiences:
            verdict_c = compatibility(query, experience,
                                      self.settings.allow_cross_shape)
            if verdict_c.ok:
                compatible.append(experience)
            else:
                excluded.update(_rule(r) for r in verdict_c.reasons)
        e.compatible, e.excluded_by = len(compatible), dict(excluded.most_common())
        if not compatible:
            e.reason = "no_compatible_experience"
            return e
        sims = [(physical_similarity(query.normalised, self.index.vector(x)), x)
                for x in compatible]
        best, nearest = max(sims, key=lambda s: (s[0].similarity, -s[0].distance))
        e.best_similarity = round(best.similarity, 4)
        e.best_coverage = round(best.coverage, 4)
        e.dominant_features = contributions(query.normalised,
                                            self.index.vector(nearest))
        e.admitted = len(scored)
        e.evidence_variants = sorted({s.experience.action.variant for s in scored
                                      if s.experience.action.action
                                      not in TERMINAL_ACTIONS})
        e.single_variant_evidence = len(movable) > 1 and len(e.evidence_variants) <= 1
        if not scored:
            comparable = any(s.coverage >= MIN_COVERAGE for s, _ in sims)
            e.reason = ("similarity_below_threshold" if comparable
                        else "missing_or_invalid_features")
            return e
        if verdict.confidence is Confidence.RECOMMEND:
            chosen = verdict.recommended.variant if verdict.recommended else ""
            e.reason = ("recommended_reactive_default" if chosen == variant(movable[0])
                        else "recommended_alternative")
        elif verdict.confidence is Confidence.DISCOURAGE:
            e.reason = "discouraged"
        elif verdict.confidence is Confidence.AMBIGUOUS:
            e.reason = "insufficient_score_margin"
        else:
            supported = any(x.support >= self.settings.min_support
                            for x in verdict.considered)
            e.reason = ("conflicting_outcomes" if supported
                        else "insufficient_supporting_evidence")
        return e


def diagnostic_policy(store: Path) -> DiagnosticStructuredPolicy:
    config = MemoryConfig(path=store, mode="read_only", role="validation")
    experiences = []
    try:
        opened = config.open()
        if opened is not None:
            experiences = load_valid(opened)[0]
    except MemoryUnavailableError:
        pass
    return DiagnosticStructuredPolicy(experiences, settings_of(config))


def rerun(spec: FailureEpisodeSpec, store: str, key: str) -> dict[str, Any]:
    """Re-run one validation episode with the diagnostic policy."""
    config = replace(load_config(Path(spec.experiments) / f"{spec.part}.json"),
                     seed=spec.seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, spec.machining_s)
    policy = diagnostic_policy(Path(store))
    handler = controller("structured-memory", memory=policy)
    start = time.perf_counter()
    injector = FailureInjector([plan(FailureScenarioConfig(
        FailureId(spec.failure_id), Severity(spec.severity),
        options=dict(spec.options)), spec.part)])
    episode, _ = run_injected_cycle(cell, spec.part, spec.seed, injector, handler)
    return {"key": key, "wall_time_s": time.perf_counter() - start,
            "traces": policy.decision_traces(),
            "explanations": [asdict(x) for x in policy.explanations],
            "terminal_reason": episode.reason}


def aggregate(records: list[dict[str, Any]]) -> dict[str, Any]:
    rows = [x for r in records for x in r["explanations"]]
    reasons = Counter(x["reason"] for x in rows)
    excluded: Counter[str] = Counter()
    for x in rows:
        if x["reason"] == "no_compatible_experience":
            excluded.update(x["excluded_by"])
    dominant: Counter[str] = Counter()
    for x in rows:
        if x["reason"] == "similarity_below_threshold" and x["dominant_features"]:
            dominant[x["dominant_features"][0][0]] += 1
    abstained = sum(reasons[r] for r in ABSTAINING)
    return {"decisions": len(rows), "reasons": dict(reasons.most_common()),
            "abstention_rate": abstained / len(rows) if rows else None,
            "abstained": abstained,
            "no_decision_change": abstained + reasons["recommended_reactive_default"],
            "single_variant_evidence": sum(x["single_variant_evidence"] for x in rows),
            "exclusion_rules": dict(excluded.most_common()),
            "top_distance_feature_when_below_threshold": dict(dominant.most_common()),
            "best_similarity_when_below_threshold": sorted(
                x["best_similarity"] for x in rows
                if x["reason"] == "similarity_below_threshold")}
