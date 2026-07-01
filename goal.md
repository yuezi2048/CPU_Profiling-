# Goal - Linux 持续 CPU Profiling 工具（黑匣子方案）

> 本项目为 **MVP 快速原型** 项目，以最短时间构建可演示的核心闭环为目标，后续可根据生产需求迭代优化。

> 最终交付形态为 **Claude Code Skill**，可通过 `/cpu-profile` 或类似命令在 Claude Code 中直接调用，复用 profiling 能力。

## 一、项目目标

开发一个 Linux 上的 7x24 持续 CPU Profiling 采集工具，类似"黑匣子"飞行记录仪，常驻后台运行，持续采集 CPU 调用栈样本并循环缓存。当 CPU 飙升故障发生时，运维人员可以通过指定时间点调出当时的 CPU 采样数据，生成火焰图定位根因。

## 二、交付形式

| 序号 | 交付物 | 说明 |
|:---:|--------|------|
| 1 | 完整项目代码 | Git 仓库，包含可追溯的提交历史 |
| 2 | README 文档 | 包含使用说明、设计说明、架构图 |
| 3 | 可运行的测试套件 | 单元测试 + 执行结果 |
| 4 | AI 完整对话记录 | 从需求到交付的全过程记录导出 |
| 5 | Claude Code Skill | 封装为 Skill 技能，通过 Claude Code 界面可直接调用启动/停止/查询 |

## 三、核心功能需求

| 分类 | 功能 | 优先级 |
|:----:|------|:------:|
| 采集 | 基于 perf_event_open / perf_events 持续采样调用栈 | P0 |
| 采集 | 以固定频率采样（默认 99 Hz / 49 Hz），避免与业务周期共振 | P0 |
| 存储 | 循环缓存设计，内存映射文件或环形缓冲区，只保留最近的 N 分钟/小时数据 | P0 |
| 查询 | 按时间窗口查询采样数据（精确到秒级），导出 perf script 格式 | P0 |
| 可视化 | 基于采样数据生成火焰图（Flame Graph） | P0 |
| 低开销 | 采样本身 CPU 开销 < 1%（生产环境约束） | P0 |
| 部署 | 守护进程 / systemd 服务形式运行 | P1 |
| 信号 | 支持 SIGUSR2 等外部信号触发 dump 当前缓存 | P1 |
| 归档 | 故障触发时自动落盘快照，保留现场数据 | P1 |
| Skill | 封装为 AI 可复用的 Skill / Claude Code 命令 | P1 |
| .gitignore | 日志文件（\*.log）、火焰图输出（\*.svg）、编译产物（\*.pyc、\__pycache__）、环形缓冲区文件（\*.ring）等自动忽略 | P0 |

## 四、边界条件分析

### 4.1 技术边界

| 维度 | 约束 / 决策 | 理由 |
|:----:|-------------|:----:|
| 操作系统 | Linux only（x86_64 / aarch64） | 依赖 perf_event_open 系统调用，非跨平台 |
| 权限 | 需要 CAP_PERFMON / CAP_SYS_ADMIN 或 root | perf 后采集受限，需降权后运行 |
| 语言 | Python + Shell 脚本 或 C/Rust 辅助模块 | Python 绑定 perf_event_open 可快速原型，瓶颈在采样路径用原生代码 |
| 采样方式 | 定时采样（timer-based profiling）而非硬件 PMU 溢出采样 | 降低权限要求（硬件 PMU 需要更高的内核权限），timer 采样足够满足 99 Hz |
| 存储格式 | 类 perf.data 的自定义环形缓冲区，或 LZ4 压缩的折叠栈 | 需平衡空间与查询效率，保留秒级索引 |
| 火焰图 | 依赖 Brendan Gregg FlameGraph 项目 | 社区标准工具，不重复造轮子 |

### 4.2 性能边界

| 约束 | 目标 | 备注 |
|:----:|:----:|:----:|
| 采样进程 CPU 占用 | < 1% CPU | 采集间隔 10ms（99 Hz）时单核占用可控 |
| 内存占用 | < 256 MB | 环形缓冲区 + 索引结构 |
| 磁盘写入 | 仅在故障快照时写入 | 常驻阶段仅内存操作，不落盘 |
| 采样延迟 | 采样本身的延迟抖动 < 1ms | timer 采样软中断开销可忽略 |

### 4.3 使用边界

| 场景 | 支持 | 说明 |
|:----:|:----:|------|
| 按时间点查采样 | Yes | curl / cli 指定时间戳导出 |
| 按时间范围查采样 | Yes | 返回该段折叠栈 |
| 生成火焰图 | Yes | 输出 SVG / 折叠栈文本 |
| 多进程/多线程 | Yes | Perf 支持 -p PID -t TID |
| 容器环境 | Yes | 需宿主机挂载 /sys/kernel/security + CAP_PERFMON |
| 跨语言（Java/Python/Go） | 部分 | 采样的是 native 帧 + vdso；Java 需额外 perf-map-agent |
| 实时流式输出 | P2 | 未来可通过 unix socket 推送 |

### 4.4 非目标（明确不做的）

- 不需要 LuaJIT / Ruby / Node.js 的符号解析
- 不需要基于 ebpf 的 profiling（权限要求更高，复杂度超纲）
- 不需要 profiling 数据的云端传输或持久化存储（本地黑匣子方案）
- 不需要与 APM / 监控系统集成（仅保留原始数据导出接口）
- 不需要实时告警功能（仅做数据采集与保存）

## 五、架构概要

```
+------------------+
| 用户触发查询/导出 |
| (CLI / curl)      |
+--------+---------+
         |
+--------v---------+       +-------------------+
|  Profiling Daemon  |----->| 环形缓冲区 (mmap)   |
|  (常驻进程)        |<-----| 基于时间戳的索引    |
|                   |       +-------------------+
|  timer 采样 (99Hz) |             |
|  perf_event_open   |             v (故障时落盘)
|  stack unwinding   |       +-------------------+
|  折叠栈编码        |       | 快照文件 / 归档    |
+-------------------+       +-------------------+
```

## 六、技术选型初步

| 组件 | 候选方案 |
|:----:|:--------:|
| 采样引擎 | Linux perf_event_open syscall（Python ctypes / C 扩展） |
| 数据编码 | 折叠栈文本 + zstd 压缩 |
| 存储 | mmap 环形缓冲区（/dev/shm 或 memfd） |
| 查询接口 | HTTP API（Flask / FastAPI）或 Unix Domain Socket |
| 火焰图 | FlameGraph 项目的 stackcollapse-perf.pl + flamegraph.pl |
| 打包 | pip install 或 docker 镜像 |
| 复用形式 | CLI 工具 + GitHub action / shell skill |

---

记录日期：2026-07-01
