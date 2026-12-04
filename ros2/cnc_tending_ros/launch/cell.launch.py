"""Launch the simulated CNC tending cell, its memory service and, optionally, RViz.

    ros2 launch cnc_tending_ros cell.launch.py repo:=/path/to/checkout rviz:=true

``repo`` is the repository checkout (default: $CNC_TENDING_REPO), where
the experiment definitions and experience stores live.
"""

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description() -> LaunchDescription:
    repo = LaunchConfiguration("repo")
    return LaunchDescription([
        DeclareLaunchArgument("repo", default_value=os.environ.get(
            "CNC_TENDING_REPO", os.getcwd())),
        DeclareLaunchArgument("rate_hz", default_value="50.0"),
        DeclareLaunchArgument("rviz", default_value="false"),
        Node(package="cnc_tending_ros", executable="cell_node", name="cnc_cell",
             output="screen", parameters=[{
                 "workdir": repo,
                 "rate_hz": LaunchConfiguration("rate_hz")}]),
        Node(package="cnc_tending_ros", executable="memory_node", name="cnc_memory",
             output="screen", parameters=[{"workdir": repo}]),
        Node(package="rviz2", executable="rviz2", name="rviz2",
             condition=IfCondition(LaunchConfiguration("rviz")),
             arguments=["-d", PathJoinSubstitution([
                 FindPackageShare("cnc_tending_ros"), "rviz", "cell.rviz"])]),
    ])
