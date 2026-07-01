"""UDS 客户端封装 — 与 cprof 守护进程通信"""

import json
import socket
from typing import Optional


class ProfilerClient:
    """cprof 守护进程的 UDS 客户端"""

    def __init__(self, socket_path: str = "/tmp/cprof.sock"):
        self.socket_path = socket_path

    def _send(self, request: str) -> str:
        """发送请求并接收响应

        Args:
            request: 请求字符串 (如 "STATUS", "QUERY?from=...&to=...")

        Returns:
            响应文本
        """
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(5.0)
        try:
            sock.connect(self.socket_path)
            sock.sendall(request.encode("utf-8"))
            response = sock.recv(65536).decode("utf-8")
            return response
        except (FileNotFoundError, ConnectionRefusedError, socket.timeout):
            return "ERROR: profiler not running"
        except Exception as e:
            return f"ERROR: {e}"
        finally:
            sock.close()

    def status(self) -> dict:
        """查询 profiler 状态

        Returns:
            状态字典, 包含 state / uptime / pid 等字段
        """
        resp = self._send("STATUS")
        try:
            return json.loads(resp)
        except (json.JSONDecodeError, TypeError):
            return {"state": "unknown", "raw": resp}

    def stop(self) -> str:
        """停止 profiler"""
        return self._send("STOP")

    def query(self, from_time: str, to_time: str) -> str:
        """查询指定时间范围内的采样数据

        Args:
            from_time: 起始时间 (ISO 格式或 HH:MM:SS)
            to_time: 结束时间

        Returns:
            折叠栈文本
        """
        return self._send(f"QUERY?from={from_time}&to={to_time}")

    def flamegraph(self, from_time: str, to_time: str,
                   output: str = "flamegraph.svg") -> str:
        """生成火焰图

        Args:
            from_time: 起始时间
            to_time: 结束时间
            output: SVG 输出路径

        Returns:
            SVG 路径或错误信息
        """
        return self._send(
            f"FLAMEGRAPH?from={from_time}&to={to_time}&output={output}"
        )
