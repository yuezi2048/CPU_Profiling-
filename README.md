# cprof — Linux 持续 CPU Profiling 黑匣子

> **黑匣子方案**：像飞行记录仪一样常驻后台，持续采集 CPU 调用栈并循环缓存。
> 出故障时只需指定时间点，即可调出当时的 CPU 采样数据，生成火焰图定位根因。

## 快速开始

```bash
# 1. 安装
git clone https://github.com/brendangregg/FlameGraph.git flamegraph
pip install -e .

# 2. 启动采样 (全系统, 99 Hz)
cprof start

# 3. 或针对特定进程
cprof start --pid 1234 --freq 99

# 4. 查询状态
cprof status

# 5. 生成火焰图 (指定时间窗口)
cprof flamegraph --from 03:00:00 --to 03:05:00 -o profile.svg

# 6. 启动可视化 Web UI
cprof ui

# 7. 停止
cprof stop
```

## 目录结构

```
cprof/
├── src/cprof/
│   ├── __init__.py      # 包定义
│   ├── __main__.py      # CLI 入口
│   ├── config.py        # 配置管理 (默认值/环境变量/CLI 三层覆盖)
│   ├── ring_buffer.py   # 环形缓冲区 (mmap 兼容, 自动覆盖最旧数据)
│   ├── sampler.py       # 采样引擎 (perf_event_open ctypes 封装)
│   ├── query.py         # 查询引擎 (聚合/TopN/格式导出)
│   ├── flamegraph.py    # 火焰图生成 (封装 FlameGraph 工具链)
│   ├── daemon.py        # 守护进程 (信号处理/快照/生命周期)
│   ├── server.py        # UDS 控制接口
│   ├── cli.py           # CLI 命令行解析
│   └── ui/              # Streamlit 可视化 UI
│       ├── app.py
│       ├── client.py
│       ├── control.py
│       ├── query_panel.py
│       └── flamegraph_view.py
├── tests/               # 100 个测试用例
├── scripts/             # 安装/部署脚本
└── flamegraph/          # FlameGraph 工具 (需 clone)
    ├── stackcollapse-perf.pl
    └── flamegraph.pl
```

## 使用指南

### CLI 子命令

| 命令 | 说明 | 示例 |
|:----:|------|:----:|
| `start` | 启动 profiler | `cprof start --pid 1234 --freq 99` |
| `stop` | 停止 profiler | `cprof stop` |
| `status` | 查询运行状态 | `cprof status` |
| `query` | 按时间查询采样 | `cprof query --from 03:00 --to 03:05` |
| `flamegraph` | 生成火焰图 SVG | `cprof flamegraph --from 03:00 --to 03:05 -o out.svg` |
| `ui` | 启动 Web 可视化 | `cprof ui` |

### 可视化 UI

```bash
cprof ui
```

功能：
- **控制面板**：启动/停止 profiler，配置 PID 和频率
- **查询面板**：按时间范围查询 Top N 调用栈，柱状图 + 数据表
- **火焰图面板**：生成并内嵌显示 SVG，下载功能 + 解读指南

### 故障排查流程

```
1. 发现 CPU 飙升 (凌晨 3:02)
    ↓
2. cprof stop              → 立即保留现场
    ↓
3. cprof flamegraph --from 03:00:00 --to 03:05:00 -o cpu_spike.svg
    ↓
4. 打开 SVG 查看火焰图      → 定位热点函数
    ↓
5. 如果是 JVM 进程          → jstack/arthas 进一步分析
```

### 系统服务 (systemd)

```bash
sudo cp scripts/cprof-daemon.service /etc/systemd/system/
sudo systemctl enable cprof-daemon
sudo systemctl start cprof-daemon
```

### 信号控制

| 信号 | 作用 |
|:----:|:----:|
| `SIGTERM` / `SIGINT` | 优雅停止 |
| `SIGUSR2` | 触发当前缓存快照到磁盘 |

## 架构设计

```
          CLI (cprof)
              |
         UDS Socket
              |
    +---------v---------+
    |  Profiling Daemon  |
    |  (常驻后台)         |
    +----+----------+----+
         |          |
   +-----v---+  +--v--------+
   | Sampler |  | RingBuffer |
   | (99 Hz) |  | (mmap)     |
   +---------+  +-----+-----+
                      |
               (故障时 dump)
                      |
               +------v------+
               | 快照文件 .snap |
               +------+------+
                      |
               +------v------+
               | FlameGraph  |
               | (SVG 火焰图) |
               +-------------+
```

## 设计决策

| 决策 | 方案 | 理由 |
|:----:|:----:|:------|
| **采样方式** | timer-based (PERF_TYPE_SOFTWARE) | 无需 CAP_SYS_ADMIN，99 Hz 避免与系统 tick 共振 |
| **存储** | 内存环形缓冲区 (mmap) | 零 I/O 开销，断电即弃 |
| **语言** | Python + ctypes | 快速原型，采样路径调用原生 syscall |
| **控制接口** | Unix Domain Socket | 本机通信，无需网络栈 |
| **UI** | Streamlit | 纯 Python，零前端依赖 |
| **火焰图** | Brendan Gregg FlameGraph | 社区标准，不重复造轮子 |

## 测试

```bash
# 全部测试 (含 mock)
pytest tests/ -v

# 仅单元测试 (快速)
pytest tests/ -v -k "not integration"
```

测试特点：
- 所有测试通过 mock 隔离外部依赖
- 无需 root / CAP_PERFMON 权限
- 100 个测试用例覆盖核心功能

## 依赖

- Linux kernel >= 4.1 (perf_event_open)
- Python >= 3.10
- Streamlit >= 1.28 (UI 模式)
- FlameGraph 工具集 (火焰图生成)

## License

MIT
