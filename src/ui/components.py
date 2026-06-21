import html

import pandas as pd
import streamlit as st

from src.config import MODULE_LABELS
from src.services.state_service import get_current_scenario_id, set_module_draft
from src.utils.formatters import format_status


def render_module_status_table(statuses: dict[str, str]) -> None:
    rows = [
        {"模块": MODULE_LABELS.get(module_key, module_key), "状态": format_status(status)}
        for module_key, status in statuses.items()
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


def render_metric_card(label: str, value: str) -> None:
    st.markdown(
        f"""
        <div class="lab-card">
            <span class="lab-muted">{label}</span><br>
            <strong class="lab-card-value">{value}</strong>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_experiment_guide(title: str, points: list[str]) -> None:
    items = "".join(f"<li>{html.escape(point)}</li>" for point in points)
    st.markdown(
        f"""
        <div class="lab-guide">
            <div class="lab-guide-title">{html.escape(title)}</div>
            <ul>{items}</ul>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_module_footer(
    module_code: str,
    previous_page: str | None,
    next_page: str | None,
    complete_hint: str = "请先使用本页正式提交按钮完成必要校验。",
) -> None:
    st.divider()
    col_back, col_draft, col_next = st.columns(3)
    with col_back:
        if previous_page and st.button("返回上一步", key=f"{module_code}_footer_back"):
            st.switch_page(previous_page)
    with col_draft:
        if st.button("保存草稿", key=f"{module_code}_footer_draft"):
            scenario_id = get_current_scenario_id()
            if scenario_id is None:
                st.info("请先创建或选择一个实验方案。")
            else:
                set_module_draft(scenario_id, module_code)
                st.success("草稿已保存。草稿不会触发下游失效。")
                st.rerun()
    with col_next:
        if next_page and st.button("完成本步骤并继续", key=f"{module_code}_footer_next", type="primary"):
            st.info(complete_hint)
