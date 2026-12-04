"""The Phase 8 episode runner, shared by every Phase 8 experiment.

One episode is one controller on one configuration under one set of
conditions. As in Phase 7, every controller of a configuration is built
from the same model and starts from the same state with the same failure
plan; Phase 8 adds the conditions under test:

- ``observation``: the measurement-error level controllers observe through
  (``phase8.observation``);
- ``part``: an evaluated or a new workpiece design (``phase8.parts``);
- ``failures``: zero, one or two planned failures (``phase8.failures``);
- ``wear``: equipment condition of one cycle of a degradation sequence
  (``phase8.degradation``);
- ``layout``: the workcell configuration (``phase8.workcell``).

The runner only observes and records. It never writes an experience to a
store; the only exception is the sequential updating-memory experiment,
which runs separately (``phase8.degradation``).
"""

from __future__ import annotations

import json
import time
import traceback
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.environment.configuration import WorkcellConfig
from cnc_tending.environment.io import load_config
from cnc_tending.evaluation.cells import MACHINING_S, initial_state
from cnc_tending.evaluation.controllers import CONTROLLERS as PHASE7
from cnc_tending.evaluation.exposure import exposure
from cnc_tending.evaluation.runner import (
    CHOICES,
    TimedSelector,
    read_records,
    recovery_attempts,
)
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import evaluate
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.v3.experience import local_outcome
from cnc_tending.phase8 import controllers as registry
from cnc_tending.phase8.observation import LEVELS, Observer, observed_cell
from cnc_tending.recovery.controller import RecoveryController, controller
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.strategy.cell import Selector, StrategyCell
from cnc_tending.strategy.variations import PhysicalVariation, build, designed_rotation
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.cycle import new_cell

RUNNER_VERSION = "phase8-runner/1"
EXPERIMENTS = Path("experiments")
PART_DIRS = (EXPERIMENTS, EXPERIMENTS / "phase8_parts")


@dataclass(frozen=True)
class Configuration:
    run: str
    block: str
    index: int
    part: str
    seed: int
    variation: PhysicalVariation
    observation: str = "accurate"
    # (failure id, severity, timing) of each planned failure
    failures: tuple[tuple[str, str, str], ...] = field(default=())
    wear: tuple[tuple[str, float], ...] = field(default=())
    layout: str = "standard"
    sequence: str = ""
    cycle: int = 0

    @property
    def unit(self) -> str:
        """The independent unit: the configuration without its conditions
        (a degradation sequence for sequential experiments)."""
        return self.sequence or f"{self.block}{self.index:03d}|{self.part}|{self.seed}"

    @property
    def id(self) -> str:
        failures = "+".join(f"{f}-{s}-{t}" for f, s, t in self.failures) or "normal"
        wear = ",".join(f"{k}={v:g}" for k, v in self.wear) or "new"
        cycle = f"|c{self.cycle:02d}" if self.sequence else ""
        return (f"{self.unit}{cycle}|{failures}|obs={self.observation}|"
                f"wear={wear}|cell={self.layout}")

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["variation"] = self.variation.to_dict()
        return out


@dataclass(frozen=True)
class Episode:
    configuration: Configuration
    controller: str

    @property
    def key(self) -> str:
        return f"{self.configuration.run}|{self.configuration.id}|{self.controller}"


# --- building one episode ------------------------------------------------------

def part_path(part: str) -> Path:
    for root in PART_DIRS:
        path = root / f"{part}.json"
        if path.exists():
            return path
    raise FileNotFoundError(f"no workpiece design {part!r} in {PART_DIRS}")


# Later items register condition hooks here: a configuration hook edits the
# workcell configuration before the model is compiled (layout); a model hook
# edits the compiled model before the episode starts (wear). Both are the
# same for every controller of a configuration.
CONFIG_HOOKS: dict[str, Callable[[WorkcellConfig, Configuration], WorkcellConfig]] = {}
MODEL_HOOKS: dict[str, Callable[[mujoco.MjModel, Configuration], None]] = {}


def _conditions(c: Configuration) -> None:
    """Import the module that registers a condition's hooks on first use."""
    import importlib

    if c.wear and "wear" not in CONFIG_HOOKS:
        importlib.import_module("cnc_tending.phase8.degradation")
    if c.layout != "standard" and "layout" not in CONFIG_HOOKS:
        importlib.import_module("cnc_tending.phase8.workcell")


def workcell(c: Configuration) -> WorkcellConfig:
    _conditions(c)
    config = replace(load_config(part_path(c.part)), seed=c.seed)
    for hook in CONFIG_HOOKS.values():
        config = hook(config, c)
    return config


