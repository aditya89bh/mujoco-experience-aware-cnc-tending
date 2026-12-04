# Phase 9 readiness: an evidence-based video narrative

Phase 9 is planned to present this work as video. This document prepares
it; it renders nothing and builds no visual model. It fixes **what the
videos may claim**, **which recorded episodes show it**, and **what they
must not imply**, so that the presentation stays as honest as the
results ([PHASE7_RESULTS.md](PHASE7_RESULTS.md),
[PHASE8_FINDINGS.md](PHASE8_FINDINGS.md)).

## 1. What is ready

- **Every scene below is a recorded, deterministic episode.** Each is
  named by its record key in `results/phase8/*.jsonl` (or the committed
  Phase 7 records). Re-running the key's configuration and controller
  with the frozen code reproduces it: `cnc-phase8 reproduce` re-ran a
  fixed sample of recorded episodes and compared every outcome field
  ([PHASE8_REPRODUCE.md](PHASE8_REPRODUCE.md)). A video built from the
  same seed shows the same physics, not a staged version of it.
- **Paired episodes exist for every contrast.** Every controller ran the
  same configuration from the same initial state, with the same injected
  failure and the same wear, so a side-by-side shows a real counterfactual.
- **The telemetry exists for overlays:** per-stage timing, decisions
  with the options offered and memory's stated reason, retrieved
  evidence (support, configurations, bounds), recovery actions, slip,
  seating error, contacts and terminal verdicts. Anything not in a record
  (for example forces at a rate higher than recorded) must not be shown
  as data.

## 2. The narrative

The story is that memory works as designed and is safe, but in this cell
it did not beat a well-tuned conventional controller, and when
conditions changed, its reliance on evidence both avoided and caused
failures. Each scene states its claim, its evidence and its limit.

| # | Scene | Claim it supports | Recorded evidence | Must not imply |
|---|---|---|---|---|
| 1 | One normal cycle, billet: pick, carry, door, seat, clamp, machine, unload | The cell and its measured steps | `observation-1\|observation000\|billet\|8029\|normal\|obs=accurate\|wear=new\|cell=standard\|tuned-v3` (104.1 s, completed) | A real machine or real cycle time |
| 2 | A failure, then recovery (Phase 7) | Recovery is the large, reliable benefit (+32 to +34 points of completion) | Phase 7 Group B records, `docs/data/phase7_records/` | That memory produced that benefit |
| 3 | Memory deciding: options offered, evidence, reason, the choice | How memory decides; it abstains without enough evidence | any hybrid record's `memory` field, e.g. scene 6's episodes | That the reasons are learned "understanding" |
| 4 | Memory vs tuned control, Phase 7 table | No meaningful benefit or loss over 300 configurations; no extra unsafe outcome | `PHASE7_RESULTS.md` §3 | Equivalence beyond what the intervals show |
| 5 | Equipment wear, side by side: tuned inserts in stages and the clamp refuses the part; memory, keeping its default, inserts nominally and completes | A fixed rule can become a liability when equipment drifts | `degradation-1\|…\|equipment-wear\|s01\|cylinder\|c06\|…\|tuned-v3` vs `…\|memory-hybrid-v3` (seed 8640) | That memory recognised the wear: it kept its fallback for lack of evidence; 4 units, not significant |
| 6 | Second cell, side by side, same contrast on a cylinder | The same insertion effect in a moved layout | `transfer-1\|transfer001\|cylinder\|8838\|…\|cell=cell-b\|tuned-v3` vs `…\|memory-hybrid-v3` | Positive transfer (source vs no store was 0/8/0) |
| 7 | Memory's risk: a tall new billet, memory reuses the small billet's brisk carry and staged insertion; the carry fails | Negative transfer by shape class | `parts-1\|parts006\|p8-billet-tall\|8285\|…\|memory-hybrid-v3` (5 mm slip) | That memory is unsafe: the stop was safe and no part dropped |
| 8 | A slippery cylinder: memory's brisk carry, later a drop during clamp recovery; the larger store's controller stops safely on the same part | The one drop that followed a memory choice; failure experience in the store changed it | `memory-1\|memory010\|cylinder\|8394\|F07-medium-default\|…\|memory-hybrid-v3` (unsafe) vs `…\|memory-hybrid-p8-x100` (safe stop) | A general safety difference between stores: one case |
| 9 | Two failures at once: an obstruction, then a pull on the carried part; the part falls and the cell stops, as it does for every controller | The safety rules hold under compound failures; drops are physical, never counted as success | `multiple-1\|multiple005\|billet\|8472\|F08-medium-default+F06-medium-default\|…\|memory-hybrid-v3` | That any controller prevents such a drop |
| 10 | Closing: the Phase 8 statistics table | Nothing was significant; the design was small; negative results stand | `PHASE8_FINDINGS.md` §1 | "Memory doesn't work" or "memory works": both overstate |

Keys shortened with `…` are written out in full in the records; the
omitted parts are `normal|obs=accurate|wear=new` (or the wear values) and
the cell, exactly as in the full keys of the same row.

## 3. Rules for the videos

- Show a physical outcome only from a recorded episode; never edit a
  trajectory, hide a contact or cut a drop.
- Label simulated time as simulated; do not convert to factory
  downtime or cost.
- Every comparison scene shows both arms of the pair, with the count of
  units it comes from and its p-value when it is cited as a result.
- Label exploratory results (all of Phase 8) as exploratory.
- Do not show deferred experiments (`PHASE8_FINDINGS.md` §1) as done.

## 4. Open before Phase 9

- A renderer replaying recorded episodes (camera, overlays from the
  record). Not built: out of scope for Phase 8.
- Scene 2 needs a specific Phase 7 Group B episode chosen from the
  committed records, by the same rule (a paired recovery vs no-recovery
  configuration, chosen before viewing the render).
