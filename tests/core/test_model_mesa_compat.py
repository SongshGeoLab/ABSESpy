#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Regression tests for MainModel construction and stepping across mesa releases.

Since mesa 3.5, ``mesa.Model`` drives ``step()`` through its event list and
treats ``model.time`` as a float, while in ABSESpy ``model.time`` is the
``TimeDriver``. Since 3.5.2 ``mesa.Model.__init__`` also reads ``model.time``
before ``MainModel`` has created its ``TimeDriver``.
"""

from __future__ import annotations

from typing import List

import pendulum

from abses import Actor, BaseNature, MainModel
from abses.core.time_driver import TimeDriver

YEARLY = {"time": {"start": "2000-01-01", "years": 1}}


class _SafetyNature(BaseNature):
    """Stops a model whose clock never reaches its end time.

    ``run_model()`` calls every subsystem's ``step`` on each round, even when
    the model's own step is skipped, so this bounds the loop either way.
    """

    MAX_ROUNDS = 50

    def step(self) -> None:
        self.rounds = getattr(self, "rounds", 0) + 1
        if self.rounds > self.MAX_ROUNDS:
            self.model.running = False


class _RecordingModel(MainModel):
    """Records the order in which the model's hooks are called."""

    def initialize(self) -> None:
        self.calls: List[str] = []

    def setup(self) -> None:
        self.calls.append("setup")

    def step(self) -> None:
        self.calls.append(f"step@{self.time.tick}")

    def end(self) -> None:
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
        def step(self) -> None:
            seen.append(self.time.tick)

    class WalkingModel(MainModel):
        def step(self) -> None:
            self.agents.shuffle_do("step")

    walking = WalkingModel()
    walking.agents.new(Walker, num=2)

    walking.run_model(steps=2)

    assert seen == [1, 1, 2, 2]


def test_a_step_set_on_the_instance_before_init_is_the_one_run() -> None:
    """``step`` is bound when the model is created, as mesa's wrapper did."""
    calls: List[int] = []

    class CustomStep(MainModel):
        def __init__(self, **kwargs) -> None:
            self.step = self.custom_step
            super().__init__(**kwargs)

        def custom_step(self) -> None:
            calls.append(self.time.tick)

    model = CustomStep()
    model.step()

    assert calls == [1]


def test_a_static_step_is_run() -> None:
    """A ``step`` that takes no ``self`` still runs and ticks."""
    calls: List[str] = []

    class StaticStep(MainModel):
        @staticmethod
        def step() -> None:
            calls.append("step")

    model = StaticStep()
    model.step()

    assert calls == ["step"]
    assert model.time.tick == 1
