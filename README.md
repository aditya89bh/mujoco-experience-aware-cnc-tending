# Experience-aware CNC tending in MuJoCo

Research foundation for Franka Panda CNC tending with persistent experience memory.
The current executable is a **workcell physics prototype**, not a tending robot or
evidence of memory-driven improvement. It contains a table, input and output trays,
a CNC enclosure, sliding door, vise with sliding jaw, and one free workpiece.

## Research goal

**Question:** Can persistent experience memory improve reliability, recovery,
and adaptation in robotic CNC machine tending under variable manufacturing
conditions? The planned comparison holds motion primitives and safety checks
constant across fixed, reactive, structured-memory, and hybrid-memory
controllers. No experimental conclusion is available yet.

The long-term workflow is to identify and grasp stock, transport and seat it in
the fixture, clamp and verify it, simulate a machining cycle, unload the part,
and record the outcome. Cutting physics is outside the initial scope.

## Run

Use Python 3.11 or later. MuJoCo 3.8 or later supports Python 3.14.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/cnc-workcell --steps 500
.venv/bin/python -m pytest
.venv/bin/ruff check .
.venv/bin/mypy src
```

The CLI prints JSON with simulation time, model counts, and workpiece position.
The command runs headlessly and does not claim to execute manufacturing stages.

## Design

Read [technical architecture](docs/ARCHITECTURE.md) and
[implementation plan](docs/PLAN.md). The initial
[environment audit](docs/ENVIRONMENT.md) records the validated host and checks.
The architecture separates MuJoCo plant state, robot-visible observations, task
control, safety validation, experience translation, and ground-truth evaluation.
The scene lives in `src/cnc_tending/models/workcell.xml`; it uses only original
primitive geometry.
The proposed Franka source, licensing, and vendoring procedure are recorded in
[third-party assets](docs/THIRD_PARTY_ASSETS.md).

The repository intentionally does not copy the external experience-memory
package. An adapter and its integration tests are planned for Phase 6.

## Roadmap

1. Foundation and headless workcell prototype (current).
2. Pinned Franka Panda model, configurable workcell, and nominal tending cycle.
3. Failure scenarios, physical recovery primitives, and safety gates.
4. Memory adapter and four-controller comparison.
5. Reproducible evaluation, generalization studies, and research release.

See the [phase plan](docs/PLAN.md) for dependencies and acceptance gates.

## Status

Phase 1 foundation and a minimal Phase 2 workcell scene. No Panda model,
manipulation controller, CNC cycle, failure injection, recovery, or benchmark
is implemented yet.

## License

Repository-authored code and primitive scene: [MIT](LICENSE). The proposed
Menagerie Panda asset is Apache-2.0 and has not been copied into this repository;
its future import requires upstream attribution and license preservation.

