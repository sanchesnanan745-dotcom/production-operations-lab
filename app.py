import streamlit as st

from src.seed import initialize_database
from src.services.state_service import initialize_session_state
from src.ui.layout import apply_global_styles, configure_page


def build_navigation() -> dict[str, list[object]]:
    return {
        "首页": [
            st.Page("views/home.py", title="首页"),
        ],
        "实验管理": [
            st.Page("views/scenario_create.py", title="开始新实验"),
            st.Page("views/scenario_list.py", title="我的实验"),
        ],
        "当前实验": [
            st.Page("views/overview.py", title="1 案例概览"),
            st.Page("views/forecast.py", title="2 需求预测"),
            st.Page("views/production.py", title="3 生产计划"),
            st.Page("views/material.py", title="4 物料需求"),
            st.Page("views/capacity.py", title="5 产能分析"),
            st.Page("views/execution.py", title="生产执行与监控"),
            st.Page("views/inventory.py", title="6 库存策略"),
            st.Page("views/decision.py", title="7 综合决策"),
            st.Page("views/report.py", title="8 实验报告"),
        ],
        "其他": [
            st.Page("views/data_center.py", title="基础数据"),
            st.Page("views/help_center.py", title="帮助中心"),
        ],
    }


def main() -> None:
    configure_page()
    apply_global_styles()
    initialize_database()
    initialize_session_state()

    navigation = st.navigation(build_navigation(), position="sidebar", expanded=True)
    navigation.run()


if __name__ == "__main__":
    main()
