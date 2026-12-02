"""Memory experiments: population runs and memory-controller episodes.

Each episode builds its own cell from the experiment configuration, as
in the Phase 5 benchmark, with one of these recovery handlers:

- ``reactive``: the frozen reactive-v1 policy;
- ``explore``: bounded exploratory reordering (population only);
- ``structured-memory`` or ``hybrid-memory``: a memory policy built
  read-only from a frozen store.

With ``record`` set, the recovery is wrapped by the recording controller
and the episode's experiences and outcome come back as memory entries.
The parent process writes them into the population store (one writer),
so a run that is interrupted resumes from its JSON-lines checkpoint
without duplicating anything.
"""

from __future__ import annotations

import json
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.analysis.recovery_benchmark import set_specs
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.benchmark import FailureEpisodeSpec
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import evaluate
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.adapter import ExternalMemoryAdapter
from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.contracts import MemoryEntry
from cnc_tending.memory.exploration import ExploratoryPolicy
from cnc_tending.memory.identity import episode_id, fingerprint
from cnc_tending.memory.persistence import ExperienceSink
from cnc_tending.memory.policies import build_policy
from cnc_tending.memory.provenance import Partition, provenance, require
from cnc_tending.memory.recording import EpisodeRecorder, RecordingController
from cnc_tending.memory.stores import IsolatedStore
from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.recovery.controller import RecoveryController, controller
from cnc_tending.recovery.policy import RecoveryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.tending.cycle import new_cell

POLICY_VERSIONS = {"reactive": "reactive-v1", "explore": "explore-v1",
                   "structured-memory": "structured-memory-v1",
                   "hybrid-memory": "hybrid-memory-v1"}


@dataclass(frozen=True)
class MemoryEpisode:
    set: str
    spec: FailureEpisodeSpec          # spec.controller names the controller
    run: str                          # run label (part of every episode id)
    record: bool = False              # return recorded experiences
    store: str = ""                   # frozen store for memory controllers
    memory_policy: str = ""           # memory configuration: policy name

    @property
    def key(self) -> str:
        s = self.spec
        return "|".join((self.set, s.controller, s.failure_id or "control",
                         s.severity or "-", s.part, str(s.seed)))


def source_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short=12", "HEAD"],
                              capture_output=True, text=True, check=True,
                              timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def _policy(item: MemoryEpisode) -> RecoveryPolicy:
    name = item.spec.controller
    if name == "reactive":
        return ReactivePolicy()
    if name == "explore":
        return ExploratoryPolicy(int(fingerprint({"key": item.key}), 16) % 2**32)
    config = MemoryConfig(path=Path(item.store), mode="read_only",
                          role="validation", policy=name)  # type: ignore[arg-type]
    return build_policy(config)


