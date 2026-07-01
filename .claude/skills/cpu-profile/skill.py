#!/usr/bin/env python3
"""
cprof Skill 桥接 — 在 Claude Code 中通过 Skill 工具调用

用法:
    Claude: /cpu-profile start --pid 1234
    Claude: /cpu-profile status
    Claude: /cpu-profile query --from 03:00 --to 03:05

此脚本由 Claude Code Skill 工具自动调用，
将 Skill 参数转发到 cprof CLI。
"""

import subprocess
import sys


def main() -> None:
    args = sys.argv[1:] if len(sys.argv) > 1 else ["--help"]

    cmd = ["cprof"] + args

    try:
        result = subprocess.run(cmd, capture_output=False, text=True, timeout=30)
        if result.returncode != 0:
            print(f"cprof 命令失败 (exit={result.returncode})", file=sys.stderr)
    except FileNotFoundError:
        print(
            "cprof 未安装。请先安装:\n"
            "  cd /home/ljy/Documents/myprogram/my-demo/7_1 && pip install -e .",
            file=sys.stderr,
        )
        sys.exit(1)
    except subprocess.TimeoutExpired:
        print("cprof 命令超时", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
