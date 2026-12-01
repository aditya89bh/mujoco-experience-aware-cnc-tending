# Phase 4 development log

Phase 4 builds the failure injection framework in a 50-item commit map
(milestones A-J), one commit per item. Seven extra fix commits record
problems found along the way; they are marked "extra". Validation ran
targeted tests on every commit and the full suite at every pushed
milestone boundary.

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Foundations** |
| 1 | `3671e29` | Canonical identifiers F01-F16 and categories |
| 2 | `0451ef7` | Severity parameters with units and bounds |
| 3 | `e959ec4` | Trigger schema (stage, time, event) |
| 4 | `b6e35c0` | Symptom schema |
| 5 | `04efd46` | Ground-truth records |
| **B** | | **Registry and configuration** |
| 6 | `034f4f6` | Scenario registry |
| 7 | `663fc1e` | Parameter, part, stage and option validation |
| 8 | `34fab7f` | Configuration loading |
| 9 | `bb6454e` | Isolated random streams |
| 10 | `d1e36ac` | Example configurations |
| **C** | | **Engine** |
| 11 | `94f443f` | Injection interface and simulator operations |
| 12 | `b7a0049` | Trigger scheduling and event detection |
| 13 | `e8d1fca` | Injection lifecycle |
| 14 | `abc8331` | Restorable overrides and bounded disturbances |
| 15 | `33d7134` | Engine on the existing simulation hooks |
| 16 | `d683543` | No-failure control mode |
| **D** | | **Acquisition** |
| 17 | `23f78c3` | F01 |
| 18 | `a644ed6` | F02 |
| 19 | `7b8c1d6` | F03 |
| 20 | `b36f0ee` | F05 |
| extra | `5ae858a` | F05 severity calibration (3/10/30 N all threw the part off the tray) |
| 21 | `7ea285a` | Grasp failure detection |
| 22 | `44efaa3` | Acquisition regression |
| **E** | | **Transport** |
| 23 | `b3b0bcb` | F06; transporting event requires horizontal motion |
| 24 | `d759fca` | F07 |
| 25 | `33f1729` | F14 |
| 26 | `747b93a` | Transport detection |
| 27 | `d20e878` | Transport regression |
| **F** | | **Fixture** |
| 28 | `8a8361c` | F04 |
| extra | `a50089a` | Refit MuJoCo's collision hierarchy when a geom moves |
| 29 | `1dcc4cc` | F08, parked props, `place_box`; severity recalibrated |
| 30 | `f294e4c` | F09 |
| 31 | `dfa03b6` | F10 |
| 32 | `1bacdf8` | F12 |
| extra | `60abf4b` | F12 severity calibration |
| 33 | `53b5445` | Fixture detection and loading regression |
| **G** | | **Machine** |
| 34 | `f29bbbb` | F11; clamp checks use the rated force (leak fixed) |
| 35 | `9445f79` | F13 |
| 36 | `5450360` | F15 and the machine readiness signal |
| 37 | `e5969ef` | F16 and the machine hold signal |
| 38 | `49e0fdf` | Machine fault detection and full-cycle suite |
| extra | `09dd267` | Test expectation missed by item 38's narrow gate |
| **H** | | **Detection and evaluation** |
| 39 | `48b0fbc` | Symptoms from observations |
| 40 | `49d2016` | Detection result model |
| extra | `87f465a` | Interlock refusals timed when they happen |
| 41 | `47f9c2d` | Evaluator |
| 42 | `d157050` | Leakage tests |
| **I** | | **Benchmark** |
| 43 | `26014a3` | Runner |
| 44 | `bf9d120` | Pre-declared matrix |
| 45 | `952ee2e` | Metrics |
| 46 | `c7fbf96` | Determinism and restoration |
| 48 | `262f2a1` | `cnc-failures` CLI (committed before item 47) |
| 47 | `d3004f4` | Benchmark Run 1 |
| extra | `1205954` | Clamped part held by both jaws counts as supported (Run 1 defect) |
| **J** | | **Release** |
| 49 | this commit | Documentation: framework guide, this log, README |
| 50 | to follow | Benchmark Run 2 (post-remediation), failure videos, release validation |

## Deviations

- **Logging:** this log was written at the end, from the history, rather
  than updated with every commit.
- **CLI order:** item 48 (CLI) was committed before item 47 (benchmark),
  because uncommitted work had to be committed and pushed first. The
  benchmark ran from the committed code.
- **Narrow gate:** item 38 passed a gate that ran only part of the tests.
  Item 39's gate caught the stale expectation, fixed forward in
  `09dd267`. Every pushed milestone also passed the full suite.
- **Calibrations:** three severity scales (F05, F08, F12) were
  recalibrated on development seed 0 before the matrix was declared.
