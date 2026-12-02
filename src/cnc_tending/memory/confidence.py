"""When memory is confident enough to influence a decision, and when not.

``assess`` turns ranked action evidence into one of:

- ``recommend``: the best usable action has at least ``min_support``
  similar evidence and successes dominate (score above 0.5), and no
  other well-supported action is within ``ambiguity_margin`` of it;
- ``ambiguous``: two well-supported actions score within the margin, so
  memory does not choose between them;
- ``discourage``: no action is recommended, but some are discouraged by
  well-supported similar failures;
- ``insufficient``: compatible evidence exists but is too thin;
- ``none``: no compatible experience at all.

Anything but ``recommend`` and ``discourage`` is an abstention: the
policy falls back to the reactive order. Scores are ranking scores, not
calibrated probabilities. Ties are broken deterministically (score,
then support, then the variant's name).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from cnc_tending.memory.ranking import ActionEvidence, split_by_evidence

AMBIGUITY_MARGIN = 0.05


class Confidence(StrEnum):
    RECOMMEND = "recommend"
    AMBIGUOUS = "ambiguous"
    DISCOURAGE = "discourage"
    INSUFFICIENT = "insufficient"
    NONE = "none"


@dataclass(frozen=True)
class Assessment:
    confidence: Confidence
    reason: str
    recommended: ActionEvidence | None = None
    discouraged: tuple[ActionEvidence, ...] = ()
    considered: tuple[ActionEvidence, ...] = field(default_factory=tuple)

    @property
    def abstains(self) -> bool:
        return self.confidence not in (Confidence.RECOMMEND, Confidence.DISCOURAGE)


def assess(ranked: list[ActionEvidence], min_support: float,
           ambiguity_margin: float = AMBIGUITY_MARGIN) -> Assessment:
    if not ranked:
        return Assessment(Confidence.NONE, "no compatible experience")
    usable, demoted = split_by_evidence(ranked, min_support)
    supported = [e for e in usable if e.support >= min_support]
    considered = tuple(ranked)
    if supported and supported[0].score > 0.5:
        best = supported[0]
        rivals = [e for e in supported[1:]
                  if best.score - e.score < ambiguity_margin]
        if rivals:
            return Assessment(Confidence.AMBIGUOUS,
                              f"{best.variant} and {rivals[0].variant} score within "
                              f"{ambiguity_margin}", None, tuple(demoted), considered)
        return Assessment(Confidence.RECOMMEND,
                          f"{best.variant}: score {best.score:.2f} on support "
                          f"{best.support:.2f}", best, tuple(demoted), considered)
    if demoted:
        return Assessment(Confidence.DISCOURAGE,
                          "similar failures: " + ", ".join(e.variant for e in demoted),
                          None, tuple(demoted), considered)
    return Assessment(Confidence.INSUFFICIENT,
                      f"evidence below support {min_support}", None, (), considered)
