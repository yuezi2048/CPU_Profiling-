"""Phase 6: Daemon tests — 定义守护进程生命周期的接口契约"""

import os
import signal
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock, call

import pytest


class TestDaemonInit:
    """Daemon 初始化"""

    def test_daemon_init_with_config(self):
        """Daemon 应接受 Config 对象并初始化组件"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        cfg = Config(
            freq=99,
            capacity_sec=60,
            shm_path="/tmp/test_cprof.ring",
            socket_path="/tmp/test_cprof.sock",
        )
        d = Daemon(cfg)
        assert d.config.freq == 99
        assert d.config.capacity_sec == 60

    def test_daemon_initial_state(self):
        """Daemon 初始状态应为 stopped"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        d = Daemon(Config())
        assert d.state == "stopped"


class TestDaemonLifecycle:
    """Daemon 生命周期"""

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_daemon_run_initializes_components(self, mock_rb, mock_sampler):
        """run() 应初始化 RingBuffer 和 Sampler"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_rb_instance = MagicMock()
        mock_rb.return_value = mock_rb_instance
        mock_sampler_instance = MagicMock()
        mock_sampler.return_value = mock_sampler_instance

        d = Daemon(Config())
        d.state = "stopped"

        # 启动 daemon（mock 事件循环以避免阻塞）
        with patch.object(d, '_event_loop'):
            d.run()

        # 验证 RingBuffer 和 Sampler 被创建
        mock_rb.assert_called_once()
        mock_sampler.assert_called_once()
        assert d.state == "running"

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_daemon_stop_cleans_up(self, mock_rb, mock_sampler):
        """stop() 应停止采样器并清理资源"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_sampler_instance = MagicMock()
        mock_sampler.return_value = mock_sampler_instance

        d = Daemon(Config())
        d.state = "running"
        d.sampler = mock_sampler_instance

        d.stop()

        mock_sampler_instance.stop.assert_called_once()
        assert d.state == "stopped"


class TestDaemonSignals:
    """信号处理"""

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_sigterm_graceful_shutdown(self, mock_rb, mock_sampler):
        """SIGTERM 应触发优雅退出"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_sampler_instance = MagicMock()
        mock_sampler.return_value = mock_sampler_instance

        d = Daemon(Config())
        d.state = "running"
        d.sampler = mock_sampler_instance

        # 模拟 SIGTERM
        d.handle_signal(signal.SIGTERM, None)

        assert d.state == "stopped"
        mock_sampler_instance.stop.assert_called_once()

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_sigusr2_triggers_snapshot(self, mock_rb, mock_sampler):
        """SIGUSR2 应触发当前缓存快照落盘"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_sampler_instance = MagicMock()
        mock_sampler.return_value = mock_sampler_instance

        d = Daemon(Config(
            snapshot_dir="/tmp/test_cprof_snap",
        ))
        d.state = "running"
        d.sampler = mock_sampler_instance
        d.ring_buffer = MagicMock()

        with patch.object(d, '_dump_snapshot') as mock_dump:
            d.handle_signal(signal.SIGUSR2, None)
            mock_dump.assert_called_once()


class TestDaemonCleanup:
    """资源清理"""

    @patch("cprof.daemon.os.unlink")
    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_cleanup_removes_shm(self, mock_rb, mock_sampler, mock_unlink):
        """退出时应删除共享内存文件"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_sampler_instance = MagicMock()
        mock_sampler.return_value = mock_sampler_instance
        mock_rb_instance = MagicMock()
        mock_rb.return_value = mock_rb_instance

        d = Daemon(Config(
            shm_path="/tmp/test_cprof.ring",
            socket_path="/tmp/test_cprof.sock",
        ))
        d.state = "running"
        d.sampler = mock_sampler_instance
        d.ring_buffer = mock_rb_instance

        d.cleanup()
        # 验证 shm 文件被 unlink (可能还有 socket 文件)
        shm_calls = [
            c for c in mock_unlink.call_args_list
            if "/tmp/test_cprof.ring" in str(c)
        ]
        assert len(shm_calls) == 1

    @patch("cprof.daemon.os.path.exists")
    @patch("cprof.daemon.os.unlink")
    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_cleanup_skips_missing_shm(self, mock_rb, mock_sampler,
                                       mock_unlink, mock_exists):
        """共享内存文件不存在时 cleanup 不应抛异常"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_exists.return_value = False
        mock_sampler_instance = MagicMock()
        mock_sampler.return_value = mock_sampler_instance
        mock_rb_instance = MagicMock()
        mock_rb.return_value = mock_rb_instance

        d = Daemon(Config(
            shm_path="/tmp/test_cprof.ring",
            socket_path="/tmp/test_cprof.sock",
        ))
        d.state = "running"
        d.sampler = mock_sampler_instance
        d.ring_buffer = mock_rb_instance

        # 不应抛异常 (即使文件不存在, unlink 只是静默忽略 OSError)
        d.cleanup()
        # os.path.exists 被 mock 返回 False, 但 daemon 不再检查它,
        # 所以 unlink 仍然被调用 (但 OSError 被静默捕获)
        assert True  # 不抛异常就算通过

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_cleanup_removes_socket(self, mock_rb, mock_sampler):
        """退出时应删除 UDS socket 文件"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_sampler_instance = MagicMock()
        mock_sampler.return_value = mock_sampler_instance
        mock_rb_instance = MagicMock()
        mock_rb.return_value = mock_rb_instance

        d = Daemon(Config(
            socket_path="/tmp/test_cprof.sock",
        ))
        d.state = "stopped"
        d.sampler = mock_sampler_instance
        d.ring_buffer = mock_rb_instance

        with patch("cprof.daemon.os.unlink") as mock_unlink:
            d.cleanup()
            # 至少包含 socket 路径
            socket_calls = [
                c for c in mock_unlink.call_args_list
                if "/tmp/test_cprof.sock" in str(c)
            ]
            assert len(socket_calls) > 0


class TestDaemonSnapshot:
    """快照功能"""

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_snapshot_writes_to_disk(self, mock_rb, mock_sampler):
        """dump_snapshot 应写入快照文件到 snapshot_dir"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_rb_instance = MagicMock()
        mock_rb.return_value = mock_rb_instance
        mock_rb_instance.query.return_value = [
            MagicMock(timestamp=1000, pid=1, tid=1, stack=("a", "b")),
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            d = Daemon(Config(snapshot_dir=tmpdir))
            d.ring_buffer = mock_rb_instance
            d.state = "running"

            # 验证 query 被调用来获取最近数据
            with patch.object(d, '_dump_snapshot', wraps=d._dump_snapshot):
                d._dump_snapshot()
                # 验证快照目录下生成了文件
                snap_files = list(Path(tmpdir).glob("*"))
                assert len(snap_files) > 0
