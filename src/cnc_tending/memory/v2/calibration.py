"""Retrieval calibration against paired ground truth (items 16-18).

Calibration data are paired branches on 6B calibration seeds: at each
genuine decision every option was run from the same seed, so the outcome
of *every* option is known (a ``Decision``). A retrieval configuration is
judged by how well memory, built only from the population corpus,
predicts those outcomes:

- **Brier score** of the predicted local-success probability of each
  option that memory has enough independent support to estimate;
- **pairwise ordering accuracy** on decisions whose options differ;
- **coverage** (the fraction of options memory estimates) is reported,
  never optimised on its own: a configuration is not chosen because it
  abstains less;
- **decision outcomes** of the induced rule (recommend the best-estimated
  option when supported and separated by a margin, else the reactive
  default) against the reactive default, per decision: helped, harmed,
  unchanged.

Support is counted in independent evidence units (configurations), never
records. Scales may be fitted only on 6B development data or the tuning
half of the calibration partition; the held-out half is only evaluated.
Version 1 retrieval is one of the candidates and is unchanged.
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from cnc_tending.memory.compatibility import parameters_valid
from cnc_tending.memory.contracts import MemoryEntry
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.features import extract
from cnc_tending.memory.normalization import NormalisedVector, physical
from cnc_tending.memory.ranking import TERMINAL, chain_success, local_success
from cnc_tending.memory.similarity import physical_similarity
from cnc_tending.memory.snapshot import ObservationSnapshot
from cnc_tending.memory.v2.geometry import (
    cross_shape_allowed,
    parameters_valid_v2,
    physical_similarity_v2,
    shape_factor,
)
from cnc_tending.memory.v2.independence import unit
from cnc_tending.memory.v2.provenance import split_of_seed
from cnc_tending.memory.v2.representation import normalise_v2, represent, scale_v2

FIT_SOURCES = frozenset({"6b-development", "tuning"})


@dataclass(frozen=True)
class RetrievalConfig:
    name: str
    representation: str = "v2"                       # "v1" or "v2"
    scales: Mapping[str, float] = field(default_factory=dict)
    weights: Mapping[str, float] = field(default_factory=dict)   # v2, per feature
    min_similarity: float = 0.5
    min_support: int = 2                             # independent units
    margin: float = 0.1


V1 = RetrievalConfig("v1", representation="v1")


@dataclass(frozen=True)
class Estimate:
    probability: float
    support: int
    similarity: float


@dataclass
class Decision:
    configuration: str
    stage: str
    part: str
    before: ObservationSnapshot
    default: str                                     # reactive first choice
    local: dict[str, bool] = field(default_factory=dict)
    episode: dict[str, bool] = field(default_factory=dict)


def fit_scales(snapshots: Iterable[tuple[ObservationSnapshot, str]],
               floor_fraction: float = 0.25) -> dict[str, float]:
    """Robust (1.4826 MAD) scales of the v2 representation. Each snapshot
    names its source; only 6B development or calibration-tuning data may
    be used."""
    columns: dict[str, list[float]] = defaultdict(list)
    for snap, source in snapshots:
        if source not in FIT_SOURCES:
            raise ValueError(f"scales may not be fitted on {source!r} data")
        vector = represent(snap)
        for name, value in vector.values.items():
            if vector.valid[name]:
                columns[name].append(value)
    scales = {}
    for name, values in columns.items():
        if len(values) < 5:
            continue
        centre = statistics.median(values)
        mad = 1.4826 * statistics.median(abs(v - centre) for v in values)
        scales[name] = max(mad, floor_fraction * scale_v2(name))
    return scales


def source_of_seed(seed: int) -> str:
    if 3000 <= seed < 3100:
        return "6b-development"
    return split_of_seed(seed)


class Retriever:
    """Similarity-weighted, unit-counted outcome estimates from a corpus."""

    def __init__(self, corpus: Sequence[RecoveryExperience], config: RetrievalConfig,
                 index: Mapping[str, str] | None = None) -> None:
        self.config = config
        self.index = dict(index or {})
        executed = [e for e in corpus if e.after is not None
                    and e.action.action not in TERMINAL]
        success = chain_success(corpus)
        self.items = [(e, success[e.identity.experience_id], self.vector(e.before))
                      for e in executed]

    def vector(self, snap: ObservationSnapshot) -> NormalisedVector:
        if self.config.representation == "v1":
            return physical().normalise(extract(snap))
        return normalise_v2(represent(snap), dict(self.config.scales))

    def similarity(self, query: NormalisedVector, other: NormalisedVector,
                   query_shape: str, other_shape: str) -> float:
        if self.config.representation == "v1":
            return physical_similarity(query, other).similarity
        sim = physical_similarity_v2(query, other, dict(self.config.weights))
        return sim.similarity * shape_factor(query_shape, other_shape)

    def compatible(self, query: ObservationSnapshot, e: RecoveryExperience) -> bool:
        b = e.before
        if (b.stage, b.condition, b.part_control, b.machine_state) != (
                query.stage, query.condition, query.part_control, query.machine_state):
            return False
        if not query.condition:
            return False
        if self.config.representation == "v1":
            return b.part_shape == query.part_shape and parameters_valid(e.action)
        same = b.part_shape == query.part_shape or cross_shape_allowed(query.stage)
        return same and parameters_valid_v2(e.action)

    def estimate(self, query: ObservationSnapshot, variant: str) -> Estimate:
        qv = self.vector(query)
        units: dict[str, list[tuple[float, bool]]] = defaultdict(list)
        for e, ok, vec in self.items:
            if e.action.variant != variant or not self.compatible(query, e):
                continue
            sim = self.similarity(qv, vec, query.part_shape, e.before.part_shape)
            if sim >= self.config.min_similarity:
                units[unit(e, self.index)].append((sim, ok))
        weight = successes = 0.0
        best = 0.0
        for rows in units.values():
            w = max(s for s, _ in rows)
            weight += w
            successes += w * sum(ok for _, ok in rows) / len(rows)
            best = max(best, w)
        return Estimate((1.0 + successes) / (2.0 + weight), len(units), best)


def decisions(records: Iterable[Mapping[str, Any]]) -> list[Decision]:
    """One decision per configuration whose branches reached a verified,
    identical genuine choice; the forced attempt's local outcome and the
    branch's episode outcome are the ground truth of that option."""
    groups: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in records:
        if r.get("choice_offered") and r.get("forced"):
            groups[r["configuration"]].append(r)
    found = []
    for configuration, branches in sorted(groups.items()):
        if len(branches) < 2 or len({b["decision_state"] for b in branches}) != 1:
            continue
        first = branches[0]["exploration"][0]
        default = next(v for v in first["offered"] if v not in ("escalate()",
                                                                  "safe_stop()"))
        decision: Decision | None = None
        for b in branches:
            attempt = forced_attempt(b)
            if attempt is None:
                continue
            if decision is None:
                decision = Decision(configuration, attempt.before.stage,
                                    b["planned"]["part"], attempt.before, default)
            decision.local[b["forced"]] = local_or_chain(b, attempt)
            decision.episode[b["forced"]] = bool(b["success"])
        if decision is not None and len(decision.local) >= 2:
            found.append(decision)
    return found


