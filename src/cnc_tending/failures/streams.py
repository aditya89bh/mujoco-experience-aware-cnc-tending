"""Named, isolated random streams derived from an episode seed.

Each consumer draws from its own stream, keyed by a stable name (CRC32, not
Python's per-process salted ``hash``). Drawing from one stream never
changes another. The nominal environment keeps its existing stream
(``numpy.random.default_rng(config.seed)`` in ``environment.reset``) and the
planner keeps its fixed seed, so enabling failure injection leaves nominal
sequences unchanged.
"""

from __future__ import annotations

import zlib

import numpy as np

FAILURE_SCHEDULE = "failure_schedule"
FAILURE_PARAMETERS = "failure_parameters"


class RandomStreams:
    def __init__(self, episode_seed: int) -> None:
        if isinstance(episode_seed, bool) or not isinstance(episode_seed, int) \
                or episode_seed < 0:
            raise ValueError("episode seed must be a non-negative integer")
        self.episode_seed = episode_seed
        self._streams: dict[str, np.random.Generator] = {}

    @staticmethod
    def key(name: str) -> int:
        return zlib.crc32(name.encode("utf-8"))

    def stream(self, name: str) -> np.random.Generator:
        """The generator for ``name``, created on first use and then reused."""
        if name not in self._streams:
            sequence = np.random.SeedSequence([self.episode_seed, self.key(name)])
            self._streams[name] = np.random.default_rng(sequence)
        return self._streams[name]
