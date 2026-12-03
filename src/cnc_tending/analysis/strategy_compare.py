"""Alternative-option comparison runs (Phase 6C items 09, 14, 19, 29-30).

A declared comparison matrix lists, per choice point, the parts, a number
of 6c-development seeds per part, and which options to compare. Each
*configuration* (part, seed, and the physical variation sampled from the
seed) is run once per option, every other choice held at its validated
nominal value, from the same reset state. Episodes are fault-free (no
injector): the variation of the part itself is the only source of
difficulty. The shared ``reactive-v2`` recovery is active, so each record
has both the option's direct effect (local outcome at the first attempt)
and the end-to-end outcome (episode completion, safety, cycle time).

Runs are resumable (finished keys are skipped) and parallel.
"""

from __future__ import annotations

import json
import random
import time
from collections import defaultdict
from collections.abc import Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from cnc_tending.analysis.memory_benchmark import load_records
from cnc_tending.environment.io import load_config
from cnc_tending.memory.v3.experience import experiences
from cnc_tending.memory.v3.provenance import PARTITIONS_6C, require
from cnc_tending.recovery.controller import controller
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.strategy.cell import Selector, StrategyCell
from cnc_tending.strategy.controllers import selector
from cnc_tending.strategy.parameters import ActionOption
from cnc_tending.strategy.variations import (
    PhysicalVariation,
    sample,
    varied_cell,
    with_fixture,
)
from cnc_tending.tending.cycle import run_cycle

COMPARISON_VERSION = "strategy-compare/2"


class FixedSelector:
    """Picks one named option at one choice point; nominal elsewhere. An
    experiment instrument, not a controller."""

    name = "fixed"

    def __init__(self, choice: str, option: str) -> None:
        self.choice, self.option = choice, option

    def choose(self, choice: str, offered: list[ActionOption],
               cell: StrategyCell) -> ActionOption:
        if choice != self.choice:
            return offered[0]
        for option in offered:
            if option.name == self.option:
                return option
        raise LookupError(f"{self.option} not valid here")


@dataclass(frozen=True)
class Item:
    run: str
    choice: str
    option: str
    part: str
    seed: int
    variation: PhysicalVariation
    controller: str = "reactive-v2"
    # "fixed": the option named by ``option`` at ``choice`` (an instrument);
    # otherwise a named strategy controller (``strategy.controllers``),
    # with ``choice`` "controller" and ``option`` the controller name.
    selector: str = "fixed"
    store: str = ""            # memory selectors: the strategy store they read

    @property
    def configuration(self) -> str:
        return f"{self.part}|{self.seed}"

    @property
    def key(self) -> str:
        return f"{self.run}|{self.choice}|{self.option}|{self.configuration}"


def load_matrix(path: Path) -> tuple[dict[str, Any], list[Item]]:
    """Seeds are drawn without replacement from the 6c-development
    partition (shuffled by the matrix seed), so different matrices drawn
    with different ``offset`` never share a configuration."""
    matrix = json.loads(path.read_text())
    partition = matrix.get("partition", "6c-development")
    seeds = list(PARTITIONS_6C[partition])
    random.Random(matrix["seed"]).shuffle(seeds)
    pool = iter(seeds[matrix.get("offset", 0):])
    items = []
    for target in matrix["targets"]:
        for part in target["parts"]:
            config = load_config(Path("experiments") / f"{part}.json")
            dims = config.workpiece.dimensions_m
            for _ in range(target["seeds_per_part"]):
                seed = next(pool)
                require(seed, partition)
                variation = sample(seed, dims) if target.get("vary", True) \
                    else PhysicalVariation.none()
                if target.get("vary_fixture", False):
                    variation = with_fixture(variation, seed)
                if "controllers" in target:
                    for name in target["controllers"]:
                        items.append(Item(matrix["run"], "controller", name, part,
                                          seed, variation, selector=name,
                                          store=target.get("store", "")))
                    continue
                for option in target["options"]:
                    items.append(Item(matrix["run"], target["choice"], option, part,
                                      seed, variation))
    keys = [i.key for i in items]
    if len(keys) != len(set(keys)):
        raise ValueError("matrix repeats an episode")
    return matrix, items


_STORES: dict[str, list[Any]] = {}


def make_selector(item: Item) -> Selector:
    if item.selector == "fixed":
        return FixedSelector(item.choice, item.option)
    if item.selector.startswith("memory-"):
        from cnc_tending.memory.v3 import store
        from cnc_tending.memory.v3.selector import MemorySelector

        mode = item.selector.removeprefix("memory-").removesuffix("-v3")
        if mode == "disabled":
            return MemorySelector([], mode)
        if not item.store:
            raise ValueError(f"{item.selector} needs a store")
        if item.store not in _STORES:
            _STORES[item.store] = store.load(Path(item.store))
        return MemorySelector(_STORES[item.store], mode)
    return selector(item.selector)


