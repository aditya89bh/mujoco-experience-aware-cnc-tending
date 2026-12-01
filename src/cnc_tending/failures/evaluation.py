"""Evaluator: score one failure episode against its ground truth.

This is the only place where the injection record (ground truth) meets
the controller's detection result. It runs after the episode, so nothing
here can reach a controller decision.

Verdicts:
  tolerated      the injection activated and the cycle still succeeded
                 (with no evaluator-detected harm);
  detected       the cycle stopped, and a symptom was recorded at or after
                 the activation;
  missed         harm without detection: the cycle stopped with no symptom
                 after activation, or the controller reported success but
                 the evaluator found a dropped part or an unintended
                 contact;
  not_triggered  the trigger never fired; the episode is a nominal run.
A symptom recorded before the activation is a false alarm.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from cnc_tending.failures.detection import DetectionResult, detect
from cnc_tending.failures.records import GroundTruthLog, InjectionRecord
from cnc_tending.tending.cycle import CycleEpisode

TIME_TOLERANCE_S = 1e-6


class Verdict(StrEnum):
    TOLERATED = "tolerated"
    DETECTED = "detected"
    MISSED = "missed"
    NOT_TRIGGERED = "not_triggered"


@dataclass
class FailureEvaluation:
    record: InjectionRecord
    verdict: Verdict
    success: bool
    failed_stage: str
    reason: str
    cycle_time_s: float
    detection: DetectionResult
    detection_latency_s: float | None
    false_alarms: int
    safe_termination: bool
    evaluator_findings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {"injection": self.record.to_dict(), "verdict": self.verdict.value,
                "success": self.success, "failed_stage": self.failed_stage,
                "reason": self.reason, "cycle_time_s": self.cycle_time_s,
                "detection": self.detection.to_dict(),
                "detection_latency_s": self.detection_latency_s,
                "false_alarms": self.false_alarms,
                "safe_termination": self.safe_termination,
                "evaluator_findings": list(self.evaluator_findings)}


def evaluate(episode: CycleEpisode, log: GroundTruthLog) -> FailureEvaluation:
    """Score a single-injection episode."""
    if len(log.injections) != 1:
        raise ValueError("evaluation expects exactly one injection per episode")
    record = log.injections[0]
    detection = detect(episode)
    findings = ([f"unintended contact: {c}" for c in episode.unintended_contacts]
                + (["dropped part"] if episode.dropped else []))
    activation = record.activation_time_s
    if activation is None:
        after: list[float] = []
        false_alarms = len(detection.symptoms)
    else:
        after = [s.time_s for s in detection.symptoms
                 if s.time_s >= activation - TIME_TOLERANCE_S]
        false_alarms = len(detection.symptoms) - len(after)
    if activation is None:
        verdict = Verdict.NOT_TRIGGERED
    elif episode.success and not findings:
        verdict = Verdict.TOLERATED
    elif not episode.success and after:
        verdict = Verdict.DETECTED
    else:
        verdict = Verdict.MISSED
    latency = (min(after) - activation if activation is not None and after
               and verdict is Verdict.DETECTED else None)
    return FailureEvaluation(
        record=record, verdict=verdict, success=episode.success,
        failed_stage=episode.failed_stage, reason=episode.reason,
        cycle_time_s=episode.cycle_time_s, detection=detection,
        detection_latency_s=latency, false_alarms=false_alarms,
        safe_termination=not findings, evaluator_findings=findings)
