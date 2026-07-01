"""控制面板组件 — 启动/停止/状态监控"""

import streamlit as st
from .client import ProfilerClient


def render_control_panel(client: ProfilerClient) -> None:
    """渲染 profiler 控制面板

    Args:
        client: Profiler 客户端
    """
    st.header("🎛 控制面板")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.subheader("目标 PID")
        pid = st.text_input("PID (留空=全系统)", value="", key="ctrl_pid")

    with col2:
        st.subheader("采样频率")
        freq = st.number_input("Freq (Hz)", min_value=1, max_value=1000,
                               value=99, key="ctrl_freq")

    with col3:
        st.subheader("操作")
        start_btn = st.button("▶ 启动 Profiler", type="primary")
        stop_btn = st.button("⏹ 停止 Profiler")

    if start_btn:
        pid_val = int(pid) if pid.strip() else None
        freq_val = int(freq)
        st.info(f"启动 profiler (freq={freq_val}Hz, pid={pid_val})...")
        # 实际启动通过 subprocess 调用 CLI
        import subprocess
        cmd = ["cprof", "start"]
        if pid_val:
            cmd.extend(["--pid", str(pid_val)])
        cmd.extend(["--freq", str(freq_val)])
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                st.success("Profiler 已启动")
            else:
                st.error(f"启动失败: {result.stderr}")
        except FileNotFoundError:
            st.warning("cprof 命令未安装，请运行 pip install -e .")
        except Exception as e:
            st.error(f"启动异常: {e}")

    if stop_btn:
        response = client.stop()
        if "ERROR" in response:
            st.error(response)
        else:
            st.success("Profiler 已停止")

    # 状态显示
    st.subheader("运行状态")
    status = client.status()
    state = status.get("state", "unknown")

    if state == "running":
        st.markdown("🔴 **状态**: 运行中")
        st.markdown(f"⏱ **运行时间**: {status.get('uptime', 'N/A')} 秒")
        st.markdown(f"🎯 **目标 PID**: {status.get('pid', 'system-wide')}")
    elif state == "stopped":
        st.markdown("⚫ **状态**: 已停止")
    else:
        st.markdown("⚠️ **状态**: 未知")
        if "raw" in status:
            st.caption(f"原始响应: {status['raw']}")
