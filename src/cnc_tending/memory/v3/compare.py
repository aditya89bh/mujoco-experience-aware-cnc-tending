"""Compare the recorded outcomes of the offered options (item 26).

For each offered option the retrieved neighbours (``retrieval``) are
summarised as:

- **support**: how many experiences match;
- **independence**: how many distinct configurations (part and seed) they
  come from. Repeated episodes of one configuration are one unit of
  evidence: they are averaged first and the unit carries the largest
  similarity weight among them, so a single configuration replayed many
  times cannot outvote several different ones;
- **similarity**: the summed and mean weight of those units;
- **local success**: the weighted rate at which the step the option
  governs succeeded the first time;
- **completion**: the weighted rate of completed episodes, and the
  number of unsafe stops or drops;
- **time**: the weighted mean cycle time of the completed episodes.

``local_bound`` is the same bound for the option's own step alone (it
succeeded the first time and nothing unsafe followed), which is not
diluted by failures elsewhere in the cycle that no option at this choice
point affects.

``lower_bound`` is a conservative success estimate: the weighted rate of
"step succeeded and episode completed safely", with a uniform prior
(one success and one failure), less one standard error. Options with
little or dissimilar evidence get a low bound whatever their raw rate.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from cnc_tending.memory.v3.retrieval import Neighbour

COMPARE_VERSION = "strategy-compare-evidence/2"


@dataclass(frozen=True)
class OptionEvidence:
    option: str
    support: int
    configurations: int
    weight: float               # summed weight of independent units
    mean_similarity: float
    local_success: float        # weighted rate (nan without evidence)
    completion: float
    success: float              # local success and safe completion
    unsafe: int
    mean_time_s: float          # completed episodes only (nan if none)
    lower_bound: float
    local_bound: float = float("nan")

    def to_dict(self) -> dict[str, float | int | str]:
        return {k: (round(v, 4) if isinstance(v, float) else v)
                for k, v in self.__dict__.items()}


def _safe(n: Neighbour) -> bool:
    e = n.experience
    return not e.dropped and e.episode_category != "unsafe_stop"


def _local_good(n: Neighbour) -> float:
    return float(n.experience.local_success and _safe(n))


def _bound(good: float, total: float) -> float:
    p = (good + 1.0) / (total + 2.0)
    return p - math.sqrt(p * (1.0 - p) / (total + 2.0))


def _good(n: Neighbour) -> float:
    e = n.experience
    safe = not e.dropped and e.episode_category != "unsafe_stop"
    return float(e.local_success and e.episode_success and safe)


def summarise(option: str, neighbours: Sequence[Neighbour]) -> OptionEvidence:
    units: dict[str, list[Neighbour]] = defaultdict(list)
    for n in neighbours:
        units[n.experience.configuration].append(n)
    nan = float("nan")
    if not units:
        return OptionEvidence(option, 0, 0, 0.0, nan, nan, nan, nan, 0, nan,
                              _bound(0.0, 0.0), _bound(0.0, 0.0))
    total = local = done = good = local_good = time_w = time_sum = 0.0
    for group in units.values():
        w = max(n.weight for n in group)
        k = len(group)
        total += w
        local += w * sum(n.experience.local_success for n in group) / k
        done += w * sum(n.experience.episode_success for n in group) / k
        good += w * sum(_good(n) for n in group) / k
        local_good += w * sum(_local_good(n) for n in group) / k
        completed = [n.experience.cycle_time_s for n in group
                     if n.experience.episode_success]
        if completed:
            time_w += w
            time_sum += w * sum(completed) / len(completed)
    unsafe = sum(1 for n in neighbours if n.experience.dropped
                 or n.experience.episode_category == "unsafe_stop")
    return OptionEvidence(option, len(neighbours), len(units), total,
                          total / len(units), local / total, done / total,
                          good / total, unsafe,
                          time_sum / time_w if time_w else nan,
                          _bound(good, total), _bound(local_good, total))


def compare(evidence: Mapping[str, Sequence[Neighbour]]) -> dict[str, OptionEvidence]:
    return {name: summarise(name, ns) for name, ns in evidence.items()}
