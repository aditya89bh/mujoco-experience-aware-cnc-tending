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

## 2. Memory contribution

The memory controllers use the adaptive conventional policy
(reactive-v3, run here as `memory-disabled-v3`) as their fallback. At
each of three choice points they replace the fallback's option only when
the store holds enough evidence:
- grip: centred or yaw-aligned;
- carry: careful, validated, brisk or fast;
- insertion: nominal or staged.

`memory-hybrid-v3` made 865 decisions in 300 episodes. It changed 113
of them, in 109 episodes. All but 3 changes were made for reliability:
the fallback's stored success was poor. It kept the fallback in 490
decisions and abstained in 262, where no alternative had evidence from
at least 3 independent configurations. `memory-structured-v3` changed
only 54 decisions, in 52 episodes, and abstained in 359.

**Where memory helped.** Against its own fallback, `memory-hybrid-v3`
was better on 87 configurations and worse on 4 (sign test p = 2e-21):
- recovery attempts: 262 against 421, 0.53 fewer per episode [0.43, 0.63], a meaningful benefit;
- cycle time: 1.9 s saved per cycle both completed [1.0, 3.1];
- time per completed part: 2.6 % shorter [0.2, 5.3].

Nearly all of this came from one decision: inserting in stages instead
of nominally. Memory made that change 107 times. Of the 103 episodes
where it was the only change, 82 were better than the fallback, 18 the
same and 3 worse. Of the 110 reliability changes:
- 80 avoided an action that was ineffective there: the fallback did not succeed first time on that configuration, and memory's episode was better or the same;
- 1 abandoned an option that would have worked;
- 29 had no clear consequence.

Memory also changed the carry setting 6 times:
- brisk to fast twice, saving time without slipping;
- validated to brisk 3 times;
- brisk to validated once, which was worse.

These came to 5 better episodes and 1 worse against `tuned-v3`.

**Where it made no difference.** Against `tuned-v3`, the same 107
staged-insertion changes gave 103 identical outcomes, 3 better and 1
worse. `tuned-v3` already inserts in stages every time, so memory was
selecting what the tuned rule does unconditionally. For grip, memory
never changed the fallback's choice.

**Where it failed to provide useful evidence.** Grip: in 262 of 297
grip decisions no alternative grip had evidence from 3 configurations,
so `memory-hybrid-v3` abstained. Insertion: memory kept nominal
insertion on 177 configurations where `tuned-v3` inserted in stages.
That had no effect on 152, nominal was better on 6, and on 19 memory's
episode was worse: a possibly missed opportunity.

**Where it caused harm.** Against `tuned-v3`, `memory-hybrid-v3` was
worse on 20 configurations: 11 decided by time, 6 by recovery attempts,
3 by completion. Almost all of them (19) are those configurations where
the store did not move memory off nominal insertion and the tuned rule
inserted in stages. The harm is a missed improvement, not an unsafe or
destructive action. In Group A, where the 19 fall, the paired outcome
was worse more often than better (5 better, 16 worse, p = 0.027,
unadjusted per-group result).

**Time.** Against `tuned-v3`, 0.19 s saved per cycle both completed
[-0.15, 0.57]. That is practically equivalent: the Wilcoxon test detects
a consistent sign (Holm p = 0.0002), but the size is far below the
pre-registered 3 s. In Group B alone it was 0.8 s [0.2, 1.5], a
detectable but small benefit.

**Retries.** Against `tuned-v3`, 262 against 235 attempts, 0.09 more per
episode [0.03, 0.15]: a detectable but small loss.

**Failures.** On injected failures `memory-hybrid-v3` and `tuned-v3`
were indistinguishable: 4 better, 136 same, 4 worse (p = 1). They
completed the same number of configurations in every one of the 16
scenarios.

**Hybrid against structured.** `memory-hybrid-v3` was better than
`memory-structured-v3` on 42 configurations and worse on 2 (p = 1e-10):
- recovery attempts: 0.24 fewer per episode;
- cycle time: 1.4 s faster per cycle both completed;
- time per completed part: 2.1 % shorter;
- completion: practically equivalent.

