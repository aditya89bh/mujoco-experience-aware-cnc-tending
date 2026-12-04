"""Items 25-27: two planned failures in one episode.

**Injection (item 25).** ``MultipleFailureInjector`` extends the frozen
``FailureInjector`` (which already accepts several plans) with what two
interacting failures need:

- each failure draws its random values from its own streams: the first
  from the episode seed exactly as a single failure does, the second from
  the seed offset by ``SECOND_STREAM_OFFSET``. A failure's draws never
  depend on whether, or when, the other one fired;
- the single-failure path is not changed: a configuration with one
  failure at its default timing is planned exactly as in Phase 7.

Nothing about the plan reaches a controller: injections act on the
simulator only, through the frozen scenario code.

**Combinations (item 26).** ``COMBINATIONS`` pairs failures that can occur
together in this workflow, each named by the two physical conditions:

- *orientation + friction* (F02 + F07): a part placed turned on the tray
  whose surfaces are also oily; both are set-up conditions;
- *fixture + grasp* (F04 + F05): a displaced vise, and the part knocked
  as the gripper closes on it;
- *disturbance + seating* (F14 + F10): a push on the part while it is
  carried, then a twist as it is seated;
- *obstacle + slip* (F08 + F06): an obstruction near the approach, and a
  pull on the part while it is carried.

Each failure of a pair acts on a different stage or a different body, so
both can physically happen in one cycle. Pairs such as a missing part with
anything else, or a door that never opens with a seating fault, cannot
both occur, and are not used. Where Phase 7 substituted a part for a
scenario (F02 and F10 on the cylinder use the irregular part), the same
substitution applies to a pair containing it.

**Timing (item 27).**

- ``default``: each failure fires at its own trigger. For F02 with F07
  both fire at the episode start (simultaneous); for the other
  combinations, the second fires later in the cycle (sequential).
- ``during-recovery``: the second failure fires at the first simulation
  step after recovery begins following the first failure's activation. If
  recovery never begins, the second failure never fires, and the record
  says so.

The ground-truth log records every failure's actual activation time and
status.

**Safety (item 28).** Two failures in one cycle change nothing about how
the cycle is judged or bounded. ``safety_audit`` checks every
multiple-failure record against the shared rules (``phase8.rules``): a
dropped part is never a success, the terminal verdict agrees with the
outcome, the recovery budget (actions in all, per stage, per action type)
was respected, every planned failure appears in the ground-truth log, and
a failure held for recovery never fired before recovery began. A record
that fails the audit is reported, never repaired or excluded.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from typing import Any

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, PlannedInjection
from cnc_tending.failures.injector import InjectionContext
from cnc_tending.failures.lifecycle import LifecycleState
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.streams import RandomStreams
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.phase8.runner import FAILURE_OPTIONS, INJECTORS, Configuration
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import Stage

MULTIPLE_VERSION = "phase8-multiple-failures/1"
SECOND_STREAM_OFFSET = 1_000_003
TIMINGS = ("default", "during-recovery")
COMBINATIONS: dict[str, tuple[str, str, str]] = {
    "orientation+friction": ("F02", "F07",
                             "part turned on the tray, slippery surfaces"),
    "fixture+grasp": ("F04", "F05", "vise displaced, grasp knocked while closing"),
    "disturbance+seating": ("F14", "F10", "push while carrying, twist while seating"),
    "obstacle+slip": ("F08", "F06", "approach obstructed, pull while carrying"),
}


class MultipleFailureInjector(FailureInjector):
    def __init__(self, plans: list[PlannedInjection], seed: int,
                 waiting: set[int] | None = None) -> None:
        super().__init__(plans)
        self.seed = seed
        self.waiting = set(waiting or ())       # plan indices held for recovery
        self.contexts: list[InjectionContext] = []
        self.recovery_started_s: float | None = None

    def attach(self, cell: CncCell, part: str, seed: int) -> tuple[
            Callable[[Stage, CncCell], None], ...]:
        hooks = super().attach(cell, part, seed)
        assert self.ctx is not None
        physics = self.ctx.physics
        self.contexts = [
            InjectionContext(cell, physics, RandomStreams(
                seed + i * SECOND_STREAM_OFFSET), part)
            for i in range(len(self.plans))]
        self.contexts[0] = self.ctx
        return hooks

    def _poll(self) -> None:
        assert self.ctx is not None and self._detector is not None
        now = self.ctx.physics.time_s
        for i, p in enumerate(self.plans):
            ctx = self.contexts[i] if self.contexts else self.ctx
            state = p.lifecycle.state
            if state is LifecycleState.ARMED:
                if i in self.waiting:
                    if self.recovery_started_s is not None:
                        self.waiting.discard(i)
                        self._activate_in(p, ctx, now)
                    continue
                trigger = p.schedule.trigger
                if trigger.event is not None and p.schedule.due_s is None:
                    p.schedule.notify_event(self._detector.occurred(trigger.event), now)
                if p.schedule.poll(now):
                    self._activate_in(p, ctx, now)
            elif state is LifecycleState.ACTIVE and p.injection.step(ctx):
                p.injection.restore(ctx)
                p.lifecycle.move(LifecycleState.COMPLETED, ctx.physics.time_s,
                                 "finished")
                p.injection.record.status = LifecycleState.COMPLETED.value
                p.injection.record.completion_time_s = ctx.physics.time_s

    def _activate_in(self, p: PlannedInjection, ctx: InjectionContext,
                     now: float) -> None:
        p.lifecycle.move(LifecycleState.ACTIVE, now)
        p.injection.record.status = LifecycleState.ACTIVE.value
        p.injection.record.activate(now)
        p.injection.activate(ctx)

    def finish(self, outcome: str = "") -> Any:
        if self.contexts and self.ctx is not None:
            now = self.ctx.physics.time_s
            for i, p in enumerate(self.plans):
                if p.lifecycle.state is LifecycleState.ACTIVE:
                    p.injection.restore(self.contexts[i])
                    p.lifecycle.move(LifecycleState.COMPLETED, now, "episode ended")
                    p.injection.record.status = LifecycleState.COMPLETED.value
                    p.injection.record.completion_time_s = now
        return super().finish(outcome)

    # --- recovery notification (timing "during-recovery") -----------------------
    def recovery_began(self) -> None:
        first = self.plans[0].lifecycle.state
        if self.recovery_started_s is None and first in (
                LifecycleState.ACTIVE, LifecycleState.COMPLETED):
            assert self.ctx is not None
            self.recovery_started_s = self.ctx.physics.time_s

    def wrap_handler(self, handler: Any) -> Any:
        return handler if handler is None or not self.waiting \
            else NotifyingHandler(handler, self)


class NotifyingHandler:
    """Passes every call to the shared recovery handler unchanged; tells
    the injector when recovery begins."""

    def __init__(self, inner: Any, injector: MultipleFailureInjector) -> None:
        self.inner, self.injector = inner, injector

    def on_failure(self, cell: CncCell, record: Any) -> str | None:
        # the cycle's only call into recovery (tending.cycle.RecoveryHandler)
        self.injector.recovery_began()
        resume: str | None = self.inner.on_failure(cell, record)
        return resume

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


def planned_injector(c: Configuration) -> MultipleFailureInjector:
    plans = []
    waiting = set()
    for i, (failure_id, severity, timing) in enumerate(c.failures):
        if timing not in TIMINGS:
            raise ValueError(f"unknown timing {timing!r}")
        config = FailureScenarioConfig(FailureId(failure_id), Severity(severity),
                                       options=dict(FAILURE_OPTIONS.get(failure_id,
                                                                        {})))
        plans.append(plan(config, c.part))
        if timing == "during-recovery":
            if i == 0:
                raise ValueError("the first failure cannot wait for recovery")
            waiting.add(i)
    return MultipleFailureInjector(plans, c.seed, waiting)


INJECTORS["multiple"] = planned_injector


# --- item 28: safety audit of a record -------------------------------------------

NOT_ATTEMPTS = (None, "escalate", "safe_stop")


def safety_audit(record: Mapping[str, Any]) -> list[str]:
    """Every way ``record`` breaks a shared rule; empty when it breaks none."""
    from cnc_tending.phase8 import rules

    budget = rules.values()["recovery_budget"]
    out: list[str] = []
    if record.get("exception"):
        return out                         # not executed: nothing to audit
    category = (record.get("terminal") or {}).get("category")
    if record.get("success") and record.get("dropped"):
        out.append("dropped part counted as success")
    if record.get("success") and category not in (None, "completed"):
        out.append(f"success with terminal category {category}")
    if record.get("dropped") and category not in (None, "unsafe_stop"):
        out.append(f"dropped part with terminal category {category}")
    # executed actions only: a proposal the budget refused has no result
    # (it is recorded with its refusal reason) and used no budget
    actions = [e for e in record.get("recovery_events", [])
               if e.get("action") not in NOT_ATTEMPTS and e.get("result")]
    if len(actions) > budget["total_attempts"]:
        out.append(f"{len(actions)} recovery actions > {budget['total_attempts']}")
    for stage, n in Counter(e.get("stage") for e in actions).items():
        if n > budget["stage_attempts"]:
            out.append(f"{n} recovery actions at {stage} > {budget['stage_attempts']}")
    for (stage, action), n in Counter((e.get("stage"), e.get("action"))
                                      for e in actions).items():
        if n > budget["action_attempts"]:
            out.append(f"{n} x {action} at {stage} > {budget['action_attempts']}")
    planned = [f[0] for f in record.get("failures", [])]
    logged = [a.get("failure_id") for a in record.get("activations", [])]
    if sorted(planned) != sorted(str(x) for x in logged):
        out.append(f"planned {planned}, ground truth logged {logged}")
    starts = [(e.get("result") or {}).get("start_s")
              for e in record.get("recovery_events", [])]
    first_recovery = min((s for s in starts if s is not None), default=None)
    fired = {str(a.get("failure_id")): a.get("activation_time_s")
             for a in record.get("activations", [])}
    for fid, _, timing in record.get("failures", []):
        t = fired.get(fid)
        if timing == "during-recovery" and t is not None and (
                first_recovery is None or t < first_recovery - 1e-9):
            out.append(f"{fid} fired at {t} before recovery began")
    return out
