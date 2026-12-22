#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Same seed, same results: pinned fingerprints of seeded runs.

ABSESpy hands random activation, selection and stepping to mesa, whose
internals change between releases. These tests run seeded models and compare
what they did with fingerprints pinned here, so a mesa release (or a change in
ABSESpy) that alters seeded results fails them. The fingerprints hold only
integers -- counts, ids, positions and integer energies -- so they are the
same on every Python version and operating system.

They were the same on Python 3.11 to 3.13 and mesa 3.2.0 to 3.5.5. On mesa
3.1.0 seeded runs are not reproducible between processes (see
``test_reproducibility.py``), so these tests are skipped there.
"""

from __future__ import annotations

from typing import Any

import mesa
import pytest

from abses import Actor, MainModel
from abses.viz.solara import _version_tuple
from examples.wolf_sheep.model import Grass, Sheep, Wolf, WolfSheepModel

pytestmark = pytest.mark.skipif(
    _version_tuple(mesa.__version__) < (3, 2),
    reason="seeded runs are not reproducible on mesa 3.1",
)


def wolf_sheep_fingerprint(steps: int = 30) -> dict[str, Any]:
    """Run the wolf-sheep example with a fixed seed and record what happened.

    Returns:
        After each step: the tick, the numbers of wolves and sheep, and the
        number of eaten grass cells. At the end: every animal's breed, id,
        energy and cell, sorted by id.
    """
    params = {
        "time": {"start": "2000-01-01", "months": 1},
        "model": {"shape": (10, 10), "n_wolves": 5, "n_sheep": 20},
        "rep_rate": 0.05,
    }
    model = WolfSheepModel(parameters=params, seed=42)
    trajectory = []
    for _ in range(steps):
        model.step()
        grass = model.nature.grassland.cells_lst
        eaten = sum(1 for cell in grass if isinstance(cell, Grass) and cell.empty)
        trajectory.append(
            [model.time.tick, model.agents.has(Wolf), model.agents.has(Sheep), eaten]
        )
    animals = sorted(model.agents, key=lambda a: a.unique_id)
    final = [
        [
            type(a).__name__,
            a.unique_id,
            int(a.energy),
            *(int(i) for i in a.at.indices),
        ]
        for a in animals
    ]
    return {"trajectory": trajectory, "final": final}


class _Member(Actor):
    """An actor with an integer group."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Create the actor in group ``unique_id % 3``."""
        super().__init__(*args, **kwargs)
        self.group = self.unique_id % 3


def actorslist_fingerprint(rounds: int = 5) -> list[list[int]]:
    """Draw from an ActorsList with a fixed seed and record the ids drawn.

    Each round shuffles and chooses at random, which consume the random
    generator, and selects ``at_most`` a share and groups, which must not:
    if they did, the draws after them would change.

    Returns:
        One list of ids per draw, in the order the draws were made.
    """
    model = MainModel(seed=7)
    members = model.agents.new(_Member, num=20)
    draws: list[list[int]] = []
    for _ in range(rounds):
        draws.append([a.unique_id for a in members.shuffle()])
        picked = members.select(lambda a: a.group > 0, at_most=0.5)
        draws.append([a.unique_id for a in picked])
        groups = members.groupby("group").groups
        draws.append([len(groups[g]) for g in sorted(groups)])
        chosen = members.random.choice(size=4, replace=False, as_list=True)
        draws.append([a.unique_id for a in chosen])
    return draws


# Pinned from a run on mesa 3.3.0; identical on the versions listed above.
# If a change to the example or to ABSESpy alters the random draws on
# purpose, recompute these by printing `wolf_sheep_fingerprint()` and
# `actorslist_fingerprint()` on the code before that change with mesa 3.4.0,
# check they still match the pinned values, then replace them with the output
# on the changed code.
WOLF_SHEEP_TRAJECTORY = [
    [1, 5, 21, 17],
    [2, 5, 21, 33],
    [3, 6, 22, 43],
    [4, 6, 24, 47],
    [5, 7, 23, 53],
    [6, 8, 24, 58],
    [7, 9, 24, 51],
    [8, 9, 24, 48],
    [9, 9, 25, 50],
    [10, 9, 23, 57],
    [11, 9, 24, 58],
    [12, 9, 25, 59],
    [13, 9, 24, 57],
    [14, 9, 23, 51],
    [15, 9, 23, 48],
    [16, 9, 22, 48],
    [17, 10, 23, 54],
    [18, 10, 22, 55],
    [19, 10, 22, 56],
    [20, 10, 20, 56],
    [21, 10, 20, 56],
    [22, 10, 19, 52],
    [23, 10, 18, 49],
    [24, 10, 18, 44],
    [25, 12, 16, 41],
    [26, 12, 15, 37],
    [27, 13, 16, 36],
    [28, 16, 15, 36],
    [29, 18, 11, 34],
    [30, 17, 10, 40],
]

