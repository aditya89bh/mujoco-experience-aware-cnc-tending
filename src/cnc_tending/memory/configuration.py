"""Validated memory configuration.

A configuration names the store (backend and location), its role in the
experiment (which data partition it belongs to), whether it may be
written, which memory policy reads it, and the retrieval limits.
Unknown fields and out-of-range values are rejected. An evaluation
store is always read-only.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any, Literal, cast

from cnc_tending.memory.adapter import Backend, ExternalMemoryAdapter

Mode = Literal["disabled", "read_only", "writable"]
Role = Literal["development", "population", "validation", "evaluation",
               "demonstration"]
PolicyName = Literal["structured-memory", "hybrid-memory"]
BACKENDS = ("memory", "jsonl", "sqlite")
MODES = ("disabled", "read_only", "writable")
ROLES = ("development", "population", "validation", "evaluation", "demonstration")
POLICIES = ("structured-memory", "hybrid-memory")


@dataclass(frozen=True)
class MemoryConfig:
    backend: Backend = "sqlite"
    path: Path | None = None
    mode: Mode = "read_only"
    role: Role = "development"
    policy: PolicyName = "structured-memory"
    top_k: int = 10                    # experiences considered per decision
    min_similarity: float = 0.5        # below this an experience is not evidence
    min_support: int = 2               # supporting experiences needed to act
    cache_enabled: bool = True         # cache retrievals within one process
    weights_version: str = "v1"        # versioned similarity weights

    def __post_init__(self) -> None:
        problems = []
        if self.backend not in BACKENDS:
            problems.append(f"backend must be one of {BACKENDS}")
        if self.mode not in MODES:
            problems.append(f"mode must be one of {MODES}")
        if self.role not in ROLES:
            problems.append(f"role must be one of {ROLES}")
        if self.policy not in POLICIES:
            problems.append(f"policy must be one of {POLICIES}")
        if self.backend != "memory" and self.mode != "disabled" and self.path is None:
            problems.append(f"{self.backend} backend needs a path")
        if self.role == "evaluation" and self.mode == "writable":
            problems.append("evaluation stores are read-only")
        if not 1 <= self.top_k <= 100:
            problems.append("top_k must be in 1..100")
        if not 0.0 <= self.min_similarity <= 1.0:
            problems.append("min_similarity must be in [0, 1]")
        if self.min_support < 1:
            problems.append("min_support must be at least 1")
        if not self.weights_version.strip():
            problems.append("weights_version must be non-empty")
        if problems:
            raise ValueError("invalid memory configuration: " + "; ".join(problems))

    @property
    def enabled(self) -> bool:
        return self.mode != "disabled"

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MemoryConfig:
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known)
        if unknown:
            raise ValueError(f"unknown memory configuration fields: {unknown}")
        values = dict(data)
        if values.get("path") is not None:
            values["path"] = Path(values["path"])
        for name in ("top_k", "min_support"):
            if name in values and (not isinstance(values[name], int)
                                   or isinstance(values[name], bool)):
                raise ValueError(f"{name} must be an integer")
        if "cache_enabled" in values and not isinstance(values["cache_enabled"], bool):
            raise ValueError("cache_enabled must be a boolean")
        if "min_similarity" in values:
            values["min_similarity"] = float(values["min_similarity"])
        return cls(**values)

    @classmethod
    def from_file(cls, path: Path) -> MemoryConfig:
        return cls.from_dict(cast(dict[str, Any], json.loads(path.read_text())))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["path"] = None if self.path is None else str(self.path)
        return data

    def open(self) -> ExternalMemoryAdapter | None:
        """The configured store, or None when memory is disabled."""
        if not self.enabled:
            return None
        return ExternalMemoryAdapter.open(self.backend, self.path,
                                          read_only=self.mode == "read_only")
