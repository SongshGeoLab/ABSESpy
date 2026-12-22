#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Regression tests for ActorsList across mesa releases.

MRO: mesa 3.5 added ``typing.Generic`` to ``AgentSet.__bases__``. If ``ActorsList``
is declared as ``class ActorsList(Generic[A], AgentSet)`` Python cannot
linearize the MRO and ``import abses`` fails. Keep ``AgentSet`` first to stay
compatible across mesa 3.1–3.5+.

Building sets: since mesa 3.5, ``AgentSet`` methods that build a new set
(``select``, ``groupby``) construct it as ``type(self)(agents, random)``.

``str``: mesa 3.5.2 gave ``AgentSet`` its own ``__str__``.
"""

from __future__ import annotations

import typing
from typing import TYPE_CHECKING

from mesa.agent import AgentSet

if TYPE_CHECKING:
    from abses import MainModel
    from abses.agents.actor import Actor
    from abses.agents.sequences import ActorsList


def test_actorslist_subclasses_agentset() -> None:
    """ActorsList must remain a real AgentSet subclass."""
    from abses.agents.sequences import ActorsList

    assert issubclass(ActorsList, AgentSet)


def test_actorslist_stays_generic() -> None:
    """Generic parameterization ``ActorsList[Actor]`` must still work."""
    from abses.agents.actor import Actor
    from abses.agents.sequences import ActorsList

    parameterized = ActorsList[Actor]
    assert typing.get_origin(parameterized) is ActorsList


def test_agentset_first_in_bases() -> None:
    """Guard against regressing to ``(Generic[A], AgentSet)`` base order."""
    from abses.agents.sequences import ActorsList

    assert ActorsList.__bases__[0] is AgentSet


def _two_breeds(
    model: MainModel,
) -> tuple[type[Actor], type[Actor], ActorsList[Actor], ActorsList[Actor]]:
    """Create three farmers with wealth 0, 1, 2 and two traders.

    Returns:
        The two breeds, then the farmers and the traders.
    """
    from abses.agents.actor import Actor

    class Farmer(Actor):
        """A breed of actor with a ``wealth``."""

    class Trader(Actor):
        """Another breed of actor."""

    farmers = model.agents.new(Farmer, num=3)
    traders = model.agents.new(Trader, num=2)
    for i, farmer in enumerate(farmers):
        farmer.wealth = i
    return Farmer, Trader, farmers, traders


def test_select_returns_an_actorslist_with_the_matching_actors(
    model: MainModel,
) -> None:
    """``select`` keeps the ActorsList type and picks the right members."""
    from abses.agents.sequences import ActorsList

    _, _, farmers, _ = _two_breeds(model)

    rich = farmers.select(lambda f: f.wealth >= 1)

    assert isinstance(rich, ActorsList)
    assert set(rich) == {farmers[1], farmers[2]}


def test_select_inplace_keeps_only_the_matching_actors(model: MainModel) -> None:
    """``inplace=True`` narrows the list itself and returns the selection."""
    _, _, farmers, _ = _two_breeds(model)
    rich = {farmers[1], farmers[2]}

    selected = farmers.select(lambda f: f.wealth >= 1, inplace=True)

    assert set(farmers) == rich
    assert set(selected) == rich


def test_select_by_agent_type_and_at_most(model: MainModel) -> None:
    """``agent_type`` and ``at_most`` filter as before."""
    from abses.agents.sequences import ActorsList

    Farmer, _, farmers, _ = _two_breeds(model)
    everyone = ActorsList(model, model.agents)

    only_farmers = everyone.select(agent_type=Farmer)
    first_two = everyone.select(at_most=2)

    assert set(only_farmers) == set(farmers)
    assert len(first_two) == 2


def test_to_dict_groups_actors_by_breed(model: MainModel) -> None:
    """``to_dict`` returns one ActorsList per breed."""
    from abses.agents.sequences import ActorsList

    _, _, farmers, traders = _two_breeds(model)
    everyone = ActorsList(model, model.agents)

    by_breed = everyone.to_dict()

    assert set(by_breed) == {"Farmer", "Trader"}
    assert all(isinstance(v, ActorsList) for v in by_breed.values())
    assert set(by_breed["Farmer"]) == set(farmers)
    assert set(by_breed["Trader"]) == set(traders)


def test_groupby_groups_actors(model: MainModel) -> None:
    """mesa's ``groupby`` works on an ActorsList and keeps every actor."""
    from abses.agents.sequences import ActorsList

    _, _, farmers, traders = _two_breeds(model)
    everyone = ActorsList(model, model.agents)

    groups = everyone.groupby("breed").groups

    assert set(groups) == {"Farmer", "Trader"}
    assert set(groups["Farmer"]) == set(farmers)
    assert set(groups["Trader"]) == set(traders)


def test_actorslist_str_is_its_repr(model: MainModel) -> None:
    """``str(actors)`` stays ABSESpy's form; mesa 3.5.2+ added its own."""
    from abses.agents.sequences import ActorsList

    _two_breeds(model)
    everyone = ActorsList(model, model.agents)

    assert str(everyone) == repr(everyone) == "<ActorsList: (3)Farmer; (2)Trader>"
