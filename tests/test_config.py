"""Phase 1: Config tests — 定义配置管理的接口契约"""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

# 测试先写接口预期，config.py 尚未实现，这些测试初始会 FAIL
# 这是 TDD 的正常节奏


class TestConfigDefaults:
    """默认配置值"""

    def test_default_freq(self):
        """默认采样频率应为 99 Hz"""
        from cprof.config import Config
        cfg = Config()
        assert cfg.freq == 99

    def test_default_capacity_sec(self):
        """默认环形缓冲区保留时长应为 3600 秒（1 小时）"""
        from cprof.config import Config
        cfg = Config()
        assert cfg.capacity_sec == 3600

    def test_default_shm_path(self):
        """默认共享内存路径应为 /dev/shm/cprof.ring"""
        from cprof.config import Config
        cfg = Config()
        assert cfg.shm_path == "/dev/shm/cprof.ring"

    def test_default_socket_path(self):
        """默认控制 socket 路径应为 /tmp/cprof.sock"""
        from cprof.config import Config
        cfg = Config()
        assert cfg.socket_path == "/tmp/cprof.sock"

    def test_default_snapshot_dir(self):
        """默认快照目录应为 /tmp/cprof-snap"""
        from cprof.config import Config
        cfg = Config()
        assert cfg.snapshot_dir == "/tmp/cprof-snap"


class TestConfigFromEnv:
    """环境变量覆盖配置值"""

    @patch.dict(os.environ, {"CPROF_FREQ": "49", "CPROF_CAPACITY_SEC": "1800"})
    def test_freq_from_env(self):
        """CPROF_FREQ 环境变量应覆盖 freq"""
        from cprof.config import Config
        cfg = Config.from_env()
        assert cfg.freq == 49
        assert cfg.capacity_sec == 1800

    @patch.dict(os.environ, {"CPROF_SHM_PATH": "/custom/cprof.ring"})
    def test_shm_path_from_env(self):
        """CPROF_SHM_PATH 环境变量应覆盖 shm_path"""
        from cprof.config import Config
        cfg = Config.from_env()
        assert cfg.shm_path == "/custom/cprof.ring"

    @patch.dict(os.environ, {"CPROF_PID": "1234"})
    def test_pid_from_env(self):
        """CPROF_PID 环境变量应设置 target_pid"""
        from cprof.config import Config
        cfg = Config.from_env()
        assert cfg.target_pid == 1234

    @patch.dict(os.environ, {"CPROF_PID": "invalid"})
    def test_invalid_pid_env(self):
        """非法的 PID 环境变量应使用 None"""
        from cprof.config import Config
        cfg = Config.from_env()
        assert cfg.target_pid is None


class TestConfigFromCLI:
    """CLI 参数覆盖配置值"""

    def test_cli_args_override_defaults(self):
        """CLI 传入的参数字典应覆盖默认值"""
        from cprof.config import Config
        cli_args = {"freq": 49, "capacity_sec": 600, "target_pid": 5678}
        cfg = Config.from_cli(cli_args)
        assert cfg.freq == 49
        assert cfg.capacity_sec == 600
        assert cfg.target_pid == 5678

    def test_cli_partial_override(self):
        """CLI 部分参数应只覆盖指定字段，其余保持默认"""
        from cprof.config import Config
        cli_args = {"freq": 199}
        cfg = Config.from_cli(cli_args)
        assert cfg.freq == 199
        assert cfg.capacity_sec == 3600  # 未覆盖，保持默认

    def test_freq_validation(self):
        """freq 应校验范围：> 0 且 <= 1000"""
        from cprof.config import Config
        with pytest.raises(ValueError, match="freq.*out of range"):
            Config(freq=0)
        with pytest.raises(ValueError, match="freq.*out of range"):
            Config(freq=2000)

    def test_capacity_validation(self):
        """capacity_sec 应校验范围：> 0 且 <= 86400"""
        from cprof.config import Config
        with pytest.raises(ValueError, match="capacity_sec.*out of range"):
            Config(capacity_sec=-1)
        with pytest.raises(ValueError, match="capacity_sec.*out of range"):
            Config(capacity_sec=100000)


class TestConfigPriority:
    """配置优先级: CLI > 环境变量 > 默认值"""

    @patch.dict(os.environ, {"CPROF_FREQ": "49"})
    def test_env_overrides_default(self):
        """环境变量应覆盖默认值"""
        from cprof.config import Config
        cfg = Config.from_env()
        assert cfg.freq == 49

    @patch.dict(os.environ, {"CPROF_FREQ": "49"})
    def test_cli_overrides_env(self):
        """CLI 参数应覆盖环境变量"""
        from cprof.config import Config
        cfg = Config.from_cli({"freq": 199}, use_env=True)
        assert cfg.freq == 199
