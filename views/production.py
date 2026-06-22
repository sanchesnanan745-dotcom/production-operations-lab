import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.ui.components import render_experiment_guide, render_module_footer
from src.services.production_service import (
    DEFAULT_BEGINNING_INVENTORY,
    DEFAULT_INVENTORY_UNIT_COST,
    DEFAULT_MAX_OVERTIME_CAPACITY,
    DEFAULT_OVERTIME_UNIT_COST,
    DEFAULT_REGULAR_CAPACITY,
    DEFAULT_REGULAR_UNIT_COST,
    DEFAULT_SHORTAGE_UNIT_COST,
    DEFAULT_TARGET_ENDING_INVENTORY,
    FLOAT_TOLERANCE,
    ProductionService,
    build_preset_plans,
    build_risk_note,
    calculate_production_plan,
)
from src.services.production_period_service import (
    ProductionPeriodService,
    generate_period_plan,
    period_plan_to_excel,
    recalculate_period_plan,
)
from src.services.state_service import get_current_scenario_id, set_module_draft
from src.ui.layout import render_module_access_guard, render_page_header


MODULE_CODE = "production"


def fmt(value: float) -> str:
    return f"{value:,.2f}"


def build_flow_figure(plan: dict[str, float]) -> go.Figure:
    demand_fulfilled = min(plan["forecast_demand"], plan["available_qty"])
    shortage_qty = float(plan["shortage_qty"])
    rows = [
        ("可供量来源", "期初库存", plan["beginning_inventory"], "#93c5fd"),
        ("可供量来源", "正常生产", plan["regular_qty"], "#2563eb"),
        ("可供量来源", "加班生产", plan["overtime_qty"], "#f59e0b"),
        ("可供量去向", "满足预测需求", demand_fulfilled, "#10b981"),
        ("可供量去向", "期末库存", plan["ending_inventory"], "#86efac"),
    ]
    if shortage_qty > 0:
        rows.append(("未满足需求", "缺货量", shortage_qty, "#ef4444"))

    figure = go.Figure()
    for category, name, value, color in rows:
        if value <= 0:
            continue
        figure.add_trace(
            go.Bar(
                y=[category],
                x=[value],
                name=name,
                orientation="h",
                marker_color=color,
                text=[f"{name}<br>{value:.0f} 台"],
                textposition="inside",
                insidetextanchor="middle",
                hovertemplate=f"{category}<br>{name}: %{{x:.0f}} 台<extra></extra>",
            )
        )
    figure.add_vline(
        x=plan["forecast_demand"],
        line_dash="dash",
        line_color="#ef4444",
        annotation_text=f"预测需求 {plan['forecast_demand']:.0f}",
        annotation_position="top right",
    )
    figure.update_layout(
        barmode="stack",
        height=330,
        margin=dict(l=10, r=10, t=45, b=25),
        title="可供量来源与去向",
        xaxis_title="数量（台）",
        yaxis_title="",
        legend_title_text="组成项目",
        uniformtext_minsize=11,
        uniformtext_mode="show",
    )
    return figure


def plan_to_row(plan: dict[str, float | str]) -> dict[str, object]:
    return {
        "方案": plan["plan_name"],
        "方案逻辑": plan.get("plan_logic", ""),
        "正常生产量": plan["regular_qty"],
        "加班生产量": plan["overtime_qty"],
        "计划总产量": plan["total_plan_qty"],
        "可供数量": plan["available_qty"],
        "预计期末库存": plan["ending_inventory"],
        "缺货量": plan["shortage_qty"],
        "目标库存差异": plan["target_inventory_gap"],
        "总成本": plan["total_cost"],
        "风险提示": plan["risk_note"],
    }


render_page_header("3 生产计划", "基于正式预测结果制定主生产计划。", MODULE_CODE)
if not render_module_access_guard(MODULE_CODE):
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

service = ProductionService()
selected_forecast = service.get_selected_forecast(scenario_id)
if selected_forecast is None:
    st.warning("尚未找到正式预测结果。请先在需求预测页面正式提交预测结果。")
    st.stop()

render_experiment_guide(
    "本页实验指导",
    [
        "先确认正式预测来源，再用期初库存、目标期末库存和产能约束计算推荐生产量。",
        "比较预设方案与自定义方案时，重点看计划总产量、可供数量、期末库存、缺货量和总成本。",
        "可供量流向图用于判断“数量从哪里来、用到哪里去”，预测需求参考线能帮助识别缺货或库存结余。",
        "学生决策区不是重复录入数据，而是记录你为什么选择该方案以及你认为最大的执行风险。",
    ],
)

