# Architecture - Linux 持续 CPU Profiling 工具

## 一、项目定位

| 属性 | 值 |
|:----:|:---:|
| 项目名 | cpu-profiler (cprof) |
| 类型 | CLI 守护进程 + 查询工具，封装为 Claude Code Skill |
| 阶段 | MVP 快速原型，Python 为主 |
| 目标平台 | Linux x86_64 / aarch64, kernel >= 4.1 (perf_event_open) |

## 二、目录结构

```
/home/ljy/Documents/myprogram/my-demo/7_1/
├── goal.md                          # 项目目标文档
├── arch.md                          # 架构文档（本文）
├── todo.md                          # 任务列表
├── .gitignore                       # git 忽略规则
├── README.md                        # 使用说明 + 设计说明
├── CLAUDE.md                        # Claude Code 项目指令
├── .claude/
│   ├── settings.json                # Claude Code 设置
│   └── skills/
│       └── cpu-profile/             # Claude Code CPU Profile Skill
│           ├── skill.json           # Skill 定义
│           └── skill.py             # Skill 入口脚本
├── pyproject.toml                   # Python 项目元数据（pip install -e .）
├── src/
│   └── cprof/
│       ├── __init__.py
│       ├── __main__.py              # CLI 入口: python -m cprof
│       ├── daemon.py                # 守护进程主循环
│       ├── sampler.py              # perf_event_open 采样器
│       ├── ring_buffer.py          # 环形缓冲区（mmap）
│       ├── query.py                # 采样数据查询引擎
│       ├── flamegraph.py           # 火焰图生成封装
│       ├── server.py               # HTTP / UDS 控制接口
│       ├── cli.py                  # 命令行参数解析
│       └── config.py              # 配置管理
├── tests/
│   ├── __init__.py
│   ├── test_sampler.py             # 采样器单元测试
│   ├── test_ring_buffer.py         # 环形缓冲区测试
│   ├── test_query.py              # 查询引擎测试
│   ├── test_flamegraph.py          # 火焰图生成测试
│   ├── test_daemon.py             # 守护进程测试
│   └── test_end_to_end.py         # 端到端集成测试
├── scripts/
│   ├── install.sh                  # 一键安装脚本
│   ├── cprof-daemon.service        # systemd 服务单元
│   └── demo.sh                     # 演示用脚本
└── flamegraph/                     # FlameGraph 子模块或本地副本
    ├── stackcollapse-perf.pl
    └── flamegraph.pl
```

## 三、模块架构

```
+====================================================================+
|                     Claude Code 界面 (Skill)                        |
|   /cpu-profile start | stop | status | query <time> | flamegraph    |
+============================+=======================================+
                             | Skill 桥接层
+============================v=======================================+
|   CLI (cli.py / __main__.py)    |   HTTP/UDS (server.py)           |
|   argparse 参数解析              |   CherryPy / http.server 轻量API  |
+=====================+============+=================================+
                      |            |
            +---------v----+   +--v-----------+
            | daemon.py    |   | query.py      |
            | 守护进程循环  |   | 查询引擎      |
            | 状态管理     |   | 时间窗口索引  |
            +------+-------+   | 数据导出      |
                   |           +--------------+
          +--------v--------+
          | sampler.py      |
          | perf_event_open |
          | 栈 unwinding    |
          | 折叠栈编码      |
          +---+------------+
              |
    +---------v---------+
    | ring_buffer.py    |
    | mmap 环形缓冲区    |
    | 秒级时间戳索引     |
    | 自动覆盖旧数据     |
    +-------------------+
              | (故障/coredump时)
    +---------v---------+
    | 快照归档 (file)    |
    | /tmp/cprof-snap/  |
    +-------------------+
```

### 3.1 模块职责

