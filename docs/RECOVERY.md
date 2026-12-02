# Reactive failure recovery (Phase 5)

`cnc_tending.recovery` adds a conventional, observation-driven recovery
controller to the unchanged tending cycle. It is the non-memory baseline
that the experience-memory controllers of Phases 6-7 must beat. The
fixed controller of Phases 3-4 is kept: it is the same cycle with no
recovery handler.

## Architecture

```text
cycle stage fails
  -> RecoveryController.on_failure            (recovery.controller)
     symptoms from the stage's own reports    (failures.detection)
  -> RecoveryCoordinator.handle               (recovery.execution)
     loop:
       RecoveryContext   observation, symptoms, safety context,
                         this episode's history, remaining budget
       ReactivePolicy    classify -> candidates -> rules -> proposals
       safety gate       eligibility + budgets + repetition checks
       execute           shared physical primitives
       verify            measured postcondition -> ActionResult
     until a verified action names a checkpoint, or escalation
  -> run_cycle accepts the checkpoint only if allowed for the failed
     stage and its entry condition holds (RESUME_CHECKPOINTS)
episode end: settle 0.5 s, measure, terminal_verdict
```

**Separation.** Recovery reads only controller-visible state:
- observations;
- the machine's own measurements and status signals;
- symptoms derived from the controller's reports;
- this episode's recovery history.

A test forbids the recovery package from importing anything from the
failure framework except the symptom schema and symptom derivation. It
never sees scenario identifiers, severities, causes or injection times,
and never talks to the injector. Persistent faults stay until recovery
copes with them or escalates.

**Shared parts.** Both controllers share the physical model,
observations, nominal primitives, machine controller, safety checks,
failure scenarios and evaluation. They differ only in recovery
decision-making and execution, which is recorded as recovery events.

## Recovery actions and primitives

| Action | Primitive | Verified when |
| --- | --- | --- |
| reobserve | `grasp.reobserve`, `fixture.recalibrate_fixture` | part at rest on a known support or in the hand; vise calibration agrees with measurement |
| retry_grasp | `grasp.retry_grasp` | a new, validated grasp, turned to the observed yaw, passes a 0.3 s measured hold |
| stabilise | `transport.stabilise` | part held by both fingers and at rest; later carries at half speed |
| regrasp | `transport.regrasp` | part set down on the tray (if still held) or picked from a support, then a verified grasp |
| replan | `transport.replan_transport`, `fixture.reroute_entry` | carried to the door securely; entry over an unknown obstacle at +5 or +10 cm |
| reseat | `fixture.reseat`, `fixture.recover_clamp_displacement` | the robot's and the machine's seating checks both pass |
| retry_clamp | `machine.retry_clamp` | jaw forces at 90 % of the rating with valid seating |
| retry_door | `machine.retry_door_opening` | machine ready for loading, door measured open |
| wait_and_reassess | `machine.wait_for_readiness`, `machine.resume_interrupted_machining` | readiness returned; or the full programmed machining time accumulated |
| retract | `primitives.retreat` | robot clear of the machine and at home, still holding what it held |
| safe_stop, escalate | `stopping.safe_stop` | everything at rest, machining stopped, part under control, robot touching nothing |

Every primitive moves the arm, gripper and machine only through their
actuators and the nominal planners, collision checks, tracking and
contact monitoring. Nothing teleports, welds, removes an obstacle or
overrides a signal.

**Machine operations.** Phase 5 adds three interlocked machine
operations:
- `release_for_reseat` needs the door open and the robot's grasp
  measured by the machine.
- `close_door_after_fault` needs the robot clear.
- `resume_machining` is allowed only after a hold, with the door closed,
  the part clamped and seated, and the robot clear.

## Reactive policy rules

From `recovery/reactive.py`, in order:

1. A part the robot no longer controls is not chased: escalate.
2. The condition is classified from observations (failed acquisition,
   unstable grasp, blocked motion, invalid seating, insufficient clamp,
   door obstruction, machine unavailable, interrupted machining, part
   lost). Its candidates are taken in a fixed order: sensing before
   motion, the least invasive motion first.
3. An unstable grasp is stabilised first, then the carry is replanned if
   the part is still held, or the part is regrasped if not.
4. A failed variant (an action with its parameters) is not repeated
   beyond its per-stage limit: grasp retry and reseat twice, everything
   else once. Verified sensing is not repeated.
5. Escalation is always the last proposal.

The coordinator takes the first eligible proposal, so ties do not arise.

## Safety supervision, budgets and escalation

**Eligibility** (`recovery/eligibility.py`) checks every proposal
against the measured safety context, independently of the policy:
- Only sensing, waiting, stabilising, stopping and escalating may run
  while machining runs or while the robot touches the world.
- Grasp actions need a part on a support and not clamped.
- Machine and door actions must be legal in the machine's transition
  table.
- The door never closes on the robot.
- Resuming into clamping or later needs valid seating.

**Budgets** (`recovery/budgets.py`) are hard limits per episode: 8
attempts, 5 per stage, 3 per action type, 6 planning-based actions and
300 simulated seconds of recovery.

**Repetition** (`recovery/repetition.py`): a stage failing a third time
despite recovery, or a variant failing twice identically, is refused.

**Escalation** is a verified safe stop with a recorded category:
- part lost;
- persistent obstruction;
- insufficient clamp capability;
- machine unavailable;
- no safe trajectory;
- seating not achievable;
- budget exhausted;
- repeated failure.

## Task resumption

`tending.cycle.RESUME_CHECKPOINTS` lists the stages each failed stage
may resume from:

| Failed stage | May resume at |
| --- | --- |
| acquisition | grasp verification |
| prepare machine | transport |
| transport | grasp verification or fixture alignment |
| alignment | seating |
| seating | clamping |
| clamping | clamping or withdrawal |
| machining | machining verification |

