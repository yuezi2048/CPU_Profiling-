"""Unix Domain Socket 控制接口

提供本机控制通道:
    - QUERY?from=NS&to=NS → 返回折叠栈文本
    - STATUS → 返回 JSON 状态
    - STOP → 停止守护进程
    - FLAMEGRAPH?from=NS&to=NS → 生成 SVG 并返回路径
"""

import json
import os
import socket
import threading
from typing import Callable, Optional


class Server:
    """UDS 控制服务器"""

    def __init__(self, socket_path: str):
        self.socket_path = socket_path
        self._server_socket: Optional[socket.socket] = None
        self._handlers: dict = {}
        self._running = False

    def register_handler(self, command: str,
                         handler: Callable[[str], str]) -> None:
        """注册命令处理器

        Args:
            command: 命令名 (如 QUERY, STATUS, STOP)
            handler: 处理函数, 接收参数字符串, 返回响应文本
        """
        self._handlers[command.upper()] = handler

    def start(self) -> None:
        """启动 UDS 服务器 (非阻塞线程)"""
        if self._running:
            return

        # 删除旧的 socket 文件
        if os.path.exists(self.socket_path):
            os.unlink(self.socket_path)

        self._server_socket = socket.socket(
            socket.AF_UNIX, socket.SOCK_STREAM
        )
        self._server_socket.bind(self.socket_path)
        self._server_socket.listen(5)
        self._server_socket.settimeout(1.0)
        self._running = True

        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """停止服务器"""
        self._running = False
        if self._server_socket:
            self._server_socket.close()
            self._server_socket = None

    def _serve(self) -> None:
        """服务器主循环"""
        while self._running:
            try:
                conn, _ = self._server_socket.accept()
                data = conn.recv(4096).decode("utf-8").strip()
                response = self._dispatch(data)
                conn.sendall(response.encode("utf-8"))
                conn.close()
            except socket.timeout:
                continue
            except OSError:
                if self._running:
                    raise

    def _dispatch(self, request: str) -> str:
        """分发请求到对应处理器

        Args:
            request: 请求字符串, 格式 "COMMAND?args"

        Returns:
            响应文本
        """
        if not request:
            return "ERROR: empty request"

        parts = request.split("?", 1)
        command = parts[0].upper()
        args = parts[1] if len(parts) > 1 else ""

        handler = self._handlers.get(command)
        if handler is None:
            return f"ERROR: unknown command '{command}'"

        return handler(args)


def uds_client(socket_path: str, request: str) -> str:
    """UDS 客户端辅助函数

    Args:
        socket_path: UDS 路径
        request: 请求字符串

    Returns:
        响应文本
    """
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(5.0)
    try:
        sock.connect(socket_path)
        sock.sendall(request.encode("utf-8"))
        response = sock.recv(65536).decode("utf-8")
        return response
    finally:
        sock.close()
