#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Regression tests for the neighbourhood cache on `PatchModule` (#159).

`get_neighboring_by_indices` used to be wrapped in a class-level
`functools.lru_cache`, which kept every module (and its model) alive for the
whole process and handed the same mutable `ActorsList` to every caller.
"""

from __future__ import annotations

import gc
import weakref
from typing import TYPE_CHECKING, Any

import pytest

import abses.space.patch as patch_module
from abses.core.model import MainModel
from abses.core.time_driver import TimeDriver
from abses.space.patch import PatchModule
from abses.utils.func import get_buffer

if TYPE_CHECKING:
    from _pytest.monkeypatch import MonkeyPatch


class TestNeighborCacheLifetime:
    """The cache must not outlive the module that owns it."""

    def test_class_level_cache_no_longer_holds_modules(
        self, monkeypatch: MonkeyPatch
    ) -> None:
        """Queried modules are not kept alive by the neighbourhood cache.

        This proves only that the cache is no longer a path holding modules.
        It does NOT prove a real model is freed: two other paths, outside the
        scope of this fix, still keep modules alive and are cut by hand here
        so that only the cache is under test:

        - `TimeDriver._instances` is a class-level dict keyed by model. It
          gets a throwaway dict, emptied before collecting.
        - `array_cells` is a numpy object array of cells that point back to
          the module; numpy does not collect cycles through object arrays,
          so its cached value is dropped before collecting.
        """
        monkeypatch.setattr(TimeDriver, "_instances", {})
        module_refs: list[weakref.ref[PatchModule]] = []
        model_refs: list[weakref.ref[MainModel]] = []
        for _ in range(3):
            model = MainModel(seed=1)
            module = model.nature.create_module(shape=(5, 5), name="grid")
            module.get_neighboring_by_indices((2, 2), moore=True)
            module_refs.append(weakref.ref(module))
            model_refs.append(weakref.ref(model))
            module.__dict__.pop("array_cells", None)
            del model, module

        TimeDriver._instances.clear()
        gc.collect()

        assert all(ref() is None for ref in module_refs)
        assert all(ref() is None for ref in model_refs)


MOORE_AROUND_2_2 = {
    (1, 1),
    (1, 2),
    (1, 3),
    (2, 1),
    (2, 3),
    (3, 1),
    (3, 2),
    (3, 3),
}


@pytest.fixture(name="grid")
def fixture_grid(model: MainModel) -> PatchModule:
    """A plain 5x5 grid."""
    return model.nature.create_module(shape=(5, 5), name="neighbor_grid")


class TestNeighborCacheResults:
    """Cached lookups return the same cells, and callers cannot corrupt them."""

    def test_modifying_a_result_does_not_change_later_lookups(
        self, grid: PatchModule
    ) -> None:
        """Removing a cell from one result leaves the next result intact."""
        first = grid.get_neighboring_by_indices((2, 2), moore=True)
        first.remove(first[0])

        second = grid.get_neighboring_by_indices((2, 2), moore=True)

        assert len(second) == 8
        assert {cell.indices for cell in second} == MOORE_AROUND_2_2

    def test_repeated_lookups_return_the_same_cells_in_order(
        self, grid: PatchModule
    ) -> None:
        """Every call yields the same cells, in the same row-major order."""
        first = grid.get_neighboring_by_indices((2, 2), moore=True)
        second = grid.get_neighboring_by_indices((2, 2), moore=True)

        assert [cell.indices for cell in first] == sorted(MOORE_AROUND_2_2)
        assert list(first) == list(second)

    def test_repeated_lookups_are_computed_once(
        self, grid: PatchModule, monkeypatch: MonkeyPatch
    ) -> None:
        """The neighbourhood mask is built once per distinct query."""
        calls: list[int] = []

        def counting_get_buffer(*args: Any, **kwargs: Any) -> Any:
            """Record the call and defer to the real buffer function."""
            calls.append(1)
            return get_buffer(*args, **kwargs)

        monkeypatch.setattr(patch_module, "get_buffer", counting_get_buffer)

        for _ in range(3):
            grid.get_neighboring_by_indices((1, 1), moore=False)
            grid.array_cells[1, 1].neighboring(moore=False)

        assert len(calls) == 1
