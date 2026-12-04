# Experience-memory-driven CNC tending in MuJoCo

A reproducible simulation research project: a Franka Panda loads a CNC vise,
coordinates a door and simulated machining cycle, retrieves the part and
verifies placement. It includes 16 failure scenarios, bounded reactive recovery,
versioned experience-memory selectors and a ROS2 Jazzy simulation bridge.

[![Simulated CNC tending](docs/media/1-tending-cycle.jpg)](docs/media/1-tending-cycle.mp4)

## Research finding

**Persistent memory provides no clearly measurable advantage over tuned
conventional control in the tested workcell.** Phase 7 compared five controllers
on 300 paired configurations (1,500 episodes): hybrid memory completed 185,
tuned control 184. Phase 8 contains six small exploratory, inconclusive
experiments; it does not demonstrate generalisation or adaptation.

[Research report](docs/RESEARCH_REPORT.md) · [Result tables](docs/release/RESULTS.md)
· [Phase 7 protocol](docs/PHASE7_PROTOCOL.md) · [Phase 8 findings](docs/PHASE8_FINDINGS.md)

## Install and run

From the repository checkout, with Python 3.11+ and Git:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/cnc-workcell --steps 10
.venv/bin/cnc-tend --part billet --seed 0
.venv/bin/cnc-failures --scenario F02 --severity high --seed 0 --controller reactive
```

[Installation and reproduction](docs/REPRODUCTION.md) includes memory-enabled
execution, evidence regeneration and ROS2 setup. MuJoCo, NumPy and memory package
versions are pinned in pyproject.toml. Python 3.11 and 3.14 are CI targets.
The wheel includes robot assets; experiments, stores, ROS2 packages and research
media require the repository checkout.

## Engineering overview

- Actuator-driven physical manipulation, collision-aware planning and grasp checks.
- Measured seating/clamping and door interlocks; machining is a timer.
- Observation-based detection, bounded recovery and verified terminal verdicts.
- Persistent evidence with compatibility checks, negative outcomes and abstention.
- Frozen controller fingerprints, seed partitions, archived Phase 7 records.
- ROS2 whole-cycle action, state topics and memory advice service.

[Architecture](docs/ARCHITECTURE.md) · [Physics](docs/PHYSICS.md)
· [Tending cycle](docs/CNC_TENDING.md) · [Failure injection](docs/FAILURE_INJECTION.md)
· [Recovery](docs/RECOVERY.md) · [Memory](docs/MEMORY.md) · [ROS2](docs/ROS2.md)

## Existing demonstrations

[Four clips and their episode references](docs/PHASE9_VIDEOS.md) show a normal
cycle, recovery, worn-equipment comparison and a memory mistake. They play at
3× simulated time. [Video production handoff](docs/release/VIDEO_HANDOFF.md)
provides sequence and claim guidance; no new media is required.

## Limitations and release status

Research preview release (0.2.0), not production-ready automation. No real hardware,
cutting physics or camera perception is demonstrated. Early phases use exact
simulator observations. Novel-part feasibility is limited. Phase 8 samples are
small and several declared comparisons are deferred. The original Phase 7 and
Phase 8 episode records are archived with checksums, and every reported
analysis regenerates identically from them
(`python tools/release/check_evidence.py`).

ROS2 supports simulated whole cycles, not ros2_control, MoveIt 2 or hardware
control. Cancellation is rejected. ROS action SUCCEEDED means a recorded
experiment returned; result.success determines manufacturing completion.

[Independent audit](docs/release/AUDIT.md) · [Release notes](docs/release/RELEASE_NOTES.md)
· [Progress/task ledger](docs/release/PROGRESS.md) · [Changelog](CHANGELOG.md)

## License and attribution

Project code: MIT. Imported Panda assets: Apache-2.0, with their original
license and file manifest retained. [Asset provenance](docs/THIRD_PARTY_ASSETS.md).
Use [CITATION.cff](CITATION.cff) and the exact commit when citing the software.
Historical methods, results and phase logs remain in docs/.
