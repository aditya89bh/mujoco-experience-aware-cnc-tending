"""Memory configuration validation."""

import json
from pathlib import Path

import pytest

from cnc_tending.memory.configuration import MemoryConfig


def test_defaults_need_a_path_for_sqlite() -> None:
    with pytest.raises(ValueError, match="needs a path"):
        MemoryConfig()
    assert MemoryConfig(backend="memory").enabled


@pytest.mark.parametrize("data", [
    {"backend": "redis"}, {"backend": "memory", "mode": "append"},
    {"backend": "memory", "role": "test"}, {"backend": "memory", "policy": "llm"},
    {"backend": "memory", "top_k": 0}, {"backend": "memory", "min_similarity": 1.5},
    {"backend": "memory", "min_support": 0}, {"backend": "memory", "top_k": "5"},
    {"backend": "memory", "cache_enabled": "yes"},
    {"backend": "memory", "role": "evaluation", "mode": "writable"},
    {"backend": "memory", "colour": "red"},
])
def test_invalid_configurations_rejected(data: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        MemoryConfig.from_dict(data)


def test_file_round_trip_and_open(tmp_path: Path) -> None:
    config = MemoryConfig(backend="sqlite", path=tmp_path / "m.sqlite",
                          mode="writable", role="population", top_k=5)
    file = tmp_path / "memory.json"
    file.write_text(json.dumps(config.to_dict()))
    assert MemoryConfig.from_file(file) == config
    store = config.open()
    assert store is not None and store.writable
    assert MemoryConfig(backend="memory", mode="disabled").open() is None
