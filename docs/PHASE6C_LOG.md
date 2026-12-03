# Phase 6C development log

Phase 6C tests memory where the robot has genuine choices of *how* to
grip, carry and insert a part (40-item commit map, milestones A-H).

## Preflight (at `e3654fa`)

- **Repository:** local HEAD equals the remote, with 255 commits and a
  clean tree.
- **Identity:** the repository-local identity is Aditya, with signing
  off. Global settings are untouched.
- **CI:** the last three pushes passed.

## Commit map

| # | Commit | Change |
| --- | --- | --- |
| **A** | | **Support different ways of performing an action** |
| 01 | | action-parameter inventory and preliminary speed probe |
| 02 | | action parameters: grip, carry and insertion records with declared limits |
| 03 | | option generation: validated nominal plus one-parameter variations, geometry-pruned |
| 04 | | option validation (limits, reachability, collision, opening, interlocks); StrategyCell applies chosen parameters; nominal selector reproduces the fixed cycle exactly |
| 05 | | strategy experience: context, exact parameters, implementation versions, measured execution, local and episode outcomes; 6C seed partitions |
| **B** | | **Different gripping strategies** |
| 06 | | grip positions from the part's contact geometry (flat faces, L-shaped step, cylinder tangent lines); executed offsets measured |
| 07 | | grip orientations: wrist tilt 20-40 degrees and mirrored closing; 90-degree-turned grasp rejected (jaw gap, pad lean, opening) |
| 08 | | reproducible physical variations: mass, centre of mass, friction, starting yaw (hidden from controllers) |
| 09 | | grip comparison runner and matrix declared before execution |
| **C** | | **Different transportation speeds** |
| 11 | | carrying speed levels tied to validated limits (careful, validated, brisk, fast) |
| 12 | | acceleration variants at the brisk and fast speeds (symmetric minimum-jerk: deceleration equals acceleration) |
| 13 | | carrying stability measurements: in-hand translation and rotation, finger-force range and drop, contact loss, tracking error |
| 14 | | transport comparison matrix declared before execution (6 carry options x 12 configurations, seeds disjoint from the grip matrix) |
| 04b | | validation/2: a grip is valid only if a loading route exists for the part held that way, for the closing direction the approach will use (found by the item 09 run) |