def run_memory_episode(item: MemoryEpisode, commit: str = "unknown") -> dict[str, Any]:
    spec = item.spec
    config = replace(load_config(Path(spec.experiments) / f"{spec.part}.json"),
                     seed=spec.seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, spec.machining_s)
    policy = _policy(item)
    episode_key = episode_id(item.run, item.key)
    recorder = EpisodeRecorder(
        episode_key, POLICY_VERSIONS[spec.controller],
        fingerprint({"policy": POLICY_VERSIONS[spec.controller], "run": item.run}),
        provenance(spec.seed, POLICY_VERSIONS[spec.controller], commit, item.run,
                   "exploratory" if spec.controller == "explore" else "recorded"))
    handler: RecoveryController | None
    if item.record:
        handler = RecordingController(policy, recorder)
    elif spec.controller in ("structured-memory", "hybrid-memory"):
        handler = controller(spec.controller, memory=policy)
    else:
        handler = RecoveryController(policy)
    start = time.perf_counter()
    failure = FailureScenarioConfig(FailureId(spec.failure_id), Severity(spec.severity),
                                    options=dict(spec.options))
    injector = FailureInjector([plan(failure, spec.part)])
    episode, log = run_injected_cycle(cell, spec.part, spec.seed, injector, handler)
    terminal = terminal_verdict(cell, episode)
    record: dict[str, Any] = {
        "key": item.key, "set": item.set, "run": item.run,
        "spec": asdict(spec), "episode_id": episode_key,
        "wall_time_s": time.perf_counter() - start,
        "success": episode.success, "failed_stage": episode.failed_stage,
        "reason": episode.reason, "cycle_time_s": episode.cycle_time_s,
        "dropped": episode.dropped, "resumed_from": list(episode.resumed_from),
        "recovery_events": episode.recovery_events, "terminal": terminal.to_dict(),
        "evaluation": evaluate(episode, log, terminal).to_dict()}
    if isinstance(policy, StructuredMemoryPolicy):
        record["traces"] = policy.decision_traces()
        record["fallbacks"] = list(policy.fallbacks)
        record["memory_notes"] = list(policy.notes)
        record["memory_size"] = len(policy.index)
        record["retrieval_stats"] = list(policy.retrieval_stats)
    if item.record:
        recorder.finish(terminal.category, episode.cycle_time_s)
        entries = [e.to_entry() for e in recorder.experiences]
        assert recorder.episode is not None
        entries.append(recorder.episode.to_entry())
        record["entries"] = [asdict(e) for e in entries]
        record["recording_errors"] = list(recorder.errors)
    return record


def _run(args: tuple[MemoryEpisode, str]) -> dict[str, Any]:
    return run_memory_episode(*args)


def load_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def run_episodes(items: list[MemoryEpisode], out: Path, workers: int = 1,
                 commit: str | None = None) -> list[dict[str, Any]]:
    """Run every episode not yet in the JSON-lines checkpoint ``out``."""
    commit = commit or source_commit()
    done = {r["key"] for r in load_records(out)}
    todo = [(item, commit) for item in items if item.key not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a") as stream:
        if workers <= 1:
            for args in todo:
                stream.write(json.dumps(_run(args), default=str) + "\n")
                stream.flush()
        else:
            with ProcessPoolExecutor(max_workers=workers) as pool:
                for future in as_completed([pool.submit(_run, a) for a in todo]):
                    stream.write(json.dumps(future.result(), default=str) + "\n")
                    stream.flush()
    records = load_records(out)
    keys = [r["key"] for r in records]
    if len(keys) != len(set(keys)):
        raise RuntimeError("duplicate episodes in the checkpoint file")
    missing = {i.key for i in items} - set(keys)
    if missing:
        raise RuntimeError(f"{len(missing)} declared episodes missing")
    return records


def ingest(records: list[dict[str, Any]], store_path: Path) -> dict[str, int]:
    """Write recorded entries into the population store (idempotent)."""
    store = IsolatedStore(ExternalMemoryAdapter.open("sqlite", store_path),
                          "population")
    sink = ExperienceSink(store)
    totals = {"written": 0, "duplicates": 0, "errors": 0}
    for record in sorted(records, key=lambda r: r["key"]):
        for raw in record.get("entries", []):
            entry = MemoryEntry(**{**raw, "tags": tuple(raw["tags"])})
            report = sink.write_entries([entry])
            totals["written"] += report.written
            totals["duplicates"] += report.duplicates
            totals["errors"] += len(report.errors)
    store.close()
    return totals


def load_matrix(path: Path) -> tuple[dict[str, Any], list[MemoryEpisode]]:
    """A pre-declared matrix: every set's conditions, once per controller."""
    matrix = json.loads(path.read_text())
    allowed = [Partition(p) for p in matrix["partitions"]]
    items = []
    for name, definition in matrix["sets"].items():
        for _, spec in set_specs(name, definition, matrix):
            require(spec.seed, *allowed)
            for name_c in definition.get("controllers", matrix["controllers"]):
                items.append(MemoryEpisode(
                    name, replace(spec, controller=name_c), matrix["run"],
                    record=bool(matrix.get("record", False)),
                    store=str(definition.get("store", matrix.get("store", "")))))
    return matrix, items
