#!/usr/bin/env python3
# -*-coding:utf-8 -*-
# @Author  : Shuang Song
# @Contact   : SongshGeo@gmail.com
# GitHub   : https://github.com/SongshGeo
# Website: https://cv.songshgeo.com/

"""
The main modelling framework of ABSESpy.
"""

from __future__ import annotations

import functools
import itertools
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Any,
    Callable,
    Dict,
    Optional,
    Set,
    Tuple,
    Type,
)

from mesa import Model
from omegaconf import DictConfig

from abses import __version__
from abses.agents.container import _ModelAgentsContainer
from abses.core.base import BaseStateManager
from abses.core.primitives import DEFAULT_INIT_ORDER, DEFAULT_RUN_ORDER, State
from abses.core.protocols import (
    ActorsListProtocol,
    ExperimentProtocol,
    HumanSystemProtocol,
    NatureSystemProtocol,
)
from abses.core.time_driver import TimeDriver
from abses.human.human import BaseHuman
from abses.space.nature import BaseNature
from abses.utils.args import merge_parameters
from abses.utils.config import apply_validation, normalize_config
from abses.utils.datacollector import ABSESpyDataCollector
from abses.utils.log_parser import (
    get_file_config,
    get_log_mode,
    get_mesa_config,
    get_stdout_config,
)
from abses.utils.logging import (
    log_repeat_separator,
    log_session,
    logger,
    setup_logger_info,
    setup_model_logger,
)
from abses.utils.tracker.factory import (
    create_tracker,
    prepare_collector_config,
)

if TYPE_CHECKING:
    from mesa.model import RNGLike, SeedLike

    from abses.core.type_aliases import (
        HowCheckName,
        SubSystemName,
    )