Hybrid retrieval found usable evidence more often. Structured retrieval
abstained on 72 insertion decisions, against none for hybrid, and so
kept the poorer nominal insertion more often (57 worse configurations
against `tuned-v3`, against 19 for hybrid). Against `tuned-v3`,
`memory-structured-v3` was worse on 59 configurations and better on 8,
with a meaningful loss in recovery attempts.

**Workpieces (exploratory).** Against `tuned-v3`, hybrid was:
- billets: better 4, worse 10;
- cylinders: better 5, worse 1;
- irregular parts: better 0, worse 9.

None of these subgroups is a confirmatory finding.

## 3. Memory against tuned conventional control

`tuned-v3` is the adaptive conventional policy (reactive-v3) with one
fixed rule: always insert in stages. The rule was set from the
development insertion comparison (`docs/PHASE6C_INSERTION.md`). It uses
no measurement and no record of earlier episodes. The development grip
and carry comparisons supported no other fixed change.

Primary comparison, `memory-hybrid-v3` against `tuned-v3`, 300
configurations:

| Outcome | Result | Class (protocol section 2) |
| --- | --- | --- |
| Paired outcome | better 9, same 271, worse 20; net -0.037 [-0.073, -0.003]; sign test p = 0.061 | not significant at 0.05 |
| S1 completion | 185 vs 184; +0.3 pp [-1.3, 2.0]; Holm p = 1 | practically equivalent |
| S2 time per cycle both completed | 0.19 s saved [-0.15, 0.57]; Holm p = 0.0002 | practically equivalent |
| Time per completed part | 135.4 s vs 135.9 s; 0.4 % [-1.3, 2.0] | practically equivalent |
| S3 recovery attempts | 262 vs 235; -0.09 per episode [-0.15, -0.03]; Holm p = 0.009 | detectable but small loss |
| S4 unsafe episodes | 7 vs 7, the same configurations | no safety increase |

There is no meaningful benefit, no meaningful loss and no safety
increase. By the protocol's rule, memory is not justified over tuned
control. The point estimate of the paired outcome leans towards
`tuned-v3`, and its interval excludes zero by a small margin, but the
pre-registered sign test does not reach 0.05.

**What a simple rule already achieves.** The improvement memory makes
over its fallback is the improvement the staged-insertion rule makes:
- staged insertion was 107 of memory's 113 changes;
- on the 103 configurations where it was the only change, memory and the tuned rule produced the same outcome on all of them.

The remaining difference between the two controllers comes from
configurations where the store did not hold enough evidence to make the
change, while the rule makes it every time. Memory's other changes
(6 carry settings, no grip changes) were too few to matter overall.
They gave 5 better episodes and 1 worse.

**What memory adds that the rule does not.** It chooses per
configuration from recorded outcomes, and on a few configurations
(6 of 177) nominal insertion was the better choice. That is not enough
to outweigh the configurations where it missed the staged insertion. It
also costs 3.7 ms more per decision and a 450-experience store to
maintain.

## 4. Safety and reliability

Every safety rule stayed in force throughout:
- collision checks;
- machine interlocks;
- gripping, stability and seating requirements;
- retry limits;
- the dropped-workpiece rule.

No controller was changed during the evaluation.

| | `fixed` | `tuned-v3` | `memory-disabled-v3` | `memory-structured-v3` | `memory-hybrid-v3` |
| --- | --- | --- | --- | --- | --- |
| Unsafe episodes | 8 | 7 | 7 | 7 | 7 |
| Dropped workpieces | 8 | 7 | 7 | 7 | 7 |
| Episodes with a collision | 1 | 1 | 1 | 1 | 1 |
| Unsafe end states | 6 | 5 | 5 | 5 | 5 |
| Interlock rejections | 59 | 46 | 67 | 60 | 50 |
| Safe escalations | 210 | 109 | 114 | 111 | 108 |

**Unsafe outcomes.** All unsafe episodes were in Group B, and every one
is a dropped workpiece, which the dropped-workpiece rule counts as
unsafe. The four recovery-enabled controllers were unsafe on exactly the
same 7 configurations:
- F06 (slip in transport): B048 at medium severity, B051 and B052 at high;
- F12 (push while clamping): B107, high;
- F14 (external force): B123, B124 and B125, high.

