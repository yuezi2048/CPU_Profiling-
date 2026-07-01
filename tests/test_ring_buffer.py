"""Phase 2: RingBuffer tests — 定义环形缓冲区数据结构的接口契约"""

import time
import struct
import pytest

# 这些测试先写接口期望，ring_buffer.py 尚不存在，初始会 FAIL


class TestRingBufferCreation:
    """环形缓冲区创建"""

    def test_create_with_capacity(self):
        """创建指定容量的 RingBuffer，应以秒为单位接受容量"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)  # 保留 60 秒
        assert rb.capacity_sec == 60
        assert rb.size == 0  # 初始为空

    def test_create_with_custom_slot_size(self):
        """创建时可指定每个 slot 的最大栈深度"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60, max_stack_depth=64)
        assert rb.max_stack_depth == 64

    def test_default_slot_size(self):
        """默认 max_stack_depth 应为 128"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        assert rb.max_stack_depth == 128


class TestRingBufferAppendAndQuery:
    """append 与 query 操作"""

    def test_append_and_query_single(self):
        """append 一条记录后，query 应能返回该记录"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        t = time.time_ns()
        rb.append(t, pid=1000, tid=1000, stack=["func_a", "func_b", "func_c"])
        results = rb.query(t - 1, t + 1)
        assert len(results) == 1
        assert results[0].pid == 1000
        assert results[0].stack == ("func_a", "func_b", "func_c")

    def test_append_multiple_entries(self):
        """append 多条记录后，query 应返回所有匹配的记录"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        now = time.time_ns()
        for i in range(10):
            rb.append(now + i * 1_000_000, pid=1000, tid=1000, stack=[f"func_{i}"])
        results = rb.query(now, now + 20_000_000)
        assert len(results) == 10

    def test_query_empty_buffer(self):
        """空缓冲区 query 应返回空列表"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        results = rb.query(0, time.time_ns())
        assert results == []

    def test_query_outside_time_range(self):
        """query 时间窗口无数据应返回空列表"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        now = time.time_ns()
        rb.append(now, pid=1, tid=1, stack=["main"])
        results = rb.query(now + 1_000_000_000, now + 2_000_000_000)  # 未来的时间
        assert results == []

    def test_query_time_order(self):
        """query 返回结果应按时间升序排列"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        now = time.time_ns()
        # 乱序插入
        rb.append(now + 3_000_000, pid=1, tid=1, stack=["c"])
        rb.append(now + 1_000_000, pid=1, tid=1, stack=["a"])
        rb.append(now + 2_000_000, pid=1, tid=1, stack=["b"])
        results = rb.query(now, now + 10_000_000)
        # 验证时间升序
        timestamps = [r.timestamp for r in results]
        assert timestamps == sorted(timestamps)

    def test_query_exact_time_boundary(self):
        """query 边界应包含 start_ns 但不包含 end_ns（左闭右开）"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        now = time.time_ns()
        rb.append(now, pid=1, tid=1, stack=["boundary"])
        # 精确匹配 start 应返回
        results = rb.query(now, now + 1)
        assert len(results) == 1
        # end 边界不应包含
        results = rb.query(now + 1, now + 10)
        assert len(results) == 0


class TestRingBufferOverwrite:
    """环形缓冲区覆盖行为"""

    def test_overwrite_oldest_when_full(self):
        """缓冲区满时应自动覆盖最旧的数据"""
        from cprof.ring_buffer import RingBuffer
        # 容量很小：保留 3 秒，99 Hz ≈ 297 slots
        rb = RingBuffer(capacity_sec=3, max_stack_depth=16)
        now = time.time_ns()
        # 写入足够多的数据触发覆盖
        for i in range(600):
            rb.append(now + i * 1_000_000, pid=1, tid=1, stack=[f"func_{i}"])
        # 最旧的数据应该已不可查
        old_results = rb.query(now, now + 500_000)
        assert len(old_results) == 0

    def test_newer_data_available_after_overwrite(self):
        """覆盖发生后，最新的数据应仍可查询"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=3, max_stack_depth=16)
        now = time.time_ns()
        for i in range(600):
            rb.append(now + i * 1_000_000, pid=1, tid=1, stack=[f"func_{i}"])
        # 最新的数据应在
        newest_start = now + 590_000_000
        new_results = rb.query(newest_start, now + 600_000_000)
        assert len(new_results) > 0


class TestRingBufferSlotFormat:
    """Slot 数据格式验证"""

    def test_slot_contains_timestamp(self):
        """每个 slot 应包含精确的纳秒级时间戳"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        t = 1234567890000000000  # 固定时间戳
        rb.append(t, pid=1, tid=1, stack=["main"])
        result = rb.query(t, t + 1)[0]
        assert result.timestamp == t

    def test_slot_contains_pid_tid(self):
        """每个 slot 应包含 pid 和 tid"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        rb.append(1000, pid=8888, tid=8889, stack=["main"])
        result = rb.query(1000, 1001)[0]
        assert result.pid == 8888
        assert result.tid == 8889

    def test_slot_contains_stack_tuple(self):
        """每个 slot 的 stack 应为 tuple of str"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        stack = ["level1", "level2", "level3"]
        rb.append(1000, pid=1, tid=1, stack=stack)
        result = rb.query(1000, 1001)[0]
        assert isinstance(result.stack, tuple)
        assert result.stack == ("level1", "level2", "level3")


class TestRingBufferEdgeCases:
    """边界条件"""

    def test_append_empty_stack(self):
        """空调用栈应被接受（idle / unknown）"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        rb.append(time.time_ns(), pid=1, tid=1, stack=[])
        results = rb.query(0, time.time_ns() + 1_000_000)
        assert len(results) == 1
        assert results[0].stack == ()

    def test_append_max_depth_stack(self):
        """调用栈深度达到 max_stack_depth 时应被截断"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60, max_stack_depth=4)
        deep_stack = [f"func_{i}" for i in range(20)]
        rb.append(time.time_ns(), pid=1, tid=1, stack=deep_stack)
        results = rb.query(0, time.time_ns() + 1_000_000)
        assert len(results[0].stack) == 4

    def test_reset_clears_buffer(self):
        """reset 应清空所有数据，size 归零"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        now = time.time_ns()
        for i in range(10):
            rb.append(now + i * 1_000_000, pid=1, tid=1, stack=[f"func_{i}"])
        rb.reset()
        assert rb.size == 0
        results = rb.query(0, now + 10_000_000)
        assert results == []

    def test_concurrent_property(self):
        """环形缓冲区应设计为 mmap 兼容（属性检查）"""
        from cprof.ring_buffer import RingBuffer
        rb = RingBuffer(capacity_sec=60)
        # 验证存在 mmap 相关属性
        assert hasattr(rb, 'shm_path')
        assert hasattr(rb, 'mmap')
