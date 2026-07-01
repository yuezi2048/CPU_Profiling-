"""配置管理模块

支持多层级配置覆盖:
    CLI 参数 > 环境变量 > 默认值

环境变量前缀: CPROF_
"""

import os
import dataclasses
from typing import Optional


@dataclasses.dataclass
class Config:
    """cprof 守护进程配置

    Attributes:
        freq: 采样频率 (Hz), 默认 99, 范围 [1, 1000]
        capacity_sec: 环形缓冲区保留时长 (秒), 默认 3600 (1 小时), 范围 [1, 86400]
        target_pid: 目标进程 PID, None 表示全系统采样
        shm_path: 共享内存文件路径
        socket_path: Unix Domain Socket 路径
        snapshot_dir: 快照落盘目录
        max_stack_depth: 最大调用栈深度
    """
    freq: int = 99
    capacity_sec: int = 3600
    target_pid: Optional[int] = None
    shm_path: str = "/dev/shm/cprof.ring"
    socket_path: str = "/tmp/cprof.sock"
    snapshot_dir: str = "/tmp/cprof-snap"
    max_stack_depth: int = 128

    def __post_init__(self):
        """创建后校验参数"""
        if not 1 <= self.freq <= 1000:
            raise ValueError(
                f"freq out of range: {self.freq}, expected [1, 1000]"
            )
        if not 1 <= self.capacity_sec <= 86400:
            raise ValueError(
                f"capacity_sec out of range: {self.capacity_sec}, expected [1, 86400]"
            )

    @classmethod
    def from_env(cls) -> "Config":
        """从环境变量构造 Config，缺失字段使用默认值"""
        kwargs = {}

        freq = os.environ.get("CPROF_FREQ")
        if freq is not None:
            kwargs["freq"] = int(freq)

        cap = os.environ.get("CPROF_CAPACITY_SEC")
        if cap is not None:
            kwargs["capacity_sec"] = int(cap)

        shm = os.environ.get("CPROF_SHM_PATH")
        if shm is not None:
            kwargs["shm_path"] = shm

        sock = os.environ.get("CPROF_SOCKET_PATH")
        if sock is not None:
            kwargs["socket_path"] = sock

        snap = os.environ.get("CPROF_SNAPSHOT_DIR")
        if snap is not None:
            kwargs["snapshot_dir"] = snap

        pid = os.environ.get("CPROF_PID")
        if pid is not None:
            try:
                kwargs["target_pid"] = int(pid)
            except (ValueError, TypeError):
                kwargs["target_pid"] = None

        return cls(**kwargs)

    @classmethod
    def from_cli(cls, cli_args: dict, use_env: bool = False) -> "Config":
        """从 CLI 参数构造 Config

        Args:
            cli_args: CLI 解析出的参数字典 (仅包含要覆盖的字段)
            use_env: 是否先加载环境变量再被 CLI 覆盖

        Priority: cli_args > env (如果 use_env=True) > defaults
        """
        if use_env:
            cfg = cls.from_env()
            base = dataclasses.asdict(cfg)
        else:
            base = {}

        # CLI 参数覆盖 (只覆盖显式传入的字段)
        for key, value in cli_args.items():
            if value is not None and key in {
                "freq", "capacity_sec", "target_pid",
                "shm_path", "socket_path", "snapshot_dir",
                "max_stack_depth",
            }:
                base[key] = value

        return cls(**base)
