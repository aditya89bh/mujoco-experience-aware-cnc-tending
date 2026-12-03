"""Paired alternative-action episodes and their equivalence checks.

Each planned item (configuration + forced option) is simulated from the
start with the same seed and disturbance; nothing is restored from a
checkpoint, so no physical failure can be resolved artificially. The
reactive-ordered explorer forces the option at the first genuine
decision and the recording controller records every attempt. Because the
simulation is deterministic up to that decision, all branches of a
configuration must reach it with the same controller-visible state and
the same disturbance exposure; ``verify_pairs`` checks this and lists
any deviation (branches whose trajectories diverged before the decision,
or whose later disturbance exposure differed) instead of hiding it.
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import evaluate
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.identity import episode_id, fingerprint
from cnc_tending.memory.recording import EpisodeRecorder, RecordingController
from cnc_tending.memory.v2.exploration import AlternativeExplorer
from cnc_tending.memory.v2.provenance import provenance
from cnc_tending.memory.v2.schedule import Planned, configuration_hash
from cnc_tending.recovery.policy import RecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.tending.cycle import new_cell

OPTIONS = {"F14": {"target": "raw_workpiece"}}


def run_planned(item: Planned, run: str, commit: str = "unknown",
                base: RecoveryPolicy | None = None,
                machining_s: float = 5.0) -> dict[str, Any]:
    config = replace(load_config(Path("experiments") / f"{item.part}.json"),
                     seed=item.seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, machining_s)
    explorer = AlternativeExplorer(item.choice, base or ReactivePolicy())
    key = f"{run}|{item.key}"
    recorder = EpisodeRecorder(
        episode_id(run, item.key), explorer.version,
        fingerprint({"policy": explorer.version, "run": run}),
        provenance(item.seed, explorer.version, commit, run, "paired",
                   configuration=configuration_hash(item), forced=item.choice))
    handler = RecordingController(explorer, recorder)
    injector = FailureInjector([plan(FailureScenarioConfig(
        FailureId(item.failure_id), Severity(item.severity),
        options=OPTIONS.get(item.failure_id, {})), item.part)])
    start = time.perf_counter()
    episode, log = run_injected_cycle(cell, item.part, item.seed, injector, handler)
    terminal = terminal_verdict(cell, episode)
    recorder.finish(terminal.category, episode.cycle_time_s)
    assert recorder.episode is not None
    entries = [e.to_entry() for e in recorder.experiences] + [
        recorder.episode.to_entry()]
    first = next((r for r in explorer.records if len([
        v for v in r.offered if v not in ("escalate()", "safe_stop()")]) >= 2), None)
    injection = log.injections[0] if log.injections else None
    return {
        "key": key, "planned": asdict(item), "configuration": item.configuration,
        "wall_time_s": time.perf_counter() - start,
        "forced": explorer.forced, "choice_offered": bool(first),
        "decision_state": first.snapshot_hash if first else "",
        "decision_stage": first.stage if first else "",
        "injection": {"activated": bool(injection and injection.activated),
                      "activation_time_s": getattr(injection, "activation_time_s",
                                                   None)},
        "exploration": [asdict(r) for r in explorer.records],
        "success": episode.success, "failed_stage": episode.failed_stage,
        "reason": episode.reason, "cycle_time_s": episode.cycle_time_s,
        "recovery_events": episode.recovery_events, "terminal": terminal.to_dict(),
        "evaluation": evaluate(episode, log, terminal).to_dict(),
        "entries": [asdict(e) for e in entries],
        "recording_errors": list(recorder.errors)}


def verify_pairs(records: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        groups[record["configuration"]].append(record)
    deviations = []
    paired = 0
    for configuration, branches in sorted(groups.items()):
        states = {b["decision_state"] for b in branches}
        activations = {b["injection"]["activation_time_s"] for b in branches}
        offered = all(b["choice_offered"] for b in branches)
        if len(branches) < 2:
            continue
        if not offered:
            deviations.append({"configuration": configuration,
                               "issue": "no genuine decision in some branches"})
        elif len(states) != 1:
            deviations.append({"configuration": configuration,
                               "issue": "different pre-decision state"})
        elif len(activations) != 1:
            deviations.append({"configuration": configuration,
                               "issue": "different disturbance exposure"})
        else:
            paired += 1
    return {"configurations": len(groups), "verified_pairs": paired,
            "deviations": deviations}
