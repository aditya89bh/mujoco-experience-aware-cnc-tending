"""Load, serialise and compare reproducible workcell configurations."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from cnc_tending.environment.configuration import (
    FixtureConfig,
    GripperConfig,
    Material,
    Solver,
    WorkcellConfig,
    WorkpieceConfig,
    WorkpieceShape,
)


def _tuple(value: Any, length: int, name: str) -> tuple[float, ...]:
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"{name} must be a list of {length} numbers")
    if any(
        isinstance(item, bool) or not isinstance(item, (int, float))
        for item in value
    ):
        raise ValueError(f"{name} must contain numbers")
    return tuple(float(item) for item in value)


def load_config(path: Path) -> WorkcellConfig:
    """Parse known keys only; reject typos and invalid physical values."""
    return config_from_dict(json.loads(path.read_text()))


def config_to_dict(config: WorkcellConfig) -> dict[str, Any]:
    """JSON-compatible representation accepted by ``config_from_dict``."""
    return json.loads(json.dumps(asdict(config)))  # type: ignore[no-any-return]


def model_affecting(config: WorkcellConfig) -> WorkcellConfig:
    """Drop fields that only ``reset`` uses, leaving those compiled into a model."""
    return replace(config, seed=0, spawn_jitter_m=0.0)


def config_from_dict(raw: Any) -> WorkcellConfig:
    """Validate a decoded JSON object into a configuration."""
    if not isinstance(raw, dict):
        raise ValueError("configuration must be a JSON object")
    allowed = {"workpiece", "fixture", "gripper", "robot_base_m", "timestep_s",
               "solver", "seed", "spawn_jitter_m", "noslip_iterations"}
    if set(raw) - allowed:
        raise ValueError(f"unknown workcell keys: {sorted(set(raw) - allowed)}")
    workpiece_raw = raw.get("workpiece", {})
    fixture_raw = raw.get("fixture", {})
    gripper_raw = raw.get("gripper", {})
    if not all(isinstance(part, dict)
               for part in (workpiece_raw, fixture_raw, gripper_raw)):
        raise ValueError("workpiece, fixture and gripper must be JSON objects")
    if set(gripper_raw) - {"force_n", "closing_speed_m_s"}:
        raise ValueError("unknown gripper key")
    wp_allowed = {"shape", "dimensions_m", "mass_kg", "friction", "initial_position_m",
                  "initial_quaternion", "material"}
    fx_allowed = {"offset_m", "jaw_friction", "clamp_force_n",
                  "jaw_closing_speed_m_s"}
    if set(workpiece_raw) - wp_allowed or set(fixture_raw) - fx_allowed:
        raise ValueError("unknown workpiece or fixture key")
    wp: dict[str, Any] = dict(workpiece_raw)
    fx: dict[str, Any] = dict(fixture_raw)
    top: dict[str, Any] = {k: v for k, v in raw.items()
                           if k not in {"workpiece", "fixture", "gripper"}}
    if "shape" in wp:
        wp["shape"] = WorkpieceShape(wp["shape"])
    if "material" in wp:
        wp["material"] = Material(wp["material"])
    for key, length in (("dimensions_m", 3), ("initial_position_m", 3),
                        ("initial_quaternion", 4)):
        if key in wp:
            wp[key] = _tuple(wp[key], length, key)
    if "offset_m" in fx:
        fx["offset_m"] = _tuple(fx["offset_m"], 2, "offset_m")
    if "robot_base_m" in top:
        top["robot_base_m"] = _tuple(top["robot_base_m"], 3, "robot_base_m")
    if "solver" in top:
        top["solver"] = Solver(top["solver"])
    return WorkcellConfig(workpiece=WorkpieceConfig(**wp),
                          fixture=FixtureConfig(**fx),
                          gripper=GripperConfig(**gripper_raw), **top)
