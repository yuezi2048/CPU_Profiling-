"""查询面板组件 — 按时间范围查询采样数据"""

import streamlit as st
import pandas as pd
from .client import ProfilerClient


def render_query_panel(client: ProfilerClient) -> None:
    """渲染查询面板

    Args:
        client: Profiler 客户端
    """
    st.header("🔍 查询面板")

    col1, col2 = st.columns(2)
    with col1:
        from_time = st.text_input("起始时间", value="03:00:00", key="q_from")
    with col2:
        to_time = st.text_input("结束时间", value="03:05:00", key="q_to")

    top_n = st.slider("Top N 调用栈", min_value=5, max_value=50, value=10, key="q_topn")

    if st.button("🔎 查询", type="primary", key="query_btn"):
        with st.spinner("查询中..."):
            result = client.query(from_time, to_time)

        if result.startswith("ERROR"):
            st.error(result)
            return

        # 解析折叠栈数据
        lines = result.strip().split("\n")
        if not lines or lines == [""]:
            st.info("该时间范围内无采样数据")
            return

        # 解析为表格
        data = []
        for line in lines:
            if " " in line:
                stack, count = line.rsplit(" ", 1)
                try:
                    data.append({
                        "调用栈": stack,
                        "采样次数": int(count),
                        "占比 %": 0.0,  # 稍后计算
                    })
                except ValueError:
                    continue

        if not data:
            st.text(result)
            return

        df = pd.DataFrame(data)
        total = df["采样次数"].sum()
        df["占比 %"] = (df["采样次数"] / total * 100).round(1)

        # 按采样次数降序排列
        df = df.sort_values("采样次数", ascending=False).head(top_n)
        df = df.reset_index(drop=True)

        st.subheader(f"Top {top_n} 调用栈 (共 {total} 次采样)")

        # 柱状图
        st.bar_chart(df.set_index("调用栈")["采样次数"])

        # 数据表格
        st.dataframe(
            df,
            column_config={
                "调用栈": st.column_config.TextColumn("调用栈", width="large"),
                "采样次数": st.column_config.NumberColumn("采样次数", format="%d"),
                "占比 %": st.column_config.ProgressColumn(
                    "占比 %",
                    format="%.1f%%",
                    min_value=0,
                    max_value=100,
                ),
            },
            use_container_width=True,
            hide_index=True,
        )

        # 折叠栈文本 (可复制)
        with st.expander("查看折叠栈原始文本"):
            st.code(result, language="text")

    # 热力图选项卡
    with st.expander("📊 时间分布热力图"):
        st.info("功能开发中 — 将展示各时间段的调用栈分布变化")
