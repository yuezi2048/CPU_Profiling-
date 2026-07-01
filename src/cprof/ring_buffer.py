"""环形缓冲区

基于列表的固定大小环形缓冲区。每个 slot 存储一条采样记录:
    - timestamp: int (纳秒)
    - pid: int
    - tid: int
    - stack: tuple[str, ...] (调用栈)

当缓冲区满时自动覆盖最旧数据。
Query 遵循左闭右开区间 [start_ns, end_ns)。
"""

import struct
import time
from collections import namedtuple
from typing import List, Optional, Tuple

# 采样记录的数据结构
Sample = namedtuple("Sample", ["timestamp", "pid", "tid", "stack"])


class RingBuffer:
    """基于列表的固定大小环形缓冲区（mmap 兼容接口）"""

    def __init__(self, capacity_sec: int = 3600, max_stack_depth: int = 128):
        self.capacity_sec = capacity_sec
        self.max_stack_depth = max_stack_depth

        # 估算 slot 数: 以 99 Hz 计每秒约 99 个采样
        self._max_slots = capacity_sec * 99
        self._buffer: List[Optional[Sample]] = [None] * self._max_slots
        self._head = 0  # 下一个写入位置
        self._size = 0  # 有效记录数

        # mmap 兼容接口 (后续可替换为真实的 mmap 实现)
        self.shm_path = "/dev/shm/cprof.ring"
        self.mmap = None

    @property
    def size(self) -> int:
        """当前有效记录数"""
        return self._size

    def append(self, timestamp_ns: int, pid: int, tid: int, stack: list) -> None:
        """追加一条采样记录

        Args:
            timestamp_ns: 时间戳 (纳秒)
            pid: 进程 ID
            tid: 线程 ID
            stack: 调用栈列表 (自动截断到 max_stack_depth)
        """
        # 截断过深的调用栈
        if len(stack) > self.max_stack_depth:
            stack = stack[:self.max_stack_depth]

        sample = Sample(
            timestamp=timestamp_ns,
            pid=pid,
            tid=tid,
            stack=tuple(stack),
        )

        self._buffer[self._head] = sample
        self._head = (self._head + 1) % self._max_slots

        if self._size < self._max_slots:
            self._size += 1

    def query(self, start_ns: int, end_ns: int) -> List[Sample]:
        """查询指定时间范围内的采样记录 [start_ns, end_ns)

        Args:
            start_ns: 起始时间 (纳秒, 包含)
            end_ns: 结束时间 (纳秒, 不包含)

        Returns:
            按时间升序排列的采样记录列表
        """
        if self._size == 0 or start_ns >= end_ns:
            return []

        # 确定遍历的起始和结束位置
        if self._size < self._max_slots:
            # 未满: 从 0 到 _head
            tail = 0
            head = self._head
        else:
            # 已满: 从 _head 到 _head (绕一圈)
            tail = self._head
            head = self._head  # 绕一圈回到自己
            head = (head + self._max_slots - 1) % self._max_slots

        results = []
        if self._size < self._max_slots:
            # 线性遍历
            for i in range(tail, head):
                s = self._buffer[i]
                if s is not None and start_ns <= s.timestamp < end_ns:
                    results.append(s)
        else:
            # 环形遍历, 从 tail 开始走一圈
            for offset in range(self._max_slots):
                idx = (tail + offset) % self._max_slots
                s = self._buffer[idx]
                if s is not None and start_ns <= s.timestamp < end_ns:
                    results.append(s)

        # 按时间升序排列
        results.sort(key=lambda x: x.timestamp)
        return results

    def reset(self) -> None:
        """清空所有数据"""
        self._buffer = [None] * self._max_slots
        self._head = 0
        self._size = 0
