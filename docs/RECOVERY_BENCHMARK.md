# Recovery benchmark

The paired recovery benchmark compares the **fixed** controller (the
Phase 4 cycle: any failure ends the episode) with the **reactive**
controller (Phase 5: observation-driven recovery, no memory) on the
same injected failures. The matrix was declared before any evaluation
episode ran (`experiments/benchmark_recovery.json`, commit `763b2f4`):

| Set | Purpose | Conditions |
| --- | --- | --- |
| A historical | the Phase 4 matrix, re-run under both controllers | F01-F16 x low/medium/high x seeds 201-203 (billet) + 3 nominal controls |
| B fresh | seeds never used in development | F01-F16 x low/medium/high x seeds 301 billet / 302 cylinder / 303 irregular (cylinder replaced by irregular for F02 and F10, where the cylinder is symmetric or unaffected) + controls on seeds 304-305 |

Each set has 144 injected episodes and 6 controls per controller: 600
episodes in all. Episodes are written one JSON line at a time, so a run
that is interrupted resumes without repeating or dropping an episode.

Run it with:

```bash
cnc-failures --recovery-benchmark experiments/benchmark_recovery.json --workers 4 --out results/recovery_benchmark.jsonl
```

```bash
cnc-failures --analyse results/recovery_benchmark.jsonl
```

## Metrics

- **Manufacturing completed:** the episode finishes all 18 stages and
  the terminal check finds a machined, safe part (`terminal_verdict`).
- **Recovery attempted / succeeded:** among episodes where a failure was
  detected, those where the controller acted, and those where it then
  completed manufacturing.
- **Safe escalation:** the controller stopped deliberately, with a
  recorded reason, and the terminal check found the cell safe.
- **Unsafe termination:** the terminal check (after a 0.5 s settle)
  found a dropped or loose part, robot motion, or a robot-fixture
  contact. A recovery gain only counts if this does not increase.
- **False alarms / spurious symptoms:** detections with no injected cause.
- Every rate is reported with a Wilson 95% interval. The difference in
  completion between the controllers is tested on the paired episodes
  with an exact McNemar test, which uses only the discordant pairs.
- The **exposure** check confirms that both controllers met the same
  activated failure in every pair. A changed trajectory could otherwise
  avoid an injection.

## Run 1 (commit `79d89d1`, all 600 episodes)

Run 1 is preserved unchanged in
[`data/recovery_benchmark_run1.jsonl`](data/recovery_benchmark_run1.jsonl).
Bulky per-episode measurements were stripped; the analysis of the
stripped file was checked to be identical to that of the full records.
The analysis output is in
[`data/recovery_benchmark_run1_analysis.json`](data/recovery_benchmark_run1_analysis.json).

| | A fixed | A reactive | B fixed | B reactive |
| --- | --- | --- | --- | --- |
| Manufacturing completed | 60/144 (0.42 [0.34, 0.50]) | **89/144 (0.62 [0.54, 0.69])** | 62/144 (0.43 [0.35, 0.51]) | **79/144 (0.55 [0.47, 0.63])** |
| Recovery attempted (of detected) | 0/84 | 66/84 | 0/82 | 63/82 |
| Recovery succeeded (of attempted) | - | 29/66 (0.44 [0.33, 0.56]) | - | 17/63 (0.27 [0.18, 0.39]) |
| Safe escalation | 0 | 48 | 0 | 57 |
| Unsafe termination | 7 (0.05 [0.02, 0.10]) | 7 (0.05 [0.02, 0.10]) | 10 (0.07 [0.04, 0.12]) | 8 (0.06 [0.03, 0.11]) |
| Dropped parts | 7 | 7 | 8 | 8 |
| False alarms / spurious symptoms | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Recovery actions (verified / rejected) | 0 | 101 (60 / 30) | 0 | 105 (46 / 28) |
| Nominal controls completed | 6/6 | 6/6 | 6/6 | 6/6 |
| Nominal cycle | 119.2 s | 119.2 s | 120.1 s | 120.1 s |
| Added cycle time when recovered | - | 9.5 s mean (1.2-14.9) | - | 12.6 s mean (0.0-54.6) |