class MainModel(Model, BaseStateManager):
    """Base class of a main ABSESpy model.

    A MainModel instance represents the core simulation environment that coordinates
    human and natural subsystems.

    Attributes:
        name: Name of the model (defaults to lowercase class name).
        settings: Structured parameters for all model components. Allows nested access
            like model.nature.params.parameter_name.
        human: The Human subsystem module.
        nature: The Nature subsystem module.
        time: Time driver controlling simulation progression.
        params: Model parameters (alias: .p).
        run_id: Identifier for current model run (useful in batch runs).
        agents: Container for all active agents. Provides methods for agent management.
        actors: List of all agents currently on the earth (in a PatchCell).
        outpath: Directory path for model outputs.
        version: Current version of the model.
        datasets: Available datasets (alias: .ds).
        plot: Visualization interface for the model.
    """

    def __init__(
        self,
        parameters: DictConfig = DictConfig({}),
        human_class: Type[HumanSystemProtocol] = BaseHuman,
        nature_class: Type[NatureSystemProtocol] = BaseNature,
        run_id: Optional[int] = None,
        seed: Optional[int] = None,
        rng: Optional[RNGLike | SeedLike] = None,
        experiment: Optional[ExperimentProtocol] = None,
        **kwargs: Optional[Any],
    ) -> None:
        """Initializes a new MainModel instance.

        Args:
            parameters: Configuration dictionary for model parameters.
            human_class: Class to use for human subsystem (defaults to BaseHuman).
            nature_class: Class to use for nature subsystem (defaults to BaseNature).
            run_id: Identifier for this model run.
            outpath: Directory path for model outputs.
            experiment: Associated experiment instance.
            **kwargs: Additional model parameters.

        Raises:
            AssertionError: If human_class or nature_class are not valid subclasses.
        """
        self._names: Set[str] = set()
        # Setting `_step_body` and `_time` before `Model.__init__`, and `step`
        # right after it: see "Where ABSESpy's clock meets mesa's" below.
        self._step_body = self.step
        # mesa's start time, read inside `Model.__init__`; the TimeDriver
        # replaces it further down.
        self._time: TimeDriver | float = 0.0
        Model.__init__(self, seed=seed, rng=rng)
        self.step = self._step_and_tick
        BaseStateManager.__init__(self)
        # Cells are not mesa `Agent`s, so they need their own ID allocator.
        # Counting *down* keeps them disjoint from mesa's agent IDs, which
        # count up from 1 -- both share the `_links` / `_node_cache` key space.
        self._cell_id_counter = itertools.count(-1, -1)
        self._exp = experiment
        self._run_id: Optional[int] = run_id
        # Filter out None values from kwargs for type safety
        clean_kwargs = {k: v for k, v in kwargs.items() if v is not None}
        normalized_params = normalize_config(parameters)
        apply_validation(normalized_params)

        self._settings = merge_parameters(normalized_params, **clean_kwargs)
        self._time = TimeDriver(model=self)
        self._steps: int = 0  # Initialize steps counter for type checking
        self._setup_subsystems(human_class, nature_class)
        self._agents_handler = _ModelAgentsContainer(
            model=self, max_len=kwargs.get("max_agents", None)
        )

        tracker_cfg = self._settings.get("tracker", {})
        tracker_backend = create_tracker(tracker_cfg, model=self)
        collector_cfg = prepare_collector_config(tracker_cfg)
        self.datacollector: ABSESpyDataCollector = ABSESpyDataCollector(
            reports=collector_cfg,
            tracker=tracker_backend,
            run_id=run_id,
        )

        # Setup logging BEFORE initialize() so user logs in initialize() are captured
        log_cfg = self.settings.get("log", {})
        if log_cfg:
            self._setup_logger(log_cfg)

        # Call initialize on model first
        self.initialize()
        # Then initialize subsystems
        self.do_each("_initialize", order=DEFAULT_INIT_ORDER)
        self.set_state(State.INIT)

    @functools.cached_property
    def name(self) -> str:
        """Get the model's name.

        Returns:
            Model name from settings, or class name if not specified.
        """
        default_name = self.__class__.__name__
        return self.settings.get("name", default_name)

    @functools.cached_property
    def outpath(self) -> Path:
        """Get the model's output directory path.

        Returns:
            Output path from settings, or current directory/model_name if not specified.
        """
        path = self.settings.get("outpath", None)
        if path is None:
            return Path.cwd() / self.name
        return Path(path)

    @functools.cached_property
    def version(self) -> str:
        """Get the model's version string.

        Returns:
            Version from settings, or 'v0' if not specified.
        """
        return str(self.settings.get("version", "v0"))

    @property
    def steps(self) -> int:
        """Get the number of steps to run.

        Returns:
            The configured number of simulation steps.
        """
        return self._steps

    @steps.setter
    def steps(self, steps: int) -> None:
        """Set the number of steps to run.

        Parameters:
            steps: Number of steps. If > 0, automatically advances time.
        """
        old_steps = self.__dict__.get("_steps", 0)
        delta = steps - old_steps
        if not isinstance(delta, int):
            raise TypeError(f"Steps must be an integer, got {type(steps)}")
        if delta > 0:
            self.time.go(delta)
        self._steps = steps

    def __deepcopy__(self, memo: dict) -> "MainModel":
        """Prevent deep copying of model.

        Returns:
            Self reference (models should not be deep copied).
        """
        return self

    def __repr__(self) -> str:
        """Return string representation of the model.

        Returns:
            String with version, name, and current state.
        """
        return f"<[{self.version}] {self.name}({self.state.name})>"

    def next_cell_id(self) -> int:
        """Allocate a model-unique ID for a `PatchCell`.

        Cells are not mesa `Agent`s, so mesa does not assign them a
        `unique_id`. Since links index actors and cells in the same key
        space, cell IDs count *down* from -1 to stay disjoint from mesa's
        agent IDs, which count up from 1.

        Returns:
            A negative integer, unique within this model.
        """
        return next(self._cell_id_counter)

    def _logging_begin(self) -> None:
        """Logging the beginning of the model."""
        msg = (
            f"Model: {self.__class__.__name__}\n"
            f"ABSESpy version: {__version__}\n"
            f"Outpath: {self.outpath}\n"
        )
        log_session(title="MainModel", msg=msg)

    def _logging_step(self) -> None:
        if not self.agent_types:
            return
        agents = self._agents_handler.select({"_birth_tick": self.time.tick})
        agents_dict = agents.to_dict()
        lst = [f"{len(lst)} {breed}" for breed, lst in agents_dict.items()]
        msg = f"\nIn [tick {self.time.tick - 1}]:\nCreated " + ", ".join(lst) + ""
        logger.bind(no_format=True).info(msg)

    def _setup_subsystems(
        self,
        human_class: Type[HumanSystemProtocol] = BaseHuman,
        nature_class: Type[NatureSystemProtocol] = BaseNature,
    ) -> None:
        """设置子系统

        Args:
            human_class: 人类子系统类
            nature_class: 自然子系统类
        """
        # 使用默认实现
        self._human = human_class(self)
        self._nature = nature_class(self)

    def do_each(
        self,
        func: str | Callable,
        order: Tuple[SubSystemName, ...] = DEFAULT_RUN_ORDER,
        **kwargs: Any,
    ) -> Dict[SubSystemName, Any]:
        """执行每个子系统

        Args:
            func: 函数名或可调用对象
            order: 子系统顺序
            **kwargs: 其他参数
        """
        _obj = {"model": self, "nature": self.nature, "human": self.human}
        result = {}
        for name in order:
            if name not in _obj:
                raise ValueError(f"{name} is not a valid component.")
            if isinstance(func, str):
                callable_func = getattr(_obj[name], func)
            else:
                callable_func = func
            if not callable(callable_func):
                raise ValueError(f"{name}.{func} is not callable.")
            callable_func(**kwargs)
            result[name] = _obj[name]
        return result

    def _setup_logger(self, log_cfg: Dict[str, Any]) -> None:
        """Setup logging for the model.

        Args:
            log_cfg: Logging configuration dictionary (legacy, kept for compatibility).
        """
        # Get logging configuration from new structure
        run_stdout = get_stdout_config(self.settings, "run")
        run_file = get_file_config(self.settings, "run")
        mesa_cfg = get_mesa_config(self.settings, "run")
        logging_mode = get_log_mode(self.settings)

        # Check if logging is enabled
        stdout_enabled = bool(run_stdout)
        file_enabled = bool(run_file) and self.outpath is not None

        if not (stdout_enabled or file_enabled):
            return

        # Extract configuration values
        name = (
            str(run_file.get("name", "model")).replace(".log", "")
            if run_file
            else "model"
        )
        level = (
            run_file.get("level", "INFO")
            if file_enabled
            else run_stdout.get("level", "INFO")
        )
        rotation = run_file.get("rotation", None) if run_file else None
        retention = run_file.get("retention", None) if run_file else None
        console = stdout_enabled

        # Extract format and datefmt from config
        console_format = run_stdout.get("format", None) if run_stdout else None
        console_datefmt = run_stdout.get("datefmt", None) if run_stdout else None
        file_format = run_file.get("format", None) if run_file else None
        file_datefmt = run_file.get("datefmt", None) if run_file else None
        console_level = run_stdout.get("level", None) if run_stdout else None
        file_level = run_file.get("level", None) if run_file else None

        # MESA configuration
        mesa_format = mesa_cfg.get("format", None) if mesa_cfg else None
        mesa_level = mesa_cfg.get("level", None) if mesa_cfg else None

        # Setup integrated logging for ABSESpy and Mesa
        setup_model_logger(
            name=name,
            level=level,
            outpath=self.outpath,
            console=console,
            console_level=console_level,
            console_format=console_format,
            console_datefmt=console_datefmt,
            rotation=rotation,
            retention=retention,
            logging_mode=logging_mode,
            run_id=self.run_id,
            file_level=file_level,
            file_format=file_format,
            file_datefmt=file_datefmt,
            mesa_format=mesa_format,
            mesa_level=mesa_level,
        )

        # For merge mode, add separator for repeats after the first one
        if logging_mode == "merge" and self.run_id is not None and self.run_id > 1:
            # Get total repeats from exp config if available
            # Both dict and DictConfig support .get() method
            total_repeats = 1
            exp_cfg = self.settings.get("exp", {})
            if isinstance(exp_cfg, (dict, DictConfig)):
                total_repeats = exp_cfg.get("repeats", 1)
            log_repeat_separator(self.run_id, total_repeats)

        # Display startup info. In separate mode the framework banner goes to the
        # experiment log instead, so only once/merge mode logs it here.
        if logging_mode != "separate":
            setup_logger_info(self.exp)
        # Always log model-specific info to model run log
        self._logging_begin()

    def add_name(self, name: str, check: Optional[HowCheckName] = None) -> None:
        """Add a name to the model's name registry with optional validation.

        This method registers names for model components and can enforce uniqueness
        or existence checks.

        Parameters:
            name: The name to add to the registry.
            check: Optional validation mode:
                - 'unique': Raise error if name already exists
                - 'exists': Raise error if name doesn't exist
                - None: No validation (default)

        Raises:
            ValueError: If check method is invalid, or if validation fails.
        """
        if check not in ["unique", "exists"] and check is not None:
            raise ValueError(f"Invalid check name method: {check}")
        in_names = name in self._names
        if check == "unique" and in_names:
            raise ValueError(f"Name '{name}' already exists.")
        if check == "exists" and not in_names:
            raise ValueError(f"Name '{name}' does not exist.")
        self._names.add(name)

    @property
    def exp(self) -> Optional[ExperimentProtocol]:
        """Returns the associated experiment."""
        return self._exp

    @property
    def run_id(self) -> int | None:
        """The run id of the current model.
        It's useful in batch run.
        When running a single model, the run id is None.
        """
        return self._run_id

    @property
    def settings(self) -> DictConfig:
        """Structured configuration for all model components.

        Allows nested parameter access. Example:
        If settings = {'nature': {'test': 3}},
        Access via:
        - model.nature.params.test
        - model.nature.p.test

        Returns:
            DictConfig containing all model settings.
        """
        return self._settings

    @property
    def agents(self) -> _ModelAgentsContainer:
        """Container managing all agents in the model.

        Provides methods for:
        - Accessing agents: agents.select()
        - Creating agents: agents.new(Actor, num=3)
        - Registering agent types: agents.register(Actor)
        - Triggering events: agents.trigger()

        Returns:
            The model's agent container instance.
        """
        return self._agents_handler

    @property
    def actors(self) -> ActorsListProtocol:
        """List of all agents currently on the earth.

        Returns:
            ActorsList containing all agents in PatchCells.
        """
        return self.agents.select("on_earth")

    @property
    def human(self) -> HumanSystemProtocol:
        """The Human subsystem."""
        return self._human

    social = human

    @property
    def nature(self) -> NatureSystemProtocol:
        """The Nature subsystem."""
        return self._nature

    space = nature

    # ---- Where ABSESpy's clock meets mesa's ---------------------------------
    # In ABSESpy, `model.time` is the TimeDriver and `model.steps` advances it.
    # mesa has its own clock under the same name: a counter its `step` wrapper
    # bumps up to 3.4, and since 3.5 the float that drives its event list. So
    # that mesa's clock never drives ABSESpy's, on every mesa version:
    #
    # - `__init__` keeps the user's `step` before `Model.__init__` wraps it,
    #   and afterwards replaces mesa's wrapper with `_step_and_tick`;
    # - until the TimeDriver exists, `_time` holds mesa's start time 0.0,
    #   because mesa 3.5.2+ reads `model.time` inside `Model.__init__`;
    # - the `time` setter ignores mesa's writes.
    #
    # Known limitation: mesa components that use `model.time` as a float clock
    # therefore do not work on a MainModel:
    #
    # - mesa's own `DataCollector`, since mesa 3.4.1, which keys its records by
    #   `model.time`: with agent reporters `collect` raises `TypeError:
    #   unhashable type: 'TimeDriver'`; with model reporters only, it records
    #   the same TimeDriver object as the time of every collection. Use
    #   ABSESpy's own `model.datacollector` instead, which works on every mesa;
    # - mesa's event scheduling (`schedule_event`, `schedule_recurring`,
    #   `run_for`, `run_until`), added in mesa 3.5;
    # - from reading mesa 3.5's source only, not run: the experimental data
    #   recorders and the DEVS simulator, which observe or write `model.time`.
    #
    # Also a known limitation, but unrelated to the clock: `mesa.batch_run`,
    # since mesa 3.4.1, which reads private fields of mesa's DataCollector
    # (such as `_agenttype_records`) from `model.datacollector`. ABSESpy's
    # collector has no such fields, so it raises `AttributeError`. Use
    # ABSESpy's `Experiment.batch_run` instead.

    def _step_and_tick(self, *args: Any, **kwargs: Any) -> None:
        """Run one model step: advance the clock, then call the user's `step`.

        This is what mesa's own `step` wrapper did up to 3.4. Since 3.5 mesa
        advances its float `time` through its event list instead, which cannot
        drive the TimeDriver, so ABSESpy wraps `step` itself on every version.
        """
        self.steps += 1  # advances the TimeDriver, see the `steps` setter
        self._step_body(*args, **kwargs)

    @property
    def time(self) -> TimeDriver:
        """The time driver & controller"""
        # A float only while `Model.__init__` runs, see `__init__`.
        return self._time  # type: ignore[return-value]

    @time.setter
    def time(self, value: Any) -> None:
        """Ignore mesa's writes to its own clock, keeping the TimeDriver.

        mesa sets `self.time = 0.0` in `__init__`; its `step` wrapper (3.4) or
        its event list (3.5+) also writes to it.

        Args:
            value: Value to set (ignored, can be TimeDriver, float, or any type).
        """
        # Ignore all attempts to set time - we manage it ourselves via _time
        pass

    @property
    def params(self) -> DictConfig:
        """The global parameters of this model."""
        return self.settings.get("model", DictConfig({}))

    # alias for model's parameters
    p = params

    @property
    def datasets(self) -> DictConfig:
        """Available datasets for the model.

        Returns:
            DictConfig containing dataset configurations.
        """
        return self.settings.get("ds", DictConfig({}))

    # alias for model's datasets
    ds = datasets

    def run_model(
        self,
        steps: Optional[int] = None,
        order: Tuple[SubSystemName, ...] = DEFAULT_RUN_ORDER,
    ) -> None:
        """Executes the model simulation.

        Runs through the following phases:
        1. Setup phase (model.setup())
        2. Step phase (model.step()) - repeated
        3. End phase (model.end())

        Args:
            steps: Number of steps to run. If None, runs until self.running is False.
        """
        run_times = 0
        self.do_each("setup", order=order)
        while self.running is True:
            self.do_each("step", order=order)
            run_times += 1
            if steps is not None and run_times >= steps:
                break
        self.do_each("end", order=order)

    def setup(self) -> None:
        """Users can custom what to do when the model is setup and going to start running."""

    def step(self) -> None:
        """A step of the model.
        By default, collect data at each step.
        """
        self.datacollector.collect(self)

    def end(self) -> None:
        """Users can custom what to do when the model is end."""
        # End tracker run if available
        if self.datacollector.tracker is not None:
            self.datacollector.tracker.end_run()