| 模块 | 职责 | 关键类/函数 |
|:----:|------|:-----------:|
| `sampler.py` | 封装 perf_event_open 系统调用，通过 timer 周期触发采样，读取调用栈并折叠为文本 | `Sampler(freq, pid)` `Sampler.start()` `Sampler.stop()` |
| `ring_buffer.py` | 基于 mmap 的固定大小环形缓冲区，每条采样记录带时间戳，支持按时间范围查询 | `RingBuffer(capacity_duration)` `append(timestamp, data)` `query(start, end)` |
| `daemon.py` | 后台常驻进程，管理采样与生命期，处理 SIGTERM/SIGUSR2 信号 | `Daemon(config)` `run()` `handle_signal()` |
| `query.py` | 按时间点/范围从 ring buffer 中提取折叠栈并聚合，支持 perf script 格式导出 | `query_by_time(ts)` `query_range(start, end)` `export_perf_script()` |
| `flamegraph.py` | 调用 FlameGraph 脚本生成 SVG 火焰图 | `generate_flamegraph(folded_stacks, output_svg)` |
| `server.py` | 提供本机 HTTP 或 Unix Domain Socket 控制接口 | `start_http_server(socket_path)` |
| `cli.py` | 命令行入口，子命令: start/stop/status/query/flamegraph | `parse_args()` `main()` |
| `config.py` | 集中管理配置项，支持环境变量覆盖 | `Config.from_env()` `Config.from_cli()` |
| `skill/` | Claude Code Skill 定义，桥接 Claude Code 与 CLI | `skill.json` + `skill.py` 转发 |

## 四、关键技术设计

### 4.1 采样引擎（sampler.py）

```
流程:
1. 构造 perf_event_attr:
   - type: PERF_TYPE_SOFTWARE
   - config: PERF_COUNT_SW_CPU_CLOCK
   - sample_type: PERF_SAMPLE_IP | PERF_SAMPLE_TID | PERF_SAMPLE_CALLCHAIN
   - sample_freq: 99 (或 49)
   - wakeup_events: 1
2. perf_event_open() -> fd
3. mmap(fd, pages) -> ring buffer
4. epoll / select 等待采样事件
5. read mmap 获取 sample + callchain
6. 解析 IP 列表 -> addr2line / /proc/PID/maps 符号解析
7. 折叠为 "func1;func2;func3 count" 格式
8. 写入 ring_buffer
```

**采样频率选择**: 默认 99 Hz（避免与 100 Hz 系统 tick 共振），备用 49 Hz。

**符号解析策略**:
- 优先读取 /proc/PID/maps 获取内存映射
- 解析 ELF 符号表读取函数名
- 对于无法解析的地址，保留 hex 地址
- 支持 Python 进程的 /tmp/perf-PID.map (JIT dump)

### 4.2 环形缓冲区（ring_buffer.py）

```
结构设计:
+-------+-------+-------+-------+-------+-------+-----+
| slot0 | slot1 | slot2 | ...   | slotN | ...   |     |  <- mmap 环形
+-------+-------+-------+-------+-------+-------+-----+
  ^                        ^
  head (最新写入)          tail (最旧有效)

每个 slot:
  - timestamp: uint64 (ns)
  - pid: uint32
  - tid: uint32
  - stack_len: uint16
  - stack_data: [uint64...]  (IP 地址列表)

元数据区：
  - 秒级时间戳 B-tree 索引 (用于快速定位时间窗口)

参数配置:
  - CAPACITY_SECONDS: 3600 (默认保留最近 1 小时)
  - SLOT_SIZE: 512 bytes (含 max stack depth = 128)
  - RING_SIZE: CAPACITY * 99 (以 99 Hz 计 ≈ 356,400 slots)
  - SHM_PATH: /dev/shm/cprof.ring (重启后丢弃)
```

### 4.3 查询引擎（query.py）

```
查询流程:
1. 输入: --from 2026-07-01T03:00:00 --to 2026-07-01T03:05:00
2. 索引二分查找定位 head/tail 对应的 mmap offset
3. 遍历时间窗口内所有 slot
4. 聚合折叠栈: 相同调用栈合并 count
5. 输出格式:
   a) collapsed: "func1;func2 42" (一行一个栈)
   b) perf script 格式
   c) SVG 火焰图 (需额外调用 flamegraph.pl)
```

