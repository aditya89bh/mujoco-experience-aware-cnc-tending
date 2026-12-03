"""Run Phase 7 evaluation episodes (items 17-24).

One episode is one controller on one configuration. Every controller of
a configuration is built from the same model (``evaluation.cells``):
the same part, seed, physical variation and, in Group B, the same
failure plan. The runner only observes. It times each selector call
through a pass-through wrapper, and it never writes an experience: the
local outcome of each choice point is computed from the episode
(``memory.v3.experience.local_outcome``), not by building experiences.
"""

from __future__ import annotations

import time
import traceback
from pathlib import Path
from typing import Any

from cnc_tending.evaluation.cells import build_cell, initial_state
from cnc_tending.evaluation.controllers import spec
from cnc_tending.evaluation.exposure import exposure
from cnc_tending.evaluation.fingerprints import controller_fingerprint, digests
from cnc_tending.evaluation.matrix import Configuration, Episode
from cnc_tending.evaluation.schema import SCHEMA_VERSION
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import evaluate
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.v3.experience import local_outcome
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.strategy.cell import StrategyCell
from cnc_tending.strategy.parameters import ActionOption

RUNNER_VERSION = "phase7-runner/1"
CHOICES = ("grip", "carry", "insertion")
NOT_ATTEMPTS = (None, "escalate", "safe_stop")
_DIGESTS: dict[str, str] = {}


def fingerprint(name: str) -> str:
    """The controller's code fingerprint, computed once per process."""
    if not _DIGESTS:
        _DIGESTS.update(digests())
    return controller_fingerprint(name, _DIGESTS)


class TimedSelector:
    """Passes every call to ``inner`` unchanged and records its wall time."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.name = inner.name
        self.calls_s: list[float] = []

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        start = time.perf_counter()
        try:
            picked: ActionOption = self.inner.choose(choice, offered, cell)
            return picked
        finally:
            self.calls_s.append(time.perf_counter() - start)

    @property
    def explanations(self) -> list[dict[str, Any]]:
        return list(getattr(self.inner, "explanations", []))


def injector(configuration: Configuration) -> FailureInjector:
    """The configuration's failure plan, or none (Group A)."""
    if not configuration.failure_id:
        return FailureInjector.disabled()
    failure = FailureScenarioConfig(FailureId(configuration.failure_id),
                                    Severity(configuration.severity),
                                    options=dict(configuration.options))
    return FailureInjector([plan(failure, configuration.part)])


def recovery_attempts(events: list[dict[str, Any]]) -> int:
    """Recovery actions executed (the Phase 6C count)."""
    return sum(1 for e in events if e.get("action") not in NOT_ATTEMPTS)


def run_episode(episode: Episode) -> dict[str, Any]:
    c = episode.configuration
    s = spec(episode.controller)
    record: dict[str, Any] = {
        "schema": SCHEMA_VERSION, "key": episode.key, "run": c.run, "group": c.group,
        "configuration": c.id, "index": c.index, "part": c.part, "seed": c.seed,
        "failure_id": c.failure_id, "severity": c.severity,
        "options": dict(c.options), "variation": c.variation.to_dict(),
        "controller": episode.controller,
        "controller_fingerprint": fingerprint(episode.controller),
        "selector": s.selector,
        "recovery": s.recovery, "store": s.store, "runner": RUNNER_VERSION}
    start = time.perf_counter()
    cell, handler = build_cell(episode.controller, c.part, c.seed, c.variation)
    record["initial_state"] = initial_state(cell)
    timed: TimedSelector | None = None
    if isinstance(cell, StrategyCell):
        timed = TimedSelector(cell.selector)
        cell.selector = timed
    try:
        found, log = run_injected_cycle(cell, c.part, c.seed, injector(c), handler)
    except Exception as error:      # a controller or simulation error is a result
        record.update({"exception": f"{type(error).__name__}: {error}",
                       "traceback": traceback.format_exc(limit=8),
                       "success": False, "dropped": False,
                       "recovery_attempts": 0, "cycle_time_s": None,
                       "wall_time_s": time.perf_counter() - start})
        return record
    finally:
        if isinstance(cell, StrategyCell):
            cell.stop_monitor()
    terminal = terminal_verdict(cell, found)
    events = list(found.recovery_events)
    record.update({
        "exception": "",
        "success": found.success, "failed_stage": found.failed_stage,
        "reason": found.reason, "cycle_time_s": found.cycle_time_s,
        "dropped": found.dropped,
        "unintended_contacts": list(found.unintended_contacts),
        "interlock_rejections": list(found.interlock_rejections),
        "max_in_hand_motion_m": found.max_in_hand_motion_m,
        "seating_error_m": found.seating_error_m,
        "placement_error_m": found.placement_error_m,
        "safe_state": found.safe_state,
        "final_machine_state": found.final_machine_state,
        "resumed_from": list(found.resumed_from),
        "stages": [{"stage": st.stage, "ok": st.ok, "reason": st.reason,
                    "start_s": st.start_s, "end_s": st.end_s} for st in found.stages],
        "recovery_attempts": recovery_attempts(events),
        "recovery_events": events,
        "terminal": terminal.to_dict(),
        "local": {choice: dict(zip(("success", "reason"),
                                   local_outcome(choice, found), strict=True))
                  for choice in CHOICES},
        "decisions": list(getattr(cell, "decisions", [])),
        "memory": timed.explanations if timed else [],
        "selector_calls_s": timed.calls_s if timed else [],
        "injection": log.to_dict(),
        "activation": exposure({"injection": log.to_dict()}),
        "failure": evaluate(found, log, terminal).to_dict() if c.failure_id else None,
        "wall_time_s": time.perf_counter() - start})
    return record


def check_store(stage: str, path: Path | None = None) -> dict[str, Any]:
    """Item 21: the frozen store, verified before and after a run. The
    memory controllers load it read-only (``memory.v3.store.load`` opens
    the SQLite file with ``read_only=True``) into immutable experiences,
    and nothing in the runner writes an experience."""
    from cnc_tending.evaluation import stores

    report = stores.verify(path or stores.STORE)
    return {"stage": stage, **report}
