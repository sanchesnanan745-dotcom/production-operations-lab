import pandas as pd
import plotly.express as px
import streamlit as st

from src.repositories.scenario_repository import ScenarioRepository
from src.services.decision_service import DecisionService, recommend_scenario
from src.services.state_service import get_current_scenario_id, set_current_scenario
from src.ui.components import render_module_status_table
from src.ui.layout import render_page_header
from src.utils.formatters import format_status
from src.utils.json_utils import loads_json
from src.utils.validators import validate_required_text


render_page_header("我的实验", "继续、复制、重命名或删除已有实验方案。")

repository = ScenarioRepository()
scenarios = repository.list_all()
current_scenario_id = get_current_scenario_id()

if not scenarios:
    st.info("暂无实验方案，请先创建一个新实验。")
    if st.button("去创建实验", type="primary"):
        st.switch_page("views/scenario_create.py")
    st.stop()

summary_rows = [
    {
        "方案名称": scenario["name"],
        "案例": scenario["product_name"],
        "情景": " / ".join(
            str(loads_json(scenario.get("scenario_context_json")).get(key, ""))
            for key in [
                "market_scenario",
                "supply_scenario",
                "capacity_scenario",
                "management_goal",
            ]
            if isinstance(loads_json(scenario.get("scenario_context_json")), dict)
        ),
        "当前状态": format_status(str(scenario["status"])),
        "当前已完成步骤": f"{scenario['completed_steps']}/8",
        "创建时间": scenario["created_at"],
        "最近修改时间": scenario["updated_at"],
    }
    for scenario in scenarios
]

st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

st.subheader("方案对比")
if len(scenarios) < 2:
    st.caption("至少需要两个实验方案才能进行对比。")
else:
    scenario_labels = {
        f"{scenario['name']}（完成 {scenario['completed_steps']}/8）": int(scenario["id"])
        for scenario in scenarios
    }
    selected_labels = st.multiselect(
        "选择2到4个方案进行对比",
        options=list(scenario_labels),
        max_selections=4,
    )
    if len(selected_labels) == 1:
        st.warning("请至少选择两个方案。")
    if len(selected_labels) >= 2:
        comparison_service = DecisionService()
        comparison_rows = comparison_service.build_scenario_comparison(
            [scenario_labels[label] for label in selected_labels]
        )
        if len(comparison_rows) < 2:
            st.warning("所选方案中可用于对比的正式结果不足。请至少完成到库存策略。")
        else:
            comparison_df = pd.DataFrame(comparison_rows).drop(columns=["scenario_id"])
            st.dataframe(comparison_df, use_container_width=True, hide_index=True)
            chart_df = comparison_df.melt(
                id_vars="方案名称",
                value_vars=["正式预测值", "计划生产量", "最大负荷率", "正式订购量", "计划相关成本", "风险数量"],
                var_name="指标",
                value_name="数值",
            )
            fig = px.bar(
                chart_df,
                x="方案名称",
                y="数值",
                color="指标",
                barmode="group",
                title="方案关键指标对比",
            )
            fig.update_layout(height=380, margin=dict(l=10, r=10, t=45, b=10))
            st.plotly_chart(fig, use_container_width=True)
            recommendation = recommend_scenario(comparison_rows)
            if recommendation:
                st.info(
                    f"推荐方案：{recommendation['方案名称']}。推荐理由：优先选择风险数量较少、缺货较少、产能负荷更稳、计划相关成本更低的方案。"
                )
            best_cost = comparison_df["计划相关成本"].min()
            worst_load = comparison_df["最大负荷率"].max()
            st.caption(
                f"差异摘要：最低计划相关成本 {best_cost:,.2f}；最高产能负荷率 {worst_load:,.2f}%。"
            )

st.subheader("方案操作")
for scenario in scenarios:
    title = f"{scenario['name']} · {format_status(str(scenario['status']))} · 已完成 {scenario['completed_steps']}/8"
    with st.expander(title, expanded=scenario["id"] == current_scenario_id):
        col1, col2, col3, col4 = st.columns([1, 1, 1, 1])
        with col1:
            if st.button("继续实验", key=f"continue_{scenario['id']}", type="primary"):
                set_current_scenario(int(scenario["id"]))
                st.switch_page("views/overview.py")
        with col2:
            if st.button("查看模块状态", key=f"status_{scenario['id']}"):
                st.session_state[f"show_status_{scenario['id']}"] = True
        with col3:
            if st.button("设为当前", key=f"select_{scenario['id']}"):
                set_current_scenario(int(scenario["id"]))
                st.success("已切换当前实验方案。")
                st.rerun()
        with col4:
            st.caption(f"类型：{scenario['scenario_type']}，周期：{scenario['analysis_period']} 月")

        if st.session_state.get(f"show_status_{scenario['id']}", False):
            render_module_status_table(repository.get_module_statuses(int(scenario["id"])))

        with st.form(f"copy_form_{scenario['id']}"):
            copy_name = st.text_input(
                "复制后的方案名称",
                value=f"{scenario['name']} - 副本",
                key=f"copy_name_{scenario['id']}",
            )
            copy_submitted = st.form_submit_button("复制方案")
            if copy_submitted:
                error = validate_required_text(copy_name, "复制后的方案名称")
                if error:
                    st.error(error)
                else:
                    new_id = repository.duplicate_scenario(int(scenario["id"]), copy_name.strip())
                    set_current_scenario(new_id)
                    st.success("方案已复制，复制后的模块状态已恢复为初始状态。")
                    st.rerun()

        with st.form(f"rename_form_{scenario['id']}"):
            new_name = st.text_input(
                "新方案名称",
                value=scenario["name"],
                key=f"rename_name_{scenario['id']}",
            )
            rename_submitted = st.form_submit_button("重命名")
            if rename_submitted:
                error = validate_required_text(new_name, "新方案名称")
                if error:
                    st.error(error)
                else:
                    repository.rename(int(scenario["id"]), new_name.strip())
                    st.success("方案名称已更新。")
                    st.rerun()

        delete_confirmed = st.checkbox(
            "确认删除该方案（软删除，可保留数据库记录）",
            key=f"delete_confirm_{scenario['id']}",
        )
        if st.button(
            "删除方案",
            key=f"delete_{scenario['id']}",
            disabled=not delete_confirmed,
        ):
            scenario_id = int(scenario["id"])
            repository.soft_delete(scenario_id)
            if current_scenario_id == scenario_id:
                set_current_scenario(None)
            st.success("方案已删除。")
            st.rerun()
