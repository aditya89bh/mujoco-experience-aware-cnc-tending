"""Item 05: the Phase 8 computational budget.

Cost is counted in simulation episodes (one controller, one tending
cycle). Phase 7 measured 41.8 s of episode wall time per episode on this
machine (62,733 s over 1,500 episodes), and four workers ran about 344
episodes an hour. The programme below is about 2,500 episodes (about
7.5 hours of simulation). The cap is 3,000; if it would be exceeded, the
lowest-priority experiments are reduced or deferred in reverse priority
order (transfer, then degradation), and the deferral is documented.

Sizes are fixed here from Phase 7's observed rates and the cost, before
any Phase 8 result exists. Each experiment's final design (its
configurations, controllers and analysis) is committed as a protocol
before it runs. Preliminary runs use development seeds only, check
physical feasibility and the machinery, and never set a final sample
size: no final size depends on whether a preliminary result favours
memory.
"""

from __future__ import annotations

from dataclasses import dataclass

SECONDS_PER_EPISODE = 41.8
EPISODES_PER_HOUR = 344
CAP_EPISODES = 3000
PRIORITY = ("observation", "parts", "memory", "multiple", "degradation", "transfer")


@dataclass(frozen=True)
class Line:
    experiment: str
    kind: str          # "preliminary", "population" or "final"
    units: int         # configurations or sequences
    conditions: int    # levels, timings or cycles per unit
    controllers: int
    note: str

    @property
    def episodes(self) -> int:
        return self.units * self.conditions * self.controllers


PLAN: tuple[Line, ...] = (
    Line("observation", "preliminary", 6, 3, 2, "dev seeds; tuned and hybrid"),
    Line("observation", "final", 48, 3, 4, "accurate, mild, large; core four"),
    Line("parts", "preliminary", 5, 2, 1, "feasibility of each new design"),
    Line("parts", "final", 50, 1, 4, "five new designs, 10 each; core four"),
    Line("memory", "population", 280, 1, 1, "targeted collection"),
    Line("memory", "final", 40, 1, 12, "store sizes, diversity, components"),
    Line("multiple", "preliminary", 4, 1, 1, "one per combination"),
    Line("multiple", "final", 24, 3, 3, "combined plus each failure alone"),
    Line("degradation", "preliminary", 2, 8, 1, "calibration sequences"),
    Line("degradation", "final", 12, 8, 4, "two conditions, 6 sequences each"),
    Line("transfer", "preliminary", 6, 1, 1, "second-cell feasibility"),
    Line("transfer", "population", 120, 1, 1, "second-cell experience"),
    Line("transfer", "final", 30, 1, 4, "tuned, no store, source, target"),
)


def totals() -> dict[str, int]:
    out = {e: sum(line.episodes for line in PLAN if line.experiment == e)
           for e in PRIORITY}
    out["total"] = sum(out.values())
    return out


def hours(episodes: int) -> float:
    return round(episodes / EPISODES_PER_HOUR, 1)