model_forecast_value = float(selected_forecast["forecast_value"])
adopted_forecast_value = float(
    selected_forecast["adopted_forecast_value"]
    if selected_forecast["adopted_forecast_value"] is not None
    else selected_forecast["forecast_value"]
)
manual_adjustment = (
    adopted_forecast_value
    if abs(adopted_forecast_value - model_forecast_value) > 1e-6
    else None
)

st.subheader("正式预测来源")
cols = st.columns(4)
cols[0].metric("预测方法", str(selected_forecast["method_label"]))
cols[1].metric("模型预测值", fmt(model_forecast_value))
cols[2].metric("人工调整值", "-" if manual_adjustment is None else fmt(manual_adjustment))
cols[3].metric("正式采用预测值", fmt(adopted_forecast_value))

with st.expander("查看预测依据"):
    st.write(f"预测运行ID：{selected_forecast['id']}")
    st.write(f"选择理由：{selected_forecast['student_reason'] or '未填写'}")
    st.write(f"方法局限：{selected_forecast['method_limit'] or '未填写'}")

st.subheader("计划参数")
with st.form("production_parameter_form"):
    col1, col2, col3, col4 = st.columns(4)
    beginning_inventory = col1.number_input(
        "期初成品库存",
        min_value=0.0,
        value=DEFAULT_BEGINNING_INVENTORY,
        step=1.0,
    )
    target_ending_inventory = col2.number_input(
        "目标期末库存",
        min_value=0.0,
        value=DEFAULT_TARGET_ENDING_INVENTORY,
        step=1.0,
    )
    regular_capacity = col3.number_input(
        "正常生产能力",
        min_value=0.0,
        value=DEFAULT_REGULAR_CAPACITY,
        step=1.0,
    )
    max_overtime_capacity = col4.number_input(
        "最大加班能力",
        min_value=0.0,
        value=DEFAULT_MAX_OVERTIME_CAPACITY,
        step=1.0,
    )

    cost_cols = st.columns(4)
    regular_unit_cost = cost_cols[0].number_input(
        "正常生产成本（元/台）",
        min_value=0.0,
        value=DEFAULT_REGULAR_UNIT_COST,
        step=1.0,
    )
    overtime_unit_cost = cost_cols[1].number_input(
        "加班生产成本（元/台）",
        min_value=0.0,
        value=DEFAULT_OVERTIME_UNIT_COST,
        step=1.0,
    )
    inventory_unit_cost = cost_cols[2].number_input(
        "库存成本（元/台/周期）",
        min_value=0.0,
        value=DEFAULT_INVENTORY_UNIT_COST,
        step=1.0,
    )
    shortage_unit_cost = cost_cols[3].number_input(
        "缺货成本（元/台）",
        min_value=0.0,
        value=DEFAULT_SHORTAGE_UNIT_COST,
        step=1.0,
    )
    parameter_submitted = st.form_submit_button("刷新计划方案", type="primary")

if parameter_submitted:
    set_module_draft(scenario_id, MODULE_CODE)
    st.success("计划参数已作为草稿刷新。草稿不会触发下游失效。")

recommended_qty = max(
    0.0, adopted_forecast_value + target_ending_inventory - beginning_inventory
)
st.subheader("推荐生产量计算")
st.info(
    "推荐生产量 = max(0, 预测需求 + 目标期末库存 - 期初库存) "
    f"= max(0, {adopted_forecast_value:.0f} + {target_ending_inventory:.0f} - {beginning_inventory:.0f}) "
    f"= {recommended_qty:.0f}"
)

plans: list[dict[str, object]] = build_preset_plans(
    adopted_forecast_value,
    beginning_inventory,
    target_ending_inventory,
    regular_capacity,
    max_overtime_capacity,
    regular_unit_cost,
    overtime_unit_cost,
    inventory_unit_cost,
    shortage_unit_cost,
)

st.subheader("自定义方案")
custom_cols = st.columns(2)
custom_regular_qty = custom_cols[0].number_input(
    "自定义正常生产量",
    min_value=0.0,
    value=min(recommended_qty, regular_capacity),
    step=1.0,
)
custom_overtime_qty = custom_cols[1].number_input(
    "自定义加班生产量",
    min_value=0.0,
    value=min(max(0.0, recommended_qty - regular_capacity), max_overtime_capacity),
    step=1.0,
)

