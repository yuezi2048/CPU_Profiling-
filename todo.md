# Todo - Linux 持续 CPU Profiling 工具（开发任务清单）

> 开发策略：**测试驱动（TDD）** — 每阶段先写测试定义接口契约，再实现功能代码。
> 测试使用 mock 隔离外部依赖（perf_event_open、进程信号、文件系统），确保可反复执行。

## 阶段零：项目初始化

- [ ] 0.1 创建 .gitignore（忽略 *.log, *.svg, *.pyc, __pycache__, .ring, *.egg-info, build/, dist/）
- [ ] 0.2 创建 pyproject.toml（项目元数据、依赖声明：pytest, streamlit）
- [ ] 0.3 创建 src/cprof/ 包目录结构
- [ ] 0.4 创建 tests/ 测试目录
- [ ] 0.5 创建 .claude/skills/cpu-profile/ 目录
- [ ] 0.6 创建 scripts/ 目录
- [ ] 0.7 更新 CLAUDE.md

## 阶段一：配置管理（TDD）

先写测试定义配置行为，再实现 config.py：
- [ ] 1.1 测试：默认配置值
- [ ] 1.2 测试：环境变量覆盖配置
- [ ] 1.3 测试：CLI 参数覆盖配置
- [ ] 1.4 实现 config.py（Config 数据类 + from_env / from_cli 工厂方法）

## 阶段二：环形缓冲区（TDD）

先写测试定义数据结构契约，再实现 ring_buffer.py：
- [ ] 2.1 测试：创建指定容量的 RingBuffer
- [ ] 2.2 测试：append 单条记录后可 query 正确返回
- [ ] 2.3 测试：query 空缓冲区返回空结果
- [ ] 2.4 测试：缓冲区满时自动覆盖最旧数据
- [ ] 2.5 测试：query 跨覆盖边界（wrap-around）正确截断
- [ ] 2.6 测试：query 返回结果按时间升序排列
- [ ] 2.7 测试：时间戳索引二分查找定位正确
- [ ] 2.8 实现 ring_buffer.py（mmap 固定大小环形缓冲区）
  - Slot 定义：timestamp(uint64) + pid(uint32) + tid(uint32) + stack_len(uint16) + stack_data[uint64...]
  - append / query 方法
  - 秒级时间戳索引

## 阶段三：采样引擎（TDD）

先写测试 mock perf_event_open，再实现 sampler.py：
- [ ] 3.1 测试：Sampler 初始化（freq / pid 参数）
- [ ] 3.2 测试：perf_event_open 调用成功
- [ ] 3.3 测试：perf_event_open 权限拒绝时的错误处理
- [ ] 3.4 测试：start/stop 生命周期（mock fd/mmap）
- [ ] 3.5 测试：调用栈折叠格式正确
- [ ] 3.6 测试：符号解析（/proc/PID/maps）
- [ ] 3.7 实现 sampler.py（Python ctypes 封装 perf_event_open）
  - Sample 解析 + callchain unwinding + 折叠栈编码

## 阶段四：查询引擎（TDD）

先写测试定义查询契约，再实现 query.py：
- [ ] 4.1 测试：按精确时间戳查询
- [ ] 4.2 测试：按时间范围查询
- [ ] 4.3 测试：时间窗口无数据时返回空
- [ ] 4.4 测试：相同调用栈聚合（合并 count）
- [ ] 4.5 测试：perf script 格式导出
- [ ] 4.6 测试：边界条件（start > end, 未来时间戳）
- [ ] 4.7 实现 query.py（RingBuffer 查询封装 + 聚合 + 格式导出）

## 阶段五：火焰图生成（TDD）

先写测试 mock 外部脚本调用，再实现 flamegraph.py：
- [ ] 5.1 测试：FlameGraph 脚本未找到时抛出友好错误
- [ ] 5.2 测试：调用 stackcollapse-perf.pl
- [ ] 5.3 测试：调用 flamegraph.pl 生成 SVG
- [ ] 5.4 实现 flamegraph.py（subprocess 封装 FlameGraph 工具链）

## 阶段六：守护进程（TDD）

先写测试 mock 信号和进程生命周期，再实现 daemon.py：
- [ ] 6.1 测试：Daemon 初始化（Config → Sampler → RingBuffer）
- [ ] 6.2 测试：SIGTERM 优雅退出
- [ ] 6.3 测试：SIGUSR2 触发快照 dump
- [ ] 6.4 测试：exit 时清理 shm / socket 文件
- [ ] 6.5 实现 daemon.py（epoll 事件循环 + 信号处理 + 生命周期）

## 阶段七：控制接口（CLI + Server）（TDD）

先写测试，再实现 server.py 和 cli.py：
- [ ] 7.1 测试：Unix Domain Socket QUERY 命令
- [ ] 7.2 测试：Unix Domain Socket STATUS 命令
- [ ] 7.3 测试：Unix Domain Socket STOP 命令
- [ ] 7.4 测试：CLI 子命令解析（start/stop/status/query/flamegraph）
- [ ] 7.5 实现 server.py（UDS select/poll 循环）
- [ ] 7.6 实现 cli.py（argparse 子命令 + 调用 server）

## 阶段八：端到端集成测试

- [ ] 8.1 测试：启动 daemon → 采集几秒 → 查询 → 停止（mock 版）
- [ ] 8.2 测试：SIGUSR2 → 快照文件生成 → 文件内容正确
- [ ] 8.3 验证所有测试通过：pytest tests/ -v

## 阶段九：可视化诊断 UI

- [ ] 9.1 实现 UDS 客户端封装 client.py
- [ ] 9.2 实现 Streamlit 控制面板 app.py（控制页 + 查询页 + 火焰图页）
- [ ] 9.3 实现控制面板组件 control.py
- [ ] 9.4 实现查询面板组件 query_panel.py
- [ ] 9.5 实现火焰图显示组件 flamegraph_view.py

## 阶段十：Claude Code Skill 集成

- [ ] 10.1 创建 .claude/skills/cpu-profile/skill.json 定义
- [ ] 10.2 实现 skill.py 桥接
- [ ] 10.3 验证 Skill 可调用性

## 阶段十一：文档与打包

- [ ] 11.1 编写 README.md（使用说明 + 设计说明 + 架构图 ASCII）
- [ ] 11.2 创建 install.sh 一键安装脚本
- [ ] 11.3 创建 scripts/demo.sh 演示脚本
- [ ] 11.4 创建 systemd 服务单元
- [ ] 11.5 最终验证：完整的 git 提交历史

## 阶段十二：AI 对话记录导出

- [ ] 12.1 导出完整对话记录

---

## 开发顺序说明

```
阶段零 (项目骨架)
    ↓
阶段一 (Config)  ← 先测试，后实现
    ↓
阶段二 (RingBuffer) ← 先测试，后实现
    ↓
阶段三 (Sampler) ← 先测试(mock)，后实现
    ↓
阶段四 (Query Engine) ← 先测试，后实现
    ↓
阶段五 (Flamegraph) ← 先测试，后实现
    ↓
阶段六 (Daemon) ← 先测试(mock)，后实现
    ↓
阶段七 (CLI+Server) ← 先测试，后实现
    ↓
阶段八 (集成测试) ← 全部串联验证
    ↓
阶段九~十二 (UI/Skill/文档) ← 增强功能
```

**MVP 边界**: 阶段零~八为核心 MVP 闭环。测试标签 `pytest tests/ -v -m "not integration"` 跑纯单元测试；`pytest tests/ -v` 跑全部（含集成）。

---

创建日期：2026-07-01
