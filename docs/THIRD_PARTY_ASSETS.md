# Third-party asset decision

## Recommended model

Use the [MuJoCo Menagerie Franka Emika Panda](https://github.com/google-deepmind/mujoco_menagerie/tree/main/franka_emika_panda)
`panda.xml` with its mesh assets. It provides seven arm joints and a parallel
gripper (nine DoF total), arm position actuators, gripper actuation, and collision
geometry. Its README specifies MuJoCo 2.3.3 or later. The model directory is
[Apache-2.0 licensed](https://github.com/google-deepmind/mujoco_menagerie/blob/main/franka_emika_panda/LICENSE).

No Menagerie files are incorporated in this initial repository. Before import:

1. Pin an upstream commit and verify all referenced meshes and include paths.
2. Copy the complete model asset subset needed to load `panda.xml` into a
   versioned `models/franka/` directory, retaining its `LICENSE`, README,
   notices, and attribution.
3. Record upstream commit and any local modifications in this document.
4. Compile the combined scene and test joint ranges, actuators, contact pairs,
   gripper closure, and reset behavior on supported MuJoCo versions.

The Panda's simulated gripper and contact behavior must be validated before
using it for research outcomes. Its model license does not establish permission
to use Franka trademarks as project branding.