custom_plan: dict[str, object] | None = None
custom_error = ""
try:
    custom_calculation = calculate_production_plan(
        adopted_forecast_value,
        beginning_inventory,
        target_ending_inventory,
        regular_capacity,
        max_overtime_capacity,
        custom_regular_qty,
        custom_overtime_qty,
        regular_unit_cost,
        overtime_unit_cost,
        inventory_unit_cost,
        shortage_unit_cost,
    )
    custom_plan = {
        "plan_type": "custom",
        "plan_name": "自定义方案",
        **custom_calculation,
        "risk_note": build_risk_note(custom_calculation),
    }
    plans.append(custom_plan)
except ValueError as exc:
    custom_error = str(exc)
    st.error(custom_error)

st.subheader("多方案对比表")
compare_df = pd.DataFrame([plan_to_row(plan) for plan in plans])
st.dataframe(compare_df, use_container_width=True, hide_index=True)

plan_options = [str(plan["plan_name"]) for plan in plans]
selected_plan_name = st.selectbox("选择用于查看和正式提交的方案", options=plan_options)
selected_plan = next(plan for plan in plans if plan["plan_name"] == selected_plan_name)

metric_cols = st.columns(6)
metric_cols[0].metric("计划总产量", fmt(float(selected_plan["total_plan_qty"])))
metric_cols[1].metric("可供数量", fmt(float(selected_plan["available_qty"])))
metric_cols[2].metric("预计期末库存", fmt(float(selected_plan["ending_inventory"])))
metric_cols[3].metric("缺货量", fmt(float(selected_plan["shortage_qty"])))
metric_cols[4].metric("加班量", fmt(float(selected_plan["overtime_qty"])))
metric_cols[5].metric("总成本", fmt(float(selected_plan["total_cost"])))

if float(selected_plan["shortage_qty"]) > FLOAT_TOLERANCE:
    st.error(f"该方案预计缺货 {float(selected_plan['shortage_qty']):.0f} 台。")
elif float(selected_plan["target_inventory_gap"]) < -FLOAT_TOLERANCE:
    st.warning(
        f"该方案未达到目标期末库存，差异 {float(selected_plan['target_inventory_gap']):.0f} 台。"
    )
elif "明显高于目标" in str(selected_plan["risk_note"]):
    st.warning(str(selected_plan["risk_note"]))
else:
    st.success("该方案无明显缺货风险。")

st.subheader("可供量流向图")
st.plotly_chart(build_flow_figure(selected_plan), use_container_width=True)

st.subheader("学生决策")
st.info(
    "学生决策用于形成正式生产计划的管理解释。"
    "“允许出现缺货”会影响是否允许提交有缺货的方案；"
    "“主要风险”和“选择理由”会随正式结果保存，并在综合决策与实验报告中作为分析依据。"
)
allow_shortage = st.checkbox("允许出现缺货", value=False)
risk_choice = st.selectbox(
    "主要风险",
    options=[
        "产能不足风险",
        "缺货交付风险",
        "库存积压风险",
        "加班成本偏高",
        "其他",
    ],
)
custom_risk = ""
if risk_choice == "其他":
    custom_risk = st.text_input("填写主要风险")
decision_reason = st.text_area("选择理由", placeholder="说明为什么选择该生产计划方案。")

if st.button("正式提交生产计划并进入物料需求", type="primary"):
    if float(selected_plan["regular_qty"]) > regular_capacity:
        st.error("正常生产量不能超过正常能力。")
        st.stop()
    if float(selected_plan["overtime_qty"]) > max_overtime_capacity:
        st.error("加班生产量不能超过最大加班能力。")
        st.stop()
    if float(selected_plan["total_plan_qty"]) > regular_capacity + max_overtime_capacity:
        st.error("计划总产量超过总能力。")
        st.stop()
    if float(selected_plan["shortage_qty"]) > FLOAT_TOLERANCE and not allow_shortage:
        st.error("该方案存在缺货。若确需提交，请勾选允许出现缺货并说明理由。")
        st.stop()
    if not decision_reason.strip():
        st.error("请填写选择理由。")
        st.stop()
    final_risk_note = custom_risk.strip() if risk_choice == "其他" else risk_choice
    if not final_risk_note:
        st.error("请填写主要风险。")
        st.stop()
    combined_risk_note = f"{final_risk_note}；{selected_plan['risk_note']}"

    changed = service.submit_official_plan(
        scenario_id=scenario_id,
        forecast_run_id=int(selected_forecast["id"]),
        adopted_forecast_value=adopted_forecast_value,
        plan_name=str(selected_plan["plan_name"]),
        plan_type=str(selected_plan["plan_type"]),
        plan=selected_plan,  # type: ignore[arg-type]
        decision_reason=decision_reason.strip(),
        risk_note=combined_risk_note,
    )
    if changed:
        st.success("生产计划已正式提交，production模块版本已更新。")
    else:
        st.info("本次正式结果与上一正式版本一致，版本未重复增加。")
    st.switch_page("views/material.py")