def build_model(c: Configuration) -> tuple[mujoco.MjModel, mujoco.MjData]:
    model, data = build(workcell(c), c.variation)
    if MODEL_HOOKS and (c.wear or c.layout != "standard"):
        for hook in MODEL_HOOKS.values():
            hook(model, c)
        mujoco.mj_forward(model, data)
    return model, data


SELECTOR_FACTORIES: dict[str, Callable[[registry.Phase8Controller], Selector]] = {}


def make_selector(name: str) -> Selector | None:
    spec = registry.get(name)
    if PHASE7[spec.base].cell == "plain":
        return None
    for prefix, factory in SELECTOR_FACTORIES.items():
        if name.startswith(prefix):
            return factory(spec)
    from cnc_tending.evaluation.cells import make_selector as phase7_selector

    return phase7_selector(spec.base)


INJECTORS: dict[str, Callable[[Configuration], FailureInjector]] = {}
# The scenario options and substitutions of the Phase 7 failure matrix
# (experiments/phase7_group_b.json), used unchanged.
FAILURE_OPTIONS: dict[str, dict[str, str]] = {"F14": {"target": "raw_workpiece"}}
SUBSTITUTIONS: dict[str, dict[str, str]] = {"cylinder": {"F02": "irregular",
                                                         "F10": "irregular"}}


def injector(c: Configuration) -> FailureInjector:
    """No failure, one failure (exactly as Phase 7 plans it) or, through a
    registered injector, more than one (item 25)."""
    if not c.failures:
        return FailureInjector.disabled()
    if len(c.failures) == 1 and c.failures[0][2] == "default":
        failure_id, severity, _ = c.failures[0]
        config = FailureScenarioConfig(FailureId(failure_id), Severity(severity),
                                       options=dict(FAILURE_OPTIONS.get(failure_id,
                                                                        {})))
        return FailureInjector([plan(config, c.part)])
    if "multiple" not in INJECTORS:
        import cnc_tending.phase8.failures  # noqa: F401  (registers it)
    return INJECTORS["multiple"](c)


def build_cell(c: Configuration, name: str,
               selector: Selector | None = None
               ) -> tuple[CncCell, RecoveryController | None]:
    spec = registry.get(name)
    base = PHASE7[spec.base]
    model, data = build_model(c)
    cell: CncCell
    if base.cell == "plain":
        cell = new_cell(model, data, MACHINING_S)
    else:
        chooser = selector if selector is not None else make_selector(name)
        cell = observed_cell(model, data, MACHINING_S, chooser,
                             Observer(LEVELS[c.observation], c.seed))
    cell.expected_rotation = designed_rotation_of(c.part)
    return cell, controller(base.recovery)


def designed_rotation_of(part: str) -> Any:
    path = part_path(part)
    return designed_rotation(path.stem, path.parent)


# --- one episode ---------------------------------------------------------------

def run_episode(episode: Episode, selector: Selector | None = None) -> dict[str, Any]:
    return execute(episode, selector)[0]


# Hooks that add to a finished record (for example the experiences of a
# population episode); called with the record, the cycle episode, the cell
# and the terminal verdict.
Finisher = Callable[[dict[str, Any], Any, CncCell, Any], None]


def execute(episode: Episode, selector: Selector | None = None,
            finish: Finisher | None = None) -> tuple[dict[str, Any], CncCell]:
    c = episode.configuration
    spec = registry.get(episode.controller)
    record: dict[str, Any] = {
        "runner": RUNNER_VERSION, "key": episode.key, "unit": c.unit,
        "configuration": c.id, **c.to_dict(), "controller": episode.controller,
        "group": c.block, "failure_id": "+".join(f for f, _, _ in c.failures),
        "severity": "+".join(s for _, s, _ in c.failures),
        "base": spec.base, "store": spec.store, "memory_choices": list(spec.choices)}
    start = time.perf_counter()
    cell, handler = build_cell(c, episode.controller, selector)
    record["initial_state"] = initial_state(cell)
    timed: TimedSelector | None = None
    if isinstance(cell, StrategyCell):
        timed = TimedSelector(cell.selector)
        cell.selector = timed
    plan = injector(c)
    wrap = getattr(plan, "wrap_handler", None)
    if wrap is not None:
        handler = wrap(handler)
    try:
        found, log = run_injected_cycle(cell, c.part, c.seed, plan, handler)
    except Exception as error:          # a controller or simulation error is a result
        record.update({"exception": f"{type(error).__name__}: {error}",
                       "traceback": traceback.format_exc(limit=8),
                       "success": False, "dropped": False, "recovery_attempts": 0,
                       "cycle_time_s": None,
                       "wall_time_s": time.perf_counter() - start})
        return record, cell
    finally:
        if isinstance(cell, StrategyCell):
            cell.stop_monitor()
    terminal = terminal_verdict(cell, found)
    events = list(found.recovery_events)
    injection = log.to_dict()
    record.update({
        "exception": "", "success": found.success,
        "failed_stage": found.failed_stage, "reason": found.reason,
        "cycle_time_s": found.cycle_time_s, "dropped": found.dropped,
        "unintended_contacts": list(found.unintended_contacts),
        "interlock_rejections": list(found.interlock_rejections),
        "max_in_hand_motion_m": found.max_in_hand_motion_m,
        "seating_error_m": found.seating_error_m,
        "safe_state": found.safe_state,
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
        "injection": injection,
        "activation": exposure({"injection": injection}),
        "activations": [{"failure_id": i.get("failure_id"), "status": i.get("status"),
                         "activation_time_s": i.get("activation_time_s")}
                        for i in _injections(injection)],
        "failure": failure_evaluation(found, log, terminal, c),
        "wall_time_s": time.perf_counter() - start})
    if finish is not None:
        finish(record, found, cell, terminal)
    return record, cell


