"""守护进程

常驻后台的 Profiling 守护进程。负责:
    - 初始化 RingBuffer 和 Sampler
    - 事件循环 (epoll/signal 驱动)
    - 信号处理 (SIGTERM/SIGINT -> 退出, SIGUSR2 -> 快照)
    - 资源清理
"""

import os
import signal
import time
from pathlib import Path
from typing import Optional

from cprof.config import Config
from cprof.ring_buffer import RingBuffer
from cprof.sampler import Sampler
from cprof.query import QueryEngine


class Daemon:
    """Profiling 守护进程"""

    # 状态常量
    STATE_STOPPED = "stopped"
    STATE_RUNNING = "running"
    STATE_ERROR = "error"

    def __init__(self, config: Config):
        self.config = config
        self.state = self.STATE_STOPPED
        self.sampler: Optional[Sampler] = None
        self.ring_buffer: Optional[RingBuffer] = None
        self._running = False

    def run(self) -> None:
        """启动守护进程"""
        if self.state == self.STATE_RUNNING:
            raise RuntimeError("Daemon is already running")

        # 创建快照目录
        snapshot_dir = Path(self.config.snapshot_dir)
        snapshot_dir.mkdir(parents=True, exist_ok=True)

        # 初始化环形缓冲区
        self.ring_buffer = RingBuffer(
            capacity_sec=self.config.capacity_sec,
            max_stack_depth=self.config.max_stack_depth,
        )

        # 初始化采样器
        self.sampler = Sampler(
            freq=self.config.freq,
            pid=self.config.target_pid,
        )

        self.state = self.STATE_RUNNING
        self._running = True

        try:
            self.sampler.start()
            self._event_loop()
        except KeyboardInterrupt:
            self.stop()
        except PermissionError as e:
            self.state = self.STATE_ERROR
            raise
        except Exception as e:
            self.state = self.STATE_ERROR
            raise

    def stop(self) -> None:
        """停止守护进程"""
        if self.sampler is not None:
            self.sampler.stop()
        self.state = self.STATE_STOPPED
        self._running = False

    def _event_loop(self) -> None:
        """事件主循环 (epoll 等待 perf fd 事件)"""
        if self.sampler is None or self.sampler.fd is None:
            return

        import select
        poll = select.epoll()
        poll.register(self.sampler.fd, select.EPOLLIN)

        while self._running:
            try:
                events = poll.poll(timeout=1.0)
                for fd, event in events:
                    if event & select.EPOLLIN:
                        self._on_sample()
            except InterruptedError:
                continue
            except Exception:
                if self._running:
                    raise

        poll.unregister(self.sampler.fd)
        poll.close()

    def _on_sample(self) -> None:
        """处理一个采样事件 (从 perf ring buffer 读取并写入环形缓冲区)"""
        # 实际实现中, 此处读取 mmap 中的 PERF_SAMPLE 数据
        # MVP: 通过 subprocess 调用 perf 读取 sample
        pass

    def handle_signal(self, signum: int, frame) -> None:
        """信号处理

        - SIGTERM/SIGINT: 优雅退出
        - SIGUSR2: 触发当前缓存快照
        """
        if signum in (signal.SIGTERM, signal.SIGINT):
            self.stop()
        elif signum == signal.SIGUSR2:
            self._dump_snapshot()

    def _dump_snapshot(self) -> Path:
        """将当前环形缓冲区内容写入快照文件

        Returns:
            快照文件路径
        """
        if self.ring_buffer is None:
            return Path(self.config.snapshot_dir) / "empty.snapshot"

        # 获取最近的数据
        now_ns = time.time_ns()
        query_start = now_ns - (self.config.capacity_sec * 1_000_000_000)
        samples = self.ring_buffer.query(query_start, now_ns)

        # 构建快照文件
        snapshot_dir = Path(self.config.snapshot_dir)
        snapshot_dir.mkdir(parents=True, exist_ok=True)

        timestamp = time.strftime("%Y%m%dT%H%M%S")
        snapshot_path = snapshot_dir / f"{timestamp}.collapsed"

        # 写入折叠栈格式
        from collections import defaultdict
        counter = defaultdict(int)
        for s in samples:
            stack_key = ";".join(s.stack) if s.stack else "[unknown]"
            counter[stack_key] += 1

        with open(snapshot_path, "w") as f:
            for stack, count in sorted(counter.items(),
                                       key=lambda x: x[1], reverse=True):
                f.write(f"{stack} {count}\n")

        return snapshot_path

    def cleanup(self) -> None:
        """清理资源: 删除 shm 和 socket 文件"""
        for path in [self.config.shm_path, self.config.socket_path]:
            try:
                os.unlink(path)
            except OSError:
                pass
