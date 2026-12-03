"""Phase 6B pilot: declared matrix -> episodes -> paired analysis (items 28-29).

Every *arm* (a controller configuration) runs every declared physical
configuration (scenario, severity, part, pilot seed), so arms are
compared pairwise on identical episodes. Seeds come from the 6b-pilot
partition only; stores are opened read-only and nothing is recorded into
them. The arms separate the three effects the plan attributes:

- A engineering: reactive-v1 vs reactive-v2;
- B data: structured-memory-v2 on population-1 vs on population-2, same
  calibrated retrieval;
- C retrieval: structured-memory-v2 on population-2 with v1-style
  retrieval vs calibrated v2 retrieval;

plus the frozen v1 memory controllers and hybrid-memory-v2.
"""

from __future__ import annotations

import json
import random
import time
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.analysis.memory_benchmark import load_records
from cnc_tending.analysis.paired_exploration import OPTIONS
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import evaluate
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.configuration import MemoryConfig
from cnc_tending.memory.persistence import load_valid
from cnc_tending.memory.policies import build_policy
from cnc_tending.memory.v2.calibration import V1, RetrievalConfig
from cnc_tending.memory.v2.independence import configuration_index
from cnc_tending.memory.v2.policies import (
    HybridMemoryPolicyV2,
    StructuredMemoryPolicyV2,
)
from cnc_tending.memory.v2.provenance import PARTITIONS_6B, require
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.tending.cycle import new_cell

RUN_INDEX = Path("docs/data/memory_population_episodes.jsonl")


@dataclass(frozen=True)
class Arm:
    name: str
    controller: str
    store: str = ""
    retrieval: str = ""            # "calibrated" | "v1-style" (v2 memory only)
    remediated: bool = False       # v2r: exclude stale-capability evidence


@dataclass(frozen=True)
class PilotEpisode:
    arm: Arm
    failure_id: str
    severity: str
    part: str
    seed: int

    @property
    def configuration(self) -> str:
        return f"{self.failure_id}|{self.severity}|{self.part}|{self.seed}"

    @property
    def key(self) -> str:
        return f"{self.arm.name}|{self.configuration}"


def load_matrix(path: Path) -> tuple[dict[str, Any], list[PilotEpisode]]:
    matrix = json.loads(path.read_text())
    rng = random.Random(matrix["seed"])
    seeds = list(PARTITIONS_6B["6b-pilot"])
    rng.shuffle(seeds)
    pool = iter(seeds)
    arms = [Arm(**a) for a in matrix["arms"]]
    configurations = []
    for target in matrix["configurations"]:
        for part in target["parts"]:
            for severity in target["severities"]:
                for _ in range(target.get("repeats", 1)):
                    seed = next(pool)
                    require(seed, "6b-pilot")
                    configurations.append((target["failure_id"], severity, part, seed))
    items = [PilotEpisode(arm, *c) for c in configurations for arm in arms]
    keys = [i.key for i in items]
    if len(keys) != len(set(keys)):
        raise ValueError("pilot matrix repeats an episode")
    return matrix, items


def retrieval_config(arm: Arm, calibrated: Mapping[str, Any]) -> RetrievalConfig:
    if arm.retrieval == "v1-style":
        return V1
    return RetrievalConfig(
        "calibrated", representation=calibrated.get("representation", "v2"),
        scales=dict(calibrated.get("scales", {})),
        min_similarity=calibrated["min_similarity"],
        min_support=calibrated["min_support"], margin=calibrated["margin"])


def build_handler(arm: Arm, calibrated: Mapping[str, Any]) -> Any:
    if arm.controller in ("reactive", "reactive-v2"):
        return controller(arm.controller), None
    if arm.controller in ("structured-memory", "hybrid-memory"):
        policy = build_policy(MemoryConfig(path=Path(arm.store), mode="read_only",
                                           role="validation",
                                           policy=arm.controller))  # type: ignore[arg-type]
        return controller(arm.controller, memory=policy), policy
    opened = MemoryConfig(path=Path(arm.store), mode="read_only",
                          role="validation").open()
    if opened is None:
        raise FileNotFoundError(arm.store)
    experiences, episodes, _ = load_valid(opened)
    opened.close()
    cls = HybridMemoryPolicyV2 if arm.controller == "hybrid-memory-v2" \
        else StructuredMemoryPolicyV2
    policy_v2 = cls(experiences, episodes, retrieval_config(arm, calibrated),
                    index=configuration_index(RUN_INDEX),
                    exclude_stale=arm.remediated)
    return controller(arm.controller, memory=policy_v2), policy_v2


def run_episode(item: PilotEpisode, calibrated: Mapping[str, Any]) -> dict[str, Any]:
    config = replace(load_config(Path("experiments") / f"{item.part}.json"),
                     seed=item.seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, 5.0)
    handler, policy = build_handler(item.arm, calibrated)
    injector = FailureInjector([plan(FailureScenarioConfig(
        FailureId(item.failure_id), Severity(item.severity),
        options=OPTIONS.get(item.failure_id, {})), item.part)])
    start = time.perf_counter()
    episode, log = run_injected_cycle(cell, item.part, item.seed, injector, handler)
    terminal = terminal_verdict(cell, episode)
    evaluation = evaluate(episode, log, terminal).to_dict()
    return {"key": item.key, "arm": item.arm.name, "controller": item.arm.controller,
            "configuration": item.configuration, "episode": asdict(item),
            "wall_time_s": time.perf_counter() - start, "success": episode.success,
            "failed_stage": episode.failed_stage, "reason": episode.reason,
            "cycle_time_s": episode.cycle_time_s, "dropped": episode.dropped,
            "recovery_events": episode.recovery_events,
            "terminal": terminal.to_dict(), "evaluation": evaluation,
            "traces": policy.decision_traces() if policy is not None else []}