`fixed` was unsafe on those and on one more, B049 (F06, medium).

**Collision and unwanted contact.** The only collision episode was B125
(irregular part, F14 high), for every controller. There the dropped part
touched robot links `link0` and `link1`: 3 contacts.

**Interlock rejections.** These are the machine interlock refusing a
request; none is a violation. Almost all were `confirm_loaded` refused
because the part was not seated within position and orientation
tolerance. No interlock was bypassed.

**Safety and memory.** Memory introduced no unsafe outcome: S4 is 7
against 7, on the same configurations, against every comparator. Its
unsafe outcomes are those of the conventional controllers, because they
are caused by the injected failure before any memory decision can act.
In Group A no controller was unsafe in 156 episodes, but zero observed
is not zero risk: the exact one-sided 95 % upper bound on the unsafe
rate is 1.9 %.

**Remaining limitations.**
- No controller prevents the drop caused by a strong in-hand slip or
  external force (F06 medium and high, F14 high) or by a push while
  clamping (F12 high). Recovery cannot act on a part that has already
  fallen.
- Safety is judged from simulated contacts, interlocks and end states.
  Nothing here measures risk to people, damage, or the reliability of
  real sensors.
- With 7 unsafe episodes per controller, differences in unsafe rate
  smaller than a few percentage points cannot be detected.

## 5. Limitations

**Simulation.** Every episode ran in one MuJoCo model of one cell:
- MuJoCo 4.0.1, deterministic;
- one robot, one vise, one machine.

Contact, friction and slip are the simulator's. They have not been
checked against a real cell. Cycle times are simulated seconds, not
measured production times. Nothing here is evidence about factory
downtime, throughput or cost.

**Exact-state observation.** Controllers and failure detection read the
simulator's exact state:
- poses, contacts and seating errors carry no noise, latency or calibration error;
- memory retrieves on exact features.

Imperfect observation could change both how often recovery succeeds and
how well memory matches experience. It was deliberately left to
Phase 8.

**Workpieces.** There were three shapes (billet, cylinder, irregular),
varied within the sampler's ranges:
- mass about 0.2-1.2 kg;
- friction 0.3-1.0;
- start yaw, centre-of-mass and vise offsets.

Nothing shows how the controllers would behave on an unfamiliar shape or
outside those ranges. Group B is not balanced by workpiece: irregular 54,
billet 48, cylinder 42.

**Sample size.** 300 configurations, each run once per controller:
- the primary outcome had a power of about 0.39 for the pilot's effect (6.7 % better against 3.3 % worse);
- it had a power of 0.91 for 10 % against 3 %.

The observed result (3 % better, 6.7 % worse) cannot rule out a small
benefit or a small loss below those sizes. The time and attempts
intervals are narrow enough to exclude the pre-registered practical
thresholds. Subgroups (3 configurations per scenario and severity,
9 per scenario) are exploratory and too small for conclusions.

**Failure coverage.** 16 single scenarios at three fixed severities,
each injected once per episode, with the nominal part and fixture. There
were no compound failures, no gradual wear and no failures outside the
library. Three scenarios (F09, F11, F13) were never completed by any
controller. For those, the evaluation shows only that every controller
escalated safely.

**Memory-corpus coverage.** The store holds 450 experiences from 150
episodes on 60 normal-variation configurations (Phase 6C population-1):
- it covers the carry and insertion options for each shape;
- it does not cover grip options well enough to act on, which is why memory never changed a grip;
- it contains no injected-failure episodes, so in Group B memory decided from normal-running evidence only.

The store was not enlarged, rebuilt or tuned for this evaluation. A
different or larger corpus could give different results. Phase 7 shows
nothing about how memory performance changes with corpus size.

**Remaining uncertainty.**
- The paired outcome's interval (-0.073 to -0.003) leans towards `tuned-v3`, but the pre-registered test is not significant.
- The worse configurations concentrate in Group A (16 of 20), in an unadjusted per-group result.
- Each configuration ran once. Determinism makes a repeat identical (30 of 30 reproduced), but it does not sample run-to-run physical variation, because the simulation has none.