### 4.4 守护进程（daemon.py）

```
生命周期:
1. 解析配置
2. 初始化 RingBuffer
3. 启动 Sampler (调用 perf_event_open)
4. 注册信号处理器 (SIGTERM / SIGINT → 优雅退出; SIGUSR2 → dump 快照)
5. 进入事件循环 (epoll on perf fd + server socket)
6. 退出时清理:
   - stop sampler
   - 可选: 最后一次 dump 到磁盘
   - unlink shm
```

### 4.5 控制接口（server.py）

提供两种控制通道（二选一，MVP 选用 UDS）：

- **Unix Domain Socket**: `/tmp/cprof.sock`
  - `QUERY?from=XXX&to=YYY` → 返回折叠栈文本
  - `FLAMEGRAPH?from=XXX&to=YYY` → 返回 SVG 路径
  - `STATUS` → 返回 JSON 状态信息
  - `SNAPSHOT` → 触发当前缓存落盘
  - `STOP` → 停止守护进程

- (可选) HTTP API: `http://127.0.0.1:4399/`

### 4.6 Claude Code Skill 集成

Skill 定义位于 `.claude/skills/cpu-profile/skill.json`:

```json
{
  "name": "cpu-profile",
  "description": "启动/停止/查询 Linux 持续 CPU Profiling 黑匣子",
  "scopes": ["linux"],
  "commands": [
    "cprof start <pid> [--freq 99] [--duration 3600]",
    "cprof stop",
    "cprof status",
    "cprof query --from <time> --to <time>",
    "cprof flamegraph --from <time> --to <time> -o output.svg"
  ]
}
```

Claude Code 中通过 `Skill` 工具调用，skill.py 桥接到项目 CLI。

## 五、数据流

```
启动阶段:
  CLI: cprof start --pid 1234
    → daemon.py: fork/exec 或 subprocess 启动守护进程
    → sampler.py: perf_event_open -> fd
    → ring_buffer.py: mmap 创建环形缓冲区
    → 进入事件循环

采样阶段 (每 ~10ms):
  kernel → perf ring buffer (mmap) → sampler 读取
    → stack unwinding → 折叠栈编码
    → ring_buffer.append(timestamp, folded_stack)
    → (buffer 满时覆盖最旧数据)

查询阶段:
  CLI: cprof query --from 03:00 --to 03:05
    → server.py (UDS 请求) 或 daemon 内部线程
    → query.py: 遍历 slot, 聚合
    → 返回折叠栈文本 / SVG 路径

故障触发:
  SIGUSR2 → daemon.handle_signal()
    → query_range(latest-5min, latest)
    → 写入 /tmp/cprof-snap/YYYYMMDDTHHMMSS.collapsed
    → 可选: 自动调用 flamegraph.pl 生成 SVG
```

## 六、配置项（config.py）

| 参数 | 默认值 | 说明 |
|:----:|:------:|------|
| pid | None (system-wide) | 目标进程 PID |
| freq | 99 | 采样频率 (Hz) |
| capacity_sec | 3600 | 环形缓冲区保留时长 |
| shm_path | /dev/shm/cprof.ring | mmap 文件路径 |
| socket_path | /tmp/cprof.sock | UDS 路径 |
| snapshot_dir | /tmp/cprof-snap | 快照落盘目录 |
| flamegraph_dir | ./flamegraph/ | FlameGraph 脚本目录 |

## 七、可视化诊断 Frontend（MVP 快速测试交互）

为了方便开发调试和结果验证，增加一个 **Python 轻量级 Web UI**，用于快速启动/停止 profiler、可视化查询结果和火焰图。

### 7.1 技术选型

