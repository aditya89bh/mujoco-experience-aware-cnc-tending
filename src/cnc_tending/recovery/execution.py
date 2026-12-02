"""Recovery execution coordinator.

For one failed task stage the coordinator repeats: build the recovery
context, take the policy's proposals, check each against the safety
supervisor (eligibility, independent of the policy) and execute the
first eligible one with the shared physical primitives; then verify its
outcome and record the event. It resumes the task only on a verified
action that names a resume stage. Rejected proposals and unverified
attempts are recorded too. When the policy offers nothing eligible but
escalation, or the budgets run out, it escalates: a verified safe stop.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cnc_tending.failures.detection import symptoms as derive_symptoms
from cnc_tending.failures.symptoms import Symptom
from cnc_tending.recovery.actions import ACTIONS
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.budgets import BudgetUse, RecoveryBudget
from cnc_tending.recovery.classification import classify
from cnc_tending.recovery.context import EpisodeHistory, HistoryEntry, build_context
from cnc_tending.recovery.eligibility import eligibility
from cnc_tending.recovery.escalation import escalation_reason
from cnc_tending.recovery.fixture import (
    recalibrate_fixture,
    recover_clamp_displacement,
    reroute_entry,
    reseat,
)
from cnc_tending.recovery.grasp import TriedGrasp, reobserve, retry_grasp
from cnc_tending.recovery.lifecycle import RecoveryLifecycle
from cnc_tending.recovery.lifecycle import RecoveryPhase as P
from cnc_tending.recovery.machine import (
    resume_interrupted_machining,
    retry_clamp,
    retry_door_opening,
    wait_for_readiness,
)
from cnc_tending.recovery.policy import Proposal, RecoveryPolicy
from cnc_tending.recovery.primitives import retreat
from cnc_tending.recovery.reactive import variant
from cnc_tending.recovery.repetition import StageLoopDetector, identical_repeat
from cnc_tending.recovery.results import ActionResult, ActionStatus
from cnc_tending.recovery.stopping import safe_stop
from cnc_tending.recovery.transport import (
    orient_for_carry,
    regrasp,
    replan_transport,
    stabilise,
)
from cnc_tending.tending.cnc import CncCell


@dataclass
class RecoveryEvent:
    stage: str
    proposal: Proposal
    rejected: tuple[str, ...] = ()
    result: ActionResult | None = None
    escalation: str = ""

    def to_dict(self) -> dict[str, object]:
        return {"stage": self.stage, "action": self.proposal.action.value,
                "variant": variant(self.proposal),
                "rationale": self.proposal.rationale,
                "rejected": list(self.rejected),
                "result": self.result.to_dict() if self.result else None,
                "escalation": self.escalation}


def _ready_to_carry(cell: CncCell, result: ActionResult) -> ActionResult:
    """After a verified (re)grasp, hold the part in the carry orientation
    (the wrist as in the nominal cycle) before the task resumes, so the
    nominal stages plan the carry and the seat as they always do."""
    if not result.verified:
        return result
    # Turn the wrist while rising clear of the support, in one collision-
    # checked move: turning near the tray could sweep the part through it.
    turn = orient_for_carry(cell, lift_m=cell.robot.settings.approach_height_m)
    if turn is None or turn.ok:
        return result
    return ActionResult(result.action, result.stage, ActionStatus.COMPLETED,
                        f"{turn.stage}: {turn.reason}", start_s=result.start_s,
                        end_s=float(cell.data.time), measurements=result.measurements)


def execute(cell: CncCell, stage: str, proposal: Proposal,
            tried: list[TriedGrasp]) -> ActionResult:
    """Run one eligible proposal with the shared physical primitives."""
    action, parameters = proposal.action, proposal.parameters
    if action is A.REOBSERVE:
        return recalibrate_fixture(cell, stage) if parameters.get(
            "target") == "fixture" else reobserve(cell, stage)
    if action is A.RETRY_GRASP:
        return _ready_to_carry(cell, retry_grasp(cell, stage, tried))
    if action is A.STABILISE:
        return stabilise(cell, stage)
    if action is A.REGRASP:
        return _ready_to_carry(cell, regrasp(cell, stage, tried))
    if action is A.REPLAN:
        if parameters.get("mode") == "reroute":
            return reroute_entry(cell, stage, float(parameters["raise_m"]))
        return replan_transport(cell, stage)
    if action is A.RESEAT:
        return recover_clamp_displacement(cell, stage) if parameters.get(
            "mode") == "clamped" else reseat(cell, stage)
    if action is A.RETRY_CLAMP:
        return retry_clamp(cell, stage)
    if action is A.RETRY_DOOR:
        return retry_door_opening(cell, stage)
    if action is A.WAIT_AND_REASSESS:
        return resume_interrupted_machining(cell, stage) if parameters.get(
            "wait_for") == "machining" else wait_for_readiness(cell, stage)
    if action is A.RETRACT:
        return retreat(cell, stage)
    start = float(cell.data.time)
    return ActionResult(action, stage, ActionStatus.REJECTED, "not executable here",
                        ("no primitive for this action in this context",),
                        start_s=start, end_s=start)


@dataclass
class RecoveryCoordinator:
    policy: RecoveryPolicy
    budget: RecoveryBudget = field(default_factory=RecoveryBudget)
    history: EpisodeHistory = field(default_factory=EpisodeHistory)
    events: list[RecoveryEvent] = field(default_factory=list)
    lifecycles: list[RecoveryLifecycle] = field(default_factory=list)
    tried_grasps: list[TriedGrasp] = field(default_factory=list)
    use: BudgetUse = field(init=False)
    loops: StageLoopDetector = field(default_factory=StageLoopDetector)

    def __post_init__(self) -> None:
        self.use = BudgetUse(self.budget)

    @property
    def attempts(self) -> int:
        return self.use.total

    def handle(self, cell: CncCell, stage: str, reason: str,
               symptoms: tuple[Symptom, ...]) -> str | None:
        """Recover from a failed stage. Returns the stage to resume the task
        from, or None after escalating to a safe stop."""
        life = RecoveryLifecycle()
        self.lifecycles.append(life)
        life.move(P.ASSESSMENT, float(cell.data.time), reason)
        looping = self.loops.failed(stage)
        while True:
            context = build_context(
                cell, stage, reason, symptoms, self.history,
                self.use.attempts_left(stage), self.use.time_left_s())
            chosen = None
            for proposal in self.policy.propose(context):
                life.move(P.ACTION_PROPOSED, float(cell.data.time),
                          proposal.action.value)
                assert context.safety is not None
                verdict = eligibility(proposal, context.safety, context)
                repeat = identical_repeat(context.history, variant(proposal))
                refused = verdict.reasons + (() if ACTIONS[proposal.action].terminal
                                             else self.use.allows(proposal.action)
                                             + ((looping,) if looping else ())
                                             + ((repeat,) if repeat else ()))
                life.move(P.ELIGIBILITY_CHECKED, float(cell.data.time))
                if refused:
                    self.events.append(RecoveryEvent(stage, proposal, refused))
                    continue
                chosen = proposal
                break
            if chosen is None or chosen.action in (A.ESCALATE, A.SAFE_STOP):
                # Every action but stopping is bounded by the budgets, and the
                # policy always ends with escalation, so this is always reached.
                why = chosen.rationale if chosen else "no eligible recovery"
                assert context.safety is not None
                category = escalation_reason(
                    classify(context, context.safety),
                    tuple(r for e in self.events if e.stage == stage
                          for r in e.rejected),
                    self.policy.name)
                life.move(P.ESCALATION, float(cell.data.time), why)
                stop = safe_stop(cell, stage, why,
                                 chosen.action if chosen else A.ESCALATE)
                self.events.append(RecoveryEvent(
                    stage, chosen or Proposal(A.ESCALATE, why), result=stop,
                    escalation=category.value))
                life.move(P.SAFE_TERMINATION, float(cell.data.time), stop.reason)
                return None
            life.move(P.ACTION_EXECUTING, float(cell.data.time), chosen.action.value)
            result = execute(cell, stage, chosen, self.tried_grasps)
            life.move(P.OUTCOME_VERIFICATION, float(cell.data.time),
                      result.status.value)
            self.use.record(stage, chosen.action, result.duration_s)
            self.events.append(RecoveryEvent(stage, chosen, result=result))
            self.history.record(HistoryEntry(chosen.action, stage, result.verified,
                                             result.reason, variant(chosen)))
            if result.verified and result.resume_stage:
                life.move(P.TASK_RESUMPTION, float(cell.data.time),
                          result.resume_stage)
                return result.resume_stage
            if not result.verified:
                life.move(P.RECOVERY_FAILED, float(cell.data.time), result.reason)
                reason = f"{chosen.action.value}: {result.reason}"
                symptoms = symptoms + tuple(derive_symptoms([{
                    "name": stage, "ok": False, "reason": result.reason,
                    "end_s": result.end_s}]))
            life.move(P.ASSESSMENT, float(cell.data.time))