def experiences_of(record: Mapping[str, Any]) -> list[RecoveryExperience]:
    out = []
    for raw in record.get("entries", []):
        if raw["kind"] == "recovery_attempt":
            entry = MemoryEntry(**{**raw, "tags": tuple(raw["tags"])})
            out.append(RecoveryExperience.from_entry(entry))
    return out


def forced_attempt(record: Mapping[str, Any]) -> RecoveryExperience | None:
    return next((e for e in experiences_of(record)
                 if e.action.variant == record["forced"]
                 and e.before.stage == record["decision_stage"]), None)


def local_or_chain(record: Mapping[str, Any], attempt: RecoveryExperience) -> bool:
    return chain_success(experiences_of(record)).get(
        attempt.identity.experience_id, local_success(attempt))


def brier(pairs: Sequence[tuple[float, bool]]) -> float | None:
    return (sum((p - float(y)) ** 2 for p, y in pairs) / len(pairs)) if pairs else None


def evaluate(config: RetrievalConfig, corpus: Sequence[RecoveryExperience],
             found: Sequence[Decision],
             index: Mapping[str, str] | None = None) -> dict[str, Any]:
    retriever = Retriever(corpus, config, index)
    scored: list[tuple[float, bool]] = []
    options = estimated = ordered = ordered_right = 0
    outcomes = {"helped": 0, "harmed": 0, "unchanged": 0, "acted": 0}
    rows = []
    for d in found:
        est = {v: retriever.estimate(d.before, v) for v in d.local}
        options += len(est)
        supported = {v: e for v, e in est.items() if e.support >= config.min_support}
        estimated += len(supported)
        scored += [(e.probability, d.local[v]) for v, e in supported.items()]
        variants = list(supported)
        for i, a in enumerate(variants):
            for b in variants[i + 1:]:
                if d.local[a] != d.local[b]:
                    ordered += 1
                    better = a if d.local[a] else b
                    worse = b if better == a else a
                    ordered_right += (supported[better].probability
                                      > supported[worse].probability)
        choice = d.default
        if supported:
            best = max(supported, key=lambda v: supported[v].probability)
            reference = supported.get(d.default)
            base = reference.probability if reference else 0.5
            gain = supported[best].probability - base
            if best != d.default and gain >= config.margin:
                choice = best
        if choice != d.default and choice in d.episode and d.default in d.episode:
            outcomes["acted"] += 1
            delta = int(d.episode[choice]) - int(d.episode[d.default])
            outcomes["helped" if delta > 0 else "harmed" if delta < 0
                     else "unchanged"] += 1
        else:
            outcomes["unchanged"] += 1
        rows.append({"configuration": d.configuration, "stage": d.stage,
                     "part": d.part, "default": d.default, "choice": choice,
                     "estimates": {v: [round(e.probability, 3), e.support,
                                       round(e.similarity, 3)]
                                   for v, e in est.items()},
                     "local": d.local, "episode": d.episode})
    return {"config": config.name, "decisions": len(found), "options": options,
            "estimated": estimated,
            "coverage": round(estimated / options, 3) if options else None,
            "brier": None if not scored else round(brier(scored) or 0.0, 4),
            "pairwise_accuracy": (round(ordered_right / ordered, 3)
                                  if ordered else None),
            "pairs_with_different_outcomes": ordered,
            "decision_outcomes": outcomes, "rows": rows}