def failure_evaluation(found: Any, log: Any, terminal: Any,
                       c: Configuration) -> dict[str, Any] | None:
    """The frozen Phase 7 failure scoring. It scores one injection per
    episode; with two (item 25) each is scored alone against the shared
    episode (``per_failure``). A symptom after both activations is then
    credited to each, so per-failure detection is an upper bound."""
    if not c.failures:
        return None
    if len(log.injections) == 1:
        return dict(evaluate(found, log, terminal).to_dict())
    return {"per_failure": [evaluate(found, replace(log, injections=[i]),
                                     terminal).to_dict()
                            for i in log.injections],
            "scoring": "each failure alone against the shared episode"}


def _injections(injection: Mapping[str, Any]) -> list[dict[str, Any]]:
    found = injection.get("injections", [])
    return [dict(i) for i in found] if isinstance(found, list) else []


def unsafe(record: Mapping[str, Any]) -> bool:
    terminal = record.get("terminal") or {}
    return bool(record.get("dropped")) or terminal.get("category") == "unsafe_stop"


# --- running many --------------------------------------------------------------

def completeness(episodes: Sequence[Episode],
                 records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Every declared episode exactly once, and nothing else."""
    declared = {e.key for e in episodes}
    keys = [r["key"] for r in records]
    counts = Counter(keys)
    duplicates = sorted(k for k, n in counts.items() if n > 1)
    return {"declared": len(declared), "records": len(records),
            "missing": sorted(declared - set(keys)), "duplicates": duplicates,
            "undeclared": sorted(set(keys) - declared)}


def harness_error(episode: Episode, error: BaseException) -> dict[str, Any]:
    """The record of an episode whose worker raised outside ``execute``'s
    own guard (e.g. in a finisher): kept, marked, never silently lost."""
    c = episode.configuration
    return {"runner": RUNNER_VERSION, "key": episode.key, "unit": c.unit,
            "configuration": c.id, **c.to_dict(), "controller": episode.controller,
            "exception": f"harness {type(error).__name__}: {error}",
            "harness_error": True, "success": False, "dropped": False,
            "recovery_attempts": 0, "cycle_time_s": None}


def run(episodes: Sequence[Episode], out: Path, workers: int = 4,
        runner: Callable[[Episode], dict[str, Any]] = run_episode) -> dict[str, Any]:
    """Run every declared episode not yet in ``out``; resumable, parallel.
    Finished records are never rewritten; an interrupted final line is set
    aside by ``read_records``."""
    records = read_records(out)
    state = completeness(episodes, records)
    if state["duplicates"] or state["undeclared"]:
        raise RuntimeError(f"{out}: duplicate or undeclared episodes")
    done = {r["key"] for r in records}
    todo = [e for e in episodes if e.key not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a") as stream:
        if workers <= 1:
            for e in todo:
                stream.write(json.dumps(runner(e), default=str) + "\n")
                stream.flush()
        else:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(runner, e): e for e in todo}
                for future in as_completed(futures):
                    try:
                        record = future.result()
                    except Exception as error:   # outside the episode's own guard
                        record = harness_error(futures[future], error)
                    stream.write(json.dumps(record, default=str) + "\n")
                    stream.flush()
    return {"ran": len(todo), "skipped": len(done),
            **completeness(episodes, read_records(out))}