def run_item(item: Item) -> dict[str, Any]:
    chooser = make_selector(item)
    cell = varied_cell(item.part, item.seed, item.variation, chooser)
    handler = controller(item.controller)
    start = time.perf_counter()
    record: dict[str, Any] = {"key": item.key, "run": item.run, "choice": item.choice,
                              "option": item.option, "part": item.part,
                              "seed": item.seed, "configuration": item.configuration,
                              "variation": item.variation.to_dict(),
                              "controller": item.controller,
                              "comparison": COMPARISON_VERSION}
    try:
        episode = run_cycle(cell, item.part, item.seed, recovery=handler)
    except LookupError as error:            # the option was not valid here
        record.update({"executed": False, "reason": str(error),
                       "decisions": cell.decisions})
        return record
    finally:
        cell.stop_monitor()
    terminal = terminal_verdict(cell, episode).to_dict()
    found = experiences(episode, cell.decisions, item.key, item.configuration,
                        item.seed, terminal)
    record.update({
        "executed": True, "success": episode.success,
        "failed_stage": episode.failed_stage, "reason": episode.reason,
        "cycle_time_s": episode.cycle_time_s, "dropped": episode.dropped,
        "unintended_contacts": episode.unintended_contacts,
        "max_in_hand_motion_m": episode.max_in_hand_motion_m,
        "seating_error_m": episode.seating_error_m,
        "recovery_attempts": sum(1 for e in episode.recovery_events
                                 if e.get("action") not in (None, "escalate",
                                                            "safe_stop")),
        "recovery_events": episode.recovery_events, "terminal": terminal,
        "decisions": cell.decisions,
        "experiences": [e.to_entry().payload for e in found],
        "local": {e.choice: {"success": e.local_success, "reason": e.local_reason,
                             "execution": e.execution} for e in found},
        "memory": list(getattr(chooser, "explanations", [])),
        "store": item.store,
        "wall_time_s": time.perf_counter() - start})
    return record


def run(items: Sequence[Item], out: Path, workers: int = 4) -> list[dict[str, Any]]:
    done = {r["key"] for r in load_records(out)}
    todo = [i for i in items if i.key not in done]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("a") as stream, ProcessPoolExecutor(max_workers=workers) as pool:
        for future in as_completed([pool.submit(run_item, i) for i in todo]):
            stream.write(json.dumps(future.result(), default=str) + "\n")
            stream.flush()
    records = load_records(out)
    missing = {i.key for i in items} - {r["key"] for r in records}
    if missing:
        raise RuntimeError(f"{len(missing)} declared episodes missing")
    return records


# --- analysis -----------------------------------------------------------------

def unsafe(record: Mapping[str, Any]) -> bool:
    return bool(record.get("dropped")) or record.get("terminal", {}).get(
        "category") == "unsafe_stop"


def table(records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Per option: executed, completed, local success, unsafe, mean time."""
    by: dict[tuple[str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for r in records:
        by[(r["choice"], r["option"])].append(r)
    out: dict[str, Any] = {}
    for (choice, option), rows in sorted(by.items()):
        ran = [r for r in rows if r.get("executed")]
        done = [r for r in ran if r["success"]]
        out[f"{choice}:{option}"] = {
            "episodes": len(rows), "executed": len(ran), "completed": len(done),
            "local_success": sum(bool(r["local"].get(choice, {}).get("success"))
                                 for r in ran),
            "unsafe": sum(unsafe(r) for r in ran),
            "recovery_attempts": sum(int(r.get("recovery_attempts", 0)) for r in ran),
            "mean_cycle_time_completed_s": round(
                sum(r["cycle_time_s"] for r in done) / len(done), 1) if done else None}
    return out


def score(record: Mapping[str, Any]) -> tuple[int, int, int, float]:
    """Order of preference between options for one configuration: safe,
    then completed, then locally successful first time, then faster."""
    if not record.get("executed"):
        return (0, 0, 0, 0.0)
    local = bool(record["local"].get(record["choice"], {}).get("success"))
    return (0 if unsafe(record) else 1, int(bool(record["success"])), int(local),
            -float(record["cycle_time_s"]))


def headroom(records: Sequence[Mapping[str, Any]], nominal: str,
             time_margin_s: float = 2.0) -> dict[str, Any]:
    """Per configuration, compare the nominal option with the best one.

    The default loses when another option is safer, completes where it
    does not, or completes more than ``time_margin_s`` faster. Also
    reports whether the best option depends on the configuration."""
    by: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in records:
        by[r["configuration"]].append(r)
    rows = []
    for configuration, group in sorted(by.items()):
        base = next((r for r in group if r["option"] == nominal), None)
        ranked = sorted(group, key=score, reverse=True)
        best = ranked[0]
        if base is None:
            continue
        b, n = score(best), score(base)
        safer = b[0] > n[0]
        completes = b[0] == n[0] and b[1] > n[1]
        faster = b[:2] == n[:2] and b[1] == 1 and (b[3] - n[3]) > time_margin_s
        equal_best = sorted(r["option"] for r in group
                            if score(r)[:3] == b[:3]
                            and abs(score(r)[3] - b[3]) <= time_margin_s)
        rows.append({"configuration": configuration, "part": base["part"],
                     "variation": base["variation"], "nominal": nominal,
                     "nominal_completed": bool(base.get("success")),
                     "best": best["option"], "equally_good": equal_best,
                     "nominal_among_best": nominal in equal_best,
                     "best_safer": safer,
                     "best_completes_where_nominal_fails": completes,
                     "best_faster_s": round(b[3] - n[3], 1) if faster else 0.0})
    losses = [r for r in rows if not r["nominal_among_best"]]
    return {"configurations": len(rows), "nominal_loses": len(losses),
            "nominal_loses_completion": sum(r["best_completes_where_nominal_fails"]
                                            for r in rows),
            "nominal_loses_safety": sum(r["best_safer"] for r in rows),
            "nominal_loses_time_only": sum(bool(r["best_faster_s"]) for r in rows),
            "best_options": sorted({o for r in losses for o in r["equally_good"]}),
            "rows": rows}
