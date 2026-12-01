"""Every example failure configuration loads and resolves."""

from pathlib import Path

import pytest

from cnc_tending.failures.configuration import load_failure_config
from cnc_tending.failures.registry import default_registry
from cnc_tending.failures.taxonomy import FailureId

EXAMPLES = Path("experiments") / "failures"


def test_one_example_per_scenario() -> None:
    names = sorted(p.stem for p in EXAMPLES.glob("F*.json"))
    assert names == [f.value for f in FailureId]


@pytest.mark.parametrize("fid", list(FailureId))
def test_example_resolves_for_every_compatible_part(fid: FailureId) -> None:
    config = load_failure_config(EXAMPLES / f"{fid.value}.json")
    assert config.failure_id is fid and config.description
    for part in sorted(default_registry().get(fid).compatible_parts):
        params, trigger = config.resolve(part)
        assert params and trigger
