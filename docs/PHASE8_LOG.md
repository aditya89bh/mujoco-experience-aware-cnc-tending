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
| 02 | (this commit) | Comparison controllers (`phase8.controllers`): `tuned-v3`, `memory-structured-v3`, `memory-hybrid-v3`, `memory-disabled-v3`, all frozen Phase 7 controllers; `fixed` only as a no-recovery reference. Primary: hybrid vs tuned. Variants must take new names and name the Phase 7 controller they run. |
