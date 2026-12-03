"""Is there anything for memory to learn? (Phase 6C items 29-30)

For each configuration of a paired comparison (every option run from the
same state), this module compares:

- the **best** option (safe, then completed, then first-attempt local
  success, then faster);
- the option the **conventional** baseline (reactive-v3) would have
  picked there. The pick is computed from the decision context recorded
  in that configuration's own episodes, which is the same measurement the
  controller would have had, and from the options that were valid;
- the **nominal** option.

It reports the success, time and safety differences between them, and
whether the best option depends on the configuration. Memory can only help
where the conventional pick is not among the best options. If that never
happens on the development data, memory has no headroom here, and that is
reported as the result.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, cast

from cnc_tending.analysis.strategy_compare import score, unsafe
from cnc_tending.strategy.conventional import AdaptiveConventionalSelector
from cnc_tending.strategy.parameters import ActionOption, from_dict

if TYPE_CHECKING:
    from cnc_tending.strategy.cell import StrategyCell

TIME_MARGIN_S = 2.0


class _Recorded:
    """The recorded decision context, standing in for the live cell."""

    def __init__(self, context: dict[str, Any]) -> None:
        self._context = context

    def context(self) -> dict[str, Any]:
        return dict(self._context)


def _decision(record: Mapping[str, Any], choice: str) -> Mapping[str, Any] | None:
    return next((d for d in record.get("decisions", []) if d["choice"] == choice),
                None)


def conventional_pick(group: Sequence[Mapping[str, Any]], choice: str,
                      nominal: str) -> str | None:
    """What reactive-v3 would choose in this configuration."""
    base = next((r for r in group if r["option"] == nominal), None)
    if base is None:
        return None
    decision = _decision(base, choice)
    if decision is None:
        return None
    valid = list(decision["valid"])
    by_name = {r["option"]: r for r in group}
    offered = []
    for name in valid:
        record = by_name.get(name)
        if record is None:
            continue
        chosen = _decision(record, choice)
        parameters = from_dict(choice, chosen["chosen"]["parameters"]) if chosen \
            else None
        if parameters is not None:
            offered.append(ActionOption(name, parameters))
    if not offered:
        return None
    selector = AdaptiveConventionalSelector()
    shim = cast("StrategyCell", _Recorded(dict(decision["context"])))
    return selector.choose(choice, offered, shim).name


def _equal(a: tuple[int, int, int, float], b: tuple[int, int, int, float]) -> bool:
    return a[:3] == b[:3] and abs(a[3] - b[3]) <= TIME_MARGIN_S


def matrix(records: Sequence[Mapping[str, Any]], nominal: str) -> dict[str, Any]:
    by: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for r in records:
        by[r["configuration"]].append(r)
    rows = []
    for configuration, group in sorted(by.items()):
        choice = group[0]["choice"]
        ranked = sorted(group, key=score, reverse=True)
        best = ranked[0]
        b = score(best)
        equally_good = sorted(r["option"] for r in group if _equal(score(r), b))
        pick = conventional_pick(group, choice, nominal)
        picked = next((r for r in group if r["option"] == pick), None)
        p = score(picked) if picked else None
        rows.append({
            "configuration": configuration, "part": group[0]["part"],
            "variation": group[0]["variation"], "best": best["option"],
            "equally_good": equally_good, "conventional": pick,
            "conventional_among_best": pick in equally_good,
            "nominal_among_best": nominal in equally_good,
            "success_delta": (b[1] - p[1]) if p else None,
            "safety_delta": (b[0] - p[0]) if p else None,
            "time_delta_s": round(b[3] - p[3], 1) if p and b[1] and p[1] else None,
            "conventional_completed": bool(picked and picked.get("success")),
            "conventional_unsafe": bool(picked and unsafe(picked)),
            "options_completed": sum(bool(r.get("success")) for r in group),
            "options_executed": sum(bool(r.get("executed")) for r in group)})
    losses = [r for r in rows if r["conventional"] and not r["conventional_among_best"]]
    bests = {frozenset(r["equally_good"]) for r in rows if r["options_completed"]}
    return {
        "configurations": len(rows),
        "outcomes_differ": sum(0 < r["options_completed"] < r["options_executed"]
                               or len(r["equally_good"]) < r["options_executed"]
                               for r in rows),
        "best_depends_on_configuration": len(bests) > 1,
        "conventional_worse": len(losses),
        "conventional_worse_on_completion": sum(r["success_delta"] == 1
                                                for r in losses),
        "conventional_worse_on_safety": sum(r["safety_delta"] == 1 for r in losses),
        "conventional_worse_on_time_only": sum(
            r["success_delta"] == 0 and r["safety_delta"] == 0
            and r["conventional_completed"] for r in losses),
        # Neither completed; the best option's own step succeeded first time.
        "conventional_worse_on_local_step_only": sum(
            r["success_delta"] == 0 and r["safety_delta"] == 0
            and not r["conventional_completed"] for r in losses),
        "nominal_worse": sum(not r["nominal_among_best"] for r in rows),
        "rows": rows}
