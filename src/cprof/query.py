"""查询引擎

提供对环形缓冲区采样数据的查询、聚合和导出功能。

主要功能:
    - 按时间点/时间范围查询
    - 相同调用栈聚合 (count)
    - Top N 调用栈
    - 导出折叠栈 / perf script 格式
"""

import time
from collections import defaultdict
from types import SimpleNamespace
from typing import Dict, List, Optional, Tuple


class QueryEngine:
    """采样数据查询引擎"""

    def __init__(self):
        self._samples: List[SimpleNamespace] = []

    def load(self, samples: List[dict]) -> None:
        """加载采样数据

        Args:
            samples: 采样数据列表，每条包含:
                - timestamp: int (纳秒)
                - pid: int
                - tid: int (可选)
                - stack: tuple[str, ...]
        """
        # 将 dict 转换为对象以便属性访问
        objs = []
        for s in samples:
            obj = SimpleNamespace()
            obj.timestamp = s.get("timestamp", 0)
            obj.pid = s.get("pid", 0)
            obj.tid = s.get("tid", obj.pid)
            obj.stack = tuple(s.get("stack", ()))
            objs.append(obj)
        self._samples = sorted(objs, key=lambda s: s.timestamp)

    def query_by_time(self, timestamp_ns: int) -> List[SimpleNamespace]:
        """查询精确时间点的采样

        Args:
            timestamp_ns: 时间戳 (纳秒)

        Returns:
            匹配该时间戳的采样列表
        """
        return [s for s in self._samples if s.timestamp == timestamp_ns]

    def query_range(self, start_ns: int, end_ns: int) -> List[SimpleNamespace]:
        """查询指定时间范围内的采样 [start_ns, end_ns)

        Args:
            start_ns: 起始时间 (纳秒, 包含)
            end_ns: 结束时间 (纳秒, 不包含)

        Returns:
            时间升序的采样列表
        """
        if start_ns > end_ns:
            start_ns, end_ns = end_ns, start_ns

        results = [
            s for s in self._samples
            if start_ns <= s.timestamp < end_ns
        ]
        return results

    def aggregate(self) -> Dict[str, int]:
        """聚合相同调用栈

        Returns:
            {"func_a;func_b": count, ...}
        """
        counter: Dict[str, int] = defaultdict(int)
        for s in self._samples:
            stack = s.stack if hasattr(s, "stack") else ()
            if isinstance(stack, (tuple, list)):
                key = ";".join(str(f) for f in stack) if stack else "[unknown]"
            else:
                key = str(stack)
            counter[key] += 1
        return dict(counter)

    def top(self, n: int = 10) -> List[Tuple[int, str]]:
        """返回出现次数最多的 N 个调用栈

        Returns:
            [(count, "func_a;func_b"), ...] 按 count 降序排列
        """
        aggregated = self.aggregate()
        sorted_stacks = sorted(aggregated.items(), key=lambda x: x[1], reverse=True)
        return [(count, stack) for stack, count in sorted_stacks[:n]]

    def export_perf_script(self) -> str:
        """导出 perf script 格式文本

        Returns:
            格式化的 perf script 文本
        """
        lines = []
        for i, s in enumerate(self._samples):
            pid = s.pid if hasattr(s, "pid") else 0
            tid = s.tid if hasattr(s, "tid") else pid
            stack = s.stack if hasattr(s, "stack") else ()
            lines.append(f"PID {pid}/{tid}:  Sample {i}")
            for frame in reversed(stack):
                lines.append(f"\t{frame}")
            lines.append("")
        return "\n".join(lines)

    def export_collapsed(self) -> str:
        """导出折叠栈格式

        Returns:
            "func_a;func_b count\\nfunc_a count\\n..."
        """
        aggregated = self.aggregate()
        lines = []
        for stack, count in sorted(aggregated.items(), key=lambda x: x[1], reverse=True):
            lines.append(f"{stack} {count}")
        return "\n".join(lines) + "\n"
