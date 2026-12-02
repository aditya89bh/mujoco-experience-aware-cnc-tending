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
