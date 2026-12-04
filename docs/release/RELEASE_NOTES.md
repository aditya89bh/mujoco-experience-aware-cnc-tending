# v0.2.0-rc.1 — research release candidate

This candidate packages the completed simulation research and its final
engineering audit. It is not production-ready robotic automation.

- MuJoCo/Panda tending, 16 failure scenarios, bounded recovery, versioned memory
  selection, comparative evaluation and ROS2 Jazzy simulation bridge.
- Original Phase 7 and Phase 8 episode records archived with checksums; every
  reported analysis regenerates identically from the archives.
- Atomic ROS goal admission, invalid pacing rejection and exception cleanup.
- Consolidated research report, reproduction guide, result inventory and
  existing-media production handoff.

The published experimental models/controllers remain frozen. Corrected ROS
wrappers are subsequent engineering work and do not rewrite historical results.

Before a stable release: review the audit's remaining limits. The Phase 8
records are archived and verified, and the ROS 2 bridge tests pass in the
Jazzy CI container.
