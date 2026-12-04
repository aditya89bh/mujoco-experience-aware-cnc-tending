# Phase 9 demo videos

Four short clips of the simulated cell, in [`docs/media/`](media/). Each
one is a recorded Phase 8 episode, run again with the frozen code and
filmed while it runs. Every filmed run was checked against its stored
record (`phase8.reproduce.differences`), and all six films matched in
every compared field. No frame is staged, edited into a different outcome
or chosen because it looked good.

| Clip | Length | Episode(s) |
|---|---|---|
| [1-tending-cycle.mp4](media/1-tending-cycle.mp4) | 39 s | observation000, billet, accurate measurement, tuned control |
| [2-failure-and-recovery.mp4](media/2-failure-and-recovery.mp4) | 47 s | observation002, irregular part, large measurement error, tuned control |
| [3-worn-equipment.mp4](media/3-worn-equipment.mp4) | 41 s | equipment-wear sequence s01, cylinder, cycle 7 of 8: tuned vs hybrid memory |
| [4-memory-mistake.mp4](media/4-memory-mistake.mp4) | 40 s | parts006, tall billet: hybrid memory vs memory disabled |

Each clip has a still taken from it (`docs/media/*.jpg`), shown below;
click one to open its video. All clips play at 3x simulated time and carry a title card and a caption.
The pairs (3 and 4) show two controllers on the same part, seed and
conditions side by side.

## How the episodes were chosen

They were picked by rule from the records, before anything was rendered
(`src/cnc_tending/phase9/scenes.py`):

1. The first Phase 8 configuration (observation000) with tuned control.
2. The first tuned-control episode, in key order, that completed after an
   executed recovery action.
3. The equipment-wear cycle behind the insertion finding
   ([results](PHASE8_RESULTS.md), section F).
4. The tall-billet configuration where memory's transferred choices were
   followed by a failure that memory-disabled control did not have
   (section C).

Scenes 3 and 4 were chosen to show one result for memory and one against
it.

## What each clip shows, and what it does not

[![1. One tending cycle](media/1-tending-cycle.jpg)](media/1-tending-cycle.mp4)

**1. One tending cycle.** Pick from the input tray, open the door, seat
and clamp the part, simulated machining, unload to the output tray: 104 s
of simulated time. *It does not show* a real machine, a real cycle time or
factory throughput.

[![2. A failed grasp, then recovery](media/2-failure-and-recovery.jpg)](media/2-failure-and-recovery.mp4)

**2. A failed grasp, then recovery.** The grasp check fails (finger width
69.4 mm, expected 74.6 mm); the part is still on the tray, so recovery
grasps again at its observed pose and the cycle completes. *It does not
show* anything about memory: every controller shares this recovery.

[![3. Worn equipment](media/3-worn-equipment.jpg)](media/3-worn-equipment.mp4)

**3. Worn equipment.** With clamp force at 57 %, gripper force at 79 % and
the vise drifted 5.1 mm, tuned control's fixed staged insertion does not
seat the part; clamp recovery is exhausted and the cell stops safely.
Hybrid memory kept its default nominal insertion and completed. Memory
had no evidence about wear, so this was its default, not a recognition of
the wear. It happened in 3 of 32 equipment-wear cycles (4 units in all of
Phase 8) and is not statistically significant. *It does not show* that
memory is better in general.

[![4. Memory's risk](media/4-memory-mistake.jpg)](media/4-memory-mistake.mp4)

**4. Memory's risk.** On a taller billet it had never seen, memory reused
the smaller billet's evidence (brisk carry, staged insertion); the part
slipped 5 mm in the gripper and the cell stopped safely. With memory
disabled the same episode completed. Tuned control made the same carry
choice and stopped the same way. No part was dropped. *It does not show*
that memory is unsafe: the stop was a safe one.

## Rendering

MuJoCo offscreen rendering (EGL), 1280x720 per film, from a camera
facing the machine door from above the robot's side, so the part stays
in view on the tray, in the gripper and in the vise
(`visualization.showcase_camera`), with the
visual-only showcase dress of the machine (enclosure, glazed door,
control cabinet, bench; `environment/showcase.py`). Its geoms have no
mass and take part in no contact or collision check, and
`tests/test_showcase.py` checks that a whole episode is bit-identical
with and without it. Films are recorded at 30 fps (clip 1)
or 15 fps (clips 2-4), then edited with ffmpeg (`phase9/compose.py`).

```bash
MUJOCO_GL=egl python -m cnc_tending.phase9.scenes docs/media
```

Rendering on a CPU takes about 20 minutes per minute of simulated time.
