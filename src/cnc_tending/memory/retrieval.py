"""Retrieval queries built from the current recovery context.

A query holds what the policy may know when it decides: the failed
stage, the controller's own observed-condition class (from
``recovery.classification``, computed from observations), the observed
symptom kinds, the part and machine context, the normalised physical
features, and the recovery actions currently on offer. It has no field
for a failure scenario, severity or cause; retrieval cannot use one.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from cnc_tending.memory.action import ActionRepresentation, represent
from cnc_tending.memory.features import FeatureVector, extract
from cnc_tending.memory.normalization import NormalisedVector, Normaliser, physical
from cnc_tending.memory.snapshot import ObservationSnapshot, snapshot
from cnc_tending.recovery.context import RecoveryContext
from cnc_tending.recovery.policy import Proposal


@dataclass(frozen=True)
class RetrievalQuery:
    stage: str
    condition: str
    symptom_kinds: tuple[str, ...]
    part_shape: str
    part_control: str
    machine_state: str
    vise_state: str
    features: FeatureVector
    normalised: NormalisedVector
    candidates: tuple[ActionRepresentation, ...]   # actions on offer now
    snapshot: ObservationSnapshot

    @property
    def candidate_variants(self) -> tuple[str, ...]:
        return tuple(c.variant for c in self.candidates)


def query_from_context(context: RecoveryContext, candidates: Sequence[Proposal],
                       normaliser: Normaliser | None = None) -> RetrievalQuery:
    snap = snapshot(context)
    features = extract(snap)
    return RetrievalQuery(
        stage=snap.stage, condition=snap.condition, symptom_kinds=snap.symptom_kinds,
        part_shape=snap.part_shape, part_control=snap.part_control,
        machine_state=snap.machine_state, vise_state=snap.vise_state,
        features=features, normalised=(normaliser or physical()).normalise(features),
        candidates=tuple(represent(p) for p in candidates), snapshot=snap)
