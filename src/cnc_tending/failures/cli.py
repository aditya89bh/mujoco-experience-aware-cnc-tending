"""cnc-failures: list, run, record or benchmark failure scenarios.

Examples:
  cnc-failures --list
  cnc-failures --scenario F06 --severity high --part billet --seed 0
  cnc-failures --scenario F14 --severity high --option target=hand
  MUJOCO_GL=egl cnc-failures --scenario F13 --severity medium --record videos/f13.mp4
  cnc-failures --benchmark experiments/benchmark_failures.json --workers 4 \\
      --out results/failure_benchmark.json
  cnc-failures --scenario F02 --severity high --controller reactive
  cnc-failures --recovery-benchmark experiments/benchmark_recovery.json --workers 4
      --out results/recovery_benchmark.jsonl   (resumable checkpoint)
  cnc-failures --analyse results/recovery_benchmark.jsonl
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import mujoco

from cnc_tending.analysis.recovery_benchmark import (
    analyse,
    load_records,
    load_recovery_matrix,
    run_paired,
)
from cnc_tending.environment.builder import build_model
from cnc_tending.environment.io import load_config
from cnc_tending.environment.reset import reset
from cnc_tending.failures.benchmark import load_matrix, run_matrix, write_results
from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.evaluation import FailureEvaluation, evaluate
from cnc_tending.failures.scenarios import SCENARIOS, plan
from cnc_tending.failures.severity import SEVERITY_LEVELS, Severity
from cnc_tending.failures.taxonomy import TAXONOMY, FailureId
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.controller import MEMORY_CONTROLLERS, controller
from cnc_tending.recovery.stopping import terminal_verdict
from cnc_tending.tending.cycle import CycleEpisode, new_cell

PARTS = ("billet", "cylinder", "irregular")


def _list() -> str:
    lines = []
    for fid, info in TAXONOMY.items():
        levels = "; ".join(
            f"{s.value}: " + ", ".join(f"{k}={v:g}" for k, v in values.items())
            for s, values in SEVERITY_LEVELS[fid].items())
        status = "" if fid in SCENARIOS else " (not implemented)"
        lines.append(f"{fid.value} {info.name} [{info.category.value}]{status}\n"
                     f"    {info.description}\n    {levels}")
    return "\n".join(lines)


def _brief(analysis: dict[str, Any]) -> dict[str, Any]:
    """Headline numbers of an analysis, per set and controller."""
    keep = ("episodes", "verdicts", "manufacturing_completed", "recovery_succeeded",
            "safe_escalation", "unsafe_termination", "dropped_parts")
    return {name: {"paired_completion": result["paired_completion"], **{
        mode: {k: v for k, v in data["summary"].items() if k in keep}
        for mode, data in result["controllers"].items()}}
        for name, result in analysis.items()}


def run_scenario(failure: FailureId, severity: Severity, part: str, seed: int,
                 options: dict[str, str], machining_s: float = 5.0,
                 experiments: Path = Path("experiments"),
                 record: Path | None = None, mode: str = "fixed",
                 budget: RecoveryBudget | None = None,
                 memory_store: Path | None = None,
                 traces_out: Path | None = None,
                 showcase: bool = False) -> FailureEvaluation:
    config = replace(load_config(experiments / f"{part}.json"), seed=seed)
    # Showcase dress is visual only and used only for recordings.
    model = build_model(config, showcase=showcase and record is not None)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, machining_s)
    hooks: list[Any] = []
    if record is not None:
        from cnc_tending.visualization import VideoRecorder

        hooks.append(VideoRecorder(model, record, showcase=showcase))
    cell.robot.arm.step_hooks.extend(hooks)
    injector = FailureInjector([plan(
        FailureScenarioConfig(failure, severity, options=options), part)])
    memory = None
    if mode in MEMORY_CONTROLLERS:
        from cnc_tending.memory.configuration import MemoryConfig
        from cnc_tending.memory.policies import build_policy

        if memory_store is None:
            raise SystemExit(f"--controller {mode} needs --memory-store")
        memory = build_policy(MemoryConfig(path=memory_store, mode="read_only",
                                           policy=mode))  # type: ignore[arg-type]
    try:
        episode, log = run_injected_cycle(cell, part, seed, injector,
                                          controller(mode, budget, memory))
    finally:
        for hook in hooks:
            hook.close()
    print(timeline(episode))
    if memory is not None:
        traces = memory.decision_traces()
        for trace in traces:
            print(f"memory {trace['stage']}: {trace['confidence']} "
                  f"({trace['fallback'] or trace['reason']}) -> "
                  f"{json.dumps(trace['proposed'])}"
                  f"; executed {trace['executed'] or '-'}: {trace['outcome'] or '-'}")
        if traces_out is not None:
            traces_out.write_text(json.dumps(traces, indent=1))
    return evaluate(episode, log, terminal_verdict(cell, episode))


def timeline(episode: CycleEpisode) -> str:
    """A readable account of the episode: stages, recovery events, end."""
    lines = []
    events = list(episode.recovery_events)
    for stage in episode.stages:
        lines.append(f"{stage.start_s:7.2f}-{stage.end_s:7.2f} s  "
                     f"{stage.stage:22s} {'ok  ' if stage.ok else 'FAIL'} "
                     f"{stage.reason}")
        while events and not stage.ok and events[0]["stage"] == stage.stage:
            event: dict[str, Any] = events.pop(0)
            result: dict[str, Any] = event.get("result") or {}
            if event.get("rejected"):
                lines.append(f"{'':18s}  refused {event['variant']}: "
                             + "; ".join(event["rejected"]))
                continue
            tag = f" [{event['escalation']}]" if event.get("escalation") else ""
            lines.append(f"{result.get('start_s', 0.0):7.2f}-"
                         f"{result.get('end_s', 0.0):7.2f} s    recovery "
                         f"{event['variant']}: {result.get('status')} "
                         f"{result.get('reason')}{tag}")
    outcome = "SUCCESS" if episode.success else f"FAILED at {episode.failed_stage}"
    resumed = (f", resumed after {', '.join(episode.resumed_from)}"
               if episode.resumed_from else "")
    lines.append(f"{outcome}{resumed}; cycle {episode.cycle_time_s:.1f} s simulated")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="cnc-failures", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true",
                        help="list the scenarios and their severity levels")
    parser.add_argument("--scenario", choices=[f.value for f in FailureId])
    parser.add_argument("--severity", choices=[s.value for s in Severity],
                        default="medium")
    parser.add_argument("--part", choices=PARTS, default="billet")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--option", action="append", default=[],
                        metavar="KEY=VALUE", help="scenario option, e.g. target=hand")
    parser.add_argument("--machining-s", type=float, default=5.0)
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--record", type=Path, help="write an MP4 of the episode")
    parser.add_argument("--showcase", action="store_true",
                        help="record with the visual-only machine dress (HD, door "
                             "camera); physics is unchanged")
    parser.add_argument("--benchmark", type=Path, help="failure matrix (JSON)")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--controller",
                        choices=["fixed", "reactive", *MEMORY_CONTROLLERS],
                        default="fixed", help="fixed: no recovery (Phase 4)")
    parser.add_argument("--max-attempts", type=int,
                        help="recovery attempts per episode (default 8)")
    parser.add_argument("--max-recovery-s", type=float,
                        help="simulated recovery seconds per episode (default 300)")
    parser.add_argument("--recovery-benchmark", type=Path,
                        help="paired recovery matrix (JSON); --out is a resumable "
                             "JSON-lines checkpoint")
    parser.add_argument("--analyse", type=Path,
                        help="analyse a recovery benchmark JSON-lines file")
    parser.add_argument("--memory-store", type=Path,
                        help="frozen memory store for the memory controllers")
    parser.add_argument("--traces-out", type=Path,
                        help="write the memory policy's decision traces (JSON)")
    parser.add_argument("--out", type=Path, help="write results as JSON")
    args = parser.parse_args(argv)
    if args.list:
        print(_list())
        return
    if args.analyse:
        print(json.dumps(_brief(analyse(load_records(args.analyse))), indent=1))
        return
    if args.recovery_benchmark:
        _, paired_specs = load_recovery_matrix(args.recovery_benchmark)
        out = args.out or Path("results/recovery_benchmark.jsonl")
        records = run_paired(paired_specs, out, args.workers)
        print(json.dumps(_brief(analyse(records)), indent=1))
        return
    if args.benchmark:
        matrix, specs = load_matrix(args.benchmark)
        records = run_matrix(specs, args.workers)
        summary = write_results(args.out or Path("results/failure_benchmark.json"),
                                matrix, records)
        print(json.dumps({k: v for k, v in summary.items()
                          if k != "by_scenario_severity"}, indent=1))
        return
    if not args.scenario:
        parser.error("choose --list, --scenario or --benchmark")
    options = dict(item.split("=", 1) for item in args.option)
    defaults = RecoveryBudget()
    budget = replace(
        defaults,
        total_attempts=(defaults.total_attempts if args.max_attempts is None
                        else args.max_attempts),
        time_s=defaults.time_s if args.max_recovery_s is None else args.max_recovery_s)
    result = run_scenario(FailureId(args.scenario), Severity(args.severity),
                          args.part, args.seed, options, args.machining_s,
                          args.experiments, args.record, args.controller, budget,
                          args.memory_store, args.traces_out, args.showcase)
    record = result.to_dict()
    print(json.dumps({k: record[k] for k in (
        "verdict", "success", "failed_stage", "reason", "detection_latency_s",
        "false_alarms", "safe_termination", "terminal_category",
        "manufacturing_completed", "recovery_actions", "escalation")}, indent=1))
    print("first symptom:", result.detection.first.to_dict()
          if result.detection.first else None)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(record, indent=1, default=str))
