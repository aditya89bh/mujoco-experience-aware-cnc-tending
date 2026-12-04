# Experience-memory-driven CNC tending: final research report

## Abstract

This repository studies persistent experience memory in a simulated Franka
Panda CNC tending cell. Shared manipulation, safety and recovery primitives
support controlled comparisons of conventional and memory-based selection.
Phase 7 evaluated five controllers over 300 paired configurations (1,500
episodes). Hybrid memory completed 185 configurations versus tuned control's
184; the declared composite comparison was 9 better, 271 same, 20 worse
(exact sign-test p=0.0614). Persistent memory provided no clearly measurable
advantage over tuned conventional control in the tested cell. Phase 8's six
reduced exploratory experiments remain inconclusive. No factory or hardware
performance is claimed.

## Research question and concepts

Can persistent experience improve reliability, recovery and adaptation under
manufacturing variation? Relevant concepts are observation-driven state
machines, bounded recovery, case-based retrieval, negative evidence,
compatibility/version checks, conservative abstention and paired evaluation.
These describe this implementation; no external literature review or invented
citations is implied.

## Physical environment

MuJoCo simulates a Panda, parallel gripper, trays, machine enclosure, sliding
door, vise and free workpiece. Actuator-driven manipulation is verified by
pose, contacts, force, stability and collision checks. Machining is a timer,
not cutting physics. See [physics](PHYSICS.md), [assets](THIRD_PARTY_ASSETS.md)
and [manufacturing cycle](CNC_TENDING.md).

## Controller architecture

The shared plant and action vocabulary isolate selection policy. Recovery
classifies observed symptoms, proposes bounded actions, validates eligibility,
executes and verifies before resuming or stopping. Memory matches compatible
experience and exact action parameters; insufficient evidence leaves the
conventional fallback unchanged. Ground-truth scoring remains separate from
controller-visible information. See [architecture](ARCHITECTURE.md),
[recovery](RECOVERY.md) and [memory](MEMORY.md).

## Methods

Phase 7 uses 156 normal-variation configurations and 144 injected-failure
configurations, each run by five frozen controllers. Reserved seeds and
population stores are separated. Its original archives and manifests are
committed; analysis regeneration is automated. See [protocol](PHASE7_PROTOCOL.md).
Phase 8 varies observations, parts, store composition, compound failures,
equipment degradation and workcell layout. It evaluates 408 episodes in
reduced designs, with 8–15 units in most comparisons and four degradation
sequences. Collection episodes and repeated cycles are not independent units.
Several declared arms, including online conventional adaptation and target
store transfer, were deferred. See [protocols](PHASE8_PROTOCOLS.md).

## Results

[Final tables](release/RESULTS.md) distinguish controller completions from
the composite paired endpoint. Recovery is a substantial improvement over
fixed execution. Memory improves against its disabled fallback but tuned
conventional selection captures its useful insertion strategy in this cell.
Phase 8 found no significant declared comparison; low sample size prevents
claims of equivalence. Memory can abstain beneficially under wear and can
transfer misleading shape-class evidence to unfamiliar parts. These are
exploratory mechanisms, not demonstrated adaptation.

## Integrity and limitations

The final audit regenerates the Phase 7 analysis and tables, and all six Phase 8
analyses, from the original episode records archived in the repository: each
Phase 8 record set matches the digest recorded when it was executed, and each
regenerated analysis is byte-identical to the committed one. It also checks
frozen sources and stores. The [audit](release/AUDIT.md) lists the engineering
corrections, all outside frozen experiment code.

Physics is simulated, initial observation is exact-state, new-part feasibility
is limited, the memory compatibility metric is narrow, and experimental
conditions are chosen rather than measured in a factory. ROS2 is an integration
bridge for simulation, not hardware deployment or safety certification.

## Conclusions and future research

Persistent memory has no clearly measurable advantage over tuned conventional
control in this tested workcell. General benefits or failures of robot memory
cannot be inferred. Larger
pre-registered comparisons, stronger geometry compatibility, adaptive
conventional baselines and measured hardware validation as separate future
projects. Preserve these frozen comparisons when developing successors.
