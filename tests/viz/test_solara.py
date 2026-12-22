#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""
Tests for the Solara visualization utilities.

Tests the visualization components to ensure they properly handle
agent portrayal functions returning both dict and AgentPortrayalStyle objects.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from abses.viz.solara import (
    _fill_alpha_per_agent,
    _version_tuple,
    collect_agent_data,
    draw_orthogonal_grid,
    make_mpl_space_component,
)

if TYPE_CHECKING:
    from abses.core.model import MainModel
    from abses.space.patch import PatchModule


class TestCollectAgentData:
    """Test the collect_agent_data function."""

    def test_collect_agent_data_with_dict(self, model: "MainModel") -> None:
        """Test collect_agent_data with dict-based agent portrayal."""
        from abses.agents.actor import Actor

        # Create a simple agent class
        class TestAgent(Actor):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.agent_type = 0

        # Create space and agents
        space: PatchModule = model.nature.create_module(shape=(5, 5))
        for i in range(3):
            agent = TestAgent(model=model)
            cell = space.cells_lst[i]
            agent.move.to(cell)

        # Define agent portrayal function returning dict
        def agent_portrayal(agent: TestAgent) -> dict:
            return {
                "color": "tab:orange" if agent.agent_type == 0 else "tab:blue",
                "size": 50,
                "marker": "o",
            }

        # Collect agent data
        result = collect_agent_data(space, agent_portrayal)

        # Verify results
        assert "loc" in result
        assert len(result["loc"]) == 3
        assert len(result["c"]) == 3
        assert len(result["s"]) == 3
        assert all(c == "tab:orange" for c in result["c"])

    def test_collect_agent_data_with_agentportrayalstyle(
        self, model: "MainModel"
    ) -> None:
        """Test collect_agent_data with AgentPortrayalStyle object (Mesa 3.3+)."""
        try:
            from mesa.visualization.components import AgentPortrayalStyle
        except ImportError:
            pytest.skip("AgentPortrayalStyle not available (requires Mesa 3.3+)")

        from abses.agents.actor import Actor

        # Create a simple agent class
        class TestAgent(Actor):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.agent_type = 0

        # Create space and agents
        space: PatchModule = model.nature.create_module(shape=(5, 5))
        for i in range(3):
            agent = TestAgent(model=model)
            cell = space.cells_lst[i]
            agent.move.to(cell)

        # Define agent portrayal function returning AgentPortrayalStyle
        def agent_portrayal(agent: TestAgent) -> AgentPortrayalStyle:
            return AgentPortrayalStyle(
                color="tab:orange" if agent.agent_type == 0 else "tab:blue",
                size=50,
            )

        # Collect agent data
        result = collect_agent_data(space, agent_portrayal)

        # Verify results
        assert "loc" in result
        assert len(result["loc"]) == 3
        assert len(result["c"]) == 3
        assert len(result["s"]) == 3
        assert all(c == "tab:orange" for c in result["c"])

    def test_collect_agent_data_empty_space(self, model: "MainModel") -> None:
        """Test collect_agent_data with empty space."""
        space: PatchModule = model.nature.create_module(shape=(5, 5))

        def agent_portrayal(agent) -> dict:
            return {"color": "red", "size": 10}

        # Collect agent data from empty space
        result = collect_agent_data(space, agent_portrayal)

        # Verify results
        assert "loc" in result
        assert len(result["loc"]) == 0
        assert result["loc"].shape == (0, 2)


class TestDrawOrthogonalGrid:
    """Test the draw_orthogonal_grid function."""

    def test_draw_orthogonal_grid_basic(self, model: "MainModel") -> None:
        """Test draw_orthogonal_grid with basic setup."""
        import matplotlib.pyplot as plt

        from abses.agents.actor import Actor

        # Create a simple agent class
        class TestAgent(Actor):
            pass

        # Create space and agents
        space: PatchModule = model.nature.create_module(shape=(5, 5))
        for i in range(3):
            agent = TestAgent(model=model)
            cell = space.cells_lst[i]
            agent.move.to(cell)

        # Define agent portrayal function
        def agent_portrayal(agent) -> dict:
            return {"color": "tab:blue", "size": 25}

        # Draw grid
        ax = draw_orthogonal_grid(space, agent_portrayal, draw_grid=True)

        # Verify axes properties
        assert ax is not None
        assert ax.get_xlim() == (-0.5, 4.5)
        assert ax.get_ylim() == (-0.5, 4.5)

        plt.close(ax.figure)

    def test_agents_without_alpha_are_all_drawn(self, model: "MainModel") -> None:
        """A portrayal without ``alpha`` still draws every agent.

        Since mesa 3.5.3, mesa's ``_scatter`` indexes ``alpha`` per agent, so
        it must hold one value per agent even when the portrayal omits it.
        """
        import matplotlib.pyplot as plt

        from abses.agents.actor import Actor

        space: PatchModule = model.nature.create_module(shape=(5, 5))
        for i in range(3):
            Actor(model=model).move.to(space.cells_lst[i])

        ax = draw_orthogonal_grid(space, lambda agent: {"color": "tab:red"})

        drawn = sum(len(c.get_offsets()) for c in ax.collections)
        assert drawn == 3

        plt.close(ax.figure)

    def test_alpha_passed_to_the_drawing_call_is_used(self, model: "MainModel") -> None:
        """``alpha=`` on the drawing call applies to agents that set none."""
        import matplotlib.pyplot as plt

        from abses.agents.actor import Actor

        space: PatchModule = model.nature.create_module(shape=(5, 5))
        for i in range(3):
            Actor(model=model).move.to(space.cells_lst[i])

        ax = draw_orthogonal_grid(space, lambda agent: {"color": "tab:red"}, alpha=0.3)

        alphas = [a for c in ax.collections for a in c.get_facecolors()[:, 3]]
        assert alphas == pytest.approx([0.3, 0.3, 0.3])

        plt.close(ax.figure)

    def test_draw_orthogonal_grid_without_grid_lines(self, model: "MainModel") -> None:
        """Test draw_orthogonal_grid without grid lines."""
        import matplotlib.pyplot as plt

        from abses.agents.actor import Actor

        # Create a simple agent class
        class TestAgent(Actor):
            pass

        # Create space
        space: PatchModule = model.nature.create_module(shape=(3, 3))

        # Define agent portrayal function
        def agent_portrayal(agent) -> dict:
            return {}

        # Draw grid without grid lines
        ax = draw_orthogonal_grid(space, agent_portrayal, draw_grid=False)

        # Verify axes properties
        assert ax is not None
        assert ax.get_xlim() == (-0.5, 2.5)
        assert ax.get_ylim() == (-0.5, 2.5)

        plt.close(ax.figure)


