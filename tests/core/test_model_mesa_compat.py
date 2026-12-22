#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Regression tests for MainModel construction and stepping across mesa releases.

Since mesa 3.5, ``mesa.Model`` drives ``step()`` through its event list and
treats ``model.time`` as a float, while in ABSESpy ``model.time`` is the
``TimeDriver``. Since 3.5.2 ``mesa.Model.__init__`` also reads ``model.time``
before ``MainModel`` has created its ``TimeDriver``.
"""

from __future__ import annotations

import numbers
from typing import Any, List

import mesa
import pendulum
import pytest
from mesa.datacollection import DataCollector

from abses import Actor, BaseNature, MainModel
from abses.core.time_driver import TimeDriver
from abses.viz.solara import _version_tuple

YEARLY = {"time": {"start": "2000-01-01", "years": 1}}


class _SafetyNature(BaseNature):
    """Stops a model whose clock never reaches its end time.

    ``run_model()`` calls every subsystem's ``step`` on each round, even when
    the model's own step is skipped, so this bounds the loop either way.
    """

    MAX_ROUNDS = 50

    def step(self) -> None:
        """Count the rounds and stop the model after ``MAX_ROUNDS``."""
        self.rounds = getattr(self, "rounds", 0) + 1
        if self.rounds > self.MAX_ROUNDS:
            self.model.running = False


class _RecordingModel(MainModel):
    """Records the order in which the model's hooks are called."""

    def initialize(self) -> None:
        """Start with no calls recorded."""
        self.calls: List[str] = []

    def setup(self) -> None:
        """Record the setup."""
        self.calls.append("setup")

    def step(self) -> None:
        """Record a step with the tick it sees."""
        self.calls.append(f"step@{self.time.tick}")

    def end(self) -> None:
        """Record the end."""
        self.calls.append("end")


def test_main_model_can_be_created() -> None:
    """A bare MainModel must construct, with its own TimeDriver as ``time``."""
    model = MainModel()

    assert isinstance(model.time, TimeDriver)
    assert model.time.tick == 0


def test_main_model_runs_and_ticks() -> None:
    """After construction, running the model advances the TimeDriver."""
    model = MainModel()

    model.run_model(steps=3)

    assert isinstance(model.time, TimeDriver)
    assert model.time.tick == 3


def test_each_step_advances_one_tick_and_one_duration() -> None:
    """Calling ``model.step()`` n times moves time n ticks and n durations."""
    model = MainModel(parameters=YEARLY)

    for _ in range(3):
        model.step()

    assert model.steps == 3
    assert model.time.tick == 3
    assert model.time.dt == pendulum.datetime(2003, 1, 1, tz=None)


def test_run_model_without_steps_stops_at_the_end_time() -> None:
    """``run_model()`` with no step count stops once the end time is reached."""
    params = {"time": {"start": "2000-01-01", "end": "2005-01-01", "years": 1}}
    model = _RecordingModel(parameters=params, nature_class=_SafetyNature)

    model.run_model()

    assert model.time.tick == 5
    assert model.running is False
    assert model.calls == [
        "setup",
        "step@1",
        "step@2",
        "step@3",
        "step@4",
        "step@5",
        "end",
    ]


def test_agents_step_with_the_model() -> None:
    """Actors see the advanced tick when stepped from the model's step."""
    seen: List[int] = []

    class Walker(Actor):
        """Records the tick it sees when stepped."""

        def step(self) -> None:
            """Record the tick."""
            seen.append(self.time.tick)

    class WalkingModel(MainModel):
        """Steps every actor on each model step."""

        def step(self) -> None:
            """Step the actors in random order."""
            self.agents.shuffle_do("step")

    walking = WalkingModel()
    walking.agents.new(Walker, num=2)

    walking.run_model(steps=2)

    assert seen == [1, 1, 2, 2]