**Paired completion.** Set A: 60 pairs both completed, 29 only the
reactive controller, 0 only the fixed one, 55 neither (exact McNemar
p = 3.7e-9). Set B: 62 / 17 / 0 / 65 (p = 1.5e-5). Every pair met the
same activated failure. The reactive controller never lost an episode
that the fixed controller completed.

**Safety.** Unsafe terminations did not increase in either set. Every
reactive unsafe stop is an episode that was also unsafe under the fixed
controller (F06 and F14 drops, and one F12 high clamping push on the
irregular part that leaves a loose part against the jaw). In set B two
fixed-controller episodes (F01 high and F03 medium on seed 301) stopped
with the arm still moving. The reactive controller completed both. So
the gain in completion is not paid for in safety.

### Completion by scenario (manufacturing completed, of 9)

| Scenario | A fixed | A reactive | B fixed | B reactive | Reactive outcome (A+B) |
| --- | --- | --- | --- | --- | --- |
| F01 part offset | 9 | 9 | 8 | 9 | tolerated; 1 recovered |
| F02 part yaw | 0 | 6 | 0 | 2 | 8 recovered; 10 escalated (see below) |
| F03 tray offset | 9 | 9 | 7 | 8 | 1 recovered; 1 escalated (no safe trajectory) |
| F04 vise offset | 1 | 6 | 2 | 5 | 8 recovered; 7 seating not achievable |
| F05 push at grasp | 2 | 9 | 3 | 5 | 9 recovered; 4 escalated (no safe trajectory) |
| F06 transport load | 3 | 5 | 4 | 4 | 2 recovered; drops at medium and high load |
| F07 sensor noise | 9 | 9 | 9 | 9 | tolerated |
| F08 obstacle | 6 | 6 | 6 | 6 | entry recovered, then 6 escalated: obstacle blocks the exit |
| F09 debris | 0 | 0 | 0 | 0 | escalated: recovery cannot clear debris |
| F10 twist | 6 | 9 | 7 | 8 | 4 recovered by reseating |
| F11 weak clamp | 0 | 0 | 0 | 0 | escalated: insufficient clamp force |
| F12 clamping push | 3 | 3 | 5 | 5 | 9 escalated (seating not achievable) |
| F13 door block | 0 | 0 | 0 | 0 | escalated: persistent obstruction |
| F14 force on part | 6 | 6 | 5 | 6 | 1 recovered; high load throws the part: escalated |
| F15 not ready | 3 | 6 | 3 | 6 | 6 recovered by waiting; persistent faults escalate |
| F16 machining hold | 3 | 6 | 3 | 6 | 6 resumed; persistent holds escalate |

By severity (A / B, reactive vs fixed): low 38 vs 33 / 35 vs 34, medium
32 vs 18 / 32 vs 20, high 19 vs 9 / 12 vs 8. By workpiece in set B:
billet 29 vs 18 of 48, cylinder 22 vs 19 of 42, irregular 28 vs 25 of 54.

### Limitations Run 1 exposed

- **F02 high on the billet (defect, fixed after Run 1).** The grasp
  retry succeeded, but turning the wrist for the carry just above the
  tray swept the part through it, and the episode escalated. This
  failed in all four billet F02-high episodes (A 201-203, B 301).
  Commit `db95ea9` turns the wrist while rising clear of the tray. The
  defect was reproduced on development seed 0, not tuned on benchmark
  seeds. Run 2 re-measures the reactive controller after the fix.
- **F02 on the irregular part (not fixed).** On seeds 302 and 303 the
  turned grasp closes to a width that does not match the expected
  projected width (e.g. 70.1 mm vs 76.3 mm), so the retries are not
  verified and the controller escalates. This was found on fresh
  seeds. It is recorded as a limitation rather than tuned against those
  seeds.
- **F08 obstacle (not fixed; frozen-baseline limitation).** In all six
  high-severity episodes the raised re-entry recovers the loading. The
  obstacle is persistent, though, and blocks the part on its way *out*
  during extraction. Extraction has no re-route and no resume
  checkpoint, so the controller escalates safely
  (`no_recovery_for_condition`). An earlier draft of this section said
  the obstacle was not recovered at all. The episode timelines show
  that the entry was recovered and the exit was not.