WOLF_SHEEP_FINAL = [
    ["Wolf", 1, 64, 6, 9],
    ["Wolf", 2, 27, 7, 7],
    ["Wolf", 3, 42, 0, 4],
    ["Wolf", 4, 6, 3, 6],
    ["Wolf", 5, 10, 2, 1],
    ["Sheep", 17, 20, 1, 7],
    ["Sheep", 22, 32, 2, 7],
    ["Sheep", 25, 68, 6, 3],
    ["Wolf", 28, 26, 9, 2],
    ["Sheep", 30, 54, 4, 8],
    ["Wolf", 32, 9, 8, 6],
    ["Wolf", 35, 37, 5, 6],
    ["Sheep", 39, 22, 2, 1],
    ["Wolf", 47, 47, 2, 3],
    ["Sheep", 53, 57, 3, 4],
    ["Wolf", 54, 45, 8, 8],
    ["Wolf", 55, 45, 8, 7],
    ["Sheep", 56, 52, 2, 9],
    ["Sheep", 57, 53, 1, 6],
    ["Wolf", 58, 57, 4, 7],
    ["Sheep", 59, 50, 6, 7],
    ["Wolf", 60, 48, 3, 0],
    ["Wolf", 61, 48, 0, 4],
    ["Wolf", 62, 48, 8, 4],
    ["Wolf", 63, 59, 6, 9],
    ["Wolf", 64, 49, 9, 5],
    ["Sheep", 65, 50, 2, 1],
]

ACTORSLIST_DRAWS = [
    [18, 16, 12, 19, 8, 7, 20, 4, 15, 1, 10, 6, 17, 9, 14, 3, 2, 13, 5, 11],
    [1, 2, 4, 5, 7, 8, 10, 11, 13, 14],
    [6, 7, 7],
    [12, 13, 17, 18],
    [6, 20, 15, 9, 5, 8, 17, 13, 7, 12, 1, 10, 19, 11, 16, 4, 2, 14, 18, 3],
    [1, 2, 4, 5, 7, 8, 10, 11, 13, 14],
    [6, 7, 7],
    [1, 4, 6, 20],
    [13, 3, 12, 8, 7, 1, 20, 9, 15, 16, 19, 11, 14, 17, 2, 6, 10, 4, 18, 5],
    [1, 2, 4, 5, 7, 8, 10, 11, 13, 14],
    [6, 7, 7],
    [3, 9, 15, 16],
    [16, 1, 9, 7, 20, 6, 14, 8, 5, 2, 18, 17, 3, 13, 4, 10, 12, 19, 15, 11],
    [1, 2, 4, 5, 7, 8, 10, 11, 13, 14],
    [6, 7, 7],
    [6, 7, 15, 19],
    [12, 10, 5, 20, 13, 18, 15, 19, 9, 2, 16, 1, 7, 8, 3, 11, 6, 14, 17, 4],
    [1, 2, 4, 5, 7, 8, 10, 11, 13, 14],
    [6, 7, 7],
    [9, 10, 12, 20],
]


class TestSameResultsAcrossMesa:
    """Seeded runs give the pinned results."""

    def test_wolf_sheep_trajectory(self) -> None:
        """Population sizes and eaten grass follow the pinned trajectory."""
        assert wolf_sheep_fingerprint()["trajectory"] == WOLF_SHEEP_TRAJECTORY

    def test_wolf_sheep_final_animals(self) -> None:
        """Every surviving animal ends with the pinned energy and cell."""
        assert wolf_sheep_fingerprint()["final"] == WOLF_SHEEP_FINAL

    def test_actorslist_draws(self) -> None:
        """Shuffling, selecting, grouping and choosing draw the pinned ids."""
        assert actorslist_fingerprint() == ACTORSLIST_DRAWS
