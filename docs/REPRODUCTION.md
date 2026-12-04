# Installation and reproduction

Run research commands from the repository root. Git is needed to install the
memory dependency pinned to c476d5bf73e72facebfd7a65d4646007afb75880.
Python 3.11 and 3.14 are CI targets; Python 3.12 is required by ROS2 Jazzy.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/cnc-workcell --steps 10
.venv/bin/cnc-tend --part billet --seed 0
.venv/bin/cnc-failures --scenario F02 --severity high --seed 0 --controller reactive
.venv/bin/python -c 'from cnc_tending.bridge.goals import episode_for; from cnc_tending.bridge.observe import run; print(run(episode_for(part="billet", seed=0, controller="memory-hybrid-v3")))' 
```

The memory-enabled example calls the v3 bridge core directly; legacy
cnc-failures controller names are a different interface. The committed
Phase 6C store is used by the v3 registry; legacy memory controllers use their
own versioned store. Do not mix incompatible stores or seed partitions.
The final audit validates installed CLI help and the lightweight workcell
smoke; full example episodes above are documented entry points, not newly
executed research runs.

## Regenerate evidence without simulation

```sh
.venv/bin/python tools/release/check_evidence.py > /tmp/evidence.json
.venv/bin/python -m pytest -q tests/test_phase7_results.py tests/test_phase7_analysis_result.py tests/test_phase7_frozen.py tests/test_phase8_freeze.py
```

The Phase 7 analysis test decompresses the committed records and checks the
regenerated analysis and Markdown tables. For explicit commands and exact
historical checkout see [Phase 7 reproduction](PHASE7_REPRODUCE.md).
[Phase 8 reproduction](PHASE8_REPRODUCE.md) documents analysis commands,
but original results/phase8 records are absent from this checkout. Recover
original files and compare digests before regenerating; the final audit does
not rerun the experiments.

## ROS2 Jazzy on Ubuntu 24.04

Follow prerequisites in [ROS2](ROS2.md), then:

```sh
bash ros2/setup_env.sh
source ros2/activate.sh
ros2 launch cnc_tending_ros cell.launch.py repo:=$PWD
```

The bridge runs whole simulated cycles, publishes state and offers strategy
advice. It has no MoveIt 2, ros2_control, hardware interface or URDF workflow.
Action SUCCEEDED means experiment execution returned; inspect result.success
for manufacturing completion. Cancellation is rejected.

## Validation

```sh
.venv/bin/python -m pip install pytest-cov
.venv/bin/python -m pytest --cov=cnc_tending --cov-report=term --cov-report=json:/tmp/coverage.json
.venv/bin/ruff check .
.venv/bin/mypy src
.venv/bin/python -m pip wheel --no-deps . -w dist
```

Rendering is optional; existing demo clips are already committed. No rendering
or benchmark rerun is needed to check the release evidence.
