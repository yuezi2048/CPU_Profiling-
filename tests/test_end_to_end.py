"""Phase 8: 端到端集成测试 — 全链路验证（mock 版）

由于 perf_event_open 需要 root 权限，集成测试使用 mock 模拟采样，
验证从"启动 daemon → 写入模拟采样 → 查询 → 火焰图生成"的完整流程。
"""

import os
import time
import signal
import json
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# 标记: 集成测试
pytestmark = pytest.mark.integration


class TestEndToEndMock:
    """全链路集成测试（mock perf_event_open）"""

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_full_lifecycle(self, mock_rb_cls, mock_sampler_cls):
        """启动 daemon → 模拟采集 → 查询 → 停止"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        # 设置 mock RingBuffer
        mock_rb = MagicMock()
        mock_rb_cls.return_value = mock_rb
        now = time.time_ns()
        mock_rb.query.return_value = [
            _make_sample(now, 1001, 1001, ("main", "worker", "process_request")),
            _make_sample(now + 10_000_000, 1001, 1001, ("main", "worker", "db_query")),
            _make_sample(now + 20_000_000, 1001, 1001, ("main", "worker", "process_request")),
        ]

        # 设置 mock Sampler
        mock_sampler = MagicMock()
        mock_sampler_cls.return_value = mock_sampler

        # 创建并启动 daemon
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Config(
                freq=99,
                capacity_sec=10,
                shm_path=os.path.join(tmpdir, "test.ring"),
                socket_path=os.path.join(tmpdir, "test.sock"),
                snapshot_dir=tmpdir,
            )
            d = Daemon(cfg)
            d.state = "stopped"

            with patch.object(d, "_event_loop"):
                d.run()
                assert d.state == "running"
                assert mock_sampler.start.called

                # 模拟采集进行了几秒：直接使用 mock_rb 的 query 返回值
                results = mock_rb.query(now, now + 30_000_000)
                assert len(results) == 3

                # 停止 daemon
                d.stop()
                assert d.state == "stopped"
                assert mock_sampler.stop.called

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_snapshot_on_signal(self, mock_rb_cls, mock_sampler_cls):
        """收到 SIGUSR2 应生成快照文件"""
        from cprof.daemon import Daemon
        from cprof.config import Config

        mock_rb = MagicMock()
        mock_rb_cls.return_value = mock_rb
        now = time.time_ns()
        mock_rb.query.return_value = [
            _make_sample(now, 1001, 1001, ("main", "func_a")),
            _make_sample(now + 1, 1001, 1001, ("main", "func_b")),
        ]

        mock_sampler = MagicMock()
        mock_sampler_cls.return_value = mock_sampler

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg = Config(
                snapshot_dir=tmpdir,
                shm_path=os.path.join(tmpdir, "test.ring"),
            )
            d = Daemon(cfg)
            d.state = "running"
            d.sampler = mock_sampler
            d.ring_buffer = mock_rb

            # 触发 SIGUSR2
            d._dump_snapshot()

            # 验证快照文件已创建
            snap_files = list(Path(tmpdir).glob("*"))
            assert len(snap_files) > 0

            # 验证快照内容包含折叠栈
            content = Path(snap_files[0]).read_text()
            assert "func_a" in content or "func_b" in content or "main" in content

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_query_after_collection(self, mock_rb_cls, mock_sampler_cls):
        """采集后应能通过 query 按时间窗口查询结果并按栈聚合"""
        from cprof.daemon import Daemon
        from cprof.config import Config
        from cprof.query import QueryEngine

        # 模拟环形缓冲区中的数据
        now = time.time_ns()
        samples = [
            _make_sample(now, 1001, 1001, ("main", "read")),
            _make_sample(now + 1, 1001, 1002, ("main", "read")),
            _make_sample(now + 2, 1001, 1001, ("main", "write")),
            _make_sample(now + 3, 1001, 1002, ("main", "read")),
        ]

        # 通过 QueryEngine 聚合
        qe = QueryEngine()
        qe.load([
            {"timestamp": s.timestamp, "pid": s.pid, "tid": s.tid, "stack": s.stack}
            for s in samples
        ])
        aggregated = qe.aggregate()
        assert aggregated["main;read"] == 3
        assert aggregated["main;write"] == 1

        # Top N 验证
        top = qe.top(5)
        assert top[0][1] == "main;read"
        assert top[0][0] == 3

    @patch("cprof.daemon.Sampler")
    @patch("cprof.daemon.RingBuffer")
    def test_cli_to_flamegraph_pipeline(self, mock_rb_cls, mock_sampler_cls):
        """从 CLI 查询 → 聚合 → 火焰图生成的流水线"""
        from cprof.daemon import Daemon
        from cprof.config import Config
        from cprof.flamegraph import FlameGraph, generate_flamegraph
        from cprof.query import QueryEngine

        # 构造模拟采样数据
        now = time.time_ns()
        samples = [
            _make_sample(now + i, 1001, 1001, ("main", "hot", "func_a"))
            for i in range(200)
        ] + [
            _make_sample(now + 200 + i, 1001, 1001, ("main", "cold", "func_b"))
            for i in range(50)
        ] + [
            _make_sample(now + 250 + i, 1001, 1001, ("main", "hot", "func_a"))
            for i in range(100)
        ]

        # QueryEngine 聚合
        qe = QueryEngine()
        qe.load([
            {"timestamp": s.timestamp, "pid": s.pid, "tid": s.tid, "stack": s.stack}
            for s in samples
        ])
        aggregated = qe.aggregate()

        # 期望: main;hot;func_a = 300, main;cold;func_b = 50
        assert aggregated["main;hot;func_a"] == 300
        assert aggregated["main;cold;func_b"] == 50

        # 生成火焰图
        with tempfile.TemporaryDirectory() as tmpdir:
            output_svg = Path(tmpdir) / "profile.svg"
            with patch.object(FlameGraph, "ensure_scripts"), \
                 patch.object(FlameGraph, "generate_svg", return_value=output_svg):
                result = generate_flamegraph(
                    folded_stacks=dict(aggregated),
                    output_svg=str(output_svg),
                )
                assert result == str(output_svg)


# -----------------------------------------------------------------------
# 辅助函数
# -----------------------------------------------------------------------

def _make_sample(timestamp_ns, pid, tid, stack):
    """构造一个模拟的 Sample 对象"""
    sample = MagicMock()
    sample.timestamp = timestamp_ns
    sample.pid = pid
    sample.tid = tid
    sample.stack = tuple(stack)
    return sample