def test_a_step_set_on_the_instance_before_init_is_the_one_run() -> None:
    """``step`` is bound when the model is created, as mesa's wrapper did."""
    calls: List[int] = []

    class CustomStep(MainModel):
        """Sets its ``step`` on the instance before ``MainModel.__init__``."""

        def __init__(self, **kwargs: Any) -> None:
            """Bind ``custom_step`` as ``step``, then create the model."""
            self.step = self.custom_step
            super().__init__(**kwargs)

        def custom_step(self) -> None:
            """Record the tick."""
            calls.append(self.time.tick)

    model = CustomStep()
    model.step()

    assert calls == [1]


def test_a_static_step_is_run() -> None:
    """A ``step`` that takes no ``self`` still runs and ticks."""
    calls: List[str] = []

    class StaticStep(MainModel):
        """Has a static ``step``."""

        @staticmethod
        def step() -> None:
            """Record the call."""
            calls.append("step")

    model = StaticStep()
    model.step()

    assert calls == ["step"]
    assert model.time.tick == 1


# Since mesa 3.4.1, mesa's own DataCollector keys what it records by
# `model.time`, which on a MainModel is the TimeDriver, not a float.
MESA_DATACOLLECTOR_WORKS = _version_tuple(mesa.__version__) < (3, 4, 1)


class _Counted(Actor):
    """An actor with a value for mesa's DataCollector to report."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Create the actor with a size of 1."""
        super().__init__(*args, **kwargs)
        self.size = 1


def _collect_three_steps(**reporters: Any) -> DataCollector:
    """Step a model with four actors three times, collecting after each step."""
    model = MainModel(seed=1)
    model.agents.new(_Counted, num=4)
    collector = DataCollector(**reporters)
    for _ in range(3):
        model.step()
        collector.collect(model)
    return collector


class TestMesaDataCollector:
    """mesa's own DataCollector on a MainModel: a known limitation.

    It works up to mesa 3.4.0 and does not since 3.4.1. These tests pin both
    sides, so a change on either side shows up here. ABSESpy's own data
    collection (`model.datacollector`) works on every mesa version.
    """

    @pytest.mark.skipif(not MESA_DATACOLLECTOR_WORKS, reason="mesa >= 3.4.1")
    def test_collects_model_and_agent_reports_up_to_mesa_340(self) -> None:
        """Up to mesa 3.4.0 both kinds of report are collected by step."""
        collector = _collect_three_steps(
            model_reporters={"n": lambda m: len(m.agents)},
            agent_reporters={"size": "size"},
        )

        assert collector.get_model_vars_dataframe()["n"].tolist() == [4, 4, 4]
        agents = collector.get_agent_vars_dataframe()
        assert len(agents) == 12
        assert sorted(set(agents.index.get_level_values(0))) == [1, 2, 3]

    @pytest.mark.skipif(MESA_DATACOLLECTOR_WORKS, reason="mesa <= 3.4.0")
    def test_agent_reports_fail_since_mesa_341(self) -> None:
        """Since mesa 3.4.1 agent reports fail: the TimeDriver is no dict key."""
        with pytest.raises(TypeError, match="unhashable type: 'TimeDriver'"):
            _collect_three_steps(agent_reporters={"size": "size"})

    @pytest.mark.skipif(MESA_DATACOLLECTOR_WORKS, reason="mesa <= 3.4.0")
    def test_model_reports_collect_without_error_since_mesa_341(self) -> None:
        """Since mesa 3.4.1 model reports still collect their values.

        They are recorded under `model.time`, though, which is not when they
        were taken: see `test_model_time_is_not_a_number`.
        """
        collector = _collect_three_steps(model_reporters={"n": lambda m: len(m.agents)})

        assert collector.get_model_vars_dataframe()["n"].tolist() == [4, 4, 4]

    def test_model_time_is_not_a_number(self) -> None:
        """The root cause: on a MainModel, `model.time` is not a number.

        mesa's DataCollector, since 3.4.1, records by `model.time`.
        """
        model = MainModel(seed=1)
        model.step()

        assert isinstance(model.time, TimeDriver)
        assert not isinstance(model.time, numbers.Real)
