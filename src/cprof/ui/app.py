"""
cprof 可视化诊断 UI — Streamlit Web 界面

启动方式:
    streamlit run src/cprof/ui/app.py -- --socket /tmp/cprof.sock

或通过 CLI:
    cprof ui
"""

import sys
import streamlit as st

from .client import ProfilerClient
from .control import render_control_panel
from .query_panel import render_query_panel
from .flamegraph_view import render_flamegraph_view


def main() -> None:
    """Streamlit 应用入口"""
    # 命令行参数中提取 socket 路径
    socket_path = "/tmp/cprof.sock"
    if len(sys.argv) > 1 and sys.argv[-2] == "--socket":
        socket_path = sys.argv[-1]

    st.set_page_config(
        page_title="cprof - CPU Profiling 黑匣子",
        page_icon="🔥",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    st.title("🔥 cprof - CPU Profiling 黑匣子")
    st.caption(f"控制接口: {socket_path}")

    # 初始化客户端
    client = ProfilerClient(socket_path=socket_path)

    # 侧边栏 — 连接状态
    with st.sidebar:
        st.header("🔗 连接状态")

        status = client.status()
        state = status.get("state", "unknown")
        if state == "running":
            st.markdown("🔴 **Profiler**: 运行中")
        elif state == "stopped":
            st.markdown("⚫ **Profiler**: 已停止")
        else:
            st.markdown("⚪ **Profiler**: 未连接")

        st.divider()
        st.markdown("### 快捷键")
        st.markdown("- `Ctrl+R` 刷新状态")
        st.markdown("- 切换标签页切换功能")

        st.divider()
        st.caption("cprof v0.1.0")
        st.caption("基于 perf_event_open 的持续 CPU Profiling")

    # 主区域 - 标签页
    tab_control, tab_query, tab_flamegraph = st.tabs([
        "🎛 控制面板",
        "🔍 查询分析",
        "🔥 火焰图",
    ])

    with tab_control:
        render_control_panel(client)

    with tab_query:
        render_query_panel(client)

    with tab_flamegraph:
        render_flamegraph_view(client)


if __name__ == "__main__":
    main()
