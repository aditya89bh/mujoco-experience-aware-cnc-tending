# Phase 8 plan and computational budget

Phase 8 asks whether experience memory becomes useful when the operating
conditions of the Phase 7 cell change. It does not assume that it will.
The comparison controllers are the frozen Phase 7 controllers
(`phase8.controllers`). The primary comparison remains `memory-hybrid-v3`
against `tuned-v3`.

## Budget

Cost is counted in simulation episodes. Phase 7 measured 41.8 s of
episode wall time per episode; four workers ran about 344 episodes an
hour. The cap for the whole phase is 3,000 episodes.

| Experiment | Kind | Units | Conditions per unit | Controllers | Episodes | Note |
| --- | --- | --- | --- | --- | --- | --- |
| observation | preliminary | 6 | 3 | 2 | 36 | dev seeds; tuned and hybrid |
| observation | final | 48 | 3 | 4 | 576 | accurate, mild, large; core four |
| parts | preliminary | 5 | 2 | 1 | 10 | feasibility of each new design |
| parts | final | 50 | 1 | 4 | 200 | five new designs, 10 each; core four |
| memory | population | 280 | 1 | 1 | 280 | targeted collection |
| memory | final | 40 | 1 | 12 | 480 | store sizes, diversity, components |
| multiple | preliminary | 4 | 1 | 1 | 4 | one per combination |
| multiple | final | 24 | 3 | 3 | 216 | combined plus each failure alone |
| degradation | preliminary | 2 | 8 | 1 | 16 | calibration sequences |
| degradation | final | 12 | 8 | 4 | 384 | two conditions, 6 sequences each |
| transfer | preliminary | 6 | 1 | 1 | 6 | second-cell feasibility |
| transfer | population | 120 | 1 | 1 | 120 | second-cell experience |
| transfer | final | 30 | 1 | 4 | 120 | tuned, no store, source, target |
| **total** | | | | | **2,448** | about 7.1 hours |

Priority, if the budget must shrink: imperfect observations, unfamiliar
workpieces, memory size and diversity, multiple failures, degradation,
transfer. A reduced or deferred experiment is documented as such.

## How sizes were set

Sizes come from Phase 7's observed rates and from cost, before any
Phase 8 result exists:

- In Phase 7, hybrid and tuned had the same outcome on 271 of 300
  configurations. They were better on 3 % and worse on 6.7 %, and
  completion was about 61 %.
- With 40-50 paired configurations per experiment, Phase 8 can detect
  only large effects. A difference of a few configurations will be
  reported as inconclusive, not as equivalence.
- The Phase 8 experiments are therefore investigations, and each result
  states its sample-size limitation. A Phase 7-sized study would need
  about 300 configurations per condition. That is outside the budget for
  six experiment families.

## Rules

- Preliminary runs use development seeds only (7000-7199).
- Each final design is committed as a protocol before it runs.
- No final size is changed after a preliminary result.
- Memory stores are read-only, except in the separately declared
  sequential updating-memory experiment.
