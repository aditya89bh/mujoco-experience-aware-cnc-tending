"""Turn a request to tend a part into a declared episode.

A request names either a recorded Phase 8 episode (its record key: the
episode is then re-executed exactly) or a part, seed and controller. In
the second case the part's physical variation and the vise offset are
drawn from the seed as in the Phase 8 experiments, with no injected
failure, accurate measurement, no wear and the standard layout.
"""

from __future__ import annotations

from cnc_tending.phase8 import controllers as registry
from cnc_tending.phase8.matrix import variation
from cnc_tending.phase8.runner import Configuration, Episode

PARTS = ("billet", "cylinder", "irregular")
DEFAULT_CONTROLLER = "tuned-v3"


def episode_for(record_key: str = "", part: str = "billet", seed: int = 0,
                controller: str = "") -> Episode:
    if record_key:
        from cnc_tending.phase9.replay import find

        return find(record_key)
    if part not in PARTS:
        raise ValueError(f"unknown part {part!r}; one of {', '.join(PARTS)}")
    name = controller or DEFAULT_CONTROLLER
    registry.get(name)                     # unknown controllers raise here
    c = Configuration("ros", "ros", 0, part, int(seed), variation(part, int(seed), {}))
    return Episode(c, name)
