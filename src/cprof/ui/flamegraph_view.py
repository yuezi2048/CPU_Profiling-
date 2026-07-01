"""火焰图展示组件 — 生成并内嵌显示 SVG"""

import streamlit as st
from pathlib import Path
from .client import ProfilerClient


def render_flamegraph_view(client: ProfilerClient) -> None:
    """渲染火焰图面板

    Args:
        client: Profiler 客户端
    """
    st.header("🔥 火焰图")

    col1, col2 = st.columns(2)
    with col1:
        from_time = st.text_input("起始时间", value="03:00:00", key="fg_from")
    with col2:
        to_time = st.text_input("结束时间", value="03:05:00", key="fg_to")

    output_path = st.text_input("SVG 输出路径", value="/tmp/cprof_flamegraph.svg",
                                key="fg_output")

    if st.button("🔥 生成火焰图", type="primary", key="fg_btn"):
        with st.spinner("生成火焰图中..."):
            result = client.flamegraph(from_time, to_time, output_path)

        if result.startswith("ERROR"):
            st.error(result)
            return

        svg_path = Path(result.strip())
        if svg_path.exists():
            st.success(f"火焰图已生成: {svg_path}")

            # 内嵌显示 SVG
            with open(svg_path, "r") as f:
                svg_content = f.read()

            st.markdown(
                f'<div style="width: 100%; overflow-x: auto;">{svg_content}</div>',
                unsafe_allow_html=True,
            )

            # 下载按钮
            with open(svg_path, "rb") as f:
                st.download_button(
                    label="📥 下载 SVG",
                    data=f,
                    file_name="flamegraph.svg",
                    mime="image/svg+xml",
                )
        else:
            st.warning(f"SVG 文件未生成: {svg_path}")

    # 火焰图解读指南
    with st.expander("📖 火焰图解读指南"):
        st.markdown("""
        ### 如何读取火焰图

        - **X 轴**: 调用栈的采样次数比例 (非时间)
        - **Y 轴**: 调用栈深度 (栈顶为当前执行函数)
        - **宽度**: 函数占用 CPU 的相对比例 — 越宽说明越热
        - **颜色**: 随机分配, 无特殊含义

        ### 常见模式

        | 模式 | 含义 |
        |:----:|------|
        | 宽阔"平顶" | 函数本身消耗大量 CPU |
        | 高瘦"尖塔" | 调用链深, 可能是锁等待或系统调用 |
        | 锯齿状"山脊" | 循环或递归 |
        | 多处"孤岛" | 多线程并行执行 |

        ### 排查步骤

        1. 找到最宽的"平顶"函数
        2. 沿调用链向上查找热点路径
        3. 双击放大查看细节
        4. 搜索(SVG 支持 Ctrl+F)特定函数名
        """)
