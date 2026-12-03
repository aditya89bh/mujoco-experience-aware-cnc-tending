# Phase 7 development log

Phase 7 is the comparative evaluation of the frozen Phase 6C controllers
(70-item map, milestones A-H). It evaluates. It adds no capability,
recovery strategy, memory algorithm or threshold.

## Preflight (item 01, at `7633ecb`)

- **Repository:** local HEAD `7633ecb` equals `origin/main`, with 305
  commits and a clean working tree.
- **CI:** the run for `7633ecb` passed on Python 3.11 and 3.14.
- **Identity:**
  - The repository-local identity is Aditya
    <aditya89bh@gmail.com>, with `commit.gpgsign=false`.
  - Co-authored-by attribution is off in the repository's Claude
    settings (`includeCoAuthoredBy: false`).
  - The global Git identity of this environment is a different one. It
    is not used and is not changed, because the local identity
    overrides it for every commit.
- **History:** every commit since the Phase 6C start (`e3654fa..7633ecb`,
  50 commits) has author and committer Aditya and carries no
  attribution trailer.
- **Environment:** Python 3.13.18, MuJoCo 4.0.1 and NumPy 2.5.5 in the
  development environment. CI uses 3.11 and 3.14.
- **Phase 6C results present locally** (not tracked; `results/` is
  ignored): grip-compare-1/2, carry-compare-1, insertion-compare-1,
  engineering-1/2, population-1, pilot-6c, and the store
  `results/strategy/store-population-1.sqlite`.
- **Phase 7 seeds:** no result file under `results/` contains a seed in
  the reserved range 5000-5999 (checked by scanning every JSON-lines
  record).
- **Feasibility (engineering seed 0, not an evaluation seed):** the
  existing failure injector runs unchanged on the Phase 6C strategy cell.
  F05, F06, F09 and F14 episodes completed, recovered, stopped safely or
  stopped unsafely as expected, in 25-73 s of wall time each.

