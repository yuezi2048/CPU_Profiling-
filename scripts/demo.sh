#!/usr/bin/env bash
# cprof 演示脚本
# 启动 profiler → CPU 施压 → 查询 → 火焰图 → 停止
set -euo pipefail

echo "============================================"
echo "  cprof - CPU Profiling 黑匣子 演示"
echo "============================================"

# 检查 cprof 是否安装
if ! command -v cprof &>/dev/null; then
    echo "Error: cprof 未安装. 请运行: pip install -e ."
    exit 1
fi

echo ""
echo "=== Step 1: 启动 profiler (system-wide) ==="
cprof start --freq 99 &
sleep 2

echo ""
echo "=== Step 2: 查看状态 ==="
cprof status

echo ""
echo "=== Step 3: CPU 施压 (后台运行 stress-ng) ==="
if command -v stress-ng &>/dev/null; then
    stress-ng --cpu 2 --timeout 15 &
    STRESS_PID=$!
    echo "  stress-ng PID: $STRESS_PID (运行 15 秒)"
elif command -v yes &>/dev/null; then
    yes > /dev/null &
    YES_PID=$!
    sleep 10
    kill "$YES_PID" 2>/dev/null || true
    echo "  使用 yes 施压完成"
else
    echo "  未找到施压工具, 跳过"
fi

echo ""
echo "=== Step 4: 触发快照 (SIGUSR2) ==="
CPROF_PID=$(pgrep -f "cprof start" || pgrep -f "cprof start" || true)
if [ -n "$CPROF_PID" ]; then
    kill -USR2 "$CPROF_PID" 2>/dev/null || echo "  (无守护进程运行)"
fi
echo "  快照已保存到 /tmp/cprof-snap/"

echo ""
echo "=== Step 5: 生成火焰图 ==="
cprof flamegraph --from "$(date -d '1 minute ago' +%H:%M:%S)" \
                 --to "$(date +%H:%M:%S)" \
                 -o /tmp/cprof_demo.svg || echo "  (需要 FlameGraph 工具)"
echo "  火焰图: /tmp/cprof_demo.svg"

echo ""
echo "=== Step 6: 查询采样数据 ==="
cprof query --from "$(date -d '1 minute ago' +%H:%M:%S)" \
            --to "$(date +%H:%M:%S)" 2>/dev/null || echo "  (需要守护进程运行)"

echo ""
echo "=== Step 7: 停止 profiler ==="
cprof stop || true

echo ""
echo "============================================"
echo "  演示完成!"
echo "============================================"
echo ""
echo "生成的文件:"
echo "  - 快照:  ls /tmp/cprof-snap/"
echo "  - 火焰图: /tmp/cprof_demo.svg"
echo ""
echo "若要清理:  rm -rf /tmp/cprof-snap/ /tmp/cprof_demo.svg"
