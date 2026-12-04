from glob import glob

from setuptools import setup

package = "cnc_tending_ros"

setup(
    name=package,
    version="0.1.0",
    packages=[package],
    data_files=[
        ("share/ament_index/resource_index/packages", [f"resource/{package}"]),
        (f"share/{package}", ["package.xml"]),
        (f"share/{package}/launch", glob("launch/*.py")),
        (f"share/{package}/rviz", glob("rviz/*.rviz")),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="Aditya",
    description="ROS 2 bridge to the simulated MuJoCo CNC tending cell",
    license="MIT",
    entry_points={"console_scripts": [
        "cell_node = cnc_tending_ros.cell_node:main",
        "memory_node = cnc_tending_ros.memory_node:main",
        "tend_client = cnc_tending_ros.tend_client:main",
    ]},
)
