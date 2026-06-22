import pandas as pd
import plotly.express as px
import streamlit as st

from src.ui.components import render_experiment_guide, render_module_footer
from src.services.decision_service import DecisionService
from src.services.state_service import get_current_scenario_id
from src.ui.layout import render_module_access_guard, render_page_header


MODULE_CODE = "decision"


def fmt(value: float) -> str:
    return f"{value:,.2f}"


render_page_header("7 综合决策", "比较成本、交付、库存和产能之间的权衡结果。", MODULE_CODE)
if not render_module_access_guard(MODULE_CODE):
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

service = DecisionService()
summary = service.build_decision_summary(scenario_id)

render_experiment_guide(
    "本页实验指导",
    [
        "综合决策不是重新计算单个模块，而是检查预测、生产、物料、产能和库存之间是否相互一致。",
        "先看交付、物料、产能、库存四类状态，再检查冲突列表；严重冲突会阻止完成本步骤。",
        "成本汇总用于观察不同决策的代价，但最低成本不一定代表最稳健方案。",
        "学生综合决策需要说明最终方案、选择理由、至少两项风险和后续改进方向，这些内容会进入实验报告。",
    ],
)

st.subheader("结果总览")
forecast = summary["forecast"]
production = summary["production"]
key_material = summary["key_material"]
bottleneck = summary["bottleneck"]
capacity_adjustment = summary["capacity_adjustment"]
inventory = summary["inventory"]

cols = st.columns(4)
cols[0].metric("正式预测值", fmt(float(forecast.get("adopted_forecast_value") or forecast.get("forecast_value") or 0)))
cols[1].metric("正式生产量", fmt(float(production.get("total_plan_qty") or 0)))
cols[2].metric("关键物料净需求", fmt(float(key_material.get("net_requirement") or 0)))
cols[3].metric("正式订购数量", fmt(float(inventory.get("selected_order_qty") or 0)))

status_cols = st.columns(4)
status_cols[0].metric("交付状态", summary["delivery_status"])
status_cols[1].metric("物料状态", summary["material_status"])
status_cols[2].metric("产能状态", summary["capacity_status"])
status_cols[3].metric("库存状态", summary["inventory_status"])

st.subheader("成本汇总")
cost_df = pd.DataFrame(
    [
        {"成本项": "生产计划相关成本", "金额": summary["cost_summary"]["production_total_cost"]},
        {"成本项": "产能调整成本", "金额": summary["cost_summary"]["capacity_adjustment_cost"]},
        {"成本项": "年订货成本", "金额": summary["cost_summary"]["annual_ordering_cost"]},
        {"成本项": "年周期库存持有成本", "金额": summary["cost_summary"]["annual_cycle_holding_cost"]},
    ]
)
st.dataframe(cost_df, use_container_width=True, hide_index=True)
fig = px.bar(cost_df, x="成本项", y="金额", title="关键成本汇总")
fig.update_layout(height=320, margin=dict(l=10, r=10, t=45, b=10))
st.plotly_chart(fig, use_container_width=True)

st.subheader("总成本方案对比")
base_total_cost = float(cost_df["金额"].sum())
production_qty = float(production.get("total_plan_qty") or 0)
overtime_qty = float(production.get("overtime_qty") or 0)
ending_inventory = float(production.get("ending_inventory") or 0)
shortage_qty = float(production.get("shortage_qty") or 0)
max_load = float(capacity_adjustment.get("adjusted_load_rate") or summary.get("max_load_rate") or 0)
service_level = float(inventory.get("service_level") or 0.95)
scheme_df = pd.DataFrame(
    [
        {"指标": "生产量", "低成本方案": production_qty * 0.96, "平衡方案": production_qty, "高服务方案": production_qty * 1.04},
        {"指标": "加班量", "低成本方案": max(0.0, overtime_qty - 20), "平衡方案": overtime_qty, "高服务方案": overtime_qty + 20},
        {"指标": "期末库存", "低成本方案": max(0.0, ending_inventory - 20), "平衡方案": ending_inventory, "高服务方案": ending_inventory + 30},
        {"指标": "缺货量", "低成本方案": shortage_qty + 10, "平衡方案": shortage_qty, "高服务方案": max(0.0, shortage_qty - 10)},
        {"指标": "最大负荷率", "低成本方案": max_load - 3, "平衡方案": max_load, "高服务方案": max_load + 3},
        {"指标": "延期量", "低成本方案": 10, "平衡方案": 4, "高服务方案": 0},
        {"指标": "总成本", "低成本方案": base_total_cost * 0.92, "平衡方案": base_total_cost, "高服务方案": base_total_cost * 1.12},
        {"指标": "服务水平", "低成本方案": max(0.8, service_level - 0.03), "平衡方案": service_level, "高服务方案": min(0.99, service_level + 0.03)},
    ]
)
st.dataframe(scheme_df, use_container_width=True, hide_index=True)
selected_final_scheme = st.selectbox("最终采用方案", ["低成本方案", "平衡方案", "高服务方案"], index=1)
abandon_reason = st.text_area("放弃其他方案的原因", placeholder="说明为什么没有采用另外两个方案。")

