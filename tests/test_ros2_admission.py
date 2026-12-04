"""Exercise the actual wrapper methods without requiring a ROS installation.

ROS message transport remains covered by ros2/.../test/test_cell_node.py.
Here the source methods are compiled with minimal message/logger substitutes.
"""
import ast
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

SOURCE = Path('ros2/cnc_tending_ros/cnc_tending_ros/cell_node.py')


def node():  # type: ignore[no-untyped-def]
    tree = ast.parse(SOURCE.read_text())
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    methods = [n for n in cls.body if isinstance(n, ast.FunctionDef)
               and n.name in {'on_goal', 'execute', 'on_cancel'}]
    result = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                  and n.name == 'result_of')
    namespace: dict[str, Any] = {
        'Any': Any, 'Snapshot': Any, 'json': json, 'time': time,
        'math': __import__('math'),
        'TendCycle': SimpleNamespace(
            Goal=Any, Result=lambda **kw: SimpleNamespace(**kw)),
        'GoalResponse': SimpleNamespace(ACCEPT=True, REJECT=False),
        'CancelResponse': SimpleNamespace(REJECT=False),
        'goals': SimpleNamespace(episode_for=lambda *a: SimpleNamespace(key='test')),
        'observe': SimpleNamespace(run=lambda *a: {
            'success': False, 'terminal': {'category': 'safe_stop'}}),
    }
    body = ast.ClassDef(name='Subject', bases=[], keywords=[], body=methods,
                        decorator_list=[])
    module = ast.fix_missing_locations(ast.Module(body=[body, result], type_ignores=[]))
    exec(compile(module, str(SOURCE), 'exec'), namespace)
    subject = namespace['Subject']()
    subject.busy = threading.Lock()
    subject.publish_scene = False
    subject.rate_hz = 50
    subject.offset_s = 0.0
    subject.get_logger = lambda: SimpleNamespace(
        warning=lambda *a: None, error=lambda *a: None, info=lambda *a: None)
    return subject, namespace


def goal(**kw):  # type: ignore[no-untyped-def]
    return SimpleNamespace(**({'record_key': '', 'part': 'billet', 'seed': 0,
                               'controller': '', 'real_time_factor': 0.0} | kw))


def test_only_one_concurrent_goal_is_admitted() -> None:
    subject, _ = node()
    barrier = threading.Barrier(16)

    def submit(_: int) -> bool:
        barrier.wait()
        return bool(subject.on_goal(goal()))

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(submit, range(16)))
    assert sum(results) == 1
    assert subject.busy.locked()


def test_invalid_goal_releases_admission() -> None:
    subject, _ = node()
    for value in (-1.0, float('nan'), float('inf')):
        assert not subject.on_goal(goal(real_time_factor=value))
        assert not subject.busy.locked()
    assert subject.on_goal(goal())


def test_execution_error_aborts_and_releases_admission() -> None:
    subject, namespace = node()
    assert subject.on_goal(goal())

    def fail(*args: Any) -> None:
        raise RuntimeError('infrastructure failed')

    namespace['observe'].run = fail
    states: list[str] = []
    handle = SimpleNamespace(request=goal(), abort=lambda: states.append('aborted'),
                             succeed=lambda: states.append('succeeded'))
    result = subject.execute(handle)
    assert states == ['aborted']
    assert not result.success and result.terminal_category == 'execution_error'
    assert not subject.busy.locked()
    assert subject.on_goal(goal())


def test_safe_stop_is_a_completed_experiment_with_failed_manufacturing() -> None:
    subject, _ = node()
    assert subject.on_goal(goal())
    states: list[str] = []
    result = subject.execute(SimpleNamespace(
        request=goal(), abort=lambda: states.append('aborted'),
        succeed=lambda: states.append('succeeded')))
    assert states == ['succeeded']
    assert not result.success and result.terminal_category == 'safe_stop'
    assert not subject.busy.locked()
