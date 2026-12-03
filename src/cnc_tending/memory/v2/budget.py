"""Exploration budgets and coverage-driven stopping.

The collector walks a planned schedule in order and runs an item only if
every budget still allows it and the item can still add evidence:

- total episodes, total simulated seconds and wall-clock seconds;
- attempts per situation (the situation is known only after a run; the
  planned failure scenario stands in for it when deciding whether to run,
  which the runner may use because it is the experiment's own design,
  never visible to a policy);
- attempts per option;
- a coverage target: once an option has the target number of independent
  configurations (with a genuine decision observed), further branches of
  that option are skipped, so collection stops when it no longer adds
  evidence. Configurations are never repeated (redundancy limit).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from cnc_tending.memory.v2.schedule import Planned


@dataclass(frozen=True)
class ExplorationBudget:
    episodes: int = 220
    sim_time_s: float = 220 * 140.0
    wall_time_s: float = 4 * 3600.0
    per_scenario: int = 80
    per_option: int = 40
    coverage_target: int = 3          # independent configurations per option and part


@dataclass
class Collector:
    budget: ExplorationBudget
    episodes: int = 0
    sim_time_s: float = 0.0
    wall_time_s: float = 0.0
    per_scenario: Counter[str] = field(default_factory=Counter)
    per_option: Counter[str] = field(default_factory=Counter)
    covered: dict[tuple[str, str, str], set[str]] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)
    skipped: Counter[str] = field(default_factory=Counter)

    def cell(self, item: Planned) -> tuple[str, str, str]:
        return (item.failure_id, item.part, item.choice)

    def allows(self, item: Planned) -> str:
        """Empty string if the item should run, else why it is skipped."""
        b = self.budget
        if item.key in self.seen:
            return "redundant"
        if self.episodes >= b.episodes:
            return "episode_budget"
        if self.sim_time_s >= b.sim_time_s or self.wall_time_s >= b.wall_time_s:
            return "time_budget"
        if self.per_scenario[item.failure_id] >= b.per_scenario:
            return "scenario_budget"
        if self.per_option[item.choice] >= b.per_option:
            return "option_budget"
        if len(self.covered.get(self.cell(item), set())) >= b.coverage_target:
            return "coverage_met"
        return ""

    def account(self, item: Planned, record: dict[str, Any]) -> None:
        self.seen.add(item.key)
        self.episodes += 1
        self.sim_time_s += float(record.get("cycle_time_s", 0.0))
        self.wall_time_s += float(record.get("wall_time_s", 0.0))
        self.per_scenario[item.failure_id] += 1
        self.per_option[item.choice] += 1
        if record.get("forced") == item.choice and item.choice:
            self.covered.setdefault(self.cell(item), set()).add(item.configuration)

    def collect(self, items: Iterable[Planned],
                run: Callable[[Planned], dict[str, Any]]) -> list[dict[str, Any]]:
        records = []
        for item in items:
            why = self.allows(item)
            if why:
                self.skipped[why] += 1
                continue
            record = run(item)
            self.account(item, record)
            records.append(record)
        return records