st.divider()
st.subheader("\u5206\u671f\u751f\u4ea7\u8ba1\u5212")
period_service = ProductionPeriodService()
official_plan = service.get_selected_plan(scenario_id)
if official_plan is None:
    st.info("\u6b63\u5f0f\u63d0\u4ea4\u751f\u4ea7\u8ba1\u5212\u540e\uff0c\u53ef\u5728\u8fd9\u91cc\u62c6\u5206\u4e3a4\u5468\u5206\u671f\u751f\u4ea7\u8ba1\u5212\u3002")
else:
    saved_period_rows = period_service.get_selected_period_plan(scenario_id)
    recommended_period_rows = generate_period_plan(
        float(official_plan["adopted_forecast_value"]),
        float(official_plan["beginning_inventory"]),
        float(official_plan["total_plan_qty"]),
        float(official_plan["regular_capacity"]),
        float(official_plan["max_overtime_capacity"]),
    )
    if (
        "period_plan_rows" not in st.session_state
        or st.session_state.get("period_plan_source") != int(official_plan["id"])
    ):
        st.session_state["period_plan_rows"] = saved_period_rows or recommended_period_rows
        st.session_state["period_plan_source"] = int(official_plan["id"])

    action_cols = st.columns(5)
    if action_cols[0].button("\u751f\u6210\u63a8\u8350\u8ba1\u5212"):
        st.session_state["period_plan_rows"] = recommended_period_rows
    if action_cols[3].button("\u6062\u590d\u63a8\u8350\u65b9\u6848"):
        st.session_state["period_plan_rows"] = recommended_period_rows

    col_period_no = "\u5468\u6b21"
    col_period_label = "\u5468\u671f"
    col_forecast = "\u9884\u6d4b\u9700\u6c42"
    col_beginning = "\u671f\u521d\u5e93\u5b58"
    col_planned = "\u8ba1\u5212\u751f\u4ea7\u91cf"
    col_regular = "\u6b63\u5e38\u751f\u4ea7\u91cf"
    col_overtime = "\u52a0\u73ed\u751f\u4ea7\u91cf"
    col_ending = "\u671f\u672b\u5e93\u5b58"
    col_shortage = "\u7f3a\u8d27\u91cf"
    col_warning = "\u4ea7\u80fd\u63d0\u793a"

    display_rows = [
        {
            col_period_no: row["period_no"],
            col_period_label: row["period_label"],
            col_forecast: round(float(row["forecast_demand"]), 2),
            col_beginning: round(float(row["beginning_inventory"]), 2),
            col_planned: float(row["planned_qty"]),
            col_regular: round(float(row["regular_qty"]), 2),
            col_overtime: round(float(row["overtime_qty"]), 2),
            col_ending: round(float(row["ending_inventory"]), 2),
            col_shortage: round(float(row["shortage_qty"]), 2),
            col_warning: row.get("capacity_warning", ""),
        }
        for row in st.session_state["period_plan_rows"]
    ]

    edited_df = st.data_editor(
        pd.DataFrame(display_rows),
        disabled=[
            col_period_no,
            col_period_label,
            col_forecast,
            col_beginning,
            col_regular,
            col_overtime,
            col_ending,
            col_shortage,
            col_warning,
        ],
        column_config={
            col_period_no: st.column_config.NumberColumn(col_period_no, width="small"),
            col_period_label: st.column_config.TextColumn(col_period_label),
            col_forecast: st.column_config.NumberColumn(col_forecast, format="%.2f"),
            col_beginning: st.column_config.NumberColumn(col_beginning, format="%.2f"),
            col_planned: st.column_config.NumberColumn(
                "\u8ba1\u5212\u751f\u4ea7\u91cf\uff08\u53ef\u7f16\u8f91\uff09",
                min_value=0.0,
                step=1.0,
                format="%.0f",
                help="\u53ea\u9700\u8981\u4fee\u6539\u8fd9\u4e00\u5217\uff0c\u5176\u4ed6\u5217\u4f1a\u81ea\u52a8\u91cd\u7b97\u3002",
            ),
            col_regular: st.column_config.NumberColumn(col_regular, format="%.2f"),
            col_overtime: st.column_config.NumberColumn(col_overtime, format="%.2f"),
            col_ending: st.column_config.NumberColumn(col_ending, format="%.2f"),
            col_shortage: st.column_config.NumberColumn(col_shortage, format="%.2f"),
            col_warning: st.column_config.TextColumn(col_warning),
        },
        hide_index=True,
        use_container_width=True,
        key=f"period_plan_editor_{official_plan['id']}",
    )

    raw_rows = [
        {
            "period_no": int(row[col_period_no]),
            "period_label": row[col_period_label],
            "forecast_demand": float(row[col_forecast]),
            "beginning_inventory": float(row[col_beginning]),
            "planned_qty": float(row[col_planned]),
        }
        for row in edited_df.to_dict("records")
    ]
    try:
        recalculated_rows = recalculate_period_plan(
            raw_rows,
            float(official_plan["regular_capacity"]),
            float(official_plan["max_overtime_capacity"]),
        )
        st.session_state["period_plan_rows"] = recalculated_rows
        total_period_qty = sum(float(row["planned_qty"]) for row in recalculated_rows)
        metric_cols = st.columns(4)
        metric_cols[0].metric("\u5206\u671f\u603b\u4ea7\u91cf", f"{total_period_qty:.0f}")
        metric_cols[1].metric("\u6b63\u5f0f\u603b\u4ea7\u91cf", f"{float(official_plan['total_plan_qty']):.0f}")
        metric_cols[2].metric(
            "\u6b63\u5e38\u751f\u4ea7\u6210\u672c",
            f"{sum(float(row['regular_qty']) for row in recalculated_rows) * float(official_plan['regular_unit_cost']):,.0f}",
        )
        metric_cols[3].metric(
            "\u52a0\u73ed\u751f\u4ea7\u6210\u672c",
            f"{sum(float(row['overtime_qty']) for row in recalculated_rows) * float(official_plan['overtime_unit_cost']):,.0f}",
        )
        if abs(total_period_qty - float(official_plan["total_plan_qty"])) > FLOAT_TOLERANCE:
            st.error("\u5206\u671f\u8ba1\u5212\u603b\u4ea7\u91cf\u5fc5\u987b\u7b49\u4e8e\u6b63\u5f0f\u751f\u4ea7\u8ba1\u5212\u603b\u4ea7\u91cf\u3002")
        if any(row["capacity_warning"] for row in recalculated_rows):
            st.warning("\u90e8\u5206\u5468\u6b21\u8d85\u8fc7\u6b63\u5e38\u4ea7\u80fd\u6216\u5206\u671f\u52a0\u73ed\u80fd\u529b\uff0c\u8bf7\u68c0\u67e5\u52a0\u73ed\u5b89\u6392\u3002")
    except ValueError as exc:
        recalculated_rows = raw_rows
        st.error(str(exc))

    if action_cols[1].button("\u4fdd\u5b58\u8349\u7a3f"):
        try:
            period_service.save_period_plan(scenario_id, recalculated_rows, official=False)
            st.success("\u5206\u671f\u751f\u4ea7\u8ba1\u5212\u8349\u7a3f\u5df2\u4fdd\u5b58\u3002")
        except ValueError as exc:
            st.error(str(exc))
    if action_cols[2].button("\u6b63\u5f0f\u91c7\u7528", type="primary"):
        try:
            period_service.save_period_plan(scenario_id, recalculated_rows, official=True)
            st.success("\u5206\u671f\u751f\u4ea7\u8ba1\u5212\u5df2\u6b63\u5f0f\u91c7\u7528\u3002")
        except ValueError as exc:
            st.error(str(exc))
    action_cols[4].download_button(
        "\u5bfc\u51fa\u751f\u4ea7\u8ba1\u5212",
        data=period_plan_to_excel(recalculated_rows),
        file_name="\u5206\u671f\u751f\u4ea7\u8ba1\u5212.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
render_module_footer("production", "views/forecast.py", "views/material.py")