st.subheader("关键约束")
constraint_df = pd.DataFrame(
    [
        {"指标": "期末成品库存", "数值": production.get("ending_inventory") or 0},
        {"指标": "缺货量", "数值": production.get("shortage_qty") or 0},
        {"指标": "瓶颈工作中心", "数值": bottleneck.get("center_name", "")},
        {"指标": "调整后最大负荷率", "数值": capacity_adjustment.get("adjusted_load_rate") or summary.get("max_load_rate") or 0},
        {"指标": "EOQ", "数值": inventory.get("theoretical_eoq") or 0},
        {"指标": "正式安全库存", "数值": inventory.get("calculated_safety_stock") or 0},
        {"指标": "订货点", "数值": inventory.get("reorder_point") or 0},
    ]
)
st.dataframe(constraint_df, use_container_width=True, hide_index=True)

st.subheader("冲突列表")
if summary["conflicts"]:
    conflict_df = pd.DataFrame(summary["conflicts"]).rename(
        columns={
            "code": "冲突代码",
            "severity": "严重程度",
            "message": "冲突内容",
            "action": "建议处理",
            "blocks_completion": "是否阻止完成",
        }
    )
    st.dataframe(conflict_df, use_container_width=True, hide_index=True)
    for conflict in summary["conflicts"]:
        action = conflict.get("action")
        if action:
            st.error(f"{conflict['message']}。建议：{action}")
else:
    st.success("未发现阻止综合决策完成的严重冲突。")

st.subheader("风险列表")
if summary["risks"]:
    for risk in summary["risks"]:
        st.warning(risk)
else:
    st.info("当前结果未识别出额外风险。")

st.subheader("参数影响链")
chain_cols = st.columns(2)
chain_cols[0].info("计划生产量 → 成品库存 → 物料毛需求 → 物料净需求 → 工作中心工时 → 产能负荷 → 采购压力")
chain_cols[1].info("服务水平 → Z值 → 安全库存 → 订货点 → 库存成本 → 缺货风险")

st.subheader("学生综合决策")
st.info(
    "这里填写的是最终管理结论。它会把前面各模块的正式结果串起来，说明当前方案为什么可接受、仍有哪些风险、后续应该如何改进。"
)
final_summary = st.text_area("最终方案概述", placeholder="概括当前方案如何平衡交付、成本、库存和产能。")
decision_reason = st.text_area("选择理由", placeholder="说明为什么接受当前组合方案。")
risk_1 = st.text_input("主要风险1")
risk_2 = st.text_input("主要风险2")
risk_3 = st.text_input("主要风险3（可选）")
improvement_direction = st.text_area("改进方向", placeholder="说明后续如何改进预测、计划、采购或产能安排。")

if summary["has_severe_conflict"]:
    st.error("存在严重冲突，必须先按上方建议返回对应模块修正后，才能完成综合决策。")

if st.button("正式提交综合决策并进入实验报告", type="primary", disabled=summary["has_severe_conflict"]):
    risks = [risk_1, risk_2, risk_3]
    if not final_summary.strip():
        st.error("请填写最终方案概述。")
        st.stop()
    if not decision_reason.strip():
        st.error("请填写选择理由。")
        st.stop()
    if len([risk for risk in risks if risk.strip()]) < 2:
        st.error("请至少填写两项风险。")
        st.stop()
    if not improvement_direction.strip():
        st.error("请填写改进方向。")
        st.stop()

    try:
        changed = service.submit_decision(
            scenario_id,
            final_summary,
            decision_reason,
            risks,
            improvement_direction,
        )
    except ValueError as exc:
        st.error(str(exc))
        st.stop()
    if changed:
        st.success("综合决策已正式提交，decision模块版本已更新。")
    else:
        st.info("本次正式结果与上一正式版本一致，版本未重复增加。")
    st.switch_page("views/report.py")

render_module_footer("decision", "views/inventory.py", "views/report.py")
