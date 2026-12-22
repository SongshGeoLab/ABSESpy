#!/usr/bin/env python3
# -*-coding:utf-8 -*-
"""
Tests for the Solara visualization utilities.

Tests the visualization components to ensure they properly handle
agent portrayal functions returning both dict and AgentPortrayalStyle objects.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Callable

import mesa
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

    @staticmethod
    def _drawn_alphas(model: "MainModel", portrayal: Callable, **kwargs: Any) -> list:
        """Draw three actors with ``portrayal`` and return their face alphas."""
        import matplotlib.pyplot as plt

        from abses.agents.actor import Actor

        space: PatchModule = model.nature.create_module(shape=(5, 5))
        for i in range(3):
            Actor(model=model).move.to(space.cells_lst[i])

        ax = draw_orthogonal_grid(space, portrayal, **kwargs)
        ax.figure.canvas.draw()  # maps numeric colours through the colormap
        alphas = [a for c in ax.collections for a in c.get_facecolors()[:, 3]]
        plt.close(ax.figure)
        return alphas

    def test_the_alpha_of_an_rgba_colour_is_kept(self, model: "MainModel") -> None:
        """An RGBA colour keeps its own alpha when no alpha is set."""
        alphas = self._drawn_alphas(model, lambda agent: {"color": (1, 0, 0, 0.4)})

        assert alphas == pytest.approx([0.4, 0.4, 0.4])

    def test_colour_values_on_a_colormap_are_opaque(self, model: "MainModel") -> None:
        """Numeric colours, mapped through a colormap, are drawn opaque."""
        alphas = self._drawn_alphas(
            model, lambda agent: {"color": float(agent.unique_id)}
        )

        assert alphas == pytest.approx([1.0, 1.0, 1.0])

    @pytest.mark.skipif(
        _version_tuple(mesa.__version__) < (3, 3),
        reason="mesa 3.1-3.2 fail on an alpha set by only some portrayals",
    )
    def test_agents_draw_when_only_some_set_an_alpha(self, model: "MainModel") -> None:
        """An alpha set by only some portrayals is dropped, as up to mesa 3.5.2.

        Every agent is drawn, with its colour's own alpha (1.0 here).
        """
        alphas = self._drawn_alphas(
            model,
            lambda agent: {"color": "tab:red", "alpha": 0.5}
            if agent.unique_id == 1
            else {"color": "tab:red"},
        )

        assert alphas == pytest.approx([1.0, 1.0, 1.0])

    @pytest.mark.skipif(
        _version_tuple(mesa.__version__) < (3, 3),
        reason="mesa 3.1-3.2 refuse an alpha set in both places",
    )
    def test_the_call_alpha_wins_over_the_portrayal_alpha(
        self, model: "MainModel"
    ) -> None:
        """``alpha=`` on the drawing call wins over the portrayal's, as in mesa 3.3."""
        alphas = self._drawn_alphas(
            model, lambda agent: {"color": "tab:red", "alpha": 0.5}, alpha=0.3
        )

        assert alphas == pytest.approx([0.3, 0.3, 0.3])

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
    def _arguments(alpha: list, colours: list | None = None) -> dict[str, Any]:
        """Agent data for two agents, as ``collect_agent_data`` returns it."""
        import numpy as np

        return {
            "s": np.asarray([25, 25]),
            "c": np.asarray(colours or ["tab:blue", "tab:blue"]),
            "alpha": np.asarray(alpha),
        }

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

    def test_takes_the_alpha_of_rgba_colours_since_mesa_353(self) -> None:
        """Agents whose colour has an alpha get that alpha, others 1.0."""
        colours = [(1.0, 0.0, 0.0, 0.4), (0.0, 0.0, 1.0, 1.0)]
        arguments, kwargs = self._arguments([], colours), {}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == pytest.approx([0.4, 1.0])

    def test_colormap_values_get_the_default_since_mesa_353(self) -> None:
        """Numeric colours carry no alpha of their own, so they get 1.0."""
        arguments, kwargs = self._arguments([], [0.4, 0.7]), {}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == [1.0, 1.0]

    def test_the_call_alpha_replaces_portrayal_alphas_since_mesa_353(self) -> None:
        """With an alpha in both places, the drawing call's wins, as up to 3.5.2."""
        arguments, kwargs = self._arguments([0.5, 0.7]), {"alpha": 0.3}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == [0.3, 0.3]
        assert "alpha" not in kwargs

    def test_leaves_both_alphas_alone_before_mesa_353(self) -> None:
        """Up to mesa 3.5.2 an alpha in both places is passed on unchanged."""
        arguments, kwargs = self._arguments([0.5, 0.7]), {"alpha": 0.3}

        _fill_alpha_per_agent(arguments, kwargs, needed=False)

        assert arguments["alpha"].tolist() == [0.5, 0.7]
        assert kwargs == {"alpha": 0.3}

    def test_alpha_set_by_only_some_portrayals_is_dropped_since_mesa_353(
        self,
    ) -> None:
        """Fewer alphas than agents are dropped, as mesa up to 3.5.2 did."""
        colours = [(1.0, 0.0, 0.0, 0.4), (0.0, 0.0, 1.0, 1.0)]
        arguments, kwargs = self._arguments([0.5], colours), {}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == pytest.approx([0.4, 1.0])

    def test_keeps_alphas_set_by_the_portrayal(self) -> None:
        """Alphas set by every portrayal stay when the call passes none."""
        arguments, kwargs = self._arguments([0.5, 0.7]), {}

        _fill_alpha_per_agent(arguments, kwargs, needed=True)

        assert arguments["alpha"].tolist() == [0.5, 0.7]


class TestVersionTuple:
    """``_version_tuple`` parses mesa's version string."""

    @pytest.mark.parametrize(
        "version, expected",
        [("3.5.3", (3, 5, 3)), ("3.5.3rc1", (3, 5, 3)), ("3.10", (3, 10, 0))],
    )
    def test_version_tuple(self, version: str, expected: tuple) -> None:
        """mesa's version string is compared as numbers."""
        assert _version_tuple(version) == expected
