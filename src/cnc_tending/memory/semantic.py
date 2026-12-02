"""Deterministic text representations of recovery contexts and experiences.

The description is generated from the same controller-visible snapshot as
the physical features, once per experience (not per simulation step):
stage, observed condition, symptoms, the failure report (with injected
object names already removed), part and grip state in coarse words,
fixture and machine state, and for a stored experience the action and its
verified outcome. Numbers are bucketed into words, so the text changes
only when the situation changes qualitatively. Experience and episode
identifiers, provenance and anything evaluator-only are never included.
"""

from __future__ import annotations

import math
import re

from cnc_tending.memory.experience import RecoveryExperience
from cnc_tending.memory.snapshot import ObservationSnapshot

TEXT_VERSION = "text/1"


def _bucket(value: float, edges: tuple[float, ...], words: tuple[str, ...]) -> str:
    for edge, word in zip(edges, words, strict=False):
        if value < edge:
            return word
    return words[-1]


def _words(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[_/:=(),]+", " ", text)).strip()


def describe_context(snapshot: ObservationSnapshot) -> str:
    grip = min(snapshot.finger_forces_n)
    parts = [
        f"stage {_words(snapshot.stage)}",
        f"condition {_words(snapshot.condition or 'unknown')}",
        "symptoms " + (" ".join(_words(k) for k in snapshot.symptom_kinds) or "none"),
        f"report {_words(re.sub(r'[0-9.]+', ' ', snapshot.failure_reason))}",
        f"part {snapshot.part_shape or 'unknown'} {_words(snapshot.part_control)}",
        "on " + (" ".join(_words(s) for s in snapshot.part_supports) or "nothing"),
        "tilt " + _bucket(snapshot.part_tilt_rad, (0.05, 0.3), ("level", "tilted",
                                                               "toppled")),
        "grip " + _bucket(grip, (1.0, 15.0), ("none", "weak", "firm")),
        f"vise {_words(snapshot.vise_state)}",
        "seated" if snapshot.seated else "not seated",
        f"machine {_words(snapshot.machine_state)}",
        "robot inside machine" if snapshot.robot_in_machine
        else "robot outside machine",
    ]
    return re.sub(r" +", " ", "; ".join(parts))


def describe_experience(experience: RecoveryExperience) -> str:
    outcome = experience.outcome
    return (f"{describe_context(experience.before)}; action "
            f"{_words(experience.action.variant)}; outcome {outcome.level.value}"
            + ("; task resumed" if outcome.resumed else ""))


# --- lexical retrieval -------------------------------------------------------
# This is lexical retrieval, not learned semantic embedding: texts are
# compared by TF-IDF weighted cosine over word unigrams and bigrams. It is
# local, deterministic, needs no model download or paid API, and calls no
# language model. Its inverse document frequencies come from the memory
# corpus only (the stored experiences, i.e. population data), never from
# queries or evaluation episodes.

LEXICAL_VERSION = "lexical-tfidf/1"


def tokens(text: str) -> list[str]:
    words = re.findall(r"[a-z]+", text.lower())
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:], strict=False)]


class LexicalIndex:
    def __init__(self, documents: dict[str, str]) -> None:
        self.size = len(documents)
        frequency: dict[str, int] = {}
        for text in documents.values():
            for token in set(tokens(text)):
                frequency[token] = frequency.get(token, 0) + 1
        self.idf = {t: math.log((1 + self.size) / (1 + n)) + 1.0
                    for t, n in frequency.items()}
        self.vectors = {key: self.vector(text) for key, text in documents.items()}

    def vector(self, text: str) -> dict[str, float]:
        counts: dict[str, int] = {}
        for token in tokens(text):
            counts[token] = counts.get(token, 0) + 1
        default = math.log(1 + self.size) + 1.0       # unseen in the corpus
        weights = {t: (1 + math.log(c)) * self.idf.get(t, default)
                   for t, c in counts.items()}
        norm = math.sqrt(sum(w * w for w in weights.values())) or 1.0
        return {t: w / norm for t, w in weights.items()}

    def similarity(self, query_text: str, key: str) -> float:
        query = self.vector(query_text)
        document = self.vectors.get(key, {})
        return max(0.0, min(1.0, sum(w * document.get(t, 0.0)
                                     for t, w in query.items())))
