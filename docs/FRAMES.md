# Coordinate frames

All quantities are SI (metres, radians, newtons). Quaternions are MuJoCo
order `(w, x, y, z)`. Positions are for the default `WorkcellConfig`.

| Frame | Origin | Axes | Source |
| --- | --- | --- | --- |
| `world` | Floor, below table centre | Z up; the CNC machine is at +X, trays at -X, door on the -Y face | `workcell.xml` |
| `table` | (0, 0, 0.38); top surface Z = 0.41 | Parallel to world | `workcell.xml` |
| `link0` (robot base) | `robot_base_m`, default (-0.25, -0.42, 0.41) | Parallel to world | builder |
| `hand` (flange) | Joint 7 flange | +Z out of the flange toward the fingertips; ±Y is the finger slide axis | Menagerie `panda.xml` |
| `tcp` site | Hand frame (0, 0, 0.1034) | Same as `hand` | builder, `robot.franka.TCP_OFFSET_M` |
| `raw_workpiece` | Part centroid (box/cylinder); irregular: body origin, see builder | Body frame; cylinder axis along body Z | builder |
| Vise | Fixture base centre near (0.30, 0.06, 0.51) + `fixture.offset_m` | Clamp axis +Y: the movable jaw moves +Y toward the fixed jaw | `workcell.xml` |
| Door | `door_slide` joint | Slides +X; 0 = closed, 0.48 = open | `workcell.xml` |

## Tool centre point

`tcp` uses Franka's nominal flange-to-TCP distance, 0.1034 m. In the
Menagerie geometry the main fingertip pads (`fingertip_pad_collision_1`)
are centred at hand Z = 0.1029 m, and their contact faces span
Z = 0.0944–0.1114 m. `tests/test_tcp.py` checks that the TCP stays within
1 mm of the midpoint of the two pads, for random arm poses and finger
openings of 0, 20 and 40 mm.

A grasp target is therefore expressed as a desired `tcp` pose. With the hand
Z axis pointing down (world −Z), the fingers close along the hand Y axis.
