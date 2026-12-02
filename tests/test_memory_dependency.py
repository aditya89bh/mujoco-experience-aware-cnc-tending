"""The external experience-memory package is installed at the pinned release."""

from importlib.metadata import version

import pydantic
import robot_experience_memory
from robot_experience_memory.store import SQLiteMemoryStore


def test_pinned_versions() -> None:
    assert version("robot-experience-memory") == "0.2.0"
    assert pydantic.VERSION == "2.14.4"


def test_package_surface_used_by_the_adapter() -> None:
    assert robot_experience_memory.ExperienceRecord is not None
    assert callable(SQLiteMemoryStore)
