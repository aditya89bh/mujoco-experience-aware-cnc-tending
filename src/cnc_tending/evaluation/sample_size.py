"""Sample-size calculations for the Phase 7 design (item 11).

The inputs come from the Phase 6C pilot (docs/PHASE6C_PILOT.md): paired
differences between memory-hybrid-v3 and tuned-v3 on 30 configurations.
The calculations are deterministic (fixed simulation seed), so the
numbers in the protocol can be regenerated.
"""

from __future__ import annotations

import math

import numpy as np

Z_975 = 1.959964
Z_80 = 0.841621


def exact_binomial_two_sided(k: int, n: int) -> float:
    """Two-sided exact p-value for k successes in n trials at p = 0.5."""
    if n == 0:
        return 1.0
    tail: float = sum(math.comb(n, i) for i in range(min(k, n - k) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def paired_pairs_needed(sd: float, delta: float) -> int:
    """Pairs for a two-sided paired test at alpha 0.05 and 80 % power."""
    return math.ceil(((Z_975 + Z_80) * sd / delta) ** 2)


def discordant_power(n: int, p_better: float, p_worse: float,
                     alpha: float = 0.05, trials: int = 20000,
                     seed: int = 7) -> float:
    """Power of the two-sided exact test on discordant pairs (McNemar or
    sign test) when each configuration is better with ``p_better``,
    worse with ``p_worse`` and otherwise the same."""
    rng = np.random.default_rng(seed)
    draws = rng.multinomial(n, (p_better, p_worse, 1 - p_better - p_worse),
                            size=trials)
    cache: dict[tuple[int, int], bool] = {}
    hits = 0
    for b, c, _ in draws:
        key = (int(b), int(c))
        if key not in cache:
            cache[key] = exact_binomial_two_sided(min(key), sum(key)) < alpha
        hits += cache[key]
    return hits / trials


def table() -> dict[str, object]:
    sizes = (150, 216, 300)
    return {
        "time_pairs_needed": {
            "sd 5 s, detect 3 s": paired_pairs_needed(5.0, 3.0),
            "sd 5 s, detect 1.5 s": paired_pairs_needed(5.0, 1.5),
            "sd 13.6 s, detect 3 s": paired_pairs_needed(13.6, 3.0)},
        "retry_pairs_needed": {
            "sd 0.37, detect 0.25": paired_pairs_needed(0.37, 0.25),
            "sd 1.0, detect 0.25": paired_pairs_needed(1.0, 0.25),
            "sd 1.5, detect 0.25": paired_pairs_needed(1.5, 0.25)},
        "completion_power": {
            f"n={n}": {
                "5pp one-way (5 % vs 0 %)": discordant_power(n, 0.05, 0.0),
                "5pp mixed (7 % vs 2 %)": discordant_power(n, 0.07, 0.02),
                "10pp mixed (12 % vs 2 %)": discordant_power(n, 0.12, 0.02)}
            for n in sizes},
        "primary_outcome_power": {
            f"n={n}": {
                "pilot rate (6.7 % vs 3.3 %)": discordant_power(n, 0.067, 0.033),
                "10 % vs 3 %": discordant_power(n, 0.10, 0.03),
                "15 % vs 5 %": discordant_power(n, 0.15, 0.05)}
            for n in sizes},
        "zero_events_upper_95": {f"n={n}": round(3 / n, 4) for n in sizes},
    }
