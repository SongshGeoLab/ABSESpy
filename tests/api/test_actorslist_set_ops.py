#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Set operators (``&``, ``|``, ``-``, ``^``) on ActorsList.

The operators come from the ``collections.abc.Set`` mixins, which build their
result through ``_from_iterable``. The result must be an ``ActorsList`` bound
to the model of the left operand, as mesa 3.5's ``AgentSet`` keeps the left
operand's ``random``.

Order and duplicates follow the mixins, the same as for a mesa ``AgentSet``:
``a & b`` keeps the order of ``b``; ``a | b`` is ``a`` then the new members of
``b``; ``a - b`` keeps the order of ``a``; ``a ^ b`` is ``a - b`` then
``b - a``. Each member appears once.

The fixtures put the oldest actor last in ``right``, so a result that came
back in creation order instead would fail.
"""

from __future__ import annotations

import operator
from typing import TYPE_CHECKING, Callable

import pytest

if TYPE_CHECKING:
    from abses import MainModel
    from abses.agents.actor import Actor
    from abses.agents.sequences import ActorsList

    Operate = Callable[[object, object], object]


def _actors(
    model: MainModel,
) -> tuple[ActorsList[Actor], ActorsList[Actor], list[Actor]]:
    """Four actors; ``left`` holds 1, 2, 3 and ``right`` holds 3, 2, 0.

    Returns:
        ``left``, ``right`` and the four actors in creation order.
    """
    from abses.agents.actor import Actor
    from abses.agents.sequences import ActorsList

    actors = list(model.agents.new(Actor, num=4))
    left = ActorsList(model, actors[1:])
    right = ActorsList(model, [actors[3], actors[2], actors[0]])
    return left, right, actors


def _check(result: object, model: MainModel, expected: list[Actor]) -> None:
    """Assert ``result`` is an ActorsList of ``model`` holding ``expected``."""
    from abses.agents.sequences import ActorsList

    assert isinstance(result, ActorsList)
    assert result._model is model
    assert list(result) == expected


def test_and_keeps_the_common_actors(model: MainModel) -> None:
    """``a & b`` holds the actors in both, in the order of ``b``."""
    left, right, actors = _actors(model)

    _check(left & right, model, [actors[3], actors[2]])


def test_or_joins_both_without_duplicates(model: MainModel) -> None:
    """``a | b`` holds ``a`` then the actors of ``b`` not already in ``a``."""
    left, right, actors = _actors(model)

    _check(left | right, model, [actors[1], actors[2], actors[3], actors[0]])


def test_sub_drops_the_actors_of_the_right_operand(model: MainModel) -> None:
    """``a - b`` holds the actors of ``a`` not in ``b``, in the order of ``a``."""
    left, right, actors = _actors(model)

    _check(left - right, model, [actors[1]])


def test_xor_keeps_the_actors_in_exactly_one(model: MainModel) -> None:
    """``a ^ b`` holds ``a - b`` then ``b - a``."""
    left, right, actors = _actors(model)

    _check(left ^ right, model, [actors[1], actors[0]])


def _swapped(operate: Operate) -> Operate:
    """The same operator with the operands the other way round."""
    return lambda left, other: operate(other, left)


@pytest.mark.parametrize(
    "operate, expected",
    [
        (operator.and_, [3, 2]),
        (_swapped(operator.and_), [3, 2]),
        (operator.or_, [1, 2, 3, 0]),
        (_swapped(operator.or_), [1, 2, 3, 0]),
        (operator.sub, [1]),
        (_swapped(operator.sub), [0]),
        (operator.xor, [1, 0]),
        (_swapped(operator.xor), [1, 0]),
    ],
    ids=["and", "rand", "or", "ror", "sub", "rsub", "xor", "rxor"],
)
def test_a_plain_list_operand_gives_an_actorslist(
    model: MainModel, operate: Operate, expected: list[int]
) -> None:
    """A list on either side gives an ActorsList; duplicates in it count once.

    With the list on the left Python falls back to the ActorsList's reflected
    operator, so the result is still bound to the ActorsList's model, and
    ``list | actors`` and ``list ^ actors`` put the ActorsList's actors first.
    """
    left, _, actors = _actors(model)
    other = [actors[3], actors[2], actors[0], actors[2]]

    _check(operate(left, other), model, [actors[i] for i in expected])


def test_a_mesa_agentset_on_the_right_gives_an_actorslist(model: MainModel) -> None:
    """An ActorsList on the left decides the type, whatever is on the right."""
    from mesa.agent import AgentSet

    left, _, actors = _actors(model)
    other = AgentSet([actors[2], actors[0]], random=model.random)

    _check(left & other, model, [actors[2]])
    _check(left | other, model, [actors[1], actors[2], actors[3], actors[0]])


@pytest.mark.parametrize(
    "operate, expected",
    [(operator.iand, [2, 3]), (operator.ixor, [1, 0])],
    ids=["iand", "ixor"],
)
def test_in_place_operators_change_the_left_operand(
    model: MainModel, operate: Operate, expected: list[int]
) -> None:
    """``&=`` and ``^=`` with a list update the ActorsList itself, in its order."""
    left, _, actors = _actors(model)
    other = [actors[3], actors[2], actors[0]]

    result = operate(left, other)

    assert result is left
    _check(left, model, [actors[i] for i in expected])


def test_operands_from_another_model_bind_to_the_left_model(
    model: MainModel,
) -> None:
    """The result belongs to the left operand's model; no error is raised."""
    from abses import MainModel
    from abses.agents.actor import Actor
    from abses.agents.sequences import ActorsList

    left, _, actors = _actors(model)
    other_model = MainModel()
    stranger = other_model.agents.new(Actor, num=1).item()
    other = ActorsList(other_model, [actors[1], stranger])

    _check(left | other, model, [*actors[1:], stranger])
    _check(other & left, other_model, [actors[1]])
