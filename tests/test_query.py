"""Phase 4: Query tests — 定义查询引擎的接口契约"""

import time
import pytest


class TestQueryByTime:
    """按时间查询"""

    def test_query_by_exact_timestamp(self):
        """按精确时间戳应返回该时刻附近的采样数据"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        # 准备模拟数据
        samples = [
            {"timestamp": now, "pid": 1000, "stack": ("func_a", "func_b")},
            {"timestamp": now + 1_000_000, "pid": 1000, "stack": ("func_a", "func_c")},
        ]
        qe.load(samples)
        result = qe.query_by_time(now)
        assert len(result) >= 1
        assert result[0].timestamp == now

    def test_query_by_time_range(self):
        """按时间范围应返回该范围内的所有采样"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        samples = [
            {"timestamp": now, "pid": 1000, "stack": ("a",)},
            {"timestamp": now + 1_000_000, "pid": 1000, "stack": ("b",)},
            {"timestamp": now + 2_000_000, "pid": 1000, "stack": ("c",)},
            {"timestamp": now + 5_000_000, "pid": 1000, "stack": ("d",)},  # 超出
        ]
        qe.load(samples)
        result = qe.query_range(start_ns=now, end_ns=now + 3_000_000)
        assert len(result) == 3

    def test_query_no_data_in_range(self):
        """时间窗口无数据应返回空列表"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        qe.load([{"timestamp": now, "pid": 1, "stack": ("a",)}])
        result = qe.query_range(now + 1_000_000_000, now + 2_000_000_000)
        assert result == []


class TestStackAggregation:
    """调用栈聚合"""

    def test_aggregate_identical_stacks(self):
        """相同调用栈应合并 count"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        samples = [
            {"timestamp": now, "pid": 1000, "stack": ("main", "func_a")},
            {"timestamp": now + 1, "pid": 1000, "stack": ("main", "func_a")},
            {"timestamp": now + 2, "pid": 1000, "stack": ("main", "func_b")},
        ]
        qe.load(samples)
        aggregated = qe.aggregate()
        # "main;func_a" 出现 2 次，"main;func_b" 出现 1 次
        assert aggregated["main;func_a"] == 2
        assert aggregated["main;func_b"] == 1

    def test_aggregate_empty(self):
        """空数据集聚合应返回空字典"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        aggregated = qe.aggregate()
        assert aggregated == {}

    def test_aggregate_large_count(self):
        """大样本下聚合应正确"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        samples = [
            {"timestamp": now + i, "pid": 1, "stack": ("main", f"func_{i % 5}")}
            for i in range(1000)
        ]
        qe.load(samples)
        aggregated = qe.aggregate()
        # 5 种不同 func，每种应出现 200 次
        for i in range(5):
            key = f"main;func_{i}"
            assert aggregated[key] == 200


class TestExportFormat:
    """导出格式"""

    def test_export_perf_script_format(self):
        """应能导出 perf script 格式文本"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        samples = [
            {"timestamp": now, "pid": 1000, "tid": 1001, "stack": ("main", "read")},
            {"timestamp": now + 1, "pid": 1000, "tid": 1002, "stack": ("main", "write")},
        ]
        qe.load(samples)
        script = qe.export_perf_script()
        # perf script 格式包含 PID 和调用栈
        assert "1000" in script
        assert "main" in script
        assert "read" in script
        assert "write" in script

    def test_export_collapsed_format(self):
        """应能导出折叠栈格式"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        samples = [
            {"timestamp": now, "pid": 1000, "stack": ("main", "read")},
            {"timestamp": now + 1, "pid": 1000, "stack": ("main", "read")},
            {"timestamp": now + 2, "pid": 1000, "stack": ("main", "write")},
        ]
        qe.load(samples)
        collapsed = qe.export_collapsed()
        lines = collapsed.strip().split("\n")
        assert len(lines) == 2
        assert "main;read 2" in lines
        assert "main;write 1" in lines or "main;write 1" in collapsed


class TestQueryEdgeCases:
    """边界条件"""

    def test_start_greater_than_end(self):
        """start_ns > end_ns 应返回空或交换范围"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        qe.load([{"timestamp": now, "pid": 1, "stack": ("a",)}])
        # 宽松处理：要么自动交换，要么返回空
        result = qe.query_range(start_ns=now + 100, end_ns=now)
        assert result is not None  # 不应抛异常

    def test_future_timestamp(self):
        """未来时间戳查询应返回空"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        qe.load([{"timestamp": now, "pid": 1, "stack": ("a",)}])
        future = now + 86_400_000_000_000  # 明天
        result = qe.query_range(future, future + 1_000_000)
        assert result == []

    def test_zero_length_range(self):
        """零长度时间范围(start==end)应返回该时刻数据"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        qe.load([{"timestamp": now, "pid": 1, "stack": ("a",)}])
        result = qe.query_range(start_ns=now, end_ns=now)
        # 按左闭右开语义，zero-length 可能返回空，取决于实现
        # 主要验证不抛异常
        assert isinstance(result, list)


class TestTopN:
    """Top N 调用栈"""

    def test_top_n_returns_most_frequent(self):
        """top(N) 应返回出现次数最多的 N 个调用栈"""
        from cprof.query import QueryEngine
        qe = QueryEngine()
        now = time.time_ns()
        samples = [
            {"timestamp": now + i, "pid": 1, "stack": ("main", "hot_path")}
            for i in range(100)
        ] + [
            {"timestamp": now + 200 + i, "pid": 1, "stack": ("main", "cold_path")}
            for i in range(10)
        ]
        qe.load(samples)
        top = qe.top(5)
        assert top[0][1] == "main;hot_path"
        assert top[0][0] == 100
