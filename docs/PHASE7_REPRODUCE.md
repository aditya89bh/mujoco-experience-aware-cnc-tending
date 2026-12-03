# Phase 7: reproducing the evaluation

Every command below uses the `cnc-phase7` command installed with the
package (`pip install -e .[dev]`), or `python -m cnc_tending.evaluation.cli`.
Run them from the repository root. The memory store
(`docs/data/phase6c_store_population_1.sqlite`) is committed and opened
read-only.

## The exact code that produced the results

The evaluation ran commit `a31c90c` from a frozen copy, as recorded in
`docs/data/phase7_launch_manifest.json`. To reproduce it exactly:

```bash
git worktree add ../phase7-frozen a31c90c
```

```bash
cd ../phase7-frozen && pip install -e .
```

Later commits change only analysis, reports and documentation. The
controller packages are fingerprinted (`tests/test_phase7_frozen.py`), and
`cnc_tending.evaluation.launch.check()` re-derives the launch manifest.

## Running either experiment group

Group A, normal variation (156 configurations x 5 controllers):

```bash
cnc-phase7 run experiments/phase7_group_a.json --out results/phase7/group_a.jsonl --workers 4
```

Group B, injected failures (144 configurations x 5 controllers):

```bash
cnc-phase7 run experiments/phase7_group_b.json --out results/phase7/group_b.jsonl --workers 4
```

List the declared episodes without running them:

```bash
cnc-phase7 run experiments/phase7_group_a.json --out /dev/null --dry-run
```

At 4 workers, a group takes about 2.5 hours.

## Resuming

Run the same command again. Finished episodes are skipped and never
rewritten. A final line cut off by an interruption is moved to
`<out>.partial`, and infrastructure errors are logged to
`<out>.errors.jsonl`. Check completeness:

```bash
cnc-phase7 check experiments/phase7_group_a.json results/phase7/group_a.jsonl
```

## Selecting controllers

The five controllers are declared in each matrix (`"controllers"`) and
defined in `cnc_tending.evaluation.controllers`. To run a subset, copy a
matrix, keep the same `run`, `seed` and `seed_range` so the configurations
are identical, and shorten its `"controllers"` list. Do not edit the
committed evaluation matrices.

## Reproducing individual configurations

One episode, from Python:

```python
from pathlib import Path
from cnc_tending.evaluation.matrix import load
from cnc_tending.evaluation.runner import run_episode

_, configs, episodes = load(Path("experiments/phase7_group_b.json"))
episode = next(e for e in episodes
               if e.configuration.id.startswith("B006|") and e.controller == "tuned-v3")
record = run_episode(episode)
```

The pre-selected reproducibility sample (protocol section 8: the first
configuration of each workpiece in Group A and of each severity in Group
B, all five controllers) is re-run into its own file and compared:

```bash
cnc-phase7 reproduce experiments/phase7_group_a.json results/phase7/group_a.jsonl --out results/phase7/reproduce_a.jsonl
```

## Regenerating the analysis and reports

```bash
cnc-phase7 analyse results/phase7/group_a.jsonl results/phase7/group_b.jsonl --out docs/data/phase7_analysis.json
```

```bash
cnc-phase7 tables results/phase7/group_a.jsonl results/phase7/group_b.jsonl --analysis docs/data/phase7_analysis.json --out docs/PHASE7_TABLES.md
```

The committed raw records are compressed in `docs/data/phase7_records/`.
Decompress them to `results/phase7/` first, and check their SHA-256 against
`docs/data/phase7_results_manifest.json`.
