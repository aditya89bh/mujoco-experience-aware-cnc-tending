"""Full cycles under the machine faults (development seed 0, billet).

Pins, for F11, F13, F15 and F16 at every severity, the episode outcome,
the stage where it ended and the symptoms in the recorded episode, and
checks safe termination: nothing dropped, no unintended contact, and the
failed stage's declared safe state recorded. The benchmark uses separate
evaluation seeds.
"""

import pytest
from failure_helpers import cell

from cnc_tending.failures.configuration import FailureScenarioConfig
from cnc_tending.failures.detection import episode_symptoms
from cnc_tending.failures.engine import FailureInjector, run_injected_cycle
from cnc_tending.failures.scenarios import plan
from cnc_tending.failures.severity import Severity
from cnc_tending.failures.symptoms import SymptomKind as K
from cnc_tending.failures.taxonomy import FailureId as F

L, M, H = Severity.LOW, Severity.MEDIUM, Severity.HIGH
OK: tuple[str, frozenset[K]] = ("", frozenset())
WEAK = frozenset({K.CLAMP_FORCE_LOW})
BLOCKED = ("prepare_machine", frozenset({K.MACHINE_FAULT, K.DOOR_OBSTRUCTED}))
REFUSED = ("prepare_machine", frozenset({K.MACHINE_REJECTED}))
HELD = ("machining", frozenset({K.MACHINE_FAULT}))
EXPECTED = {
    (F.F11, L): ("clamp", WEAK), (F.F11, M): ("clamp", WEAK),
    (F.F11, H): ("clamp", frozenset({K.MACHINE_FAULT, K.VISE_STATE})),
    (F.F13, L): BLOCKED, (F.F13, M): BLOCKED, (F.F13, H): BLOCKED,
    (F.F15, L): OK, (F.F15, M): REFUSED, (F.F15, H): REFUSED,
    (F.F16, L): OK, (F.F16, M): HELD, (F.F16, H): HELD,
}


@pytest.mark.parametrize(("failure", "severity"), list(EXPECTED))
def test_cycle_outcome_detection_and_safe_termination(failure: F,
                                                      severity: Severity) -> None:
    c = cell(machining_s=5.0)
    config = FailureScenarioConfig(failure, severity)
    episode, log = run_injected_cycle(c, "billet", 0,
                                      FailureInjector([plan(config, "billet")]))
    record = log.injections[0]
    assert record.activated and record.status == "completed"
    stage, kinds = EXPECTED[failure, severity]
    assert episode.success is (stage == ""), episode.reason
    assert episode.failed_stage == stage
    assert {s.kind for s in episode_symptoms(episode)} == kinds
    assert not episode.dropped and not episode.unintended_contacts
    if stage:
        assert episode.safe_state