- **F06 / F14 heavy loads.** The part leaves the gripper before any
  recovery can act. The controller escalates (part lost) and the
  terminal check records the drop.
- **A drop is never forgiven.** By the Phase 3 rule, a part dropped at
  any point makes the episode unsuccessful and unsafe. In three F06
  medium episodes (A 201 and 203, B 301) the part fell onto the input
  tray. The reactive controller picked it up again and completed the
  whole cycle, yet each still counts as an unsafe termination. The
  rule was kept rather than relaxed after the results were seen.
- Recovery succeeded less often on fresh seeds (17/63) than on the
  historical ones (29/66). Part of that gap is the irregular part, and
  part is the F02 defect.
- Each failure condition has 9 episodes (3 severities x 3 seeds), so
  intervals per scenario are wide. The per-scenario table is
  descriptive; only the pooled paired difference was tested.

## Run 2: post-remediation (commit `db95ea9`)

Run 2 is labelled **post-remediation**: it measures the reactive
controller after the one fix Run 1 led to (`db95ea9`). The matrix,
seeds and every other setting are unchanged.
- **Fixed-controller records** were reused from Run 1, since the fix
  touches only the recovery path. To confirm that path is
  deterministic, 8 randomly sampled fixed episodes were re-run on the
  fixed code. All 8 were identical in outcome, failed stage, reason,
  cycle time, drop flag and terminal verdict.
- **Reactive episodes:** all 300 were re-run.
- **Data:** [`data/recovery_benchmark_run2.jsonl`](data/recovery_benchmark_run2.jsonl)
  and [`data/recovery_benchmark_run2_analysis.json`](data/recovery_benchmark_run2_analysis.json).

**Exactly four episodes changed**, all from safe stop to completed:
F02 high on the billet (A 201-203, B 301), the case the fix addressed.
No other episode changed outcome, failed stage or terminal category.

| | A fixed | A reactive | B fixed | B reactive |
| --- | --- | --- | --- | --- |
| Manufacturing completed | 60/144 (0.42 [0.34, 0.50]) | **92/144 (0.64 [0.56, 0.71])** | 62/144 (0.43 [0.35, 0.51]) | **80/144 (0.56 [0.47, 0.63])** |
| Recovery succeeded (of attempted) | - | 32/66 (0.48 [0.37, 0.60]) | - | 18/63 (0.29 [0.19, 0.41]) |
| Safe escalation | 0 | 45 | 0 | 56 |
| Unsafe termination | 7 | 7 | 10 | 8 |
| False alarms / spurious symptoms | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Recovery actions (verified / rejected) | 0 | 101 (63 / 27) | 0 | 105 (47 / 27) |
| Added cycle time when recovered | - | 9.6 s mean (1.2-18.4) | - | 12.6 s mean (0.0-54.6) |

Paired completion: set A 60 both / 32 reactive only / 0 fixed only / 52
neither (exact McNemar p = 4.7e-10). Set B 62 / 18 / 0 / 64
(p = 7.6e-6). Exposure was identical in every pair. F02 completion is
now 9/9 (A) and 3/9 (B; the irregular part's misses remain). By
workpiece in set B: billet 30, cylinder 22, irregular 28 (vs 18, 19,
25 fixed).

**Which run to cite.** Run 1 is the result of the pre-declared
benchmark. Run 2 is the measurement of the frozen baseline (see
[RECOVERY.md](RECOVERY.md#frozen-baseline)) after a fix made on
development evidence. Both are kept. The fresh-seed results of Run 2
are no longer strictly held out for the F02-billet case, because Run 1
had already shown that case failing.

**Phase 7.** The final evaluation reused the 16 scenarios at three
severities on fresh evaluation seeds (Group B, 144 configurations), with
`reactive-v2` recovery under four controllers and `fixed` without it.
Every recovery-enabled controller completed 87-88 of 144 against 64 for
`fixed`. See the [Phase 7 results](PHASE7_RESULTS.md) and
[tables](PHASE7_TABLES.md).
