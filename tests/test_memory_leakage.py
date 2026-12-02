"""Memory policies cannot see ground truth, evaluator state or the future.

Structural checks (imports, schema fields) and a recorded real episode:
nothing a memory policy reads, stores or traces names the injected
scenario, its severity or parameters, the injection schedule, the
evaluator's findings, or the episode's own final outcome.
"""

import ast
import json
from dataclasses import fields
from pathlib import Path

from failure_helpers import armed

from cnc_tending.failures.severity import Severity
from cnc_tending.failures.taxonomy import FailureId
from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.recording import EpisodeRecorder, RecordingController
from cnc_tending.memory.retrieval import RetrievalQuery
from cnc_tending.memory.snapshot import ObservationSnapshot
from cnc_tending.memory.structured_policy import StructuredMemoryPolicy
from cnc_tending.recovery.reactive import ReactivePolicy
from cnc_tending.tending.cycle import run_cycle

MEMORY = Path(__file__).resolve().parents[1] / "src" / "cnc_tending" / "memory"
ALLOWED_FAILURE_MODULES = {"cnc_tending.failures.symptoms",
                           "cnc_tending.failures.detection"}
HIDDEN = ("F08", "fault_", "obstacle", "severity", "high", "inject", "scenario",
          "size_m", "dropped", "unintended", "terminal", "manufacturing_completed")


def imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(a.name for a in node.names)
    return found


def test_memory_imports_no_ground_truth_modules() -> None:
    for module in sorted(MEMORY.glob("*.py")):
        leaked = {m for m in imports(module) if m.startswith("cnc_tending.failures")
                  and m not in ALLOWED_FAILURE_MODULES}
        assert not leaked, f"{module.name} imports {leaked}"
        assert "GroundTruth" not in module.read_text(), module.name


def test_schemas_have_no_label_fields() -> None:
    for cls in (ObservationSnapshot, RetrievalQuery, RecoveryExperience):
        names = {f.name for f in fields(cls)}
        assert not {n for n in names for w in ("scenario", "severity", "inject",
                                               "failure_id", "cause", "terminal")
                    if w in n}, cls


def test_recorded_real_episode_and_traces_hide_ground_truth() -> None:
    cell, injector, hooks = armed(FailureId.F08, Severity.HIGH)
    recorder = EpisodeRecorder("ep-leak", "reactive-v1", "cfg")
    handler = RecordingController(ReactivePolicy(), recorder)
    try:
        run_cycle(cell, "billet", 0, stage_hooks=hooks, recovery=handler)
    finally:
        log = injector.finish()
    assert log.injections and recorder.experiences
    stored = json.dumps([e.to_entry().payload for e in recorder.experiences])
    for word in HIDDEN:
        assert word not in stored, word
    # the policy deciding in the real recorded state: its trace is label-free
    policy = StructuredMemoryPolicy(recorder.experiences)
    real_context = handler.tap.decisions[0].context
    policy.propose(real_context)
    traces = json.dumps(policy.decision_traces())
    assert policy.traces and policy.traces[0].candidates
    for word in HIDDEN:
        assert word not in traces, word
