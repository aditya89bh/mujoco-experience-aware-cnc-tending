# v0.2.0: research preview release

This release packages the completed simulation research and its final
engineering audit. It is research software, not production-ready robotic
automation, and nothing in it has been tested on hardware.

## Contents

- MuJoCo/Panda CNC tending cell, 16 failure scenarios, bounded recovery,
  versioned experience-memory selection and comparative evaluation.
- ROS 2 Jazzy bridge: whole simulated cycles as an action, simulated-time
  state topics, RViz markers and a strategy-advice service.
- Original Phase 7 and Phase 8 episode records archived with checksums; every
  reported analysis regenerates identically from the archives.
- Four demo clips with stills, each checked against its recorded episode.
- Research report, reproduction guide, result tables, audit and video
  production handoff.

## Research conclusion

Persistent experience memory gave no clearly measurable advantage over tuned
conventional control in this simulated workcell (Phase 7: 300 paired
configurations). Phase 8 is exploratory and inconclusive: small samples, and
some declared comparisons deferred.

## Corrections since the experiments

- ROS 2 goal admission is atomic (one cycle at a time is now enforced, not
  only documented); invalid pacing values are refused; execution errors abort
  the goal and release the cell. These are bridge changes only.

The experimental models, controllers, stores and records are frozen and
unchanged.

## Validation (final audit)

| Check | Result |
|---|---|
| Full test suite (Python 3.13, 4 workers) | 1170 passed |
| Line coverage of `cnc_tending` | 91 % |
| Ruff, MyPy (227 source files) | pass |
| ROS 2 Jazzy bridge and admission tests | 12 passed |
| Wheel build and clean install | 71 Panda asset files and licences included; all 11 commands start |
| Phase 7 archives, Phase 8 archive, assets, SQLite stores | all checksums and integrity checks pass |
| Phase 8 analyses regenerated from archive | 6 of 6 identical |

## Known limits

See [the audit](AUDIT.md). In short: simulated physics only; exact-state
observation in early phases; novel parts rarely complete; small Phase 8
samples; cancellation of a running ROS cycle is refused; research commands
read `experiments/` and stores from the repository checkout, so the wheel
alone runs the workcell but not a tending cycle.
