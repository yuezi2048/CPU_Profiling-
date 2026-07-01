"""CLI 命令行入口

子命令:
    start      启动 profiler 守护进程
    stop       停止守护进程
    status     查看运行状态
    query      查询采样数据
    flamegraph 生成火焰图

使用:
    cprof start --pid 1234 --freq 99
    cprof stop
    cprof status
    cprof query --from 03:00 --to 03:05
    cprof flamegraph --from 03:00 --to 03:05 -o profile.svg
"""

import argparse
import sys


def parse_args(argv: list = None) -> argparse.Namespace:
    """解析命令行参数

    Args:
        argv: 命令行参数列表 (默认 sys.argv[1:])

    Returns:
        解析后的命名空间
    """
    if argv is None:
        argv = sys.argv[1:]

    parser = argparse.ArgumentParser(
        prog="cprof",
        description="Linux 持续 CPU Profiling 工具 (黑匣子方案)",
    )
    parser.add_argument("--socket", default="/tmp/cprof.sock",
                        help="控制 socket 路径 (默认: /tmp/cprof.sock)")

    subparsers = parser.add_subparsers(dest="command", required=True,
                                       help="子命令")

    # start
    start_parser = subparsers.add_parser("start", help="启动 profiler")
    start_parser.add_argument("--pid", type=int, default=None,
                              help="目标进程 PID (默认: 全系统)")
    start_parser.add_argument("--freq", type=int, default=99,
                              help="采样频率 Hz (默认: 99)")

    # stop
    subparsers.add_parser("stop", help="停止 profiler")

    # status
    subparsers.add_parser("status", help="查看 profiler 状态")

    # query
    query_parser = subparsers.add_parser("query", help="查询采样数据")
    query_parser.add_argument("--from", dest="from_time", required=True,
                              help="起始时间 (如 03:00:00 或 ISO 格式)")
    query_parser.add_argument("--to", dest="to_time", required=True,
                              help="结束时间")

    # flamegraph
    fg_parser = subparsers.add_parser("flamegraph", help="生成火焰图")
    fg_parser.add_argument("--from", dest="from_time", required=True,
                           help="起始时间")
    fg_parser.add_argument("--to", dest="to_time", required=True,
                           help="结束时间")
    fg_parser.add_argument("--output", "-o", default="flamegraph.svg",
                           help="输出 SVG 路径 (默认: flamegraph.svg)")

    return parser.parse_args(argv)


def main() -> None:
    """主入口"""
    args = parse_args()

    if args.command == "start":
        handle_start(pid=args.pid, freq=args.freq)
    elif args.command == "stop":
        handle_stop()
    elif args.command == "status":
        handle_status()
    elif args.command == "query":
        handle_query(
            from_time=args.from_time,
            to_time=args.to_time,
            socket=args.socket,
        )
    elif args.command == "flamegraph":
        handle_flamegraph(
            from_time=args.from_time,
            to_time=args.to_time,
            output=args.output,
            socket=args.socket,
        )


def handle_start(pid: int = None, freq: int = 99) -> None:
    """启动 profiler 守护进程"""
    from cprof.config import Config
    from cprof.daemon import Daemon

    cfg = Config(freq=freq, target_pid=pid)
    daemon = Daemon(cfg)
    print(f"Starting profiler (freq={freq}Hz, pid={pid})...")

    import threading
    t = threading.Thread(target=daemon.run, daemon=True)
    t.start()
    print(f"Profiler running. PID: {pid or 'system-wide'}")
    print(f"Socket: {cfg.socket_path}")
    print(f"Use 'cprof status' to check, 'cprof stop' to stop.")


def handle_stop() -> None:
    """停止 profiler"""
    from cprof.server import uds_client
    try:
        response = uds_client("/tmp/cprof.sock", "STOP")
        print(f"Response: {response}")
    except Exception as e:
        print(f"Error stopping profiler: {e}", file=sys.stderr)


def handle_status(socket: str = "/tmp/cprof.sock") -> None:
    """查询 profiler 状态"""
    from cprof.server import uds_client
    try:
        response = uds_client(socket, "STATUS")
        print(response)
    except Exception as e:
        print(f"Error: profiler not running? ({e})", file=sys.stderr)


def handle_query(from_time: str, to_time: str,
                 socket: str = "/tmp/cprof.sock") -> None:
    """查询采样数据"""
    from cprof.server import uds_client
    request = f"QUERY?from={from_time}&to={to_time}"
    try:
        response = uds_client(socket, request)
        print(response)
    except Exception as e:
        print(f"Query failed: {e}", file=sys.stderr)


def handle_flamegraph(from_time: str, to_time: str,
                      output: str, socket: str = "/tmp/cprof.sock") -> None:
    """生成火焰图"""
    from cprof.server import uds_client
    request = f"FLAMEGRAPH?from={from_time}&to={to_time}&output={output}"
    try:
        response = uds_client(socket, request)
        print(f"FlameGraph saved to: {response}")
    except Exception as e:
        print(f"FlameGraph generation failed: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
