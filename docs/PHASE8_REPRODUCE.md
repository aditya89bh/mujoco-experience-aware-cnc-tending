# Reproducing Phase 8

Every Phase 8 result comes from a declared matrix
(`experiments/phase8_*.json`, digests in `docs/data/phase8_protocols.json`),
the frozen execution code (`docs/data/phase8_freeze_manifest.json`) and
fixed seeds. Episodes are deterministic for a given seed. Results go to
`results/phase8/` (not committed). Every run resumes after its last
finished episode, so an interrupted run is continued by running the same
command again.

Cost: about 42-55 s of simulation per episode; four workers on four
cores run about 270-340 episodes an hour.

## 0. Check the baseline and the freeze

```bash
python -m pytest -q tests/test_phase8_baseline.py tests/test_phase8_freeze.py
```

## 1. Collections and stores

```bash
cnc-phase8 collect experiments/phase8_population.json results/phase8/population.jsonl
```

```bash
cnc-phase8 collect experiments/phase8_population_grip.json results/phase8/population_grip.jsonl
```

The cell-b collection (`experiments/phase8_transfer_population.json`)
and its target store were deferred by the declared reduction and have
not been run.

The expanded store and its variants are built from these records by
`phase8.stores` (`build_expanded`, `manifest`). A store is written once
and never overwritten; the committed digests in the freeze manifest
identify the stores the final runs read.

## 2. Final experiments, in priority order

```bash
cnc-phase8 run experiments/phase8_observation.json results/phase8/observation.jsonl
```

```bash
cnc-phase8 run experiments/phase8_parts.json results/phase8/parts.jsonl
```

```bash
cnc-phase8 run experiments/phase8_memory.json results/phase8/memory.jsonl
```

```bash
cnc-phase8 run experiments/phase8_multiple.json results/phase8/multiple.jsonl
```

```bash
cnc-phase8 sequences experiments/phase8_degradation.json results/phase8/degradation
```

```bash
cnc-phase8 run experiments/phase8_transfer.json results/phase8/transfer.jsonl
```

## 3. The declared analyses

```bash
cnc-phase8 analyse observation results/phase8/observation.jsonl docs/data/phase8_results_observation.json
```

The same command with `parts`, `memory`, `multiple`, `degradation` (the
results directory) and `transfer` produces the other result files.

## 4. Completeness and reproduction checks

```bash
cnc-phase8 execution docs/data/phase8_execution.json
```

checks that every declared episode has exactly one record (item 40).

```bash
cnc-phase8 reproduce experiments/phase8_multiple.json results/phase8/multiple.jsonl /tmp/repro_multiple.jsonl --sample 4
```

re-runs a fixed, seeded sample of a matrix's recorded episodes with the
frozen code and compares outcome, terminal verdict, failed stage, drop,
cycle time, recovery actions and every decision (item 44). A
degradation job is reproduced by running `cnc-phase8 sequences` into an
empty directory.

**Result of the check (item 44):** 32 of 32 re-executed episodes were
identical to their records in every compared field: 4 sampled from each
of observation, multiple failures, memory and transfer, and both
complete degradation jobs behind the insertion finding (equipment wear,
cylinder; tuned and hybrid, 8 cycles each, the updating history
included). Details: `docs/data/phase8_reproduction.json`.

## Preliminary and development runs

`experiments/phase8_observation_dev.json`, `phase8_parts_dev.json`,
`phase8_multiple_dev.json` and `phase8_degradation_calibration.json` are
the development and calibration runs; they use development or calibration
seeds and are never pooled with the final runs.
