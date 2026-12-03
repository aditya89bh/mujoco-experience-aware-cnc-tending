"""Coverage of a memory corpus: which situations and actions it can inform.

A *situation* is the controller-visible recovery context a decision is
made in: failed stage, observed condition class and part shape. For each
situation and each action variant the report counts attempts, but also
how much of that evidence is *independent*:

- several attempts in one episode are one episode of evidence;
- episodes that ran the same configuration (same scenario, severity, part
  and seed, e.g. the reactive and exploratory twins of a population run)
  are one configuration of evidence.

Configurations are identified from the run index (episode id -> runner
key), which is analysis-only data; nothing here is visible to a policy.
The corpus is read, never modified.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from cnc_tending.memory.experience import EpisodeRecord, RecoveryExperience
from cnc_tending.memory.ranking import TERMINAL, chain_success

MIN_INDEPENDENT = 2      # configurations needed before evidence counts as sufficient


def situation(e: RecoveryExperience) -> str:
    b = e.before
    return f"{b.stage}|{b.condition or 'unknown'}|{b.part_shape or 'unknown'}"


def configuration(key: str) -> str:
    """Runner key without the controller: the physical configuration."""
    parts = key.split("|")
    return "|".join(parts[:1] + parts[2:]) if len(parts) >= 6 else key


@dataclass(frozen=True)
class VariantEvidence:
    attempts: int
    episodes: int
    configurations: int
    successes: int
    failures: int
    success_configurations: int
    failure_configurations: int


def _variant(items: list[tuple[RecoveryExperience, bool]],
             config_of: Mapping[str, str]) -> VariantEvidence:
    episodes = {e.identity.episode_id for e, _ in items}
    configs = {config_of.get(e.identity.episode_id, e.identity.episode_id)
               for e, _ in items}
    ok_configs = {config_of.get(e.identity.episode_id, e.identity.episode_id)
                  for e, ok in items if ok}
    bad_configs = {config_of.get(e.identity.episode_id, e.identity.episode_id)
                   for e, ok in items if not ok}
    return VariantEvidence(len(items), len(episodes), len(configs),
                           sum(ok for _, ok in items),
                           sum(not ok for _, ok in items),
                           len(ok_configs), len(bad_configs))


def coverage(experiences: Iterable[RecoveryExperience],
             episodes: Iterable[EpisodeRecord] = (),
             config_of: Mapping[str, str] | None = None) -> dict[str, Any]:
    items = list(experiences)
    config_of = dict(config_of or {})
    succeeded = chain_success(items)
    executed = [e for e in items if e.after is not None]
    movable = [e for e in executed if e.action.action not in TERMINAL]
    groups: dict[str, dict[str, list[tuple[RecoveryExperience, bool]]]] = \
        defaultdict(lambda: defaultdict(list))
    for e in movable:
        groups[situation(e)][e.action.variant].append(
            (e, succeeded[e.identity.experience_id]))
    escalated = Counter(situation(e) for e in executed
                        if e.action.action in TERMINAL)
    refused = Counter(situation(e) for e in items if e.after is None)
    outcome_of = {r.outcome.episode_id: r.outcome.level.value for r in episodes}

    per_situation: dict[str, Any] = {}
    flags: dict[str, list[str]] = {"single_action": [], "conflicting": [],
                                   "insufficient_independent": [],
                                   "escalation_only": []}
    for name in sorted(set(groups) | set(escalated) | set(refused)):
        variants = {v: _variant(rows, config_of)
                    for v, rows in sorted(groups.get(name, {}).items())}
        per_situation[name] = {
            "variants": {v: ev.__dict__ for v, ev in variants.items()},
            "escalations": escalated.get(name, 0),
            "refused_proposals": refused.get(name, 0),
            "independent_configurations": len({
                config_of.get(e.identity.episode_id, e.identity.episode_id)
                for rows in groups.get(name, {}).values() for e, _ in rows}),
        }
        if not variants:
            flags["escalation_only"].append(name)
            continue
        if len(variants) == 1:
            flags["single_action"].append(name)
        if any(ev.successes and ev.failures for ev in variants.values()):
            flags["conflicting"].append(name)
        if all(ev.configurations < MIN_INDEPENDENT for ev in variants.values()):
            flags["insufficient_independent"].append(name)

    def tally(key: Any) -> dict[str, int]:
        return dict(sorted(Counter(key(e) for e in executed).items()))

    configs_all = {config_of.get(e.identity.episode_id, e.identity.episode_id)
                   for e in items}
    return {
        "experiences": len(items), "executed": len(executed),
        "refused": len(items) - len(executed),
        "episodes": len({e.identity.episode_id for e in items}),
        "independent_configurations": len(configs_all),
        "situations": len(per_situation),
        "by_stage": tally(lambda e: e.before.stage),
        "by_condition": tally(lambda e: e.before.condition or "unknown"),
        "by_symptom": dict(sorted(Counter(k for e in executed
                                          for k in e.before.symptom_kinds).items())),
        "by_part_shape": tally(lambda e: e.before.part_shape),
        "by_part_control": tally(lambda e: e.before.part_control),
        "by_action": tally(lambda e: e.action.variant),
        "parameter_values": dict(sorted(Counter(
            f"{e.action.action}.{k}={v}" for e in executed
            for k, v in e.action.parameters).items())),
        "verified_outcomes": tally(lambda e: e.outcome.level.value),
        "local_success": sum(succeeded[e.identity.experience_id] for e in movable),
        "episode_outcomes": dict(sorted(Counter(
            outcome_of.get(e.identity.episode_id, "unknown") for e in executed
        ).items())),
        "per_situation": per_situation,
        "flags": {k: sorted(v) for k, v in flags.items()},
    }


def decision_situations(records: Iterable[Mapping[str, Any]]) -> Counter[str]:
    """Situations memory policies actually decided in (from their traces)."""
    found: Counter[str] = Counter()
    for record in records:
        shape = record["spec"]["part"]
        for trace in record.get("traces", []):
            if trace.get("condition"):
                found[f"{trace['stage']}|{trace['condition']}|{shape}"] += 1
    return found


def unseen(report: Mapping[str, Any], decided: Counter[str]) -> dict[str, int]:
    """Decision situations with no executed, non-terminal experience at all."""
    covered = {name for name, s in report["per_situation"].items() if s["variants"]}
    return {name: n for name, n in sorted(decided.items()) if name not in covered}
