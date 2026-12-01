"""Ground-truth injection records."""

import json

import pytest

from cnc_tending.failures.records import GroundTruthLog, InjectionRecord
from cnc_tending.failures.schema import Trigger
from cnc_tending.failures.taxonomy import FailureId


def test_record_lifecycle_and_serialisation() -> None:
    record = InjectionRecord("F06", "medium", {"force_n": 30.0},
                             Trigger.on_event("transporting").to_dict())
    assert record.failure_id is FailureId.F06 and not record.activated
    assert "slip" in record.cause.lower()
    record.activate(14.2, slip_m=0.004)
    record.consequences.append("part slipped 4 mm")
    log = GroundTruthLog([record], "failed")
    data = json.loads(json.dumps(log.to_dict()))
    entry = data["injections"][0]
    assert entry["failure_id"] == "F06" and entry["activated"] is True
    assert entry["activation_time_s"] == 14.2
    assert entry["measurements"]["slip_m"] == 0.004
    assert data["episode_outcome"] == "failed"


def test_record_rejects_unknown_ids_and_bad_times() -> None:
    with pytest.raises(ValueError):
        InjectionRecord("F99", "low", {}, {})
    record = InjectionRecord("F01", "low", {"displacement_m": 0.005}, {})
    with pytest.raises(ValueError):
        record.activate(float("nan"))


def test_observation_layer_does_not_depend_on_ground_truth() -> None:
    import cnc_tending.tending.observations as observations

    source = open(observations.__file__).read()
    assert "failures" not in source and "InjectionRecord" not in source
