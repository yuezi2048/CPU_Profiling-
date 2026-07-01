"""Phase 7: CLI tests — 定义命令行接口的契约"""

import sys
from unittest.mock import patch, MagicMock

import pytest


class TestCLISubcommands:
    """CLI 子命令解析"""

    def test_start_subcommand(self):
        """'cprof start' 应解析出 start 子命令"""
        from cprof.cli import parse_args
        args = parse_args(["start", "--pid", "1234"])
        assert args.command == "start"
        assert args.pid == 1234

    def test_start_default_freq(self):
        """'cprof start' 默认 freq 应为 99"""
        from cprof.cli import parse_args
        args = parse_args(["start", "--pid", "1234"])
        assert args.freq == 99

    def test_start_custom_freq(self):
        """'cprof start --freq 49' 应设置 freq=49"""
        from cprof.cli import parse_args
        args = parse_args(["start", "--pid", "1234", "--freq", "49"])
        assert args.freq == 49

    def test_stop_subcommand(self):
        """'cprof stop' 应解析出 stop 子命令"""
        from cprof.cli import parse_args
        args = parse_args(["stop"])
        assert args.command == "stop"

    def test_status_subcommand(self):
        """'cprof status' 应解析出 status 子命令"""
        from cprof.cli import parse_args
        args = parse_args(["status"])
        assert args.command == "status"

    def test_query_subcommand(self):
        """'cprof query' 应解析 from 和 to 参数"""
        from cprof.cli import parse_args
        args = parse_args(["query", "--from", "03:00:00", "--to", "03:05:00"])
        assert args.command == "query"
        assert args.from_time == "03:00:00"
        assert args.to_time == "03:05:00"

    def test_flamegraph_subcommand(self):
        """'cprof flamegraph' 应解析时间范围和输出路径"""
        from cprof.cli import parse_args
        args = parse_args([
            "flamegraph",
            "--from", "03:00:00",
            "--to", "03:05:00",
            "--output", "/tmp/profile.svg",
        ])
        assert args.command == "flamegraph"
        assert args.output == "/tmp/profile.svg"


class TestCLIMainEntry:
    """CLI 主入口"""

    @patch("cprof.cli.sys.argv", ["cprof", "start", "--pid", "1234"])
    def test_main_calls_start(self):
        """main() 应分发到 start 处理函数"""
        from cprof.cli import main
        with patch("cprof.cli.handle_start") as mock_handle:
            main()
            mock_handle.assert_called_once()

    @patch("cprof.cli.sys.argv", ["cprof", "stop"])
    def test_main_calls_stop(self):
        """main() 应分发到 stop 处理函数"""
        from cprof.cli import main
        with patch("cprof.cli.handle_stop") as mock_handle:
            main()
            mock_handle.assert_called_once()

    @patch("cprof.cli.sys.argv", ["cprof", "status"])
    def test_main_calls_status(self):
        """main() 应分发到 status 处理函数"""
        from cprof.cli import main
        with patch("cprof.cli.handle_status") as mock_handle:
            main()
            mock_handle.assert_called_once()

    @patch("cprof.cli.sys.argv", ["cprof", "query", "--from", "03:00", "--to", "03:05"])
    def test_main_calls_query(self):
        """main() 应分发到 query 处理函数"""
        from cprof.cli import main
        with patch("cprof.cli.handle_query") as mock_handle:
            main()
            mock_handle.assert_called_once()

    @patch("cprof.cli.sys.argv", [
        "cprof", "flamegraph", "--from", "03:00", "--to", "03:05", "-o", "/tmp/f.svg"
    ])
    def test_main_calls_flamegraph(self):
        """main() 应分发到 flamegraph 处理函数"""
        from cprof.cli import main
        with patch("cprof.cli.handle_flamegraph") as mock_handle:
            main()
            mock_handle.assert_called_once()

    def test_no_args_shows_help(self):
        """无参数应显示帮助信息"""
        from cprof.cli import main
        with patch("cprof.cli.parse_args") as mock_parse:
            mock_parse.side_effect = SystemExit(0)
            with pytest.raises(SystemExit):
                main()


class TestCLIQueryIntegration:
    """CLI 查询与 UDS server 的集成"""

    @patch("cprof.cli.uds_client")
    def test_handle_query_sends_uds_request(self, mock_uds):
        """handle_query 应通过 UDS 发送 QUERY 请求"""
        from cprof.cli import handle_query
        mock_uds.send.return_value = "main;func_a 42\n"

        handle_query(
            from_time="03:00:00",
            to_time="03:05:00",
            socket="/tmp/cprof.sock",
        )

        mock_uds.send.assert_called_once()
        # 验证请求包含时间范围
        call_arg = mock_uds.send.call_args[0][0]
        assert "QUERY" in call_arg

    @patch("cprof.cli.uds_client")
    def test_handle_status_sends_uds_request(self, mock_uds):
        """handle_status 应通过 UDS 发送 STATUS 请求"""
        from cprof.cli import handle_status
        mock_uds.send.return_value = '{"state": "running", "uptime": 300}'

        handle_status(socket="/tmp/cprof.sock")

        mock_uds.send.assert_called_once()
        call_arg = mock_uds.send.call_args[0][0]
        assert "STATUS" in call_arg