def _run(args: tuple[PilotEpisode, Mapping[str, Any]]) -> dict[str, Any]:
    return run_episode(*args)


def run_pilot(items: Sequence[PilotEpisode], calibrated: Mapping[str, Any], out: Path,
              workers: int = 4) -> list[dict[str, Any]]:
    done = {r["key"] for r in load_records(out)}
    todo = [(i, calibrated) for i in items if i.key not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a") as stream, ProcessPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(_run, a) for a in todo]):
            stream.write(json.dumps(future.result(), default=str) + "\n")
            stream.flush()
    records = load_records(out)
    if {i.key for i in items} - {r["key"] for r in records}:
        raise RuntimeError("declared pilot episodes missing")
    return records


# --- analysis (item 29) -------------------------------------------------------

def unsafe(record: Mapping[str, Any]) -> bool:
    return bool(record.get("dropped")) or record["terminal"].get(
        "category") == "unsafe_stop"


def summary(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    by_arm: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in records:
        by_arm[r["arm"]].append(r)
    out = {}
    for arm, rows in sorted(by_arm.items()):
        n = len(rows)
        done = [r for r in rows if r["success"]]
        out[arm] = {"episodes": n, "completed": len(done),
                    "completion_rate": round(len(done) / n, 3) if n else None,
                    "unsafe": sum(unsafe(r) for r in rows),
                    "mean_cycle_time_completed_s": round(
                        sum(r["cycle_time_s"] for r in done) / len(done), 1)
                    if done else None,
                    "failed_stages": dict(Counter(r["failed_stage"] for r in rows
                                                  if not r["success"]))}
    return out


def compare(records: Sequence[Mapping[str, Any]], base: str,
            other: str) -> dict[str, Any]:
    """Paired comparison on identical configurations: helped (other
    completed, base did not), harmed (the reverse), unchanged."""
    index = {(r["arm"], r["configuration"]): r for r in records}
    configurations = sorted({r["configuration"] for r in records})
    helped: list[str] = []
    harmed: list[str] = []
    added: list[str] = []
    unchanged = pairs = 0
    for c in configurations:
        a, b = index.get((base, c)), index.get((other, c))
        if a is None or b is None:
            continue
        pairs += 1
        if b["success"] and not a["success"]:
            helped.append(c)
        elif a["success"] and not b["success"]:
            harmed.append(c)
        else:
            unchanged += 1
        if unsafe(b) and not unsafe(a):
            added.append(c)
    return {"base": base, "other": other, "pairs": pairs, "helped": helped,
            "harmed": harmed, "unchanged": unchanged, "unsafe_added": added}


def decisions_changed(records: Sequence[Mapping[str, Any]], arm: str) -> dict[str, int]:
    traces = [t for r in records if r["arm"] == arm for t in r.get("traces", [])]
    acted = [t for t in traces if t.get("recommended") or t.get("discouraged")
             or t.get("escalate_first")]
    return {"decisions": len(traces), "acted": len(acted),
            "abstained": sum(bool(t.get("abstained")) for t in traces),
            "recommended": sum(bool(t.get("recommended")) for t in traces),
            "escalate_first": sum(bool(t.get("escalate_first")) for t in traces)}


# Declared paired comparisons (item 28): effect -> (base arm, other arm).
COMPARISONS = {
    "A_engineering(reactive-v1->reactive-v2)": ("reactive-v1", "reactive-v2"),
    "memory_v1(reactive-v1->structured-v1)": ("reactive-v1", "structured-v1"),
    "memory_v1(reactive-v1->hybrid-v1)": ("reactive-v1", "hybrid-v1"),
    "memory_v2(reactive-v2->structured-v2)": ("reactive-v2", "structured-v2"),
    "memory_v2(reactive-v2->hybrid-v2)": ("reactive-v2", "hybrid-v2"),
    "B_data(structured-v2-pop1->structured-v2)": ("structured-v2-pop1",
                                                  "structured-v2"),
    "C_retrieval(structured-v2-v1retrieval->structured-v2)": (
        "structured-v2-v1retrieval", "structured-v2"),
    "memory_v2_pop1(reactive-v2->structured-v2-pop1)": ("reactive-v2",
                                                        "structured-v2-pop1"),
    "memory_v2_v1retrieval(reactive-v2->structured-v2-v1retrieval)": (
        "reactive-v2", "structured-v2-v1retrieval"),
}


def report(records: Sequence[Mapping[str, Any]],
           comparisons: Mapping[str, tuple[str, str]] = COMPARISONS) -> dict[str, Any]:
    arms = {r["arm"] for r in records}
    by_scenario: dict[str, dict[str, list[int]]] = defaultdict(
        lambda: defaultdict(lambda: [0, 0]))
    for r in records:
        cell = by_scenario[r["arm"]][r["configuration"].split("|")[0]]
        cell[0] += bool(r["success"])
        cell[1] += 1
    return {"episodes": len(records), "summary": summary(records),
            "paired": {k: compare(records, *v) for k, v in comparisons.items()
                       if set(v) <= arms},
            "memory_decisions": {a: decisions_changed(records, a)
                                 for a in sorted(arms)},
            "completion_by_scenario": {a: {f: f"{s[0]}/{s[1]}"
                                           for f, s in sorted(v.items())}
                                       for a, v in sorted(by_scenario.items())},
            "unsafe_episodes": sorted(r["key"] for r in records if unsafe(r))}
