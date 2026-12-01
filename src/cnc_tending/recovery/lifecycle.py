"""Recovery lifecycle: one instance per detected task failure.

    failure_observed -> assessment -> action_proposed -> eligibility_checked
      -> action_executing -> outcome_verification -> task_resumption
A rejected proposal goes back to the next proposal; an unverified outcome
goes back to assessment or to recovery_failed; recovery_failed and
assessment can escalate; escalation ends in safe_termination. Task
resumption and safe termination are terminal.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class RecoveryPhase(StrEnum):
    FAILURE_OBSERVED = "failure_observed"
    ASSESSMENT = "assessment"
    ACTION_PROPOSED = "action_proposed"
    ELIGIBILITY_CHECKED = "eligibility_checked"
    ACTION_EXECUTING = "action_executing"
    OUTCOME_VERIFICATION = "outcome_verification"
    TASK_RESUMPTION = "task_resumption"
    RECOVERY_FAILED = "recovery_failed"
    ESCALATION = "escalation"
    SAFE_TERMINATION = "safe_termination"


P = RecoveryPhase
ALLOWED: dict[RecoveryPhase, frozenset[RecoveryPhase]] = {
    P.FAILURE_OBSERVED: frozenset({P.ASSESSMENT}),
    P.ASSESSMENT: frozenset({P.ACTION_PROPOSED, P.ESCALATION, P.SAFE_TERMINATION}),
    P.ACTION_PROPOSED: frozenset({P.ELIGIBILITY_CHECKED}),
    P.ELIGIBILITY_CHECKED: frozenset({P.ACTION_EXECUTING, P.ACTION_PROPOSED,
                                      P.ESCALATION}),
    P.ACTION_EXECUTING: frozenset({P.OUTCOME_VERIFICATION}),
    P.OUTCOME_VERIFICATION: frozenset({P.TASK_RESUMPTION, P.ASSESSMENT,
                                       P.RECOVERY_FAILED}),
    P.RECOVERY_FAILED: frozenset({P.ASSESSMENT, P.ESCALATION, P.SAFE_TERMINATION}),
    P.ESCALATION: frozenset({P.SAFE_TERMINATION}),
    P.TASK_RESUMPTION: frozenset(),
    P.SAFE_TERMINATION: frozenset(),
}
TERMINAL = frozenset({P.TASK_RESUMPTION, P.SAFE_TERMINATION})


@dataclass
class RecoveryLifecycle:
    phase: RecoveryPhase = P.FAILURE_OBSERVED
    history: list[tuple[float, str, str, str]] = field(default_factory=list)

    def move(self, target: RecoveryPhase, time_s: float, reason: str = "") -> None:
        if target not in ALLOWED[self.phase]:
            raise ValueError(f"recovery cannot go from {self.phase} to {target}")
        self.history.append((time_s, self.phase.value, target.value, reason))
        self.phase = target

    @property
    def finished(self) -> bool:
        return self.phase in TERMINAL

    @property
    def resumed(self) -> bool:
        return self.phase is P.TASK_RESUMPTION
