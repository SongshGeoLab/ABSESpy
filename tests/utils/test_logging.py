#!/usr/bin/env python3
# -*-coding:utf-8 -*-
# @Author  : Shuang (Twist) Song
# @Contact   : SongshGeo@gmail.com
# GitHub   : https://github.com/SongshGeo
# Website: https://cv.songshgeo.com/

"""
测试 logging 相关功能。

测试内容：
1. 配置解析功能 (log_parser.py)
2. 日志设置功能 (log_config.py)
3. 实验日志设置 (exp_logging.py)
4. 模型日志设置 (logging.py)
5. 集成测试：完整的日志流程
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path
from typing import Iterator, Mapping, Optional

import pytest
from omegaconf import DictConfig, OmegaConf

from abses import MainModel
from abses.core.experiment import Experiment
from abses.utils.exp_logging import EXP_LOGGER_NAME, setup_exp_logger
from abses.utils.log_config import (
    DEFAULT_DATEFMT,
    DEFAULT_FORMAT,
    DEFAULT_LEVEL,
    create_console_handler,
    create_file_handler,
    determine_log_file_path,
    setup_abses_logger,
)
from abses.utils.log_parser import (
    get_file_config,
    get_log_mode,
    get_mesa_config,
    get_stdout_config,
)
from abses.utils.logging import setup_model_logger


class TestLogParser:
    """测试配置解析功能"""

    def test_get_log_mode_default(self) -> None:
        """测试获取默认日志模式"""
        cfg = {}
        assert get_log_mode(cfg) == "once"

    def test_get_log_mode_from_config(self) -> None:
        """测试从配置中获取日志模式"""
        cfg = {"log": {"mode": "separate"}}
        assert get_log_mode(cfg) == "separate"

        cfg = {"log": {"mode": "merge"}}
        assert get_log_mode(cfg) == "merge"

    def test_get_stdout_config_enabled(self) -> None:
        """测试获取启用的 stdout 配置"""
        cfg = {
            "log": {
                "run": {
                    "stdout": {
                        "enabled": True,
                        "level": "DEBUG",
                        "format": "[%(levelname)s] %(message)s",
                        "datefmt": "%Y-%m-%d",
                    }
                }
            }
        }
        stdout_cfg = get_stdout_config(cfg, "run")
        assert stdout_cfg["enabled"] is True
        assert stdout_cfg["level"] == "DEBUG"
        assert stdout_cfg["format"] == "[%(levelname)s] %(message)s"
        assert stdout_cfg["datefmt"] == "%Y-%m-%d"

    def test_get_stdout_config_disabled(self) -> None:
        """测试获取禁用的 stdout 配置"""
        cfg = {"log": {"run": {"stdout": {"enabled": False}}}}
        stdout_cfg = get_stdout_config(cfg, "run")
        assert stdout_cfg == {}

    def test_get_file_config_enabled(self) -> None:
        """测试获取启用的文件配置"""
        cfg = {
            "log": {
                "run": {
                    "file": {
                        "enabled": True,
                        "name": "test_model",
                        "level": "WARNING",
                        "format": "[%(levelname)s] %(message)s",
                        "rotation": "1 day",
                        "retention": "10 days",
                    }
                }
            }
        }
        file_cfg = get_file_config(cfg, "run")
        assert file_cfg["enabled"] is True
        assert file_cfg["name"] == "test_model"
        assert file_cfg["level"] == "WARNING"
        assert file_cfg["rotation"] == "1 day"
        assert file_cfg["retention"] == "10 days"

    def test_get_file_config_defaults(self) -> None:
        """测试文件配置的默认值"""
        cfg = {"log": {"run": {"file": {"enabled": True}}}}
        file_cfg = get_file_config(cfg, "run")
        assert file_cfg["name"] == "model"  # Default name for run
        assert file_cfg["level"] == DEFAULT_LEVEL
        assert file_cfg["format"] == DEFAULT_FORMAT
        assert file_cfg["datefmt"] == DEFAULT_DATEFMT

    def test_get_mesa_config(self) -> None:
        """测试获取 Mesa 配置"""
        cfg = {"log": {"run": {"mesa": {"level": "DEBUG", "format": "%(message)s"}}}}
        mesa_cfg = get_mesa_config(cfg, "run")
        assert mesa_cfg["level"] == "DEBUG"
        assert mesa_cfg["format"] == "%(message)s"

    def test_get_mesa_config_defaults(self) -> None:
        """测试 Mesa 配置的默认值"""
        cfg = {"log": {"run": {}}}
        mesa_cfg = get_mesa_config(cfg, "run")
        assert mesa_cfg["level"] == "WARNING"
        assert mesa_cfg["format"] is None

    def test_get_mesa_config_explicit_null_follows_run_level(self) -> None:
        """显式写 null 时不套用默认值，交给 run 级别决定"""
        cfg = {"log": {"run": {"mesa": {"level": None}}}}
        assert get_mesa_config(cfg, "run")["level"] is None


class TestLogConfig:
    """测试日志配置功能"""

    def test_create_console_handler_defaults(self) -> None:
        """测试创建控制台处理器（使用默认值）"""
        handler = create_console_handler()
        assert handler.level == logging.getLevelName(DEFAULT_LEVEL)
        assert isinstance(handler, logging.StreamHandler)

    def test_create_console_handler_custom(self) -> None:
        """测试创建自定义控制台处理器"""
        handler = create_console_handler(
            level="DEBUG", fmt="%(message)s", datefmt="%Y-%m-%d"
        )
        assert handler.level == logging.DEBUG
        formatter = handler.formatter
        assert formatter._fmt == "%(message)s"
        assert formatter.datefmt == "%Y-%m-%d"

    def test_create_file_handler_defaults(self, tmp_path: Path) -> None:
        """测试创建文件处理器（使用默认值）"""
        log_file = tmp_path / "test.log"
        handler = create_file_handler(log_file)
        assert handler.level == logging.getLevelName(DEFAULT_LEVEL)
        assert isinstance(handler, logging.FileHandler)

    def test_create_file_handler_custom(self, tmp_path: Path) -> None:
        """测试创建自定义文件处理器"""
        log_file = tmp_path / "test.log"
        handler = create_file_handler(
            log_file, level="WARNING", fmt="%(message)s", datefmt="%Y-%m-%d"
        )
        assert handler.level == logging.WARNING
        formatter = handler.formatter
        assert formatter._fmt == "%(message)s"
        assert formatter.datefmt == "%Y-%m-%d"

    def test_determine_log_file_path_once_mode(self, tmp_path: Path) -> None:
        """测试确定日志文件路径（once 模式）"""
        # First repeat should create file
        path = determine_log_file_path(
            outpath=tmp_path, log_name="test", logging_mode="once", run_id=1
        )
        assert path == tmp_path / "test.log"

        # Subsequent repeats should return None
        path = determine_log_file_path(
            outpath=tmp_path, log_name="test", logging_mode="once", run_id=2
        )
        assert path is None

    def test_determine_log_file_path_separate_mode(self, tmp_path: Path) -> None:
        """测试确定日志文件路径（separate 模式）"""
        path1 = determine_log_file_path(
            outpath=tmp_path, log_name="test", logging_mode="separate", run_id=1
        )
        assert path1 == tmp_path / "test_1.log"

        path2 = determine_log_file_path(
            outpath=tmp_path, log_name="test", logging_mode="separate", run_id=2
        )
        assert path2 == tmp_path / "test_2.log"

    def test_determine_log_file_path_merge_mode(self, tmp_path: Path) -> None:
        """测试确定日志文件路径（merge 模式）"""
        path1 = determine_log_file_path(
            outpath=tmp_path, log_name="test", logging_mode="merge", run_id=1
        )
        assert path1 == tmp_path / "test.log"

        path2 = determine_log_file_path(
            outpath=tmp_path, log_name="test", logging_mode="merge", run_id=2
        )
        assert path2 == tmp_path / "test.log"  # Same file

    def test_setup_abses_logger_console_only(self) -> None:
        """测试设置 ABSESpy 日志器（仅控制台）"""
        logger = setup_abses_logger(
            name="test_logger", console=True, console_level="DEBUG"
        )
        assert logger.name == "test_logger"
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.StreamHandler)

    def test_setup_abses_logger_file_only(self, tmp_path: Path) -> None:
        """测试设置 ABSESpy 日志器（仅文件）"""
        log_file = tmp_path / "test.log"
        logger = setup_abses_logger(
            name="test_logger", console=False, file_path=log_file, file_level="WARNING"
        )
        assert logger.name == "test_logger"
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.FileHandler)
        assert log_file.exists()


class TestExpLogging:
    """测试实验日志功能"""

    def test_setup_exp_logger_stdout_only(self, tmp_path: Path) -> None:
        """测试设置实验日志器（仅控制台）"""
        cfg = OmegaConf.create(
            {
                "outpath": str(tmp_path),
                "log": {
                    "exp": {
                        "stdout": {"enabled": True, "level": "INFO"},
                        "file": {"enabled": False},
                    }
                },
            }
        )
        logger = setup_exp_logger(cfg)
        assert logger.name == EXP_LOGGER_NAME
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.StreamHandler)

    def test_setup_exp_logger_file_only(self, tmp_path: Path) -> None:
        """测试设置实验日志器（仅文件）"""
        cfg = OmegaConf.create(
            {
                "outpath": str(tmp_path),
                "log": {
                    "exp": {
                        "stdout": {"enabled": False},
                        "file": {
                            "enabled": True,
                            "name": "experiment.log",
                            "level": "INFO",
                        },
                    }
                },
            }
        )
        logger = setup_exp_logger(cfg)
        assert logger.name == EXP_LOGGER_NAME
        # When stdout is disabled, only file handler should be added
        assert len(logger.handlers) == 1
        # Check that file handler exists
        file_handlers = [
            h for h in logger.handlers if isinstance(h, logging.FileHandler)
        ]
        assert len(file_handlers) == 1
        assert (tmp_path / "experiment.log").exists()

    def test_setup_exp_logger_both(self, tmp_path: Path) -> None:
        """测试设置实验日志器（控制台和文件）"""
        cfg = OmegaConf.create(
            {
                "outpath": str(tmp_path),
                "log": {
                    "exp": {
                        "stdout": {"enabled": True, "level": "DEBUG"},
                        "file": {
                            "enabled": True,
                            "name": "experiment.log",
                            "level": "INFO",
                        },
                    }
                },
            }
        )
        logger = setup_exp_logger(cfg)
        assert logger.name == EXP_LOGGER_NAME
        assert len(logger.handlers) == 2

    def test_setup_exp_logger_separate_mode(self, tmp_path: Path) -> None:
        """测试 separate 模式下的实验日志器"""
        cfg = OmegaConf.create(
            {
                "outpath": str(tmp_path),
                "exp": {"name": "test_experiment"},
                "log": {
                    "mode": "separate",
                    "run": {"file": {"name": "model"}},
                    "exp": {"file": {"enabled": True}},
                },
            }
        )
        _ = setup_exp_logger(cfg)  # Setup logger
        # In separate mode, exp log should use exp.name if not explicitly set
        assert (tmp_path / "test_experiment.log").exists()


class TestModelLogging:
    """测试模型日志功能"""

    def test_setup_model_logger_console_only(self, tmp_path: Path) -> None:
        """测试设置模型日志器（仅控制台）"""
        logger, mesa_logger, mesa_upper_logger = setup_model_logger(
            name="test_model",
            level="INFO",
            outpath=None,  # No outpath to disable file logging
            console=True,
            console_level="DEBUG",
            logging_mode="once",
        )
        assert logger.name == "abses"
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.StreamHandler)

    def test_setup_model_logger_file_only(self, tmp_path: Path) -> None:
        """测试设置模型日志器（仅文件）"""
        logger, mesa_logger, mesa_upper_logger = setup_model_logger(
            name="test_model",
            level="INFO",
            outpath=tmp_path,
            console=False,
            logging_mode="once",
            run_id=1,
        )
        assert logger.name == "abses"
        assert len(logger.handlers) == 1
        assert isinstance(logger.handlers[0], logging.FileHandler)
        assert (tmp_path / "test_model.log").exists()

    def test_setup_model_logger_custom_format(self, tmp_path: Path) -> None:
        """测试设置模型日志器（自定义格式）"""
        logger, mesa_logger, mesa_upper_logger = setup_model_logger(
            name="test_model",
            level="INFO",
            outpath=tmp_path,
            console=True,
            console_format="%(levelname)s: %(message)s",
            console_datefmt="%Y-%m-%d",
            file_format="[%(asctime)s] %(message)s",
            file_datefmt="%H:%M:%S",
            logging_mode="once",
            run_id=1,
        )
        # Check that handlers have correct formatters
        console_handler = next(
            (h for h in logger.handlers if isinstance(h, logging.StreamHandler)), None
        )
        assert console_handler is not None
        # Check format (may include datefmt in the format string)
        assert "%(levelname)s" in console_handler.formatter._fmt
        assert "%(message)s" in console_handler.formatter._fmt

        # Check file handler if it exists
        file_handler = next(
            (h for h in logger.handlers if isinstance(h, logging.FileHandler)), None
        )
        if file_handler is not None:
            assert "%(asctime)s" in file_handler.formatter._fmt
            assert "%(message)s" in file_handler.formatter._fmt


class TestLoggingIntegration:
    """测试日志功能的集成测试"""

    @pytest.fixture
    def temp_dir(self) -> Path:
        """创建临时目录"""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield Path(tmpdir)

    def test_experiment_logging_integration(self, temp_dir: Path) -> None:
        """测试实验日志的完整流程"""
        cfg = OmegaConf.create(
            {
                "outpath": str(temp_dir),
                "log": {
                    "mode": "separate",
                    "exp": {
                        "stdout": {"enabled": True, "level": "INFO"},
                        "file": {"enabled": True, "name": "experiment.log"},
                    },
                    "run": {
                        "stdout": {"enabled": False},
                        "file": {
                            "enabled": True,
                            "name": "model",
                            "level": "INFO",
                        },
                    },
                },
            }
        )

        # Setup experiment logger
        exp_logger = setup_exp_logger(cfg)

        try:
            # Check handlers
            file_handlers = [
                h for h in exp_logger.handlers if isinstance(h, logging.FileHandler)
            ]
            if file_handlers:
                # Get the actual file path from the handler
                actual_file_path = Path(file_handlers[0].baseFilename)
                exp_logger.info("Experiment started")
                # Force flush to ensure file is written
                file_handlers[0].flush()
                # Verify the actual file exists
                assert actual_file_path.exists(), (
                    f"Log file not found at {actual_file_path}. Files in temp_dir: {list(temp_dir.iterdir())}"
                )
            else:
                # No file handler was created, which might be expected in some cases
                # But in this test we expect one
                assert False, f"No file handler found. Handlers: {exp_logger.handlers}"
        finally:
            # Close all handlers to release file handles (required on Windows)
            for handler in exp_logger.handlers[:]:
                handler.close()
                exp_logger.removeHandler(handler)

    def test_model_logging_integration(self, temp_dir: Path) -> None:
        """测试模型日志的完整流程"""
        _ = {
            "outpath": str(temp_dir),
            "log": {
                "mode": "once",
                "run": {
                    "stdout": {"enabled": True, "level": "INFO"},
                    "file": {
                        "enabled": True,
                        "name": "model",
                        "level": "INFO",
                    },
                },
            },
        }

        # Setup model logger
        logger, mesa_logger, mesa_upper_logger = setup_model_logger(
            name="model",
            level="INFO",
            outpath=temp_dir,
            console=True,
            logging_mode="once",
            run_id=1,
        )
        try:
            logger.info("Model started")

            # Verify model log file exists
            assert (temp_dir / "model.log").exists()
        finally:
            # Close all handlers to release file handles (required on Windows)
            for log in [logger, mesa_logger, mesa_upper_logger]:
                for handler in log.handlers[:]:
                    handler.close()
                    log.removeHandler(handler)

    def test_logging_modes(self, temp_dir: Path) -> None:
        """测试不同的日志模式"""
        # Test once mode
        path1 = determine_log_file_path(
            outpath=temp_dir, log_name="model", logging_mode="once", run_id=1
        )
        path2 = determine_log_file_path(
            outpath=temp_dir, log_name="model", logging_mode="once", run_id=2
        )
        assert path1 == temp_dir / "model.log"
        assert path2 is None

        # Test separate mode
        path1 = determine_log_file_path(
            outpath=temp_dir, log_name="model", logging_mode="separate", run_id=1
        )
        path2 = determine_log_file_path(
            outpath=temp_dir, log_name="model", logging_mode="separate", run_id=2
        )
        assert path1 == temp_dir / "model_1.log"
        assert path2 == temp_dir / "model_2.log"

        # Test merge mode
        path1 = determine_log_file_path(
            outpath=temp_dir, log_name="model", logging_mode="merge", run_id=1
        )
        path2 = determine_log_file_path(
            outpath=temp_dir, log_name="model", logging_mode="merge", run_id=2
        )
        assert path1 == temp_dir / "model.log"
        assert path2 == temp_dir / "model.log"

    def test_experiment_with_logging(self, temp_dir: Path) -> None:
        """测试实验运行时的日志功能"""
        # Clean ExperimentManager singleton to avoid conflicts with other tests
        from abses.core.job_manager import ExperimentManager

        # Save and reset the singleton instance
        original_instance = getattr(ExperimentManager, "_instance", None)
        ExperimentManager._instance = None

        try:
            cfg = OmegaConf.create(
                {
                    "outpath": str(temp_dir),
                    "time": {"end": 2},  # Add time config to avoid errors
                    "log": {
                        "mode": "once",
                        "exp": {
                            "stdout": {"enabled": True, "level": "INFO"},
                            "file": {"enabled": True},
                        },
                        "run": {
                            "stdout": {"enabled": False},
                            "file": {"enabled": True, "name": "model"},
                        },
                    },
                }
            )

            class TestModel(MainModel):
                def setup(self):
                    pass

                def step(self):
                    pass

            # Create and run experiment
            exp = Experiment.new(TestModel, cfg)

            # Get the actual outpath used by experiment
            actual_outpath = exp.outpath

            exp.batch_run(repeats=2, display_progress=False)

            # Verify log files exist
            # Files are created in exp.outpath, not necessarily temp_dir
            exp_log = actual_outpath / "experiment.log"
            model_log = actual_outpath / "model.log"
            assert exp_log.exists(), (
                f"Experiment log not found at {exp_log}. Files in {actual_outpath}: {list(actual_outpath.iterdir()) if actual_outpath.exists() else 'directory does not exist'}"
            )
            assert model_log.exists(), (
                f"Model log not found at {model_log}. Files in {actual_outpath}: {list(actual_outpath.iterdir()) if actual_outpath.exists() else 'directory does not exist'}"
            )
        finally:
            # Close all log handlers to release file handles (required on Windows)
            for logger_name in ["abses.core.experiment", "abses", "mesa", "MESA"]:
                log = logging.getLogger(logger_name)
                for handler in log.handlers[:]:
                    handler.close()
                    log.removeHandler(handler)
            # Restore the original instance
            ExperimentManager._instance = original_instance

    def test_user_module_logger_writes_to_model_log(self, temp_dir: Path) -> None:
        """测试用户模块的 logger 是否写入模型日志文件"""
        # Setup model logger
        logger, mesa_logger, mesa_upper_logger = setup_model_logger(
            name="model",
            level="INFO",
            outpath=temp_dir,
            console=False,
            logging_mode="once",
            run_id=1,
        )

        try:
            # Create a user module logger (simulating logging.getLogger(__name__))
            user_logger = logging.getLogger("my_custom_module")
            user_logger.info("User module log message")

            # Read the log file and verify the message is present
            log_file = temp_dir / "model.log"
            assert log_file.exists(), f"Log file not found at {log_file}"

            log_content = log_file.read_text()
            assert "User module log message" in log_content, (
                f"User module log not found in model.log. Content: {log_content}"
            )
            assert "my_custom_module" in log_content, (
                f"Logger name not found in model.log. Content: {log_content}"
            )
        finally:
            # Close all handlers to release file handles (required on Windows)
            for log in [logger, mesa_logger, mesa_upper_logger]:
                for handler in log.handlers[:]:
                    handler.close()
                    log.removeHandler(handler)
            # Also clean root logger handlers
            root_logger = logging.getLogger()
            for handler in root_logger.handlers[:]:
                handler.close()
                root_logger.removeHandler(handler)


DEFAULT_CONFIG_PATH = Path(__file__).parents[2] / "abses" / "conf" / "absespy.yaml"
LOGGERS_TOUCHED_BY_MODEL = ("abses", "mesa", "MESA", "")
# Mesa 3.3 的 `Model.step` 包装器往这个 logger 写逐 tick 的 INFO
MESA_MODEL_LOGGER = "MESA.mesa.model"


def load_default_config(
    outpath: Path, overrides: Optional[Mapping[str, object]] = None
) -> DictConfig:
    """读取随包发布的 ``absespy.yaml`` 默认配置，与 Hydra 运行时一致。

    Args:
        outpath: 模型写日志的目录。
        overrides: 在默认值之上再设置的点路径键，如 ``log.run.mesa.level``。

    Returns:
        去掉 ``hydra`` 段之后的默认配置。
    """
    cfg = OmegaConf.load(DEFAULT_CONFIG_PATH)
    cfg.pop("hydra")
    cfg.outpath = str(outpath)
    for key, value in (overrides or {}).items():
        OmegaConf.update(cfg, key, value)
    return cfg


@pytest.fixture(name="release_model_log_handlers")
def release_model_log_handlers_fixture() -> Iterator[None]:
    """测试结束后关闭模型挂上的 handler，让文件写完整并释放句柄。"""
    yield
    for name in LOGGERS_TOUCHED_BY_MODEL:
        log = logging.getLogger(name)
        for handler in log.handlers[:]:
            handler.close()
            log.removeHandler(handler)


def read_model_log(outpath: Path) -> str:
    """刷新模型的 handler 并返回 ``model.log`` 的内容。"""
    for handler in logging.getLogger("abses").handlers:
        handler.flush()
    return (outpath / "model.log").read_text()


def model_file_handler() -> logging.Handler:
    """返回模型挂在 ``abses`` logger 上的唯一 handler（文件 handler）。"""
    (handler,) = logging.getLogger("abses").handlers
    return handler


@pytest.mark.usefixtures("release_model_log_handlers")
class TestDefaultLogVolume:
    """默认配置下长时间运行的日志体积有上界 (issue #157)"""

    def test_default_config_drops_mesa_info(self, tmp_path: Path) -> None:
        """默认配置下 mesa 的逐 tick INFO 不进入 ``model.log``"""
        model = MainModel(parameters=load_default_config(tmp_path))
        for _ in range(3):
            model.step()
        # 直接往 mesa 的 logger 写，不依赖 mesa 的 step 包装器是否还在
        logging.getLogger(MESA_MODEL_LOGGER).info("mesa info probe")
        logging.getLogger(MESA_MODEL_LOGGER).warning("mesa warning probe")

        content = read_model_log(tmp_path)
        assert "calling model.step" not in content
        assert "mesa info probe" not in content
        assert "mesa warning probe" in content

    def test_explicit_mesa_info_is_still_recorded(self, tmp_path: Path) -> None:
        """把 ``log.run.mesa.level`` 显式调到 INFO 时 mesa 的 INFO 仍会记录"""
        cfg = load_default_config(tmp_path, {"log.run.mesa.level": "INFO"})
        MainModel(parameters=cfg)
        logging.getLogger(MESA_MODEL_LOGGER).info("mesa info probe")

        assert "mesa info probe" in read_model_log(tmp_path)


def fill_handler(handler: logging.Handler, megabytes: int) -> None:
    """往 ``handler`` 写入约 ``megabytes`` MB 的记录，然后关闭它。"""
    log = logging.getLogger("abses.tests.rotation")
    log.propagate = False
    log.setLevel(logging.INFO)
    log.addHandler(handler)
    try:
        for _ in range(megabytes * 1024):
            log.info("x" * 1000)
    finally:
        log.removeHandler(handler)
        handler.close()


class TestLogRotation:
    """按大小轮转时保留的文件数有上界 (issue #157)"""

    def test_rotation_keeps_at_most_retention_backups(self, tmp_path: Path) -> None:
        """整数 ``retention`` 限定轮转后保留的文件个数"""
        handler = create_file_handler(
            tmp_path / "model.log", rotation="1 MB", retention=2
        )
        fill_handler(handler, megabytes=5)

        assert sorted(p.name for p in tmp_path.iterdir()) == [
            "model.log",
            "model.log.1",
            "model.log.2",
        ]
        for path in tmp_path.iterdir():
            assert path.stat().st_size <= 1024 * 1024


@pytest.mark.usefixtures("release_model_log_handlers")
class TestDefaultLogRotation:
    """模型日志的默认轮转与用户显式配置 (issue #157)"""

    def test_default_model_log_is_capped(self, tmp_path: Path) -> None:
        """默认 ``model.log`` 在 100 MB 时轮转并保留 5 个备份"""
        MainModel(parameters=load_default_config(tmp_path))

        handler = model_file_handler()
        assert handler.maxBytes == 100 * 1024 * 1024
        assert handler.backupCount == 5

    def test_missing_rotation_keys_get_the_default(self) -> None:
        """配置里没写 rotation/retention 时也套用默认上界"""
        file_cfg = get_file_config({"log": {"run": {"file": {}}}}, "run")
        assert file_cfg["rotation"] == "100 MB"
        assert file_cfg["retention"] == 5

    def test_explicit_null_turns_rotation_off(self) -> None:
        """显式写 ``null`` 表示不轮转，而不是套用默认值"""
        cfg = {"log": {"run": {"file": {"rotation": None, "retention": None}}}}
        file_cfg = get_file_config(cfg, "run")
        assert file_cfg["rotation"] is None
        assert file_cfg["retention"] is None

    def test_user_rotation_overrides_default(self, tmp_path: Path) -> None:
        """用户显式设置的 ``rotation``/``retention`` 优先于默认值"""
        cfg = load_default_config(
            tmp_path,
            {"log.run.file.rotation": "1 MB", "log.run.file.retention": 1},
        )
        MainModel(parameters=cfg)
        handler = model_file_handler()
        logging.getLogger("abses").removeHandler(handler)
        fill_handler(handler, megabytes=3)

        assert sorted(p.name for p in tmp_path.iterdir()) == [
            "model.log",
            "model.log.1",
        ]
