# Third-party Panda assets

## Recommended model

The repository includes the [MuJoCo Menagerie Franka Emika Panda](https://github.com/google-deepmind/mujoco_menagerie/tree/79a68d43c43bf2a2b281495be4c0fe7759506db2/franka_emika_panda)
`panda.xml` with its mesh assets. It provides seven arm joints and a parallel
gripper (nine DoF total), arm position actuators, gripper actuation, and collision
geometry. Its README specifies MuJoCo 2.3.3 or later. The model directory is
[Apache-2.0 licensed](https://github.com/google-deepmind/mujoco_menagerie/blob/79a68d43c43bf2a2b281495be4c0fe7759506db2/franka_emika_panda/LICENSE).

## Provenance and modifications

- Upstream commit: `79a68d43c43bf2a2b281495be4c0fe7759506db2`.
- Source directory: `franka_emika_panda/` in that commit.
- Imported: `panda.xml`, all 67 mesh files it references, `README.md`,
  `CHANGELOG.md`, and `LICENSE` in `src/cnc_tending/models/franka/`.
- File hashes: [`ASSET_MANIFEST.json`](../src/cnc_tending/models/franka/ASSET_MANIFEST.json).
- Local modifications to imported files: **none**. The scene builder composes
  the model in memory, changes its base transform, and remaps mesh paths at
  runtime. The original bytes remain unchanged.
- `panda.png`, alternative MJX models, and unused scene files were not imported.

The model and its assets remain Apache-2.0; repository-authored code remains
MIT. Retain the imported license, upstream attribution, and any future change
notices when distributing modified assets.

The Panda's simulated gripper and contact behavior must be validated before
using it for research outcomes. Its model license does not establish permission
to use Franka trademarks as project branding.

