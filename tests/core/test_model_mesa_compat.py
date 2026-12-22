#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""Regression tests for MainModel construction across mesa releases.

Since mesa 3.5.2, ``mesa.Model.__init__`` reads ``model.time`` before
``MainModel`` has created its ``TimeDriver``.
"""

from __future__ import annotations

from abses import MainModel
from abses.core.time_driver import TimeDriver


def test_main_model_can_be_created() -> None:
    """A bare MainModel must construct, with its own TimeDriver as ``time``."""
    model = MainModel()

    assert isinstance(model.time, TimeDriver)
    assert model.time.tick == 0
