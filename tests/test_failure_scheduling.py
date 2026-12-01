"""Deterministic trigger scheduling and physical event detection."""

from dataclasses import replace
from pathlib import Path

import mujoco
import pytest

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.scheduling import EventDetector, TriggerSchedule
from cnc_tending.failures.schema import Event, Trigger
from cnc_tending.tending.cycle import Stage, new_cell


def test_stage_trigger_fires_once_after_its_delay() -> None:
    schedule = TriggerSchedule(Trigger.at_stage(Stage.CLAMP, 0.5))
    schedule.notify_stage(Stage.SEAT_WORKPIECE, 10.0)
    assert not schedule.poll(20.0)
    schedule.notify_stage(Stage.CLAMP, 40.0)
    schedule.notify_stage(Stage.CLAMP, 45.0)  # first entry counts
    assert not schedule.poll(40.4)
    assert schedule.poll(40.5) and not schedule.poll(41.0)


def test_time_and_event_triggers() -> None:
    timed = TriggerSchedule(Trigger.at_time(3.0))
    assert not timed.poll(2.99) and timed.poll(3.0)
    event = TriggerSchedule(Trigger.on_event(Event.DOOR_MOVING, 1.0))
    event.notify_event(False, 1.0)
    assert not event.poll(5.0)
    event.notify_event(True, 6.0)
    event.notify_event(True, 7.0)
    assert not event.poll(6.5) and event.poll(7.0)


@pytest.fixture(scope="module")
def detector() -> EventDetector:
    config = replace(load_config(Path("experiments") / "billet.json"), seed=0)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    for _ in range(50):
        mujoco.mj_step(model, data)
    return EventDetector(new_cell(model, data))


def test_events_at_rest_after_reset(detector: EventDetector) -> None:
    assert detector.occurred(Event.EPISODE_START)
    for event in (Event.GRASP_DESCENT, Event.PART_LIFTED, Event.TRANSPORTING,
                  Event.INSERT_DESCENT, Event.JAW_CLOSING, Event.DOOR_MOVING,
                  Event.MACHINING_RUNNING):
        assert not detector.occurred(event), event


def test_door_motion_event(detector: EventDetector) -> None:
    cell = detector.cell
    cell.data.ctrl[cell.model.actuator("door_position").id] = 0.48
    for _ in range(100):
        mujoco.mj_step(cell.model, cell.data)
    assert detector.occurred(Event.DOOR_MOVING)
