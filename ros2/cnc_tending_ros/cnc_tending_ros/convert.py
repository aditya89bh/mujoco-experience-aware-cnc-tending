"""Plain bridge data (``cnc_tending.bridge``) to ROS 2 messages."""

from __future__ import annotations

from collections.abc import Iterable

from builtin_interfaces.msg import Time
from cnc_tending_interfaces.msg import MachineState
from geometry_msgs.msg import Point, TransformStamped
from sensor_msgs.msg import JointState
from std_msgs.msg import ColorRGBA
from visualization_msgs.msg import Marker, MarkerArray

from cnc_tending.bridge.markers import Marker as SceneMarker
from cnc_tending.bridge.state import WORLD, Snapshot

SHAPES = {"cube": Marker.CUBE, "sphere": Marker.SPHERE,
          "cylinder": Marker.CYLINDER, "mesh": Marker.TRIANGLE_LIST}


def stamp(seconds: float) -> Time:
    sec = int(seconds)
    return Time(sec=sec, nanosec=int(round((seconds - sec) * 1e9)) % 1_000_000_000)


def joint_state(snap: Snapshot, t: Time) -> JointState:
    msg = JointState()
    msg.header.stamp = t
    msg.name = list(snap.joint_names)
    msg.position = list(snap.positions)
    msg.velocity = list(snap.velocities)
    return msg


def transforms(snap: Snapshot, t: Time) -> list[TransformStamped]:
    out = []
    for name, pose in snap.frames.items():
        tf = TransformStamped()
        tf.header.stamp = t
        tf.header.frame_id = WORLD
        tf.child_frame_id = name
        tf.transform.translation.x, tf.transform.translation.y, \
            tf.transform.translation.z = pose.position
        w, x, y, z = pose.quaternion
        tf.transform.rotation.w, tf.transform.rotation.x = w, x
        tf.transform.rotation.y, tf.transform.rotation.z = y, z
        out.append(tf)
    return out


def machine_state(snap: Snapshot, t: Time) -> MachineState:
    msg = MachineState()
    msg.stamp = t
    msg.state = str(snap.machine.get("state", ""))
    msg.fault = str(snap.machine.get("fault", ""))
    msg.machined_s = float(snap.machine.get("machined_s", 0.0))
    joints = dict(zip(snap.joint_names, snap.positions, strict=True))
    msg.door_position_m = float(joints.get("door_slide", 0.0))
    msg.jaw_position_m = float(joints.get("jaw_slide", 0.0))
    return msg


def scene(markers: Iterable[SceneMarker], t: Time, namespace: str = "cnc_cell"
          ) -> MarkerArray:
    out = MarkerArray()
    clear = Marker()
    clear.action = Marker.DELETEALL
    out.markers.append(clear)
    for m in markers:
        msg = Marker()
        msg.header.stamp = t
        msg.header.frame_id = m.frame
        msg.frame_locked = True             # follow the frame as it moves
        msg.ns, msg.id = namespace, m.id
        msg.type, msg.action = SHAPES[m.shape], Marker.ADD
        msg.pose.position.x, msg.pose.position.y, msg.pose.position.z = m.position
        w, x, y, z = m.quaternion
        msg.pose.orientation.w, msg.pose.orientation.x = w, x
        msg.pose.orientation.y, msg.pose.orientation.z = y, z
        msg.scale.x, msg.scale.y, msg.scale.z = m.scale
        msg.color = ColorRGBA(r=m.rgba[0], g=m.rgba[1], b=m.rgba[2], a=m.rgba[3])
        msg.points = [Point(x=p[0], y=p[1], z=p[2]) for p in m.triangles]
        out.markers.append(msg)
    return out
