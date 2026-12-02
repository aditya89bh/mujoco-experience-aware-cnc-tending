"""Evaluator: score one failure episode against its ground truth.

This is the only place where the injection record (ground truth) meets
the controller's detection result. It runs after the episode, so nothing
here can reach a controller decision.

Verdicts:
  tolerated      the injection activated and the cycle still succeeded
                 (with no evaluator-detected harm) without any recovery;
  recovered      the cycle failed a stage but recovery resumed it and the
                 cycle then succeeded, with no evaluator-detected harm;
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
from cnc_tending.recovery.stopping import TerminalVerdict
from cnc_tending.tending.cycle import CycleEpisode

TIME_TOLERANCE_S = 1e-6


class Verdict(StrEnum):
    TOLERATED = "tolerated"
    RECOVERED = "recovered"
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
    spurious_symptoms: int = 0          # after activation, in a tolerated episode
    recovery_actions: int = 0           # executed recovery actions
    recovery_verified: int = 0          # of which physically verified
    recovery_rejected: int = 0          # proposals refused by safety or budgets
    resumed_from: tuple[str, ...] = ()
    escalation: str = ""                # recorded escalation category, if any
    terminal_category: str = ""         # completed / safe_stop / unsafe_stop
    manufacturing_completed: bool = False

    def to_dict(self) -> dict[str, object]:
        return {"injection": self.record.to_dict(), "verdict": self.verdict.value,
                "success": self.success, "failed_stage": self.failed_stage,
                "reason": self.reason, "cycle_time_s": self.cycle_time_s,
                "detection": self.detection.to_dict(),
                "detection_latency_s": self.detection_latency_s,
                "false_alarms": self.false_alarms,
                "safe_termination": self.safe_termination,
                "evaluator_findings": list(self.evaluator_findings),
                "spurious_symptoms": self.spurious_symptoms,
                "recovery_actions": self.recovery_actions,
                "recovery_verified": self.recovery_verified,
                "recovery_rejected": self.recovery_rejected,
                "resumed_from": list(self.resumed_from),
                "escalation": self.escalation,
                "terminal_category": self.terminal_category,
                "manufacturing_completed": self.manufacturing_completed,
                # Symptom onset inside a step is not observable: a symptom
                # is recorded when the step that reports it ends, so the
                # latency is activation to that report.
                "symptom_onset_measurable": False}


def evaluate(episode: CycleEpisode, log: GroundTruthLog,
             terminal: TerminalVerdict | None = None) -> FailureEvaluation:
    """Score a single-injection episode. With ``terminal`` (the settled end
    state) the manufacturing and termination outcome are scored too."""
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
        verdict = Verdict.RECOVERED if episode.resumed_from else Verdict.TOLERATED
    elif not episode.success and after:
        verdict = Verdict.DETECTED
    else:
        verdict = Verdict.MISSED
    latency = (min(after) - activation if activation is not None and after
               and verdict in (Verdict.DETECTED, Verdict.RECOVERED) else None)
    events = episode.recovery_events
    executed = [e for e in events if e.get("result") and e["action"] not in (
        "escalate", "safe_stop")]
    escalations = [str(e.get("escalation", "")) for e in events
                   if e.get("escalation")]
    return FailureEvaluation(
        record=record, verdict=verdict, success=episode.success,
        failed_stage=episode.failed_stage, reason=episode.reason,
        cycle_time_s=episode.cycle_time_s, detection=detection,
        detection_latency_s=latency, false_alarms=false_alarms,
        safe_termination=(not findings if terminal is None else terminal.safe
                          or terminal.category == "completed"),
        evaluator_findings=findings,
        spurious_symptoms=len(after) if verdict is Verdict.TOLERATED else 0,
        recovery_actions=len(executed),
        recovery_verified=sum(
            e["result"]["status"] == "verified" for e in executed),  # type: ignore[index]
        recovery_rejected=sum(bool(e.get("rejected")) for e in events),
        resumed_from=tuple(episode.resumed_from),
        escalation=escalations[-1] if escalations else "",
        terminal_category=terminal.category if terminal else "",
        manufacturing_completed=bool(terminal and terminal.manufacturing_completed))