The checkpoint's entry condition must hold, measured. Machining is
never re-entered and the final verification never repeats. A stage
whose result recovery already established (door open for loading) is
recorded as satisfied. Machining records the accumulated machining
time; an interrupted cycle is not complete until the full programmed
time is reached.

## Termination

Every episode ends with the arm holding for 0.5 s while the evaluator
still watches, then a measured terminal verdict:
- **completed:** the final verification passed, the part is on the
  output tray, the machine is idle and closed, and the cell is safe;
- **safe stop;**
- **unsafe stop.**

A safe stop is not manufacturing success. Phase 4 ended episodes at the
moment of failure, so a part still falling was not counted as dropped;
Phase 5 measures it.

## Usage

```sh
cnc-failures --scenario F02 --severity high --controller reactive
cnc-failures --scenario F11 --severity medium --controller reactive --max-attempts 4
cnc-failures --recovery-benchmark experiments/benchmark_recovery.json --workers 4 --out results/recovery_benchmark.jsonl
cnc-failures --analyse results/recovery_benchmark.jsonl
```

## Results

The paired benchmark ([recovery benchmark](RECOVERY_BENCHMARK.md)) runs
600 episodes: 144 injected episodes and 6 controls per set and
controller.

| Run 2 (post-remediation, `db95ea9`) | Fixed | Reactive |
| --- | --- | --- |
| Historical set: manufacturing completed | 60/144 | **92/144** |
| Fresh seeds: manufacturing completed | 62/144 | **80/144** |
| Unsafe terminations (historical / fresh) | 7 / 10 | 7 / 8 |
| False alarms | 0 | 0 |

- In no pair did the fixed controller complete an episode that the
  reactive one failed. Exact McNemar test: p = 4.7e-10 (historical),
  p = 7.6e-6 (fresh).
- Run 1, recorded before the F02 carry fix, gave 89 and 79 completed
  and is preserved.
- Recovery adds about 10-13 s to a cycle of about 120 s when it
  succeeds.

## Demonstrations

Each demonstration was recorded with the reactive controller on
development seed 0 (`videos/` is not tracked):

```bash
MUJOCO_GL=egl cnc-failures --scenario F02 --severity high --seed 0 --controller reactive --record videos/recovery_orientation.mp4
```

| Video | Scenario | What happens | Outcome |
| --- | --- | --- | --- |
| `recovery_orientation.mp4` | F02 high (45 deg yaw) | grasp turned to the observed yaw, wrist turned while rising clear of the tray | **recovered**, cycle completed |
| `recovery_missed_grasp.mp4` | F05 medium | grasp retried after the part is pushed | **recovered**, cycle completed |
| `recovery_reseat.mp4` | F10 high (twist) | part physically reseated in the vise | **recovered**, cycle completed |
| `recovery_slip_regrasp.mp4` | F06 high (60 N) | part slips out onto a support, is regrasped and the full cycle runs | cycle completed but **scored unsafe**: the drop counts |
| `recovery_obstacle_replan.mp4` | F08 high | entry recovered by a 5 cm raised re-entry; the obstacle then blocks extraction | **safe escalation** at extraction |
| `recovery_escalation.mp4` | F11 medium (weak clamp) | clamp force measured below 90 % of rating | **safe escalation** (insufficient clamp capability) |

Only the first three are successful recoveries.

## Frozen baseline

The reactive controller is frozen as baseline **reactive-v1**. Phases
6-7 must compare against this version.

| | |
| --- | --- |
| Recovery code | commit `db95ea9`. `src/` is unchanged from there to the Phase 5 release. |
| Benchmark matrix | `experiments/benchmark_recovery.json`, declared in `763b2f4` |
| Budget | 8 attempts, 5 per stage, 3 per action type, 6 planning actions, 300 s |
| Policy parameters | repeat limits: grasp retry and reseat 2, others 1; re-entry raises 5 and 10 cm; 0.5 s terminal settle |
| Recorded result | Run 2, [recovery benchmark](RECOVERY_BENCHMARK.md) |
| Selection | `recovery.controller.controller("reactive")`, or `--controller reactive` on the command line |

`tests/test_recovery_baseline_frozen.py` pins these parameters and a
SHA-256 digest of the recovery package's source. The digest excludes
the controller registry and `__init__.py`, so new controllers can be
registered beside the baseline. A change to the baseline therefore
fails the test suite until it is re-benchmarked and recorded as a new
version. Memory controllers must reuse the same physical primitives,
safety gates, budgets and evaluation, and differ only in how they choose
recovery actions.

## Known limitations

- **Observations:** part and fixture poses are exact simulator state (no
  perception); unknown objects are learned only by contact.
- **Grasping:** a part knocked onto a side face is not regrasped
  upright. A billet grasped across its other face pair cannot be loaded
  in this cell layout. On the irregular part, a turned grasp (F02)
  fails width verification and escalates.
- **Extraction:** a persistent obstacle at the door blocks the exit
  after a successful raised entry. Extraction has no re-route and no
  resume checkpoint, so it escalates (all six F08-high benchmark
  episodes).
- **Drops:** a part that falls is recovered when it lands on a support,
  but the episode still counts as unsafe.
- **Unrecoverable by design:** debris stays under the seat (recovery
  does not clean the fixture). Persistent clamp, door and readiness
  faults escalate.
- **Gripper force** stays at the validated 20 N; slip recovery slows
  carries and regrasps instead.
- **Symptom timing:** a symptom is recorded when its reporting step
  ends, so symptom onset inside a step is not measured separately from
  detection.
- **Scope:** one injected failure per episode, one platform.
