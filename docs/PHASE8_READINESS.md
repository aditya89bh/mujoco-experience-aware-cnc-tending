# Phase 8 readiness

This assessment is based on the Phase 7 results
([PHASE7_RESULTS.md](PHASE7_RESULTS.md)). It recommends experiments; it
implements none of them.

## What Phase 7 settled

- **Recovery.** Recovery against no recovery is a large, reliable
  benefit in this cell:
  - +32 to +34 percentage points of completion;
  - 27-29 % shorter time per completed part;
  - no extra unsafe outcome.
- **Memory against its own fallback.** Memory improves on its fallback
  (reactive-v3): better on 87 of 300 configurations, worse on 4, with a
  meaningful reduction in recovery attempts. Hybrid retrieval improves on
  structured retrieval.
- **Memory against tuned control.** Against the tuned conventional
  controller, memory gave no measurable advantage. Nearly all of its gain
  is one change, staged insertion, which a fixed rule already makes every
  time.
- **Safety.** Memory introduced no unsafe outcome. Every unsafe outcome
  was a drop caused by the injected failure, identical across the
  recovery-enabled controllers.

## Questions Phase 7 leaves open

1. **Does memory help where no simple rule is known?** In Phase 7 the one
   decision that mattered (insertion) has a good fixed answer. Memory's
   value, if any, lies in decisions whose best option depends on the
   configuration and cannot be written as a rule. Phase 7 had too few of
   these to tell.
2. **Is memory limited by its corpus?** Grip options lacked evidence
   (262 of 297 grip decisions abstained). Insertion evidence was missing
   on 19 configurations where staged insertion would have helped. The
   store holds no injected-failure experience. Phase 7 did not vary the
   corpus, so it cannot say whether more or different experience would
   close the gap to tuned control.
3. **How do both approaches behave under imperfect observation?** Every
   controller read exact simulator state. Retrieval on noisy features,
   and rules on noisy thresholds, may degrade differently.
4. **Do the results hold beyond the tested conditions?** This means
   unfamiliar shapes, slow physical degradation and several failures in
   one episode. Phase 7 tested none of them.

## Recommended experiments

Each experiment should keep the Phase 7 discipline:
- pre-registered protocol and frozen controllers;
- read-only stores and paired configurations;
- `tuned-v3` as the conventional baseline.

| Experiment | What it would answer | Design |
| --- | --- | --- |
| Imperfect observations | Whether memory's retrieval or the rules degrade first when sensing is imperfect | The Phase 7 matrices re-run with calibrated noise, latency and bias on pose, contact and seating measurements at two or three levels; same five controllers; paired by configuration and noise draw |
| Gradual physical degradation | Whether recorded experience goes stale as the cell changes, and whether rules are more robust | Gripper friction, actuator gain or fixture wear drifted across a long sequence of cycles; memory with its frozen store against tuned control; outcome by degradation level |
| Compound failures | Whether recovery and memory hold when failures interact | Pairs of the 16 scenarios in one episode, drawn before the run; the Phase 7 scenarios alone as reference |
| Unfamiliar workpieces | Whether memory transfers to shapes it has no experience of, and whether it abstains safely | New shapes outside the three tested, with the Phase 7 store unchanged; abstention rate, outcome and safety against tuned control |
| Memory ablation | Which part of memory carries any benefit: choice point, retrieval mode or evidence threshold | Memory restricted to one choice point at a time (grip, carry, insertion); store sizes of 25, 50 and 100 % of a larger corpus; corpus with and without failure episodes |
| Experience transfer | Whether experience from one cell or workpiece family helps another | A store built from one family or cell, evaluated on another; compared with a store built on the target and with no store |

## Recommended priority

1. **Memory ablation and corpus size.** This directly tests whether
   Phase 7's null result against tuned control is a limit of memory or
   of the corpus. It needs no new physics.
2. **Imperfect observations.** This is the largest gap between the
   simulation and a real cell, and it affects every controller.
3. **Unfamiliar workpieces.** This is where a fixed rule has no prior
   tuning, and so where memory could most plausibly add value.
4. Compound failures, then gradual degradation, then experience transfer.

A future study should set its sample size from Phase 7's observed rates:
- paired outcome: 3 % better, 6.7 % worse;
- completion: about 61 %;
- per-cycle time difference: SD about 2.4 s.

It should not be set from the Phase 6 pilot.
