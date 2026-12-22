#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Regression tests for creating actors across mesa releases.

Since mesa 3.4.1, ``mesa.Agent`` is generic (``class Agent[M: Model]``), which
moves mesa-geo's ``GeoBase`` to the end of ``Actor``'s MRO. The cooperative
``super().__init__()`` inside ``Agent.__init__`` then reached ABSESpy's own
bases and failed with ``BaseModelElement.__init__() missing ... 'model'``.
"""

from __future__ import annotations

from typing import Any

from abses import Actor, MainModel


def test_actor_can_be_created(model: MainModel) -> None:
    """Creating an actor registers it with the model and the right CRS."""
    actor = model.agents.new(Actor, singleton=True)

    assert isinstance(actor, Actor)
    assert actor.model is model
    assert actor.crs == model.nature.crs
    assert actor in model.agents
    assert actor.unique_id == 1


def test_customized_actor_keeps_its_init(model: MainModel) -> None:
    """A subclass with its own ``__init__`` arguments still constructs."""

    class Farmer(Actor):
        """An actor with its own ``__init__`` argument."""

        def __init__(self, *args: Any, wealth: int = 0, **kwargs: Any) -> None:
            """Take ``wealth`` on top of Actor's own arguments."""
            super().__init__(*args, **kwargs)
            self.wealth = wealth

    farmers = model.agents.new(Farmer, num=3, wealth=5)

    assert len(farmers) == 3
    assert {f.wealth for f in farmers} == {5}
    assert model.agents.has(Farmer) == 3


def test_actor_crs_can_be_reassigned(model: MainModel) -> None:
    """``crs`` keeps mesa-geo's read-write property on every mesa version."""
    actor = model.agents.new(Actor, singleton=True)

    actor.crs = "EPSG:3857"

    assert actor.crs.to_epsg() == 3857


def test_actor_str_is_its_repr(model: MainModel) -> None:
    """``str(actor)`` stays ABSESpy's form; mesa 3.5.2+ added its own."""
    actor = model.agents.new(Actor, singleton=True)

    assert str(actor) == repr(actor) == "<Actor [1]>"
    assert f"{actor}" == "<Actor [1]>"