def select(results: Sequence[Mapping[str, Any]], reference_brier: float = 0.25
           ) -> Mapping[str, Any]:
    """Lowest Brier among configurations that predict better than an
    uninformed 0.5 (Brier 0.25) and never harm a tuning decision; ties go
    to the earlier (simpler) candidate. Coverage is not a criterion."""
    eligible = [r for r in results if r["brier"] is not None
                and r["brier"] < reference_brier
                and r["decision_outcomes"]["harmed"] == 0]
    if not eligible:
        return {"config": None, "reason": "no candidate beats an uninformed estimate"}
    return min(eligible, key=lambda r: (r["brier"], results.index(r)))


def candidates(fitted: Mapping[str, float]) -> list[RetrievalConfig]:
    """The declared candidate set, simplest first: v1 unchanged; v2
    representation with fixed physical scales; v2 with robust scales
    fitted on tuning data. Thresholds stay at v1 values here (item 17
    calibrates them)."""
    return [V1, RetrievalConfig("v2-physical"),
            RetrievalConfig("v2-fitted", scales=dict(fitted))]


# --- thresholds and abstention (item 17) -----------------------------------
# Hard compatibility filters and the safety supervisor are not calibrated;
# only the soft thresholds that decide when memory may act.

SIMILARITY_GRID = (0.3, 0.4, 0.5, 0.6, 0.7)
SUPPORT_GRID = (1, 2, 3)
MARGIN_GRID = (0.05, 0.1, 0.2)


def threshold_grid(base: RetrievalConfig) -> list[RetrievalConfig]:
    return [replace(base, name=f"{base.name}/s{s}/n{n}/m{m}", min_similarity=s,
                    min_support=n, margin=m)
            for s in SIMILARITY_GRID for n in SUPPORT_GRID for m in MARGIN_GRID]


def conservativeness(config: RetrievalConfig) -> tuple[float, int, float]:
    return (config.min_similarity, config.min_support, config.margin)


def select_thresholds(configs: Sequence[RetrievalConfig],
                      results: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    """Among settings that harm no tuning decision and predict better than
    an uninformed estimate, the one with the largest net decision gain;
    ties go to the most conservative setting (highest similarity, support
    and margin). With no net gain anywhere, the most conservative setting
    is kept: abstention is not reduced for its own sake."""
    paired = list(zip(configs, results, strict=True))
    safe = [(c, r) for c, r in paired if r["decision_outcomes"]["harmed"] == 0
            and (r["brier"] is None or r["brier"] < 0.25)]
    if not safe:
        return {"config": None, "reason": "every setting harms a tuning decision"}

    def key(item: tuple[RetrievalConfig, Mapping[str, Any]]) -> tuple[Any, ...]:
        c, r = item
        o = r["decision_outcomes"]
        return (o["helped"] - o["harmed"], conservativeness(c))
    chosen, result = max(safe, key=key)
    return {"config": chosen.name, "min_similarity": chosen.min_similarity,
            "min_support": chosen.min_support, "margin": chosen.margin,
            "net_gain": result["decision_outcomes"]["helped"],
            "coverage": result["coverage"], "brier": result["brier"]}
