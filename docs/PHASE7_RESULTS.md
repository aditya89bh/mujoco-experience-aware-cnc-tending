# Phase 7: results

This report interprets the final evaluation. Every number comes from
the frozen records (`docs/data/phase7_records/`, checksums in
`docs/data/phase7_results_manifest.json`) through the committed analysis
(`docs/data/phase7_analysis.json`). The full tables, generated from the
same records, are in [PHASE7_TABLES.md](PHASE7_TABLES.md). The protocol
that fixed the methods before any result was read is
[PHASE7_PROTOCOL.md](PHASE7_PROTOCOL.md).

The evaluation covers 300 configurations: 156 of normal variation
(Group A) and 144 of injected failures (Group B, 16 scenarios x 3
severities x 3). Each configuration was run once by each of five
controllers, giving 1,500 episodes. Every controller of a configuration
started from the same state and received the same planned failure. In
Group B the failure activated for every controller, so no comparison
has pairs with differing exposure (`docs/data/phase7_conditions.json`).

The results describe this simulated cell, these three workpieces and
these 16 failure scenarios. They are not evidence about factory
downtime or costs.

## 1. Controller comparison

Completed cycles, with Wilson 95 % intervals:

| Controller | Normal variation (A, 156) | Injected failures (B, 144) | All (300) |
| --- | --- | --- | --- |
| `fixed` | 18 (11.5 % [7.4, 17.5]) | 64 (44.4 % [36.6, 52.6]) | 82 (27.3 %) |
| `tuned-v3` | 96 (61.5 % [53.7, 68.8]) | 88 (61.1 % [53.0, 68.7]) | 184 (61.3 %) |
| `memory-disabled-v3` | 92 (59.0 % [51.1, 66.4]) | 87 (60.4 % [52.3, 68.0]) | 179 (59.7 %) |
| `memory-structured-v3` | 95 (60.9 % [53.1, 68.2]) | 87 (60.4 % [52.3, 68.0]) | 182 (60.7 %) |
| `memory-hybrid-v3` | 97 (62.2 % [54.4, 69.4]) | 88 (61.1 % [53.0, 68.7]) | 185 (61.7 %) |

Recovery attempts, all 300 configurations: `tuned-v3` 235,
`memory-hybrid-v3` 262, `memory-structured-v3` 335, `memory-disabled-v3`
421, `fixed` 0 (it has no recovery). Time per completed part (all
simulated time divided by completed cycles): `memory-hybrid-v3` 135.4 s,
`tuned-v3` 135.9 s, `memory-structured-v3` 138.3 s, `memory-disabled-v3`
139.1 s, `fixed` 190.4 s.

**Normal variation.** The plain cell (`fixed`) completed 18 of 156
configurations. It failed mostly when acquiring the workpiece (72
episodes) and at the clamp interlock (60). Every recovery-enabled
controller completed 59-62 %, and their intervals overlap almost
entirely. The remaining failures are the same for all four: the clamp
interlock refusing a part that is not seated within tolerance (43-44
episodes each) and placing the finished part (14-16 each). In 112 of the
300 configurations neither `memory-hybrid-v3` nor `tuned-v3` completed.
That ceiling comes from what the cell can physically do, not from which
option a controller chooses.

**Injected failures.** `fixed` completed 64 of 144: many injected
failures do not stop a cycle without recovery. The four recovery-enabled
controllers completed 87-88. Three scenarios (F09, F11, F13) were never
completed by any controller; each ended in a safe escalation. The
recovery controllers' gain over `fixed` (+23 to +24 completions) came
mainly from F02, F05, F08, F15 and F16 (+19 for `tuned-v3`), where
recovery resumed the cycle.

**Recovery against no recovery.** Each recovery-enabled controller
against `fixed` is a meaningful benefit:
- completion: +32 to +34 percentage points, Holm p < 1e-25;
- time per completed part: 27-29 % shorter;
- about 14 s saved per cycle that both completed.

The protocol's attempts measure classifies those comparisons as a
"meaningful loss" (`fixed` makes no attempts). That label is the
measure's definition at work, not a finding about wasted effort: `fixed`
gives up instead.

The safe outcome is not the same for every controller. `fixed` was
unsafe on 8 configurations and the recovery-enabled controllers on 7
each. `fixed` also made 210 safe escalations, against 108-114 for the
others.

**Cost.** Mean decision time:
- `tuned-v3`: 0.23 ms;
- `memory-disabled-v3`: 0.36 ms;
- `memory-structured-v3`: 2.61 ms;
- `memory-hybrid-v3`: 3.97 ms, at most 12.2 ms.

Each memory controller reads a 3.3 MB store of 450 experiences. This
time is negligible beside a cycle of about 107 s.
