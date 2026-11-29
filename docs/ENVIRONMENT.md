# Initial environment audit (2026-11-29)

| Item | Observed |
| --- | --- |
| Host | macOS Darwin 25.6.0, arm64 |
| System Python | 3.14.5 at `/opt/homebrew/bin/python3` |
| Initial workspace | Empty; no Git repository |
| Initially installed | No MuJoCo, NumPy, pytest, Ruff, or MyPy in system Python |
| Project virtual environment | MuJoCo 4.0.1, NumPy 2.5.5, pytest 9.2.0, Ruff 0.17.6, MyPy 2.4.1 |

Validation in the project virtual environment:

- `pytest -q`: 2 passed.
- `ruff check .`: passed.
- `mypy src`: passed with a targeted override for the untyped MuJoCo import.
- `cnc-workcell --steps 500`: completed 1.0 simulated second; reported workpiece position `[-0.48, -0.18, 0.474943]` m.
- Built a wheel and confirmed it contains `cnc_tending/models/workcell.xml`.

These checks validate loading and stepping this small scene on one host. They do
not validate Panda integration, CNC operations, manipulation reliability, or
cross-platform determinism. Freeze dependency versions and record engine/build
metadata before research experiments.