class TestMakeMplSpaceComponent:
    """Test the make_mpl_space_component function."""

    def test_make_mpl_space_component_basic(self, model: "MainModel") -> None:
        """Test make_mpl_space_component with basic setup."""

        # Define agent portrayal function
        def agent_portrayal(agent) -> dict:
            return {"color": "tab:blue", "size": 25}

        # Create component factory
        component_factory = make_mpl_space_component(agent_portrayal=agent_portrayal)

        # Verify it's callable
        assert callable(component_factory)

        # Create component
        component = component_factory(model)

        # Verify component is created (it's a Solara component)
        assert component is not None

    def test_make_mpl_space_component_with_property_layers(
        self, model: "MainModel"
    ) -> None:
        """Test make_mpl_space_component with property layers."""

        # Define agent portrayal function
        def agent_portrayal(agent) -> dict:
            return {"color": "tab:blue", "size": 25}

        # Define property layer portrayal
        # Note: This test just verifies the component can be created with property layers
        # The actual layer data would need to be set up properly in a real scenario
        propertylayer_portrayal = {
            "mask": {"colormap": "viridis", "alpha": 0.5, "colorbar": False}
        }

        # Create component factory
        component_factory = make_mpl_space_component(
            agent_portrayal=agent_portrayal,
            propertylayer_portrayal=propertylayer_portrayal,
        )

        # Verify it's callable
        assert callable(component_factory)

        # Create component (may raise error if layer doesn't exist, which is expected)
        # We just verify the factory works
        try:
            component = component_factory(model)
            assert component is not None
        except (ValueError, KeyError, AttributeError):
            # Expected if layer doesn't exist - the factory still works
            pass

    def test_make_mpl_space_component_default_agent_portrayal(
        self, model: "MainModel"
    ) -> None:
        """Test make_mpl_space_component with default agent portrayal."""
        # Create component factory without agent_portrayal
        component_factory = make_mpl_space_component()

        # Verify it's callable
        assert callable(component_factory)

        # Create component
        component = component_factory(model)

        # Verify component is created
        assert component is not None


class TestFillAlphaPerAgent:
    """``_fill_alpha_per_agent`` covers both sides of mesa 3.5.3's change."""

    @staticmethod
    def _arguments(alpha: list) -> dict:
        import numpy as np

        return {"s": np.asarray([25, 25]), "alpha": np.asarray(alpha)}

    def test_leaves_everything_alone_before_mesa_353(self) -> None:
        """Up to mesa 3.5.2 an empty ``alpha`` must stay empty."""
        arguments, kwargs = self._arguments([]), {"alpha": 0.3}

        _fill_alpha_per_agent(arguments, kwargs, needed=False)

        assert len(arguments["alpha"]) == 0
        assert kwargs == {"alpha": 0.3}

    def test_fills_the_default_since_mesa_353(self) -> None:
        """Since mesa 3.5.3 every agent gets an alpha, 1.0 by default."""
        arguments, kwargs = self._arguments([]), {}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == [1.0, 1.0]

    def test_moves_the_call_alpha_to_the_agents_since_mesa_353(self) -> None:
        """An ``alpha`` passed to the drawing call becomes every agent's."""
        arguments, kwargs = self._arguments([]), {"alpha": 0.3}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == [0.3, 0.3]
        assert "alpha" not in kwargs

    def test_keeps_alphas_set_by_the_portrayal(self) -> None:
        """Agent-level alphas from the portrayal are never replaced."""
        arguments, kwargs = self._arguments([0.5, 0.7]), {}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == [0.5, 0.7]


@pytest.mark.parametrize(
    "version, expected",
    [("3.5.3", (3, 5, 3)), ("3.5.3rc1", (3, 5, 3)), ("3.10", (3, 10, 0))],
)
def test_version_tuple(version: str, expected: tuple) -> None:
    """mesa's version string is compared as numbers."""
    assert _version_tuple(version) == expected
