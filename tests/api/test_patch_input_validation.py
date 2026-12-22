#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Invalid input to `PatchModule` raises explicit errors (#159).

These checks used to be bare `assert` statements, which `python -O` strips:
the bad input then either went through silently or failed later with an
unrelated message.
"""

from __future__ import annotations

from typing import Any

import pytest

from abses.core.model import MainModel
from abses.space.patch import PatchModule


def returns_nested_lists(data: Any) -> list[list[float]]:
    """A dynamic variable that wrongly returns nested lists, not an array."""
    return [[1.0] * 3 for _ in range(3)]


class TestShapeBasedCreation:
    """`create_module(shape=...)` validates `resolution`, `width` and `height`."""

    @pytest.mark.parametrize(
        "resolution",
        ["1", None, (1, 1)],
        ids=["string", "none", "tuple"],
    )
    def test_non_numeric_resolution_raises_type_error(
        self, model: MainModel, resolution: Any
    ) -> None:
        """A resolution that is not a single number is rejected by type."""
        with pytest.raises(TypeError, match="resolution"):
            model.nature.create_module(shape=(3, 3), resolution=resolution)

    @pytest.mark.parametrize(
        "size",
        [{"width": 3}, {"height": 3}, {"width": 3, "height": 3}],
        ids=["width", "height", "both"],
    )
    def test_width_or_height_with_shape_raises_value_error(
        self, model: MainModel, size: dict[str, int]
    ) -> None:
        """`shape` already fixes the size, so `width`/`height` conflict with it."""
        with pytest.raises(ValueError, match="shape"):
            model.nature.create_module(shape=(3, 3), **size)


class TestRasterAccessValidation:
    """Reading rasters reports a clear error instead of asserting."""

    def test_get_raster_without_attributes_raises_value_error(
        self, model: MainModel
    ) -> None:
        """Asking for all attributes of a module that has none is an error."""
        module: PatchModule = model.nature.create_module(shape=(3, 3))

        with pytest.raises(ValueError, match="No attribute"):
            module.get_raster()

    def test_dynamic_variable_of_wrong_type_raises_type_error(
        self, model: MainModel
    ) -> None:
        """A dynamic variable must return an array, and the error names it."""
        module: PatchModule = model.nature.create_module(shape=(3, 3))
        module.add_dynamic_variable(
            name="bad", data=None, function=returns_nested_lists
        )

        with pytest.raises(TypeError, match="bad"):
            module.dynamic_var("bad")
