"""Phase 9 highlight set: four demo clips, each a recorded Phase 8 episode.

Every scene names the record keys it films, what it shows and what it must
not be taken to show (``docs/PHASE9_READINESS.md``). The episodes were
chosen by rule from the records, not by watching renders:

1. the first Phase 8 configuration (observation000, billet, accurate
   measurement) with tuned control;
2. the first tuned-control episode, in key order, that completed after an
   executed recovery action;
3. the equipment-wear degradation cycle behind the insertion finding
   (``PHASE8_RESULTS.md`` §F);
4. the tall-billet configuration where memory's transferred choices were
   followed by a failure that memory-disabled control did not have (§C).

``make`` films each episode (``replay.film``: re-executed with the frozen
code, checked against its record) and edits the clip (``compose``).

    MUJOCO_GL=egl python -m cnc_tending.phase9.scenes OUT_DIR [FILM_DIR]
"""

from __future__ import annotations

import glob
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from cnc_tending.phase9 import compose, replay

DEG = ("degradation-1|degradation-1|equipment-wear|s01|cylinder|c06|normal"
       "|obs=accurate|wear=clamp_force=0.571429,fixture_drift_m=0.005143,"
       "gripper_force=0.785714|cell=standard|")
TALL = ("parts-1|parts006|p8-billet-tall|8285|normal|obs=accurate|wear=new"
        "|cell=standard|")


@dataclass(frozen=True)
class Scene:
    name: str
    keys: tuple[str, ...]            # one film, or a pair shown side by side
    title: tuple[str, ...]
    caption: tuple[str, ...]
    speed: float
    labels: tuple[str, ...] = ()
    fps: int = 15
    not_shown: str = ""              # what the clip must not be taken to show
    results: str = ""                # where the episode's numbers are reported
    extra: dict[str, Any] = field(default_factory=dict)


SCENES = (
    Scene("1-tending-cycle",
          ("observation-1|observation000|billet|8029|normal|obs=accurate"
           "|wear=new|cell=standard|tuned-v3",),
          ("1. One tending cycle",
           "Simulated Franka Panda tending a CNC machine (MuJoCo)",
           "Billet, tuned conventional control: completed in 104 s"),
          ("Pick from the input tray, open the door, seat and clamp the part,",
           "machine it, unload to the output tray. Every frame is the recorded "
           "episode re-run."),
          speed=3, fps=30,
          not_shown="a real machine, a real cycle time or factory throughput",
          results="docs/PHASE8_RESULTS.md section B"),
    Scene("2-failure-and-recovery",
          ("observation-1|observation002|irregular|8006|normal|obs=large"
           "|wear=new|cell=standard|tuned-v3",),
          ("2. A failed grasp, then recovery",
           "Irregular part, large measurement errors, tuned conventional control",
           "The grasp check fails; recovery grasps again; the cycle completes"),
          ("First grasp: finger width 69.4 mm, expected 74.6 mm, so the check "
           "fails.",
           "Recovery: the part is still on the tray, so grasp it again, turned "
           "to its observed pose."),
          speed=3,
          not_shown="that memory produced this recovery: every controller "
                    "shares the same recovery",
          results="docs/PHASE8_RESULTS.md section B; Phase 7 recovery results"),
    Scene("3-worn-equipment",
          (DEG + "tuned-v3", DEG + "memory-hybrid-v3"),
          ("3. Worn equipment: a fixed rule fails, memory's default does not",
           "Cylinder, cycle 7 of 8: clamp force 57 %, gripper force 79 %, "
           "vise drifted 5.1 mm",
           "Same part, same wear, same seed for both controllers"),
          ("Tuned control always inserts in stages: the part is not seated, "
           "clamp recovery is exhausted, safe stop.",
           "Memory kept its default nominal insertion (no evidence about wear) "
           "and completed.",
           "3 such cycles in 32 under equipment wear; 4 units in all of Phase 8; "
           "not significant."),
          speed=3, labels=("Tuned conventional control: stopped",
                           "Hybrid memory: completed"),
          not_shown="that memory recognised the wear, or that memory is "
                    "better in general",
          results="docs/PHASE8_RESULTS.md section F"),
    Scene("4-memory-mistake",
          (TALL + "memory-hybrid-v3", TALL + "memory-disabled-v3"),
          ("4. Memory's risk: experience applied to the wrong part",
           "A new, taller billet that memory has never seen",
           "Memory reuses what worked on the familiar billet"),
          ("Memory changed the carry to brisk and insertion to staged, from the "
           "smaller billet's evidence:",
           "the tall part slipped 5 mm while carrying and the cell stopped "
           "safely. Without memory it completed.",
           "Tuned control made the same carry choice and stopped the same way. "
           "No part was dropped."),
          speed=3, labels=("Hybrid memory: stopped (slip)",
                           "Memory disabled: completed"),
          not_shown="that memory is unsafe: the stop was a safe one",
          results="docs/PHASE8_RESULTS.md section C"),
)

RESULTS = {"observation": "results/phase8/observation.jsonl",
           "parts": "results/phase8/parts.jsonl",
           "degradation": "results/phase8/degradation/*.jsonl"}


def stored(key: str) -> dict[str, Any]:
    run = key.split("|", 1)[0].rsplit("-", 1)[0]
    for path in glob.glob(RESULTS[run]):
        for line in Path(path).read_text().splitlines():
            record = json.loads(line)
            if record["key"] == key:
                return dict(record)
    raise KeyError(key)


def make(scene: Scene, out: Path, films: Path) -> dict[str, Any]:
    films.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    checks = []
    paths = []
    for i, key in enumerate(scene.keys):
        path = films / f"{scene.name}-{i}.mp4"
        if not path.exists():
            checks.append(replay.film(key, stored(key), path, fps=scene.fps))
        paths.append(path)
    card, body = films / f"{scene.name}-title.mp4", films / f"{scene.name}-body.mp4"
    if len(paths) == 1:
        compose.title(list(scene.title), card, 1280, 720)
        compose.single(paths[0], scene.speed, list(scene.caption), body)
    else:
        compose.pair(paths[0], paths[1], (scene.labels[0], scene.labels[1]),
                     scene.speed, list(scene.caption), body)
        compose.title(list(scene.title), card, 1920,
                      540 + 34 * len(scene.caption) + 60)
    compose.join([card, body], out / f"{scene.name}.mp4")
    return {"scene": scene.name, "keys": list(scene.keys), "films": checks}


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    out = Path(args[0])
    films = Path(args[1]) if len(args) > 1 else out / "films"
    for scene in SCENES:
        print(json.dumps(make(scene, out, films)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
