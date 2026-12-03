"""Item 19: every random draw in the evaluated code comes from its own
locally seeded generator.

- the environment's spawn jitter: ``default_rng(config.seed)`` in
  ``environment.reset``;
- the physical variation: ``default_rng([salt, seed])`` in
  ``strategy.variations``;
- the failure schedule and parameters: named streams from the episode
  seed (``failures.streams``);
- the motion planner and IK seeds: ``default_rng(planner.rng_seed)``,
  re-created on every call.

None of them is shared between consumers or depends on how many numbers
another consumer drew, so a controller that plans more or fewer motions
cannot shift another stream. ``audit`` scans the frozen packages for any
draw from a global generator, which would break this.
"""

from __future__ import annotations

import re
from pathlib import Path

from cnc_tending.evaluation.fingerprints import PACKAGES

SOURCE = Path(__file__).resolve().parents[1]
GLOBAL_DRAW = re.compile(
    r"np\.random\.(seed|rand|randn|randint|random|normal|uniform|choice|shuffle|"
    r"permutation)\(|(?<![\w.])random\.(seed|random|uniform|randint|choice|"
    r"shuffle|gauss|sample)\(|\bhash\(")
SEEDED = re.compile(r"default_rng\(|random\.Random\(|SeedSequence\(")


def audit(source: Path = SOURCE) -> dict[str, list[str]]:
    """``global``: lines that draw from a global generator (must be empty);
    ``seeded``: the locally seeded generators found."""
    out: dict[str, list[str]] = {"global": [], "seeded": []}
    for package in PACKAGES:
        for path in sorted((source / package).rglob("*.py")):
            for n, line in enumerate(path.read_text().splitlines(), 1):
                code = line.split("#", 1)[0]
                where = f"{path.relative_to(source)}:{n}"
                if GLOBAL_DRAW.search(code):
                    out["global"].append(where)
                if SEEDED.search(code):
                    out["seeded"].append(where)
    return out
