"""Which physical features drive similarity, and are they the right ones?

Computed on a memory corpus (development or population data only): for
every pair of compatible experiences from *different* configurations
(same situation, executed actions), the weighted squared distance of
similarity v1 is split into per-feature shares. Also reported per
feature: validity rate, spread relative to its physical scale (robust
spread / scale: above 1 means the feature routinely differs by more than
the scale that is meant to mean "similar"), and strong correlations
between features. Absolute-position features and per-stage relevance are
summarised to show whether strict similarity reflects genuine physical
differences or the representation.
"""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping
from typing import Any

from cnc_tending.analysis.memory_coverage import situation
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.features import extract
from cnc_tending.memory.normalization import physical
from cnc_tending.memory.similarity import MIN_COVERAGE, weight

ABSOLUTE = ("robot.q", "robot.tcp_x", "robot.tcp_y", "robot.tcp_z", "part.x_m",
            "part.y_m", "part.z_m")


def _mad(values: list[float]) -> float:
    centre = statistics.median(values)
    return 1.4826 * statistics.median(abs(v - centre) for v in values)


def analyse(experiences: Iterable[RecoveryExperience],
            config_of: Mapping[str, str] | None = None,
            threshold: float = 0.5) -> dict[str, Any]:
    config_of = dict(config_of or {})
    norm = physical()
    items = [e for e in experiences if e.after is not None]
    vectors = {e.identity.experience_id: norm.normalise(extract(e.before))
               for e in items}
    raw = {e.identity.experience_id: extract(e.before) for e in items}
    names = sorted(next(iter(vectors.values())).values) if vectors else []

    # Pairwise contributions within situations, across configurations.
    groups: dict[str, list[RecoveryExperience]] = defaultdict(list)
    for e in items:
        groups[situation(e)].append(e)
    shares: dict[str, list[float]] = defaultdict(list)
    similarities: list[float] = []
    below = 0
    by_stage: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for group in groups.values():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                ca = config_of.get(a.identity.episode_id, a.identity.episode_id)
                cb = config_of.get(b.identity.episode_id, b.identity.episode_id)
                if ca == cb:
                    continue
                va, vb = vectors[a.identity.experience_id], vectors[
                    b.identity.experience_id]
                parts, total_w, shared_w = {}, 0.0, 0.0
                for n in names:
                    w = weight(n)
                    if not w or not va.valid[n]:
                        continue
                    total_w += w
                    if vb.valid[n]:
                        shared_w += w
                        parts[n] = w * (va.values[n] - vb.values[n]) ** 2
                if not shared_w or shared_w / total_w < MIN_COVERAGE:
                    continue
                distance = math.sqrt(sum(parts.values()) / shared_w)
                sim = math.exp(-distance)
                similarities.append(sim)
                below += sim < threshold
                total = sum(parts.values()) or 1.0
                for n, v in parts.items():
                    shares[n].append(v / total)
                    by_stage[a.before.stage][n].append(v / total)

    def mean_share(values: list[float]) -> float:
        return round(sum(values) / len(similarities), 4) if similarities else 0.0

    contribution = sorted(((n, mean_share(v)) for n, v in shares.items()),
                          key=lambda kv: -kv[1])
    per_feature = {}
    for n in names:
        valid = [raw[k].values[n] for k in raw if raw[k].valid[n]]
        scale = norm.scale(n)
        per_feature[n] = {
            "valid_rate": round(len(valid) / len(raw), 3) if raw else 0.0,
            "weight": weight(n), "scale": scale,
            "spread_over_scale": (round(_mad(valid) / scale, 3)
                                  if len(valid) > 2 else 0.0),
            "constant": len(set(valid)) <= 1}
    correlated = []
    for i, fa in enumerate(names):
        for fb in names[i + 1:]:
            pairs = [(vectors[k].values[fa], vectors[k].values[fb]) for k in vectors
                     if vectors[k].valid[fa] and vectors[k].valid[fb]]
            if len(pairs) < 10:
                continue
            xs, ys = zip(*pairs, strict=True)
            if statistics.pstdev(xs) == 0 or statistics.pstdev(ys) == 0:
                continue
            r = statistics.correlation(xs, ys)
            if abs(r) > 0.95:
                correlated.append((fa, fb, round(r, 3)))
    return {
        "experiences": len(items), "pairs": len(similarities),
        "pairs_below_threshold": below,
        "pair_similarity_median": (round(statistics.median(similarities), 4)
                                   if similarities else None),
        "mean_distance_share": dict(contribution),
        "absolute_position_share": round(sum(s for n, s in contribution
                                             if n.startswith(ABSOLUTE)), 4),
        "per_feature": per_feature,
        "strongly_correlated": correlated,
        "dominant_by_stage": {stage: sorted(((n, round(statistics.mean(v), 4))
                                             for n, v in feats.items()),
                                            key=lambda kv: -kv[1])[:5]
                              for stage, feats in sorted(by_stage.items())},
    }