| 方案 | 选择 | 理由 |
|:----:|:----:|:------:|
| 框架 | **Streamlit** 或 **Gradio** | 纯 Python，无前端依赖，快速出界面；MVP 首选 Streamlit |
| 部署 | `streamlit run ui/app.py` 开发模式；可与 daemon 同机运行 | 不侵入核心守护进程，相互独立 |
| 通信 | 通过 UDS 或 HTTP 调用 daemon 接口 | 复用 server.py 控制通道 |

### 7.2 UI 功能

| 页面 | 功能 | 实现方式 |
|:----:|------|:--------:|
| 🎛 控制面板 | 选择 PID，启动/停止 profiler，查看运行状态 | 调用 UDS `STATUS` / `STOP` / CLI `cprof start` |
| 📊 实时概览 | 展示采样速率、环形缓冲区水位、内存占用 | 定时轮询 STATUS 接口 |
| 🔍 查询面板 | 选择时间范围 → 查询 → 展示 Top N 调用栈 | 调用 UDS `QUERY`，返回折叠栈表格 |
| 🔥 火焰图 | 选择时间范围 → 生成并内嵌显示 SVG | 调用 UDS `FLAMEGRAPH`，iframe 嵌入 SVG |
| 📋 原始数据 | 导出 collapsed / perf script 格式文本 | 查询结果可直接复制或下载 |

### 7.3 UI 目录结构

```
src/cprof/ui/
├── __init__.py
├── app.py              # Streamlit 入口
├── control.py          # 控制面板组件
├── query_panel.py      # 查询面板组件
├── flamegraph_view.py  # 火焰图显示组件
└── client.py           # UDS/HTTP 客户端封装
```

### 7.4 使用方式

```bash
# 方式一：直接通过 Streamlit 启动
streamlit run src/cprof/ui/app.py -- --socket /tmp/cprof.sock

# 方式二：作为 cprof 子命令
cprof ui
```

### 7.5 MVP 简化

- 不做用户认证（仅本地访问）
- 不做 WebSocket 实时推送（轮询即可）
- 不做多语言国际化
- UI 组件直接使用 Streamlit 内置组件，不自定义前端

## 八、测试策略

| 层级 | 目标 | 工具 |
|:----:|:----:|:----:|
| 单元测试 | sampler 参数构造 / ring_buffer 增删查 / 折叠栈解析 | pytest |
| 模拟测试 | mock perf_event_open, 验证采样回调 | unittest.mock |
| 集成测试 | 启动守护进程→采集几秒→查询→停止 全链路 | pytest + subprocess |
| 性能测试 | 验证 CPU 开销 < 1%, 内存 < 256 MB | time + ps + valgrind |

**CI 要求**: `pytest tests/ -v` 通过即可。

## 九、MVP 简化决策

| 完整方案 | MVP 方案 | 理由 |
|---------|---------|:----:|
| C/Rust 扩展实现采样 | Python ctypes 直接调用 perf_event_open | 减少编译步骤，快速迭代 |
| 硬件 PMU 计数器采样 | timer-based (PERF_TYPE_SOFTWARE) | 无需 CAP_SYS_ADMIN |
| 持久化索引数据库 | mmap 环形缓冲区 + 内存索引 | 零 I/O 开销，断电即弃 |
| gRPC 远程控制 | Unix Domain Socket / 本地 HTTP | 简化通信协议 |
| Docker + k8s 部署 | systemd 服务 + install.sh | MVP 聚焦核心功能 |
| async/await 事件驱动 | select / epoll 同步 + 线程 | 降低复杂度，容易调试 |
| perf map agent (JVM) | 不支持 | Python 原生够用 |
| 加密鉴权 | 无 | 仅监听本地 socket |
| 专业前端 UI（React/Grafana） | Streamlit 纯 Python Web UI | 零前端依赖，快速调试 |
| WebSocket 实时推送 | HTTP 轮询 | 简化实现 |

---

文档版本: v1.0
最后更新: 2026-07-01
