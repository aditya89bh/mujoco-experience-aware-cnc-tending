# Phase 8 development log

Phase 8 tests whether experience memory becomes useful when operating
conditions change: imperfect measurements, unfamiliar workpieces, more and
more diverse experience, multiple failures, gradual degradation and a
second workcell. The plan is the 45-item map; each row names its commit.

All Phase 8 code is in `src/cnc_tending/phase8`. No frozen Phase 7 package
is edited, so the Phase 7 controllers stay byte-identical baselines.

| Item | Commit | Summary |
| --- | --- | --- |
| 01 | `e555e75` | Phase 7 baseline verified: HEAD `944387a` (377 commits) is an ancestor of HEAD; CI passed on 3.11 and 3.14 for `944387a`; every package digest and controller fingerprint equals the freeze manifest; the 450-experience store is byte-identical; both compressed record files and the four related data files match their SHA-256; the three workpiece configurations are unchanged; no seed partition overlaps the Phase 7 evaluation range (`docs/data/phase8_baseline.json`, `phase8.baseline`). |
| 02 | `506b2a1` | Comparison controllers (`phase8.controllers`): `tuned-v3`, `memory-structured-v3`, `memory-hybrid-v3`, `memory-disabled-v3`, all frozen Phase 7 controllers; `fixed` only as a no-recovery reference. Primary: hybrid vs tuned. Variants must take new names and name the Phase 7 controller they run. |
| 03 | `2df7a55` | Seed partitions (`phase8.partitions`): development 7000-7199, population 7200-7499, second-cell population 7500-7599, calibration 7600-7699, evaluation 8000-8999 in one block per experiment family. Disjoint from every earlier partition and from the Phase 7 evaluation range; only population partitions may enter a store. |
| 04 | `26aec9e` | Shared evaluation rules (`phase8.rules`): success, dropped-workpiece and unsafe-stop rules, the reactive-v2 recovery budget (8/5/3/6 actions, 300 s), 2 recoveries per stage, held-motion limits, interlocks. All enforced by frozen Phase 7 packages, checked by digest. Conventional and memory controllers share the cell, options, validation, recovery and observation channel. |
| 05 | `41f780e` | Computational budget (`phase8.budget`, `docs/PHASE8_PLAN.md`): 2,448 episodes (about 7.1 h), cap 3,000; final sizes set from Phase 7 rates and cost before any Phase 8 result; with 40-50 paired configurations only large effects are detectable, so results are labelled preliminary where they are. |
| 06 | `29cea3c` | Observation disturbance interface (`phase8.observation`): `ObservedCell` routes `context()` and `part_view()` through an `Observer`; errors are added to copies, never to the simulator; draws are seeded by episode seed and choice point only, so every controller and every error level gets the same draw; decision records keep observed and true contexts. Motion layer, recovery and safety checks keep exact simulator measurements (stated limitation). |
| 07 | `44997cc` | Position errors: workpiece x/y (context and part view together), fixture centre and jaw face, end-effector position (the in-hand offsets) and measured extents, each with its own standard deviation. CAD dimensions stay exact. Simulated errors at chosen levels, not calibrated against real sensors. |
| 08 | `2456955` | Orientation errors: the measured part orientation is the true one turned by a small random rotation (always a valid rotation matrix); yaw, tilt from level and the symmetry-reduced turn used for grip options are recomputed from it; the in-hand tilt gets its own error. |
| 09 | `56865b7` | Force and contact errors: finger contact force (gain bias plus random fraction) and the lift slip estimate (additive), non-negative. No controller reads a clamping force or contact flag at a choice point in this cell; those measurements belong to stage verification and safety, which stay exact and independent. |
| 10 | (this commit) | Delayed observations: with `delay_s`, a read-only step hook samples the streamed measurements every 10 steps (20 ms) and controllers see the pose, extents, in-hand offsets and finger force as they were `delay_s` earlier. Summaries computed once (lift slip, closures), the part model and the fixture survey are not delayed. |
