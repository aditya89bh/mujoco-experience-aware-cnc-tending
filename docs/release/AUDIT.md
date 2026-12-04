# Independent final engineering audit

Baseline: c77a3a8 (453 commits). Scope: targeted review of interfaces, physical
verification, recovery budgets, memory compatibility, evidence and packaging;
this is not a certification or exhaustive proof of safety.

## Confirmed corrections

| Finding | Effect | Correction | Evidence |
|---|---|---|---|
| ROS2 check-then-acquire race | Two concurrent goals could both be accepted; synchronous observer wrappers mutate process-wide runner functions | Reserve execution lock with nonblocking acquire during admission, retain through execution | 16 simultaneous requests admit exactly one, tests/test_ros2_admission.py |
| Unhandled ROS execution exceptions | A failed experiment could leave action lifecycle/time accounting to executor behavior | Abort with execution_error, release lock in finally, advance time by last published sample | Exception cleanup regression |
| Invalid pacing values accepted | Negative/nonfinite pacing silently ran unpaced | Reject before acceptance | Negative, NaN, infinite regression |
| Stale top-level documentation | Implemented memory and task features described as future work | Current overview and navigation | README and architecture review |

The ROS action status contract is preserved: SUCCEEDED means an experiment
returned a record. Manufacturing success is result.success, with a separate
terminal category. Safe stops therefore remain valid experiment executions.
No frozen research implementation, model, controller or historical result was
modified by these corrections.

## Architecture, physics and safety

Plant state is separate from controller-visible observation and ground-truth
scoring. Strategy selection offers parameters; validation and shared motion
primitives own execution. Recovery has explicit lifecycle transitions and
per-action, per-stage, planning, total-attempt and simulated-time budgets.
Dropped-part scoring overrides successful termination. Machine guards inspect
actual door/jaw positions, seating and measured grasp/clamp contact.

Reviewed entry points: machine.controller, recovery.safety, recovery.budgets,
recovery.lifecycle, recovery.stopping, strategy.validation, strategy.monitor,
bridge.observe. Existing focused regressions are reused at final validation.
No additional confirmed bypass was found in this targeted review. This does
not establish real-world safety or certify all possible execution paths.
The safety context's HELD classification uses bilateral positive contact,
while machine release requires stronger grasp verification; these are distinct
observations, not interchangeable safety assurances.

## Memory

memory.v3.retrieval compares exact action parameters and measured context;
version keys cell/options/parameters/validation filter stale experience.
MemorySelector requires independent configuration support and uses fallback
when evidence is inadequate. Negative outcomes participate in bounds and
unsafe-outcome checks. Stores enforce population partitions, exclude reserved
Phase 7 seeds and are reopened read-only. Physical similarity and same-shape
backoff remain limited: sparse/missing features and geometry shift can lead
to weak compatibility. These are documented research limitations, not changed
weights or retrospective improvements to frozen controllers.

## Reproducibility and packaging

Phase 7: 780 + 720 archived records; compressed and uncompressed checksums,
matrix hashes, schema, completeness, controller fingerprints and regenerated
analysis/tables pass. Phase 8: the original records were found in the
execution environment's ignored results/phase8 directory. All 8 record sets
match the digests recorded at execution (phase8.execution.digest: file names
and bytes), and are now archived unchanged (gzip, 19 files, 760 KB) in
docs/data/phase8_records with a manifest. From the archive alone, all six
reported analyses regenerate byte-identically
(tools/release/check_evidence.py). The historical execution manifest lists 408 evaluation
episodes, plus 258 collection episodes; do not count those as independent
configurations or add the Phase 7 reruns to original episode counts.

Two committed SQLite databases pass read-only integrity_check. All 71 imported
Panda files match their asset manifest; Apache-2.0 licensing and source commit
are retained alongside MIT project licensing. Wheel validation must include
MJCF/mesh/license files. Experiments, stores, ROS packages and videos are
repository resources, so research/ROS commands require the checkout; the wheel
alone is not a self-contained research dataset.

## Remaining limits and release blockers

- ROS2 transport integration was verified on Ubuntu with ROS 2 Jazzy: all
  bridge, action, memory-service, launch and admission tests pass (12 tests),
  locally and in the ros:jazzy-ros-base CI job.
- Cancellation is rejected; shutdown is not an interruptible recovery architecture.
- One observing run per process: bridge.observe temporarily wraps runner functions.
- Exact state observations in early phases; no camera perception or hardware proof.
- Contact/friction/wear parameters are simulated assumptions; not physical validation.
- Novel parts rarely complete; small Phase 8 samples and deferred adaptive-control
  arms prevent general claims of transfer, adaptation or equivalence.

- Research commands read experiment definitions and stores relative to the
  repository root: from an installed wheel outside the checkout,
  `cnc-workcell` runs but `cnc-tend` stops with "experiments/billet.json not
  found". Run research commands from the checkout.
- The pinned memory dependency (robot-experience-memory, SQLite store) opens
  connections with `with sqlite3.connect(...)`, which commits but does not
  close them; CPython closes them when collected. The test suite reports
  about 1,250 ResourceWarnings from this; no data effect was found. The pin
  is frozen, so the fix is deferred to that library.

Release posture: research preview (0.2.0), not production-ready automation.
