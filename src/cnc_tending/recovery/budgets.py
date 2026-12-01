"""Recovery budgets: hard limits enforced by the coordinator, independent
of the policy's own repetition rules.

Units: attempts are counts of executed (non-rejected) recovery actions;
time is simulated seconds spent executing recovery actions.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from cnc_tending.recovery.actions import RecoveryAction as A

# Actions whose execution starts with motion planning.
PLANNING_ACTIONS = frozenset({A.RETRY_GRASP, A.REGRASP, A.REPLAN, A.RESEAT,
                              A.RETRACT, A.RETRY_CLAMP})


@dataclass(frozen=True)
class RecoveryBudget:
    total_attempts: int = 8           # per episode
    stage_attempts: int = 5           # per failed task stage
    action_attempts: int = 3          # per action type, per episode
    planning_attempts: int = 6        # actions that plan motion, per episode
    time_s: float = 300.0             # simulated seconds of recovery, per episode

    def __post_init__(self) -> None:
        for name in ("total_attempts", "stage_attempts", "action_attempts",
                     "planning_attempts"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be non-negative")
        if self.time_s < 0:
            raise ValueError("time_s must be non-negative")

    def to_dict(self) -> dict[str, float]:
        return {"total_attempts": self.total_attempts,
                "stage_attempts": self.stage_attempts,
                "action_attempts": self.action_attempts,
                "planning_attempts": self.planning_attempts, "time_s": self.time_s}


@dataclass
class BudgetUse:
    budget: RecoveryBudget = field(default_factory=RecoveryBudget)
    total: int = 0
    time_s: float = 0.0
    by_stage: Counter[str] = field(default_factory=Counter)
    by_action: Counter[A] = field(default_factory=Counter)
    planning: int = 0

    def record(self, stage: str, action: A, duration_s: float) -> None:
        self.total += 1
        self.time_s += duration_s
        self.by_stage[stage] += 1
        self.by_action[action] += 1
        self.planning += action in PLANNING_ACTIONS

    def attempts_left(self, stage: str) -> int:
        budget = self.budget
        return max(0, min(budget.total_attempts - self.total,
                          budget.stage_attempts - self.by_stage[stage]))

    def time_left_s(self) -> float:
        return max(0.0, self.budget.time_s - self.time_s)

    def allows(self, action: A) -> tuple[str, ...]:
        """Reasons the budget refuses this action (empty if allowed)."""
        reasons = []
        if self.by_action[action] >= self.budget.action_attempts:
            reasons.append(f"{action.value} budget exhausted "
                           f"({self.budget.action_attempts} per episode)")
        if action in PLANNING_ACTIONS and self.planning >= \
                self.budget.planning_attempts:
            reasons.append(f"planning budget exhausted "
                           f"({self.budget.planning_attempts} per episode)")
        return tuple(reasons)

    def to_dict(self) -> dict[str, object]:
        return {"budget": self.budget.to_dict(), "attempts": self.total,
                "time_s": self.time_s, "planning": self.planning,
                "by_stage": dict(self.by_stage),
                "by_action": {a.value: n for a, n in self.by_action.items()}}
