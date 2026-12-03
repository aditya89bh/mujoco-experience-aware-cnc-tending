"""The complete autonomous CNC tending cycle as an explicit stage machine.

Canonical workflow. The architecture's 17 planned stages are reconciled
with the Phase 3 specification as 18 physical stages, followed by episode
recording, which is not a physical stage:

 1 initialise              machine idle, door closed, vise open, part on input tray
 2 acquire_workpiece       open, approach (tilted grasp), align, close, lift
 3 verify_grasp            both fingers loaded, width matches the part
 4 prepare_machine         machine opens the door for loading
 5 transport_to_machine    routed carry to the door-side pose
 6 align_with_fixture      enter the machine; align above the seat
 7 seat_workpiece          descend, contact check, release, settled seating check
 8 clamp                   machine clamps; jaw forces and clamped pose verified
 9 withdraw                lift, exit, home; robot clear of the hazard region
10 close_door              machine closes the door (robot-clear interlock)
11 machining               machine runs its timer (door and clamp monitored)
12 verify_machining        machining complete, door closed, part still clamped
13 open_door               machine opens the door for unloading
14 regrasp                 route in, descend around the clamped part, grasp
15 unclamp                 machine releases only after it measures the grasp
16 extract                 lift out of the vise, exit through the door
17 place_output            route to the output tray, place, release
18 final_verification      placement verified, robot home, machine unloaded and closed

Each stage declares its entry condition on the controller observation, its
permitted actions, its completion condition, a simulated-time budget, and
its safe termination. On any failure the arm holds where it is, a running
machining cycle is stopped (the machine goes to FAULT with the door
closed), and the episode ends as failed. A failed episode is never
reported as successful. No recovery is attempted in this phase.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

import mujoco

from cnc_tending.environment.builder import model_config
from cnc_tending.environment.io import config_to_dict
from cnc_tending.machine.controller import MachineSettings, MachineState
from cnc_tending.manipulation.grasping import StageResult, width_across
from cnc_tending.tending.cnc import CncCell
from cnc_tending.tending.observations import GroundTruthMonitor, Observation, observe


class Stage(StrEnum):
    INITIALISE = "initialise"
    ACQUIRE_WORKPIECE = "acquire_workpiece"
    VERIFY_GRASP = "verify_grasp"
    PREPARE_MACHINE = "prepare_machine"
    TRANSPORT_TO_MACHINE = "transport_to_machine"
    ALIGN_WITH_FIXTURE = "align_with_fixture"
    SEAT_WORKPIECE = "seat_workpiece"
    CLAMP = "clamp"
    WITHDRAW = "withdraw"
    CLOSE_DOOR = "close_door"
    MACHINING = "machining"
    VERIFY_MACHINING = "verify_machining"
    OPEN_DOOR = "open_door"
    REGRASP = "regrasp"
    UNCLAMP = "unclamp"
    EXTRACT = "extract"
    PLACE_OUTPUT = "place_output"
    FINAL_VERIFICATION = "final_verification"


Check = Callable[[Observation], str | None]  # None when the condition holds


@dataclass(frozen=True)
class StageSpec:
    stage: Stage
    entry: Check
    action: Callable[[CncCell], list[StageResult]]
    completion: Check
    timeout_s: float
    safe_termination: str


def _machine(*states: MachineState) -> Check:
    names = {s.value for s in states}
    return lambda o: None if o.machine_state in names else (
        f"machine is {o.machine_state}, expected {'/'.join(sorted(names))}")


def _all(*checks: Check) -> Check:
    def check(observation: Observation) -> str | None:
        for item in checks:
            reason = item(observation)
            if reason is not None:
                return reason
        return None
    return check


def _holding(o: Observation) -> str | None:
    return None if min(o.finger_forces_n) > 0.0 else "part not held by both fingers"


def _not_holding(o: Observation) -> str | None:
    return None if max(o.finger_forces_n) == 0.0 else "fingers still touch the part"


def _on(support: str) -> Check:
    return lambda o: None if support in o.part_supports else f"part not on {support}"


def _door(open_: bool) -> Check:
    return lambda o: None if (o.door_position_m >= 0.475) == open_ and (
        open_ or o.door_position_m <= 0.003) else f"door at {o.door_position_m:.3f} m"


def _vise(state: str) -> Check:
    return lambda o: None if o.vise_state == state else f"vise is {o.vise_state}"


def _verify_grasp(cell: CncCell) -> list[StageResult]:
    start = float(cell.data.time)
    o = observe(cell)
    # The width across the pads: the part's own dimensions projected on the
    # fingers' closing direction (for the nominal x-closing grasp this is
    # the part's x extent).
    robot = cell.robot
    tcp = cell.data.site_xmat[cell.model.site("tcp").id].reshape(3, 3)
    closing = robot.part_pose().rotation.T @ tcp[:, 1]
    width = width_across(robot.config.workpiece.shape.value,
                         robot.config.workpiece.dimensions_m, closing)
    ok = min(o.finger_forces_n) >= 0.5 * cell.robot.config.gripper.force_n and \
        abs(o.finger_separation_m - width) <= cell.robot.settings.width_tolerance_m
    reason = "ok" if ok else (f"grasp not verified (forces {o.finger_forces_n}, "
                              f"separation {o.finger_separation_m * 1e3:.1f} mm)")
    return [StageResult("verify_grasp", ok, reason, start, start)]


def _seat(cell: CncCell) -> list[StageResult]:
    results = [cell.insert()]
    for stage in (cell.verify_contact, cell.release_on_fixture, cell.verify_seating):
        if not results[-1].ok:
            break
        results.append(stage())
    return results


def _machining(cell: CncCell) -> list[StageResult]:
    results = [cell._machine_op("start_machining", "start_machining")]
    if results[-1].ok:
        results.append(cell._machine_op("run_machining", "run_machining"))
    return results


def _verify_machining(cell: CncCell) -> list[StageResult]:
    start = float(cell.data.time)
    return [StageResult("verify_machining", True, "ok", start, start)]


def _withdraw(cell: CncCell) -> list[StageResult]:
    results = cell.withdraw()
    return results + [cell.verify_stable()] if all(r.ok for r in results) else results


def _then(first: list[StageResult],
          second: Callable[[], list[StageResult]]) -> list[StageResult]:
    return first + second() if all(r.ok for r in first) else first


def _initialise(cell: CncCell) -> list[StageResult]:
    """Let a freshly spawned part settle on the tray (bounded)."""
    start = float(cell.data.time)
    cell.robot.arm.hold()
    while not (cell.robot.touching("input_tray") and cell.robot.part_speed() < 1e-3):
        if cell.data.time - start >= 0.5:
            return [StageResult("initialise", False, "no part resting on the input "
                                "tray", start, float(cell.data.time))]
        cell.robot.arm.step()
    return [StageResult("initialise", True, "ok", start, float(cell.data.time))]


SPECS: tuple[StageSpec, ...] = (
    StageSpec(Stage.INITIALISE, _all(_machine(MachineState.IDLE), _door(False),
                                     _vise("open")),
              _initialise, _on("input_tray"), 1.0, "nothing has moved"),
    StageSpec(Stage.ACQUIRE_WORKPIECE, _on("input_tray"), lambda c: c.acquire(),
              _holding,
              30.0, "arm holds; part stays on the tray or in the hand"),
    StageSpec(Stage.VERIFY_GRASP, _holding, _verify_grasp, _holding, 0.1,
              "arm holds the part above the tray"),
    StageSpec(Stage.PREPARE_MACHINE, _all(_machine(MachineState.IDLE), _holding),
              lambda c: [c.open_for_loading()],
              _all(_machine(MachineState.READY_FOR_LOADING), _door(True)), 5.0,
              "door stops where it is (FAULT on obstruction or timeout)"),
    StageSpec(Stage.TRANSPORT_TO_MACHINE, _all(_door(True), _holding),
              lambda c: [c._route_to_door(True, c.robot.tcp_pose().rotation)],
              _holding, 60.0,
              "arm holds the part outside the machine"),
    StageSpec(Stage.ALIGN_WITH_FIXTURE, _all(_door(True), _vise("open"), _holding),
              lambda c: [c.robot.move_linear(c.above_seat(c.robot.tcp_pose().rotation),
                                             "enter_machine")],
              _holding, 20.0, "arm holds the part above the open vise"),
    StageSpec(Stage.SEAT_WORKPIECE, _all(_vise("open"), _holding), _seat,
              _all(_on("fixture_base"), _not_holding), 20.0,
              "arm holds; part rests on the fixture or stays in the hand"),
    StageSpec(Stage.CLAMP, _all(_machine(MachineState.READY_FOR_LOADING),
                                _on("fixture_base")),
              lambda c: [c.clamp()], _all(_machine(MachineState.CLAMPED),
                                          _vise("clamped")), 10.0,
              "vise stays where it is (FAULT on timeout); door open"),
    StageSpec(Stage.WITHDRAW, _machine(MachineState.CLAMPED), _withdraw,
              _machine(MachineState.CLAMPED), 60.0,
              "arm holds; door stays open so it cannot close on the arm"),
    StageSpec(Stage.CLOSE_DOOR, _machine(MachineState.CLAMPED),
              lambda c: [c._machine_op("close_door", "close_door")],
              _all(_machine(MachineState.DOOR_CLOSED), _door(False)), 5.0,
              "door stops on obstruction (FAULT)"),
    StageSpec(Stage.MACHINING, _all(_machine(MachineState.DOOR_CLOSED), _door(False),
                                    _vise("clamped")),
              _machining, _machine(MachineState.MACHINING_COMPLETE), 700.0,
              "machining stopped; machine FAULT with the door closed"),
    StageSpec(Stage.VERIFY_MACHINING, _machine(MachineState.MACHINING_COMPLETE),
              _verify_machining,
              _all(_machine(MachineState.MACHINING_COMPLETE), _door(False),
                   _vise("clamped")), 0.1, "machine stays closed"),
    StageSpec(Stage.OPEN_DOOR, _machine(MachineState.MACHINING_COMPLETE),
              lambda c: [c.open_for_unloading()],
              _all(_machine(MachineState.READY_FOR_UNLOADING), _door(True)), 5.0,
              "door stops (FAULT); part stays clamped"),
    StageSpec(Stage.REGRASP, _all(_machine(MachineState.READY_FOR_UNLOADING),
                                  _vise("clamped")),
              lambda c: c.reach_clamped_part() + c.regrasp(), _holding, 60.0,
              "arm holds; part stays clamped"),
    StageSpec(Stage.UNCLAMP, _all(_machine(MachineState.READY_FOR_UNLOADING), _holding),
              lambda c: [c.unclamp()],
              _all(_machine(MachineState.UNCLAMPED), _vise("open"), _holding), 10.0,
              "vise stays clamped unless the grasp is measured"),
    StageSpec(Stage.EXTRACT, _all(_machine(MachineState.UNCLAMPED), _holding),
              CncCell.extract, _holding, 30.0, "arm holds the part"),
    StageSpec(Stage.PLACE_OUTPUT, _holding,
              CncCell.place_output, _all(_on("output_tray"), _not_holding),
              60.0, "arm holds; part stays in the hand or on the tray"),
    StageSpec(Stage.FINAL_VERIFICATION, _on("output_tray"),
              lambda c: _then(c.deliver_finish(), c.finish_unloading),
              _all(_machine(MachineState.IDLE), _door(False), _on("output_tray")),
              60.0, "arm holds; machine stays open if not confirmed empty"),
)


@dataclass
class StageRecord:
    stage: str
    ok: bool
    reason: str
    start_s: float
    end_s: float
    steps: list[dict[str, object]]
    observation: dict[str, object]


@dataclass
class CycleEpisode:
    part: str
    seed: int
    fixture_offset_m: tuple[float, float]
    success: bool = False
    failed_stage: str = ""
    reason: str = ""
    cycle_time_s: float = 0.0
    wall_time_s: float = 0.0
    placement_error_m: float = float("nan")
    seating_error_m: float = float("nan")
    clamped_error_m: float = float("nan")
    max_tracking_error_m: float = 0.0
    max_in_hand_motion_m: float = 0.0
    interlock_rejections: list[str] = field(default_factory=list)
    unintended_contacts: list[str] = field(default_factory=list)
    dropped: bool = False
    final_machine_state: str = ""
    safe_state: str = ""
    stages: list[StageRecord] = field(default_factory=list)
    config: dict[str, object] = field(default_factory=dict)
    resumed_from: list[str] = field(default_factory=list)   # recovered stages
    recovery_events: list[dict[str, object]] = field(default_factory=list)
    final_observation: dict[str, object] = field(default_factory=dict)


StageHook = Callable[[Stage, CncCell], None]


class RecoveryHandler(Protocol):
    """Recovery after a failed stage: returns the checkpoint stage to resume
    from, or None after stopping safely. Supplied by the recovery package;
    the cycle itself knows nothing about how recovery decides."""

    def on_failure(self, cell: CncCell, record: StageRecord) -> str | None: ...

    def events(self) -> list[dict[str, object]]: ...


# Checkpoints a failed stage may resume from, after a verified recovery.
# Machining is never re-entered and the final verification never repeats.
RESUME_CHECKPOINTS: dict[str, frozenset[str]] = {
    Stage.ACQUIRE_WORKPIECE.value: frozenset({Stage.VERIFY_GRASP.value}),
    Stage.VERIFY_GRASP.value: frozenset({Stage.VERIFY_GRASP.value}),
    Stage.PREPARE_MACHINE.value: frozenset({Stage.TRANSPORT_TO_MACHINE.value}),
    Stage.TRANSPORT_TO_MACHINE.value: frozenset({Stage.VERIFY_GRASP.value,
                                                 Stage.ALIGN_WITH_FIXTURE.value}),
    Stage.ALIGN_WITH_FIXTURE.value: frozenset({Stage.SEAT_WORKPIECE.value}),
    Stage.SEAT_WORKPIECE.value: frozenset({Stage.CLAMP.value}),
    Stage.CLAMP.value: frozenset({Stage.CLAMP.value, Stage.WITHDRAW.value}),
    Stage.MACHINING.value: frozenset({Stage.VERIFY_MACHINING.value}),
    # Phase 6B: a blocked extraction re-planned out of the machine (only v2
    # controllers propose it) continues with delivery.
    Stage.EXTRACT.value: frozenset({Stage.PLACE_OUTPUT.value}),
}
# Stages whose result recovery may already have established; on a resumed
# path they are recorded as satisfied instead of being repeated.
IDEMPOTENT = frozenset({Stage.PREPARE_MACHINE})


def run_cycle(cell: CncCell, part: str = "", seed: int = 0,
              stage_hooks: tuple[StageHook, ...] = (),
              recovery: RecoveryHandler | None = None) -> CycleEpisode:
    """Run one complete tending cycle on a freshly reset cell.

    ``stage_hooks`` are called at the start of every stage, before its entry
    check (used by experiment instrumentation such as failure injection;
    they receive the cell, never the controller's decisions).
    """
    config = model_config(cell.model)
    monitor = GroundTruthMonitor(cell)
    cell.robot.arm.step_hooks.append(monitor)
    episode = CycleEpisode(part or config.workpiece.shape.value, seed,
                           config.fixture.offset_m, config=config_to_dict(config))
    start, wall = float(cell.data.time), time.perf_counter()
    index = 0
    try:
        while index < len(SPECS):
            spec = SPECS[index]
            for hook in stage_hooks:
                hook(spec.stage, cell)
            if episode.resumed_from and spec.stage in IDEMPOTENT and \
                    spec.completion(observe(cell)) is None:
                _record_satisfied(cell, spec, episode)
                index += 1
                continue
            if _run_stage(cell, spec, episode, terminate=recovery is None):
                index += 1
                continue
            resume = _recover(cell, spec, episode, recovery) if recovery else None
            if resume is None:
                if recovery is not None:
                    _terminate(cell, spec, episode, episode.stages[-1].reason)
                break
            episode.resumed_from.append(spec.stage.value)
            index = [s.stage.value for s in SPECS].index(resume)
        else:
            episode.success = True
            episode.reason = "ok"
        end = float(cell.data.time)
        _settle(cell)
    finally:
        cell.robot.arm.step_hooks.remove(monitor)
        if recovery is not None:
            episode.recovery_events = recovery.events()
    episode.final_observation = observe(cell).summary()
    episode.cycle_time_s = end - start
    episode.wall_time_s = time.perf_counter() - wall
    episode.unintended_contacts = list(monitor.unintended_contacts)
    episode.dropped = bool(monitor.drops)
    episode.final_machine_state = cell.machine.state.value
    if episode.success and (episode.dropped or episode.unintended_contacts):
        episode.success = False  # evaluator ground truth overrides the controller
        episode.failed_stage = "evaluation"
        episode.reason = ("dropped part" if episode.dropped else
                          f"unintended contact: {episode.unintended_contacts[0]}")
    return episode


TERMINAL_SETTLE_S = 0.5


def _settle(cell: CncCell) -> None:
    """After the episode ends, however it ends, hold the arm and let the
    cell come to rest while the evaluator still watches, so the final state
    (and a part still falling when the task stopped) is measured, not
    assumed. Cycle time is taken before this."""
    cell.robot.arm.hold()
    for _ in range(int(round(TERMINAL_SETTLE_S / cell.model.opt.timestep))):
        cell.robot.arm.step()


def _record_satisfied(cell: CncCell, spec: StageSpec, episode: CycleEpisode) -> None:
    now = float(cell.data.time)
    episode.stages.append(StageRecord(spec.stage.value, True,
                                      "already satisfied after recovery", now, now,
                                      [], observe(cell).summary()))


def _recover(cell: CncCell, spec: StageSpec, episode: CycleEpisode,
             recovery: RecoveryHandler) -> str | None:
    """Ask recovery for a checkpoint and accept it only if it is allowed for
    this failed stage and its entry condition holds, measured now."""
    try:
        resume = recovery.on_failure(cell, episode.stages[-1])
    except Exception as error:  # noqa: BLE001 - any recovery fault stops safely
        cell.robot.arm.hold()
        episode.stages[-1].reason += f" (recovery error: {error!r})"
        return None
    if resume is None:
        return None
    allowed = RESUME_CHECKPOINTS.get(spec.stage.value, frozenset())
    target = next((s for s in SPECS if s.stage.value == resume), None)
    if resume not in allowed or target is None or target.entry(observe(cell)):
        episode.stages[-1].reason += f" (resume at {resume} refused)"
        return None
    return resume


def _run_stage(cell: CncCell, spec: StageSpec, episode: CycleEpisode,
               terminate: bool = True) -> bool:
    before = observe(cell)
    start = float(cell.data.time)
    entry = spec.entry(before)
    results: list[StageResult] = []
    if entry is not None:
        ok, reason = False, f"entry condition: {entry}"
    else:
        results = spec.action(cell)
        failed = next((r for r in results if not r.ok), None)
        ok, reason = (False, f"{failed.stage}: {failed.reason}") if failed else (True,
                                                                                "ok")
        if ok:
            completion = spec.completion(observe(cell))
            if completion is not None:
                ok, reason = False, f"completion condition: {completion}"
        duration = float(cell.data.time) - start
        if ok and duration > spec.timeout_s:
            ok, reason = False, (f"exceeded {spec.timeout_s:.1f} s budget "
                                 f"({duration:.1f} s)")
    for result in results:
        if result.reason.startswith("interlock:"):
            episode.interlock_rejections.append(f"{spec.stage.value}: {result.reason}")
        metrics = result.metrics
        episode.max_tracking_error_m = max(episode.max_tracking_error_m,
                                           metrics.get("max_tracking_error_m", 0.0))
        episode.max_in_hand_motion_m = max(episode.max_in_hand_motion_m,
                                           metrics.get("slip_m", 0.0))
        if result.stage == "verify_seating":
            episode.seating_error_m = metrics.get("position_error_m", float("nan"))
        if result.stage == "clamp":
            episode.clamped_error_m = metrics.get("position_error_m", float("nan"))
        if result.stage == "verify_placement":
            episode.placement_error_m = metrics.get("placement_error_m", float("nan"))
    episode.stages.append(StageRecord(
        spec.stage.value, ok, reason, start, float(cell.data.time),
        [{"name": r.stage, "ok": r.ok, "reason": r.reason,
          "start_s": round(r.start_s, 4), "end_s": round(r.end_s, 4),
          **{k: round(v, 6) for k, v in r.metrics.items()}} for r in results],
        observe(cell).summary()))
    if not ok and terminate:
        _terminate(cell, spec, episode, reason)
    return ok


def _terminate(cell: CncCell, spec: StageSpec, episode: CycleEpisode,
               reason: str) -> None:
    """Safe termination: hold the arm; stop a running machining cycle."""
    cell.robot.arm.hold()
    if cell.machine.state is MachineState.MACHINING:
        cell.machine.stop_machining(f"tending stage {spec.stage.value} failed")
    episode.failed_stage, episode.reason = spec.stage.value, reason
    episode.safe_state = spec.safe_termination


def new_cell(model: mujoco.MjModel, data: mujoco.MjData,
             machining_s: float = 5.0) -> CncCell:
    return CncCell(model, data,
                   settings=MachineSettings(machining_duration_s=machining_s))
