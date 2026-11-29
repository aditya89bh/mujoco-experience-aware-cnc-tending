# Phase 2 physics validation and limitations

Validated on macOS arm64, Python 3.14.5, MuJoCo 4.0.1. CI also runs Python
3.11. These checks establish numerical behavior of this model, not calibration
against a physical robot or milling machine.

## Checks

- The unchanged Menagerie Panda compiles standalone and in the workcell.
- The combined model has 7 arm joints, 2 finger joints, door and jaw slides;
  7 arm actuators, 1 gripper actuator, and 2 workcell actuators.
- Each arm actuator moved toward a +0.15 rad target over 0.5 simulated seconds;
  the standalone joint-limit test held joint 1 within its upper limit under an
  out-of-range command.
- Finger joints close below 0.005 m and reopen above 0.035 m in free space.
- At reset, no robot geom contacts the workcell; only expected workpiece/tray
  contacts occur. A sampled arm pose places the hand within 0.015 m of a
  fixture target with the door open and no deep penetration. This is a single
  pose, not a validated path or orientation-constrained reachability result.
- A part positioned in the vise receives positive normal contact force from
  both jaws after closing. Door and jaw state predicates then report the
  expected load/machine interlock conditions.
- Billet, cylinder and irregular compound-box examples compile and remain on
  the input tray for one simulated second under nominal conditions.
- A 1 N horizontal disturbance moves a low-friction part farther than a
  high-friction part. The tray's explicit sliding friction of 0.2 allows this
  response to vary; MuJoCo otherwise combines the pair's friction parameters.
- Newton and CG solvers at 1, 2 and 4 ms timesteps remain finite with the
  default part on the tray for one simulated second.
- Repeated resets with the same seed produce identical generalized positions;
  a different seed changes the configured spawn jitter.

## Assumptions and unresolved validation

- The rigid workpiece does not deform, cut, heat, or create chips. Material
  selection changes appearance; mass and friction are explicit independent
  effective properties. It does not infer mass from a material density.
- Contact stiffness/damping, fingertip friction, jaw force threshold and
  actuator gains are simulation parameters, not measurements from hardware.
- The vise's `CLAMPED` state means both jaws have at least 0.5 N aggregate
  simulated normal force. It does not prove milling-grade retention.
- A feasible sampled end-effector position does not establish a feasible path,
  safe orientation, grasp approach, or insertion clearance.
- Timestep and solver tests are short stability checks. They do not demonstrate
  convergence, cross-platform bitwise determinism, or realistic machining.
- No physical robot or CNC safety certification is claimed.
