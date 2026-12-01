"""The failure injection engine: scheduling, lifecycle and restoration.

``FailureInjector`` attaches to an existing cell through the arm's step
hooks and the tending cycle's stage hooks. It does not run its own
simulation loop, and it never changes controller decisions, observations
or safety checks; it only applies the planned physical changes when their
triggers fire. ``finish`` restores every temporary change and finalises the
ground-truth records.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import mujoco

from cnc_tending.failures.injector import Injection, InjectionContext
from cnc_tending.failures.lifecycle import Lifecycle, LifecycleState
from cnc_tending.failures.physics import MuJoCoPhysics
from cnc_tending.failures.records import GroundTruthLog
from cnc_tending.failures.scheduling import EventDetector, TriggerSchedule
from cnc_tending.failures.schema import Trigger, TriggerKind
from cnc_tending.failures.streams import RandomStreams
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import CycleEpisode, RecoveryHandler, Stage, run_cycle


@dataclass
class PlannedInjection:
    injection: Injection
    schedule: TriggerSchedule
    lifecycle: Lifecycle = field(default_factory=Lifecycle)

    @classmethod
    def of(cls, injection: Injection, trigger: Trigger) -> PlannedInjection:
        return cls(injection, TriggerSchedule(trigger))


class FailureInjector:
    def __init__(self, plans: list[PlannedInjection] | None = None) -> None:
        self.plans = plans or []
        self.log = GroundTruthLog([p.injection.record for p in self.plans])
        self.ctx: InjectionContext | None = None
        self._detector: EventDetector | None = None
        self._attached: tuple[CncCell, Callable[[mujoco.MjData], None]] | None = None

    @classmethod
    def disabled(cls) -> FailureInjector:
        """No-failure control mode: attaches nothing, changes nothing."""
        return cls([])

    @property
    def enabled(self) -> bool:
        return bool(self.plans)

    def attach(self, cell: CncCell, part: str, seed: int) -> tuple[Callable[
            [Stage, CncCell], None], ...]:
        """Arm the plans on ``cell``; returns the stage hooks for run_cycle."""
        if not self.enabled:
            return ()
        self.ctx = InjectionContext(cell, MuJoCoPhysics(cell.model, cell.data),
                                    RandomStreams(seed), part)
        self._detector = EventDetector(cell)
        for plan in self.plans:
            plan.lifecycle.move(LifecycleState.ARMED, float(cell.data.time))
            plan.injection.record.status = LifecycleState.ARMED.value
        cell.robot.arm.step_hooks.append(self._on_step)
        self._attached = (cell, self._on_step)
        self._poll()  # episode-start triggers fire before the first stage
        return (self._on_stage,)

    def _on_stage(self, stage: Stage, cell: CncCell) -> None:
        for plan in self.plans:
            plan.schedule.notify_stage(stage, float(cell.data.time))
        self._poll()

    def _on_step(self, data: mujoco.MjData) -> None:
        self._poll()

    def _poll(self) -> None:
        assert self.ctx is not None and self._detector is not None
        now = self.ctx.physics.time_s
        for plan in self.plans:
            state = plan.lifecycle.state
            if state is LifecycleState.ARMED:
                trigger = plan.schedule.trigger
                if trigger.kind is TriggerKind.EVENT and plan.schedule.due_s is None:
                    assert trigger.event is not None
                    plan.schedule.notify_event(self._detector.occurred(trigger.event),
                                               now)
                if plan.schedule.poll(now):
                    self._activate(plan, now)
            elif state is LifecycleState.ACTIVE and plan.injection.step(self.ctx):
                self._complete(plan, self.ctx.physics.time_s, "finished")

    def _activate(self, plan: PlannedInjection, now: float) -> None:
        assert self.ctx is not None
        plan.lifecycle.move(LifecycleState.ACTIVE, now)
        record = plan.injection.record
        record.status = LifecycleState.ACTIVE.value
        record.activate(now)
        plan.injection.activate(self.ctx)

    def _complete(self, plan: PlannedInjection, now: float, reason: str) -> None:
        assert self.ctx is not None
        plan.injection.restore(self.ctx)
        plan.lifecycle.move(LifecycleState.COMPLETED, now, reason)
        plan.injection.record.status = LifecycleState.COMPLETED.value
        plan.injection.record.completion_time_s = now

    def finish(self, outcome: str = "") -> GroundTruthLog:
        """End of episode: complete or mark untriggered, restore everything,
        and detach. Safe to call once the episode stopped for any reason."""
        if self.ctx is not None:
            now = self.ctx.physics.time_s
            for plan in self.plans:
                if plan.lifecycle.state is LifecycleState.ACTIVE:
                    self._complete(plan, now, "episode ended")
                elif plan.lifecycle.state is LifecycleState.ARMED:
                    plan.lifecycle.move(LifecycleState.NOT_TRIGGERED, now,
                                        "episode ended before the trigger")
                    plan.injection.record.status = LifecycleState.NOT_TRIGGERED.value
            self.ctx.physics.restore()
        if self._attached is not None:
            cell, hook = self._attached
            if hook in cell.robot.arm.step_hooks:
                cell.robot.arm.step_hooks.remove(hook)
            self._attached = None
        self.log.episode_outcome = outcome
        return self.log


def run_injected_cycle(
    cell: CncCell, part: str, seed: int, injector: FailureInjector,
    recovery: RecoveryHandler | None = None,
) -> tuple[CycleEpisode, GroundTruthLog]:
    """Run one tending cycle with ``injector`` attached, then finish it.

    With ``FailureInjector.disabled()`` this is exactly ``run_cycle``.
    """
    hooks = injector.attach(cell, part, seed)
    try:
        episode = run_cycle(cell, part, seed, stage_hooks=hooks, recovery=recovery)
    finally:
        log = injector.finish()
    log.episode_outcome = "success" if episode.success else (
        f"failed at {episode.failed_stage}")
    return episode, log
