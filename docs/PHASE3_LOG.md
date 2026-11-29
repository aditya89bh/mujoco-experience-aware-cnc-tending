# Phase 3 development log

Phase 3 builds the nominal tending capability. Work is split into reviewable
tasks; layout changes need separate approval.

## 3.0 Workcell physics remediation

| Commit | Change | Evidence |
| --- | --- | --- |
| `b3d7ea5` | Vise contacts attributed by workpiece body; `CLOSED_EMPTY` state | Irregular lobe contact attributed; transition sequences tested |
| `160c212` | Force-limited configurable vise clamp (default 200 N) | Measured jaw force within 2 % for 3 geometries × 100-300 N |
| `9ff3961` | Elliptic cones and noslip | 20 N sustained load: 12-30 mm creep → < 1 mm |
| `1773e29` | `tcp` site and frame documentation | Within 1 mm of the fingertip pad midpoint across poses and openings |
| `7bfa416` | Embedded build configuration; reset mismatch rejected; `scene_path` removed | Round-trip and mismatch tests |
| `54e125d` | Force-limited gripper (default 20 N per finger) | Static hold under +10 N load, < 1 mm slip at 1-2 ms |

See [physics validation](PHYSICS.md) for numbers and limitations.
