# Final comparative results and experiment inventory

Phase 7: definitive pre-specified comparison in this simulated cell.

| Controller | Completed | Episodes | Rate |
|---|---:|---:|---:|
| fixed | 82 | 300 | 27.3% |
| memory-disabled-v3 | 179 | 300 | 59.7% |
| memory-hybrid-v3 | 185 | 300 | 61.7% |
| memory-structured-v3 | 182 | 300 | 60.7% |
| tuned-v3 | 184 | 300 | 61.3% |

The primary composite paired endpoint is 9 better / 271 same / 20 worse for
hybrid versus tuned (p=0.0614); this is distinct from completion counts.
No clearly measurable memory advantage over tuned control is established.

## Phase 8 inventory (original records archived in docs/data/phase8_records)

| Matrix | Episode records | Role | Status |
|---|---:|---|---|
| phase8_observation.json | 108 | evaluation | complete |
| phase8_population.json | 195 | collection | complete |
| phase8_degradation.json | 96 | evaluation | complete |
| phase8_population_grip.json | 63 | collection | complete |
| phase8_transfer_population.json | — | collection | deferred |
| phase8_parts.json | 45 | evaluation | complete |
| phase8_multiple.json | 72 | evaluation | complete |
| phase8_memory.json | 60 | evaluation | complete |
| phase8_transfer.json | 27 | evaluation | complete |

The six evaluation experiments total 408 episodes, not 408 independent
configurations; degradation cycles and observation variants share units.
Collection totals 258 records, including not-applicable cases. Store lineage:
Phase 6/6B recovery memories, Phase 6C strategy memory (450 experiences),
Phase 8 expanded memory (1,125 experiences) and derived variants. See
MEMORY.md, PHASE6B_DATA.md, PHASE6C_LOG.md and PHASE8_PROTOCOLS.md for independent
population configurations and seeds. Do not sum these corpora as disjoint
experiences: variants and expanded stores reuse original experience.

Original protocol, launch, freeze and results manifests remain authoritative.
Repeated reproduction episodes and development/calibration runs are excluded
from these headline totals. All Phase 8 declared comparisons were inconclusive;
no significant advantage and no equivalence claim. Deferred arms include the
online conventional controller and target-store transfer.

Declared independent units reconstructed from committed matrices, without
simulation: observation 12 unique part/seeds (three observation conditions),
parts 15, multiple failures 8 (single and combined conditions share seeds),
memory 12, degradation 4 sequences, transfer 9 declared part/seeds with 8
analysable units (one layout configuration could not build). These are not
additional episodes. See final_comparative_results.json for controller arms
and configuration-variant counts.
