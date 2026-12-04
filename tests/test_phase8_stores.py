"""Items 20-23: the expanded store, its variants and restricted memory."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from cnc_tending.phase8 import stores
from cnc_tending.phase8.adaptive import frozen_store
from cnc_tending.phase8.population import payload_of


def _collected(n: int) -> list[dict[str, object]]:
    """Fake collection records: copies of frozen experiences re-tagged as
    Phase 8 population experiences on population seeds."""
    out = []
    for i, e in enumerate(frozen_store()[:n]):
        seed = 7200 + i // 3
        moved = replace(e, experience_id=f"p8:{e.experience_id}",
                        episode_id=f"p8ep{seed}", configuration=f"p8cfg{seed}",
                        seed=seed, partition="8-population")
        out.append({"key": moved.episode_id, "experiences": [payload_of(moved)]})
    return out


def test_expanded_store_keeps_the_original_and_adds_collected(tmp_path: Path) -> None:
    path = tmp_path / "expanded.sqlite"
    info = stores.build_expanded(_collected(30), path)
    assert info["experiences"] == len(frozen_store()) + 30
    assert info["by_partition"] == {"6c-population": len(frozen_store()),
                                    "8-population": 30}
    loaded = stores.load(path)
    original = {e.experience_id: e for e in frozen_store()}
    for e in loaded:
        if e.experience_id in original:
            assert e == original[e.experience_id]          # copied unchanged
    with pytest.raises(FileExistsError):
        stores.build_expanded(_collected(3), path)


def test_evaluation_experience_is_refused(tmp_path: Path) -> None:
    e = replace(frozen_store()[0], experience_id="bad", seed=8650,
                partition="8-evaluation")
    with pytest.raises(ValueError):
        stores.write([e], tmp_path / "s.sqlite")
    mislabelled = replace(frozen_store()[0], experience_id="bad2", seed=8650,
                          partition="8-population")
    with pytest.raises(ValueError):
        stores.write([mislabelled], tmp_path / "t.sqlite")


def test_variants_are_reproducible_and_whole_configurations(tmp_path: Path) -> None:
    path = tmp_path / "expanded.sqlite"
    stores.build_expanded(_collected(60), path)
    failures = {"p8ep7200"}
    data = stores.manifest(path, failures)
    again = stores.manifest(path, failures)
    assert data["variants"] == again["variants"]
    v = data["variants"]
    expanded = {e.experience_id: e for e in stores.load(path)}
    assert len(v["x100"]["ids"]) == len(expanded)
    assert len(v["original"]["ids"]) == len(frozen_store())
    assert len(v["div450"]["ids"]) == len(frozen_store())
    for name in ("x25a", "x25b", "x50a"):
        chosen = {expanded[i].configuration for i in v[name]["ids"]}
        whole = [i for i, e in expanded.items() if e.configuration in chosen]
        assert sorted(whole) == v[name]["ids"]
    assert v["x25a"]["ids"] != v["x25b"]["ids"]
    assert not any(expanded[i].episode_id == "p8ep7200" for i in v["nofail"]["ids"])


def test_restricted_memory_uses_memory_only_at_its_choices() -> None:
    from cnc_tending.phase8 import controllers as registry

    spec = registry.get("memory-hybrid-p8-x100-carry")
    assert spec.choices == ("carry",) and spec.base == "memory-hybrid-v3"
    selector = stores.RestrictedMemorySelector(frozen_store(), "hybrid", ("carry",))
    assert selector.choices == ("carry",)
    assert {registry.get(f"memory-hybrid-p8-{n}").store
            for n in stores.STORE_VARIANTS} == set(stores.STORE_VARIANTS)


def test_target_store_holds_second_cell_experience_only(tmp_path: Path) -> None:
    records = _collected(6)
    with pytest.raises(ValueError):
        stores.build_target(records, tmp_path / "t.sqlite")
    moved = []
    for i, e in enumerate(frozen_store()[:6]):
        seed = 7500 + i // 3
        moved.append({"experiences": [payload_of(replace(
            e, experience_id=f"t:{e.experience_id}", seed=seed,
            configuration=f"t{seed}", partition="8-transfer-population"))]})
    info = stores.build_target(moved, tmp_path / "t.sqlite")
    assert info["by_partition"] == {"8-transfer-population": 6}
