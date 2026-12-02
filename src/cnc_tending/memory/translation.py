"""Turning remembered evidence into a proposal for the current state.

A remembered action is not replayed. Its variant is matched against the
proposals the shared candidate generator offers *now*, and the current
proposal (with parameters valid for the current observation) is
returned with a rationale that cites the evidence. The primitive that
runs it plans its targets and trajectories from the current observed
state through the normal planners and collision checks; no stored joint
trajectory, target pose or simulator state is used.
"""

from __future__ import annotations

from collections.abc import Sequence

from cnc_tending.memory.compatibility import parameters_valid
from cnc_tending.memory.ranking import ActionEvidence
from cnc_tending.recovery.policy import Proposal
from cnc_tending.recovery.reactive import variant


def translate(evidence: ActionEvidence, offered: Sequence[Proposal]) -> Proposal | None:
    """The current proposal matching remembered evidence, or None if that
    action is not on offer now or its parameters are not valid."""
    if not parameters_valid(evidence.action):
        return None
    for proposal in offered:
        if variant(proposal) == evidence.variant:
            cited = (f"memory: {evidence.successes:.1f} of {evidence.support:.1f} "
                     "similar-weighted attempts succeeded")
            return Proposal(proposal.action, f"{cited}; {proposal.rationale}",
                            dict(proposal.parameters))
    return None


# --- contextual parameter adaptation ---------------------------------------
# The shared primitives expose one tunable parameter: the re-entry raise
# (validated at 5 and 10 cm). Grasp orientation, carry speed and approach
# waypoints are computed by the primitives from the current observation,
# so memory cannot change them without new shared capabilities (which would
# have to be given to every policy). Adaptation therefore chooses among the
# validated parameter values on offer now, by similar-weighted outcome.


def adapt(offered: Sequence[Proposal], evidence: Sequence[ActionEvidence],
          min_support: float) -> tuple[list[Proposal], list[str]]:
    """Order variants of the same action by their remembered outcome when
    one of them has enough similar evidence; returns the proposals and a
    note per adaptation made. Only offered (validated) values are used."""
    by_variant = {e.variant: e for e in evidence}
    result = list(offered)
    notes = []
    for key in dict.fromkeys(strategy(p) for p in offered):
        group = [p for p in result if strategy(p) == key]
        known = [by_variant[variant(p)] for p in group if variant(p) in by_variant]
        if len(group) < 2 or not any(e.support >= min_support for e in known):
            continue
        ranked = sorted(group, key=lambda p, g=group: (  # type: ignore[misc]
            -(by_variant[variant(p)].score if variant(p) in by_variant else 0.5),
            g.index(p)))
        if ranked != group:
            notes.append(f"{key}: {variant(group[0])} -> {variant(ranked[0])}")
            slots = [i for i, p in enumerate(result) if strategy(p) == key]
            for slot, proposal in zip(slots, ranked, strict=True):
                result[slot] = proposal
    return result, notes


def strategy(proposal: Proposal) -> str:
    """The action with its non-numeric parameters (e.g. replan in reroute
    mode); variants of one strategy differ only in numeric values."""
    fixed = ",".join(f"{k}={v}" for k, v in sorted(proposal.parameters.items())
                     if isinstance(v, str))
    return f"{proposal.action.value}({fixed})"
