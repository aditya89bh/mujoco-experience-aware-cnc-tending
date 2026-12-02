"""Building memory policies from a memory configuration.

The store is opened read-only and read once. If it cannot be opened, or
holds corrupted records, the policy is still built, with whatever valid
experience could be read (possibly none), and the problem is noted: an
unavailable memory makes the policy fall back to the reactive order, it
never stops recovery or produces an experience-based recommendation from
nothing.
"""

from __future__ import annotations

from dataclasses import replace

from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.contracts import MemoryUnavailableError
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.persistence import load_valid
from cnc_tending.memory.structured_policy import MemorySettings, StructuredMemoryPolicy


def settings_of(config: MemoryConfig) -> MemorySettings:
    return MemorySettings(min_similarity=config.min_similarity,
                          min_support=float(config.min_support), top_k=config.top_k)


def build_structured_policy(config: MemoryConfig) -> StructuredMemoryPolicy:
    notes: list[str] = []
    experiences: list[RecoveryExperience] = []
    try:
        store = replace(config, mode="read_only").open() if config.enabled else None
        if store is None:
            notes.append("memory disabled")
        else:
            experiences, _, problems = load_valid(store)
            store.close()
            notes.extend(f"skipped record: {p}" for p in problems)
    except MemoryUnavailableError as exc:
        notes.append(f"memory unavailable: {exc}")
    policy = StructuredMemoryPolicy(experiences, settings_of(config))
    policy.notes.extend(notes)
    return policy
