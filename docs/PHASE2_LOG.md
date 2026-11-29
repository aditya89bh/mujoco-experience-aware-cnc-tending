# Phase 2 development log

The approximate 50-commit target is a scale estimate, not a quota. This phase
used cohesive engineering commits. All hashes below preserve the three
pre-existing commits and were pushed to `main`.

| Module | Task / commit | Principal files | Checks and result | Open issue |
| --- | --- | --- | --- | --- |
| 2.1 Assets | `13eb144` Import 67 referenced Menagerie meshes, unchanged MJCF, license and SHA-256 manifest | `models/franka/`, `docs/THIRD_PARTY_ASSETS.md` | Standalone Panda compiled with MuJoCo 4.0.1; 9 generalized coordinates, 8 actuators | Visual and contact geometry not hardware calibrated |
| 2.2–2.4, 2.8 Robot/workcell | `fe368fa` Compose Panda with the workcell, reset home state, report joint properties and verify actuation/placement | `environment/`, `robot/`, `simulation.py`, `workcell.xml`, `tests/test_franka.py` | Each arm joint responded; gripper closed/reopened; sampled fixture pose within 15 mm; initial robot contacts absent | No collision-free trajectory or grasp controller |
| 2.5–2.7, 2.8 Workpieces/fixture/physics | `8e05576` Add three configurations, vise contacts and interlocks, seeded reset, solver/friction checks | `experiments/`, `fixtures/`, `tests/test_workcell_configuration.py` | 20 tests passed locally; Ruff and MyPy passed | Short stability checks only; clamp force not calibrated |
| 2.9 CI/package | `1d1a643` Update GitHub Actions runtime and wheel build gate | `.github/workflows/ci.yml` | Wheel built locally; 67 meshes and Apache license included; installed wheel ran outside source tree | Initial CI revealed Python 3.11 NumPy incompatibility |
| 2.9 Dependency correction | `41a5c41` Select tested NumPy pins by Python version | `pyproject.toml` | Python 3.11 and 3.14 CI matrix passed, including wheel build | None |
| 2.5–2.6 Property validation | `89f62e6` Check configured mass, shape, pose, friction and fixture offset reach the model | `tests/test_workcell_configuration.py` | 22 local tests passed; Ruff and MyPy passed | CI on this commit pending at time of entry |

## Validation procedure

```sh
python -m pytest -q
ruff check .
mypy src
python -m cnc_tending.simulation --config experiments/cylinder.json --steps 500
python -m pip wheel --no-deps . -w dist
```

The local physics checks use macOS arm64, Python 3.14.5 and MuJoCo 4.0.1.
CI passed on the dependency correction commit. The final documentation commit
must pass the same matrix before Phase 2 is declared complete.

Post-entry verification (Phase 3 audit): GitHub Actions passed on Python 3.11
and 3.14 for `89f62e6` and `5516ba5`. The red runs on `fe368fa`, `8e05576` and
`1d1a643` were the NumPy/Python 3.11 incompatibility fixed in `41a5c41`.
