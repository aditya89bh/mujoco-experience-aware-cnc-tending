"""Deterministic, budgeted scheduling of paired exploration episodes.

A target names a failure scenario (used by the *runner* to set up the
physical disturbance, never by a policy), severities, parts, the options
to compare at the first genuine decision, and how many independent
configurations each option should get. Every configuration (scenario,
severity, part, seed) is run once per option with the same seed, so the
branches are paired. Seeds are taken from the 6B population partition in
a seeded, reproducible order; configurations are never repeated, and the
total and per-option budgets cap the schedule.
"""

from __future__ import annotations

import hashlib
import random
from collections import Counter
from dataclasses import dataclass

from cnc_tending.memory.v2.provenance import PARTITIONS_6B, require


@dataclass(frozen=True)
class Target:
    failure_id: str
    severities: tuple[str, ...]
    parts: tuple[str, ...]
    options: tuple[str, ...]          # variant names compared at the first choice
    configurations: int = 3           # independent configurations per option and part


@dataclass(frozen=True)
class Planned:
    failure_id: str
    severity: str
    part: str
    seed: int
    choice: str                       # "" = reactive order (no forcing)

    @property
    def configuration(self) -> str:
        return f"{self.failure_id}|{self.severity}|{self.part}|{self.seed}"

    @property
    def key(self) -> str:
        return f"{self.configuration}|{self.choice or 'reactive'}"


def configuration_hash(item: Planned) -> str:
    return hashlib.sha256(item.configuration.encode()).hexdigest()[:12]


def schedule(targets: list[Target], seed: int = 0, budget: int = 220,
             per_option_cap: int = 30,
             partition: str = "6b-population",
             seeds_from: range | None = None) -> list[Planned]:
    rng = random.Random(seed)
    if seeds_from is not None and not set(seeds_from) <= set(PARTITIONS_6B[partition]):
        raise ValueError("seed range outside the partition")
    seeds = list(seeds_from if seeds_from is not None else PARTITIONS_6B[partition])
    rng.shuffle(seeds)
    pool = iter(seeds)
    planned: list[Planned] = []
    used: Counter[str] = Counter()
    for target in targets:
        for part in target.parts:
            for index in range(target.configurations):
                severity = target.severities[index % len(target.severities)]
                episode_seed = next(pool)
                require(episode_seed, partition)
                for option in target.options:
                    if used[option] >= per_option_cap or len(planned) >= budget:
                        continue
                    planned.append(Planned(target.failure_id, severity, part,
                                           episode_seed, option))
                    used[option] += 1
    keys = [p.key for p in planned]
    if len(keys) != len(set(keys)):
        raise ValueError("schedule repeats a configuration and option")
    return planned
