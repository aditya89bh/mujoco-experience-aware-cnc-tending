"""Run one episode while observing it, without changing it.

``run`` executes an episode exactly as the Phase 8 runner does and calls
``on_snapshot`` at a fixed simulated-time rate and ``on_stage`` at the
start of every cycle stage. Both callbacks only receive copies of state;
the simulator is never written. ``tests/test_bridge.py`` checks that an
observed episode reproduces its stored record.

The frozen runner is not edited: for the duration of one run, its
``build_cell`` and ``injector`` functions are wrapped to attach the
observers (the same technique as ``phase9.replay``). Runs are therefore
not thread-safe; a node runs one episode at a time.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from typing import Any

from cnc_tending.bridge.state import Snapshot, SnapshotReader
from cnc_tending.phase8 import runner
from cnc_tending.phase8.runner import Configuration, Episode

SnapshotCallback = Callable[[Snapshot], None]
StageCallback = Callable[[str, float], None]
ModelCallback = Callable[[Any], None]


class Sampler:
    """Step hook: a snapshot every ``1 / rate_hz`` simulated seconds."""

    def __init__(self, cell: Any, callback: SnapshotCallback, rate_hz: float) -> None:
        self.reader = SnapshotReader(cell.model)
        self.machine = getattr(cell, "machine", None)
        self.callback = callback
        self.interval = 1.0 / rate_hz
        self._next = 0.0
        self.count = 0

    def __call__(self, data: Any) -> None:
        if data.time + 1e-9 < self._next:
            return
        self._next = data.time + self.interval
        self.callback(self.reader.read(data, self.machine))
        self.count += 1


class _StageHooks:
    """Wraps an injector so that its stage hooks also report the stage."""

    def __init__(self, inner: Any, on_stage: StageCallback) -> None:
        self._inner = inner
        self._on_stage = on_stage

    def attach(self, cell: Any, part: str, seed: int) -> tuple[Any, ...]:
        hooks = self._inner.attach(cell, part, seed)

        def report(stage: Any, cell: Any) -> None:
            self._on_stage(str(getattr(stage, "value", stage)), float(cell.data.time))

        return (report, *hooks)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


@contextlib.contextmanager
def observing(on_snapshot: SnapshotCallback | None, on_stage: StageCallback | None,
              rate_hz: float = 50.0, on_model: ModelCallback | None = None
              ) -> Iterator[list[Sampler]]:
    samplers: list[Sampler] = []
    original_cell = runner.build_cell
    original_injector = runner.injector

    def build_cell(c: Configuration, name: str, selector: Any = None) -> Any:
        cell, handler = original_cell(c, name, selector)
        if on_model is not None:      # the episode's model, before its first step
            on_model(cell.model)
        if on_snapshot is not None:
            sampler = Sampler(cell, on_snapshot, rate_hz)
            cell.robot.arm.step_hooks.append(sampler)
            samplers.append(sampler)
        return cell, handler

    def injector(c: Configuration) -> Any:
        found = original_injector(c)
        return found if on_stage is None else _StageHooks(found, on_stage)

    setattr(runner, "build_cell", build_cell)  # noqa: B010
    setattr(runner, "injector", injector)  # noqa: B010
    try:
        yield samplers
    finally:
        setattr(runner, "build_cell", original_cell)  # noqa: B010
        setattr(runner, "injector", original_injector)  # noqa: B010


def run(episode: Episode, on_snapshot: SnapshotCallback | None = None,
        on_stage: StageCallback | None = None, rate_hz: float = 50.0,
        on_model: ModelCallback | None = None) -> dict[str, Any]:
    """Execute ``episode`` with the frozen runner, observed; its record."""
    with observing(on_snapshot, on_stage, rate_hz, on_model):
        record, _ = runner.execute(episode)
    return record
