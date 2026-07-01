# CLAUDE.md — cprof 项目指令

## 项目简介

cprof — Linux 持续 CPU Profiling 黑匣子工具。
常驻后台采集 CPU 调用栈，故障时按时间点生成火焰图定位根因。

## 项目结构

```
src/cprof/          # 核心模块
tests/              # 100 个测试用例
flamegraph/         # FlameGraph 工具集 (需 git clone)
scripts/            # 安装/部署脚本
.claude/skills/     # Claude Code Skill
```

## 常用命令

```bash
# 运行全部测试
pytest tests/ -v

# 运行单个测试文件
pytest tests/test_ring_buffer.py -v

# 安装开发模式
pip install -e .

# 启动 profiler
cprof start --pid 1234 --freq 99

# 生成火焰图
cprof flamegraph --from 03:00 --to 03:05 -o profile.svg

# 启动 Web UI
cprof ui
```

## 技术栈

- Python 3.10+ (ctypes perf_event_open)
- pytest (测试)
- Streamlit (UI)
- FlameGraph 工具集 (火焰图 SVG)

## 架构要点

- 采样引擎: timer-based PERF_TYPE_SOFTWARE, 99 Hz
- 存储: 内存环形缓冲区 (mmap 兼容)
- 控制接口: Unix Domain Socket
- CLI 子命令: start/stop/status/query/flamegraph/ui
