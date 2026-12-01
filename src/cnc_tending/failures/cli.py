"""cnc-failures: list, run, record or benchmark failure scenarios.

Examples:
  cnc-failures --list
  cnc-failures --scenario F06 --severity high --part billet --seed 0
  cnc-failures --scenario F14 --severity high --option target=hand
  MUJOCO_GL=egl cnc-failures --scenario F13 --severity medium --record videos/f13.mp4
  cnc-failures --benchmark experiments/benchmark_failures.json --workers 4 \\
      --out results/failure_benchmark.json
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import mujoco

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
from cnc_tending.tending.cycle import new_cell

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


def run_scenario(failure: FailureId, severity: Severity, part: str, seed: int,
                 options: dict[str, str], machining_s: float = 5.0,
                 experiments: Path = Path("experiments"),
                 record: Path | None = None) -> FailureEvaluation:
    config = replace(load_config(experiments / f"{part}.json"), seed=seed)
    model = build_model(config)
    data = mujoco.MjData(model)
    reset(model, data)
    cell = new_cell(model, data, machining_s)
    hooks: list[Any] = []
    if record is not None:
        from cnc_tending.visualization import VideoRecorder

        hooks.append(VideoRecorder(model, record))
    cell.robot.arm.step_hooks.extend(hooks)
    injector = FailureInjector([plan(
        FailureScenarioConfig(failure, severity, options=options), part)])
    try:
        episode, log = run_injected_cycle(cell, part, seed, injector)
    finally:
        for hook in hooks:
            hook.close()
    for stage in episode.stages:
        print(f"{stage.stage:22s} {'ok  ' if stage.ok else 'FAIL'} "
              f"{stage.start_s:7.2f}-{stage.end_s:7.2f} s  {stage.reason}")
    return evaluate(episode, log)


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
    parser.add_argument("--benchmark", type=Path, help="failure matrix (JSON)")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--out", type=Path, help="write results as JSON")
    args = parser.parse_args(argv)
    if args.list:
        print(_list())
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
    result = run_scenario(FailureId(args.scenario), Severity(args.severity),
                          args.part, args.seed, options, args.machining_s,
                          args.experiments, args.record)
    record = result.to_dict()
    print(json.dumps({k: record[k] for k in (
        "verdict", "success", "failed_stage", "reason", "detection_latency_s",
        "false_alarms", "safe_termination")}, indent=1))
    print("first symptom:", result.detection.first.to_dict()
          if result.detection.first else None)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(record, indent=1, default=str))
