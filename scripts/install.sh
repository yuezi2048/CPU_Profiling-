#!/usr/bin/env bash
# cprof 一键安装脚本
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
echo "==> 安装 cprof - CPU Profiling 黑匣子"

# 1. 安装 Python 包
echo "==> 安装 Python 依赖..."
pip install -e "$PROJECT_DIR" 2>&1 | tail -3

# 2. 克隆 FlameGraph 工具
FLAMEGRAPH_DIR="$PROJECT_DIR/flamegraph"
if [ ! -f "$FLAMEGRAPH_DIR/flamegraph.pl" ]; then
    echo "==> 克隆 FlameGraph 工具集..."
    git clone --depth 1 https://github.com/brendangregg/FlameGraph.git "$FLAMEGRAPH_DIR"
else
    echo "==> FlameGraph 已存在, 跳过"
fi

# 3. 验证安装
echo "==> 验证安装..."
python -c "from cprof.config import Config; print('  cprof 包: OK')"
python -c "from cprof.sampler import Sampler; print('  sampler: OK')"

echo ""
echo "==> 安装完成!"
echo ""
echo "使用方法:"
echo "  cprof start --pid <PID>   启动采样"
echo "  cprof status              查看状态"
echo "  cprof flamegraph ...      生成火焰图"
echo "  cprof ui                  启动 Web UI"
echo ""
echo "详细说明见 README.md"
