"""The v2 recovery coordinator and controller.

The frozen v1 coordinator (``recovery.execution``) dispatches proposals to
the v1 primitives and classifies with the v1 rules; its module is part of
the frozen reactive baseline and is not edited. The v2 coordinator repeats
its loop unchanged (same lifecycle, eligibility check, budgets, loop and
repeat detection, escalation and history) with two hooks:

- ``execute``: v1 dispatch, plus ``replan(mode=exit)`` -> ``reroute_exit``
  and grasp retries with the v2 candidate check (``retry_grasp_v2``);
- ``classify``: ``classify_v2`` for the escalation category.

All v2 controllers (reactive-v2, structured-memory-v2, hybrid-memory-v2)
run on this coordinator, so the shared capabilities are the same for each.
"""

from __future__ import annotations

from dataclasses import dataclass

from cnc_tending.failures.detection import symptoms as derive_symptoms
from cnc_tending.failures.symptoms import Symptom
from cnc_tending.recovery.actions import ACTIONS
from cnc_tending.recovery.actions import RecoveryAction as A
from cnc_tending.recovery.budgets import RecoveryBudget
from cnc_tending.recovery.context import HistoryEntry, build_context
from cnc_tending.recovery.controller import RecoveryController
from cnc_tending.recovery.eligibility import eligibility
from cnc_tending.recovery.escalation import escalation_reason
from cnc_tending.recovery.execution import (
    RecoveryCoordinator,
    RecoveryEvent,
    _ready_to_carry,
    execute,
)
from cnc_tending.recovery.grasp import TriedGrasp
from cnc_tending.recovery.lifecycle import RecoveryLifecycle
from cnc_tending.recovery.lifecycle import RecoveryPhase as P
from cnc_tending.recovery.policy import Proposal, RecoveryPolicy
from cnc_tending.recovery.reactive import variant
from cnc_tending.recovery.repetition import identical_repeat
from cnc_tending.recovery.results import ActionResult
from cnc_tending.recovery.stopping import safe_stop
from cnc_tending.recovery.v2.extraction import classify_v2, reroute_exit
from cnc_tending.recovery.v2.grasp import retry_grasp_v2
from cnc_tending.tending.cnc import CncCell


def execute_v2(cell: CncCell, stage: str, proposal: Proposal,
               tried: list[TriedGrasp]) -> ActionResult:
    if proposal.action is A.REPLAN and proposal.parameters.get("mode") == "exit":
        return reroute_exit(cell, stage, float(proposal.parameters["raise_m"]))
    if proposal.action is A.RETRY_GRASP:
        return _ready_to_carry(cell, retry_grasp_v2(cell, stage, tried))
    return execute(cell, stage, proposal, tried)


@dataclass
class RecoveryCoordinatorV2(RecoveryCoordinator):
    def handle(self, cell: CncCell, stage: str, reason: str,
               symptoms: tuple[Symptom, ...]) -> str | None:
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
                why = chosen.rationale if chosen else "no eligible recovery"
                assert context.safety is not None
                category = escalation_reason(
                    classify_v2(context, context.safety),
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
            result = execute_v2(cell, stage, chosen, self.tried_grasps)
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


class RecoveryControllerV2(RecoveryController):
    def __init__(self, policy: RecoveryPolicy,
                 budget: RecoveryBudget | None = None) -> None:
        self.coordinator = RecoveryCoordinatorV2(policy, budget or RecoveryBudget())