## Commit map

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Freeze the system under evaluation** |
| 01 | | preflight: baseline verification and Phase 7 log |
| 02 | | controller registry (`evaluation.controllers`): the five controllers by exact identifier, cell, selector, recovery and store; no aliases; fixed = the original plain cell without recovery; hybrid-v3 described as implemented (same-shape back-off at weight 0.3, not the Phase 6/6B hybrid) |
| 03 | | controller fingerprints (`evaluation.fingerprints`, `tests/test_phase7_frozen.py`): every file of the strategy and memory.v3 packages and of the shared physical packages (recovery, tending, manipulation, machine, robot, environment, fixtures, models incl. MJCF and meshes, failures); one fingerprint per controller; the three memory controllers share one (they differ only in mode) |
| 04 | | memory store frozen (`evaluation.stores`): the Phase 6C population store (strategy-store/1, 450 experiences, 6c-population only) committed as a byte-identical copy `docs/data/phase6c_store_population_1.sqlite` (file sha256 0c41a541…d7b2, content fingerprint f1e01a1e…bf9d); provenance, schema, verify() refuses any other content; not rebuilt or modified |
| 05 | | physical model consistency (`evaluation.cells`, `tests/test_phase7_physics.py`): every controller's cell is built from one compiled model per configuration (timestep, solver, robot, CNC, vise, workpiece, masses, friction, actuator limits digested equal across all five), the same designed seating orientation and machining duration; workpiece configurations frozen by digest |
| 06 | | recovery capability fairness (`tests/test_phase7_fairness.py`): the four recovery-enabled controllers get the same reactive-v2 coordinator, policy and default budget (8 attempts, 5 per stage, 3 per action, 6 planning, 300 s), and are offered the same validated grip options; fixed has no recovery by design |
| 07 | | memory-disabled behaviour (`tests/test_phase7_disabled.py`): same choice as reactive-v3 over a grid of measured contexts at every choice point, and an identical F09 episode on engineering seed 0 (success, stage, cycle time, recovery events, decisions); the Phase 6C pilot showed the same on 30 configurations |
| 08 | | baseline freeze manifest (`evaluation.manifest`, `docs/data/phase7_freeze_manifest.json`): controllers with fingerprints, primary comparison, package digests, store report and provenance, workpiece configuration digests, implementation versions, recovery budget; `check()` refuses any difference |
| **B** | | **Design the experiments** |
| 09 | | research questions, primary comparison (hybrid-v3 vs tuned-v3), primary outcome (paired outcome order, exact sign test), key secondary outcomes S1-S4 with Holm adjustment, secondary and exploratory analyses; `docs/PHASE7_PROTOCOL.md` section 1 |
| 10 | | practical thresholds fixed in advance: completion 5 pp, time 3 s per completed cycle and 3 % per completed part, recovery attempts 0.25 per episode, safety no increase; classification rules (meaningful, small, equivalent, inconclusive) and the justification rule for question 9; protocol section 2 |
| 11 | | sample-size analysis from pilot data (`evaluation.sample_size`, `docs/data/phase7_sample_size.json`): fixed 300 configurations (156 normal, 144 failure = 16 x 3 x 3), 1,500 episodes, about 6 h; the pilot-size primary effect is not detectable (power ~0.4) and is reported as such; no staged expansion; protocol section 3 |
| 12 | | evaluation seeds verified unused (`evaluation.seeds`): Group A 5000-5499, Group B 5500-5999; no overlapping partition, no store experience, no committed matrix or data file and no local result in the range (84 files); protocol section 4 |
| 13 | | Group A matrix (`experiments/phase7_group_a.json`, `evaluation.matrix`): 156 fresh configurations on seeds 5000-5499, 52 per workpiece, part (spawn jitter, yaw, mass, centre of mass, friction) and fixture (vise offset, jaw friction) varied from each seed; 780 episodes; deterministic expansion into configurations (independent units) and episodes |
| 14 | | Group B matrix (`experiments/phase7_group_b.json`): F01-F16 x low/medium/high x billet/cylinder/irregular, one configuration per cell (144) on seeds 5500-5999; F02 and F10 use the irregular part instead of the cylinder; F14 targets the raw workpiece; nominal part and fixture; one failure per episode; every plan checked compatible; 720 episodes |
| 15 | | balance and coverage (`evaluation.matrix.balance`, `docs/data/phase7_balance.json`): Group A 52 per workpiece spanning the full variation ranges; Group B 48 per severity, 9 per scenario, workpieces irregular 54 / billet 48 / cylinder 42 from the F02/F10 substitution, reported with own denominators |
| 16 | | protocol frozen: measures, analysis rules (sign test, exact McNemar, Wilson, bootstrap 10,000 seed 7, Wilcoxon, Holm), missing-data and retry rules, execution and integrity, pre-selected 30-episode reproducibility sample; SHA-256 recorded (`docs/data/phase7_protocol.sha256`) and tested; pushed before any evaluation episode |
| **C** | | **Generalise the benchmark runner** |
| 17 | | multi-controller episode runner (`evaluation.runner.run_episode`): builds any of the five controllers from the frozen registry (`fixed` on the original cell, the others on the strategy cell), attaches the configuration's failure plan or none, and records outcome, stages, recovery, decisions, memory explanations, injection and failure verdict. Reuses the Phase 6C cell builders, the failure engine and `local_outcome`; Phase 6C's `strategy_compare` runner is item-and-option shaped, so the Phase 7 runner reuses its record fields rather than its matrix. Selector calls are timed by a pass-through wrapper. Controller and simulation exceptions are recorded as results (protocol section 7) |
| 18 | | paired execution: `evaluation.cells.initial_state` digests the compiled model and the starting state (time, positions, velocities, controls, mocap, expected seating orientation); every record carries it, and a test shows all five controllers start from the same state on nominal and varied configurations while different seeds differ |
| 19 | | independent random streams (`evaluation.randomness`): every random draw in the frozen packages comes from its own locally seeded generator (spawn jitter, variation, failure streams, planner and IK seeds re-created per call), so a controller that plans more motions cannot shift another stream; the audit finds no global draw, and an episode is identical after the global generators are disturbed. No code change was needed in the controllers |
| 20 | | failure-trigger consistency (`evaluation.exposure`): every controller of a configuration gets the same plan (scenario, severity, parameters, trigger condition) from the seed's own failure streams; whether and when the trigger fires depends on the trajectory and is recorded per episode and per pair (both, neither, only one), with the activation-time spread, so differences in exposure are reported rather than removed |
| 21 | | read-only memory (`evaluation.runner.check_store`): the frozen store is verified (file SHA-256, content fingerprint, 450 entries, partitions) before and after every run; the memory controllers load it with `read_only=True` into immutable experiences; tests show the loaded experiences equal a fresh load after a hybrid episode, no record carries experiences, and a changed store stops the run. The read-only opening already existed (Phase 6C), so this item adds only the checks |
| 22 | | episode result schema (`evaluation.schema`, phase7-episode/1): configuration identifier, controller with its code fingerprint and runner version, initial physical conditions (variation, initial-state digest), decisions and memory explanations, recovery attempts and events, disturbance plan and activation, physical, manufacturing and safety outcomes, simulated and wall timing and per-decision selector time; `validate` lists missing or mistyped fields, with a shorter required set for an episode that ended in an exception |
| 23 | | resumable execution (`evaluation.runner.run`): records are appended one line per finished episode and flushed; a re-run skips finished keys and never rewrites a record; a final line cut off by an interruption is moved to `<out>.partial` rather than deleted; a file with a duplicate or undeclared episode stops the run before anything executes; each record is validated before it is written; the run ends with a completeness report (missing, duplicate, undeclared) and the store check |
| 24 | | parallel execution: a process pool of `workers`; each episode builds its own model, data, cell, selector and recovery controller in the worker, so workers share nothing mutable (the only per-process caches are the read-only store experiences and the code digests); records are written by the parent only; a dead worker or an error outside the episode is logged to `<out>.errors.jsonl` and the unfinished episodes are retried with the same configuration (at most twice). Tests: a killed worker is retried and logged; two real episodes run in parallel equal the sequential ones |
| 25 | | runner tests completed and command added: an exception inside an episode is recorded as a valid unsuccessful result; `cnc-phase7 run` runs or resumes a declared matrix (`--dry-run` lists its episodes) and `cnc-phase7 check` reports completeness. Together with items 17-24 the tests cover controller selection, paired execution, failure handling, interrupted execution, persistence, duplicate prevention and missing-episode detection, all on development seed 0 or stand-in episodes. The command is added here, not at item 67, because Milestone G needs it to run the evaluation |
| **D** | | **Measure robot performance** (written before any evaluation result was read; `evaluation.metrics`) |
| 26 | | manufacturing completion: `completed` is the cycle's own `success` (every stage passed, including the grasp, machining and placement verifications); the settled end-state check is reported beside it and any disagreement counted, not resolved; exceptions count as not completed with failed stage "exception". `summarise` aggregates any measure per controller (counts and rates, sums and means with their n, text counts) |
| 27 | | manufacturing time: simulated cycle time, split into successful-cycle time and time in unsuccessful episodes; time per completed part = all simulated time of a controller / its completions; exceptions have no simulated time and are excluded from the time sums (they are counted in completion) |
| 28 | | recovery time (simulated): detection = injected failure activation to first symptom (Group B evaluator latency); execution = summed duration of recovery actions; time until resumed = stage failure to the next stage starting, over failures the cycle resumed from. Planning takes no simulated time and its wall time cannot be separated from execution without changing the frozen controller, so it is reported as not measured rather than estimated |
| 29 | | recovery attempts: the frozen count (protocol outcome S3), broken down into successful (verified), unsuccessful (attempted or completed without its postcondition), rejected (preconditions failed), repeated (same variant at the same stage again), unnecessary (attempts after a failure the cycle never resumed from) and escalations |
| 30 | | gripping (input grasp): first-attempt grip success, grasp attempts (acquire stages plus grasp retries), successful and failed grasps, maximum slip during the carry stages (and whether it exceeded the 1 mm lift-slip level, descriptive only), and loss of grasp (a "not held" failure or a drop). The unloading regrasp is part of the shared cycle and is not a grip choice |
| 31 | | transportation: the carry option and its speed and acceleration (the fixed cycle makes no decision and carries at the original nominal speed), first-attempt carry success, duration of the first transport and alignment to the machine, maximum in-hand motion, drops |
| 32 | | fixture insertion: the insertion option (nominal for the fixed cycle), first-attempt seating (seat and clamp first time, no unwanted contact; the Phase 6C local outcome), insertion attempts (seat stages plus reseat actions), whether the last seating was verified, the verified seating position error, unwanted contacts |
| 33 | | safety: unsafe (the existing definition, tested equal to `analysis.strategy_compare.unsafe`), drops, collisions (unintended contacts) per episode and as an episode flag, interlock rejections (commands the interlocks refused), unsafe termination, an unsafe end state found by the terminal safe-state check, safe escalation (safe stop) and the terminal category |
| 34 | | memory decisions: per decision, retrieval attempted, experiences found, options with evidence from at least 3 independent configurations (the frozen threshold, read only), the decision kind (no memory, abstained, kept the fallback, changed as more reliable, changed as faster), the fallback (reactive-v3) pick, memory's pick and the executed option, and the options safety validation rejected. A changed option is a change of action parameters; memory chooses only among validated options, so validation never has to reject a memory choice |
| 35 | | computational overhead (wall clock, kept apart from simulated time): time inside the selector per decision (for memory: retrieval, ranking and rule together, not separable without instrumenting the frozen selector), its maximum, the extra over tuned-v3's rule, episode wall time, and the memory database footprint (file bytes, entries). Further resource use (memory, CPU) is not measured per episode |
