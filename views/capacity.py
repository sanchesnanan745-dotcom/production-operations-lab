import pandas as pd
import plotly.express as px
import streamlit as st

from src.ui.components import render_experiment_guide, render_module_footer
from src.services.capacity_service import (
    CapacityService,
    apply_capacity_adjustment,
    build_default_adjustments,
)
from src.services.scheduling_service import SchedulingService
from src.services.state_service import get_current_scenario_id, set_module_draft
from src.ui.layout import render_module_access_guard, render_page_header


MODULE_CODE = "capacity"


def fmt(value: float) -> str:
    return f"{value:,.2f}"


def result_rows(results: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "工作中心": f"{row['center_code']} {row['center_name']}",
                "包含工序": "、".join(str(op["operation_name"]) for op in row["operations"]),
                "需求工时": row["required_hours"],
                "理论工时": row["theoretical_hours"],
                "利用率": row["utilization_rate"],
                "效率": row["efficiency_rate"],
                "实际能力": row["normal_available_hours"],
                "能力差额": row["capacity_gap"],
                "负荷率": row["load_rate"],
                "状态": row["load_status"],
                "瓶颈": "是" if row["is_bottleneck"] else "否",
            }
            for row in results
        ]
    )


def adjustment_row(row: dict[str, object]) -> dict[str, object]:
    return {
        "调整方案": row["adjustment_name"],
        "类型": row["adjustment_type"],
        "调整后能力": row["adjusted_capacity"],
        "调整后负荷率": row["adjusted_load_rate"],
        "成本": row["adjustment_cost"],
        "是否完全可行": "是" if row["is_feasible"] else "否",
    }


def render_work_center_process(row: dict[str, object]) -> None:
    st.markdown("**完整计算过程**")
    st.write(f"工作中心：{row['center_code']} {row['center_name']}")
    st.write("包含工序：")
    for operation in row["operations"]:
        st.write(
            f"- {operation['operation_code']} {operation['operation_name']}："
            f"{fmt(float(operation['required_hours']))} 小时"
        )
    st.write(f"需求工时合计：{fmt(float(row['required_hours']))} 小时")
    st.write(
        "正常可用能力 = 理论工时 × 利用率 × 效率 = "
        f"{fmt(float(row['theoretical_hours']))} × {float(row['utilization_rate']):.2f} × "
        f"{float(row['efficiency_rate']):.2f} = {fmt(float(row['normal_available_hours']))} 小时"
    )
    st.write(
        "负荷率 = 需求工时 ÷ 总可用能力 × 100% = "
        f"{fmt(float(row['required_hours']))} ÷ {fmt(float(row['total_available_hours']))} × 100% "
        f"= {float(row['load_rate']):.2f}%"
    )
    st.write(f"能力差额：{fmt(float(row['capacity_gap']))} 小时")
    st.write(f"负荷状态：{row['load_status']}")


render_page_header("5 产能分析", "基于工艺路线和工作中心能力分析产能负荷。", MODULE_CODE)
if not render_module_access_guard(MODULE_CODE):
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

service = CapacityService()
selected_plan = service.get_selected_production_plan(scenario_id)
if selected_plan is None:
    st.warning("尚未找到正式生产计划。请先在生产计划页面正式提交计划。")
    st.stop()

render_experiment_guide(
    "本页实验指导",
    [
        "先阅读工艺路线，明确每台产品要经过哪些工序以及每道工序所在的工作中心。",
        "能力需求由生产数量和标准工时决定，同一工作中心的多道工序需要汇总计算。",
        "负荷分析重点看负荷率、能力差额和瓶颈工作中心；超过100%意味着当前能力不足。",
        "调整方案用于比较加班、临时能力、提高利用率或效率等措施的效果和成本，模拟降低产量不会自动修改生产计划。",
    ],
)

try:
    input_data = service.get_capacity_input_data(scenario_id)
    capacity_results = service.calculate_capacity_results(scenario_id, int(selected_plan["id"]))
except ValueError as exc:
    st.error(str(exc))
    st.stop()

st.caption(
    f"当前正式生产计划：{selected_plan['plan_name']}，计划总产量 {fmt(float(selected_plan['total_plan_qty']))} 台"
)

tab_route, tab_requirement, tab_load, tab_adjustment = st.tabs(
    ["工艺路线", "能力需求", "负荷分析", "调整方案"]
)

with tab_route:
    st.subheader("工艺路线")
    operations = input_data["routing_operations"]
    route_text = " → ".join(str(operation["operation_name"]) for operation in operations)
    st.info(route_text)
    route_df = pd.DataFrame(
        [
            {
                "顺序": operation["sequence"],
                "工序编码": operation["operation_code"],
                "工序名称": operation["operation_name"],
                "工作中心": f"{operation['center_code']} {operation['center_name']}",
                "标准分钟/台": operation["standard_minutes"],
            }
            for operation in operations
        ]
    )
    st.dataframe(route_df, use_container_width=True, hide_index=True)

    cols = st.columns(2)
    cols[0].markdown("**BOM回答：需要什么物料**")
    cols[0].write("例如外壳、电机、风扇叶片、包装盒等。")
    cols[1].markdown("**工艺路线回答：经过什么工序**")
    cols[1].write("例如部件装配、整机装配、性能检测、产品包装。")

with tab_requirement:
    st.subheader("能力需求结果")
    result_df = result_rows(capacity_results)
    st.dataframe(result_df, use_container_width=True, hide_index=True)

    chart_df = result_df.sort_values("负荷率", ascending=True)
    fig = px.bar(
        chart_df,
        x="负荷率",
        y="工作中心",
        orientation="h",
        color="状态",
        text=chart_df["负荷率"].map(lambda value: f"{value:.1f}%"),
        title="工作中心负荷率",
    )
    fig.add_vline(x=100, line_dash="dash", line_color="#ef4444")
    fig.update_layout(height=360, margin=dict(l=10, r=10, t=45, b=10))
    st.plotly_chart(fig, use_container_width=True)

with tab_load:
    st.subheader("瓶颈分析")
    bottlenecks = [row for row in capacity_results if row["is_bottleneck"]]
    bottleneck_names = [f"{row['center_code']} {row['center_name']}" for row in bottlenecks]
    st.warning(f"当前瓶颈工作中心：{'、'.join(bottleneck_names)}")

    metric_cols = st.columns(4)
    highest_load = max(float(row["load_rate"]) for row in capacity_results)
    lowest_gap = min(float(row["capacity_gap"]) for row in capacity_results)
    metric_cols[0].metric("最高负荷率", f"{highest_load:.2f}%")
    metric_cols[1].metric("最小能力差额", f"{lowest_gap:.2f} 小时")
    metric_cols[2].metric("瓶颈数量", str(len(bottlenecks)))
    metric_cols[3].metric("工作中心数量", str(len(capacity_results)))

    process_options = [f"{row['center_code']} {row['center_name']}" for row in capacity_results]
    selected_process_label = st.selectbox("选择工作中心查看完整计算过程", process_options)
    selected_process_code = selected_process_label.split(" ", 1)[0]
    selected_process = next(
        row for row in capacity_results if row["center_code"] == selected_process_code
    )
    if st.button("查看工作中心完整计算过程", type="primary"):
        st.session_state[f"capacity_process_viewed_{scenario_id}"] = True
    if st.session_state.get(f"capacity_process_viewed_{scenario_id}", False):
        render_work_center_process(selected_process)

with tab_adjustment:
    st.subheader("调整方案")
    bottleneck = max(capacity_results, key=lambda row: float(row["load_rate"]))
    st.caption(f"默认针对瓶颈工作中心：{bottleneck['center_code']} {bottleneck['center_name']}")
    default_adjustments = [
        {
            **adjustment,
            "work_center_id": int(bottleneck["id"]),
        }
        for adjustment in build_default_adjustments(bottleneck)
    ]

    st.markdown("**默认方案**")
    default_df = pd.DataFrame([adjustment_row(row) for row in default_adjustments])
    st.dataframe(default_df, use_container_width=True, hide_index=True)

    st.markdown("**自定义敏感性分析**")
    st.info("模拟降低生产数量不会修改正式生产计划。若决定采用降低产量方案，请返回生产计划修改。")
    adjustment_type = st.selectbox(
        "调整类型",
        [
            "增加加班有效工时",
            "增加临时有效能力",
            "模拟提高利用率",
            "模拟提高效率",
            "模拟降低生产数量",
            "组合调整",
        ],
    )
    parameter_values: dict[str, float] = {}
    adjustment_type_code = "overtime"

    if adjustment_type == "增加加班有效工时":
        adjustment_type_code = "overtime"
        parameter_values["overtime_hours"] = st.number_input("加班有效工时", min_value=0.0, value=2.0, step=0.5)
    elif adjustment_type == "增加临时有效能力":
        adjustment_type_code = "temporary_capacity"
        parameter_values["temporary_hours"] = st.number_input("临时有效能力小时", min_value=0.0, value=2.0, step=0.5)
    elif adjustment_type == "模拟提高利用率":
        adjustment_type_code = "utilization"
        parameter_values["utilization_rate"] = st.number_input("模拟利用率", min_value=0.0, max_value=1.0, value=min(1.0, float(bottleneck["utilization_rate"]) + 0.05), step=0.01)
    elif adjustment_type == "模拟提高效率":
        adjustment_type_code = "efficiency"
        parameter_values["efficiency_rate"] = st.number_input("模拟效率", min_value=0.0, max_value=1.0, value=min(1.0, float(bottleneck["efficiency_rate"]) + 0.05), step=0.01)
    elif adjustment_type == "模拟降低生产数量":
        adjustment_type_code = "reduce_quantity"
        parameter_values["reduction_ratio"] = st.number_input("降低生产数量比例", min_value=0.0, max_value=1.0, value=0.05, step=0.01)
    else:
        adjustment_type_code = "combined"
        combo_cols = st.columns(4)
        parameter_values["overtime_hours"] = combo_cols[0].number_input("加班有效工时", min_value=0.0, value=1.0, step=0.5)
        parameter_values["temporary_hours"] = combo_cols[1].number_input("临时能力小时", min_value=0.0, value=0.0, step=0.5)
        parameter_values["utilization_rate"] = combo_cols[2].number_input("利用率", min_value=0.0, max_value=1.0, value=float(bottleneck["utilization_rate"]), step=0.01)
        parameter_values["efficiency_rate"] = combo_cols[3].number_input("效率", min_value=0.0, max_value=1.0, value=min(1.0, float(bottleneck["efficiency_rate"]) + 0.02), step=0.01)

    custom_adjustment: dict[str, object] | None = None
    if st.button("运行产能敏感性分析", type="primary"):
        custom_result = apply_capacity_adjustment(
            bottleneck,
            adjustment_type_code,
            parameter_values,
        )
        custom_adjustment = {
            "work_center_id": int(bottleneck["id"]),
            "adjustment_name": f"自定义：{adjustment_type}",
            "adjustment_type": adjustment_type_code,
            "parameter_values": parameter_values,
            **custom_result,
        }
        st.session_state[f"capacity_sensitivity_done_{scenario_id}"] = True
        st.session_state[f"capacity_custom_adjustment_{scenario_id}"] = custom_adjustment
        set_module_draft(scenario_id, MODULE_CODE)
        st.success("产能敏感性分析已完成，模拟结果不会覆盖正式方案。")

    saved_custom = st.session_state.get(f"capacity_custom_adjustment_{scenario_id}")
    all_adjustments = default_adjustments + ([saved_custom] if saved_custom else [])
    if saved_custom:
        st.dataframe(
            pd.DataFrame([adjustment_row(saved_custom)]),
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("学生决策")
    st.info(
        "学生决策用于确认你是否正确识别瓶颈，以及为什么选择某个能力调整方案。"
        "选择理由和风险说明会保存为正式产能分析的一部分，并进入综合决策与实验报告。"
    )
    identified_bottleneck = st.selectbox("识别瓶颈工作中心", options=[f"{row['center_code']} {row['center_name']}" for row in capacity_results])
    selected_adjustment_name = st.selectbox(
        "选择正式调整方案",
        options=[str(row["adjustment_name"]) for row in all_adjustments],
    )
    selected_adjustment = next(
        row for row in all_adjustments if row["adjustment_name"] == selected_adjustment_name
    )
    selected_adjustment["work_center_id"] = int(bottleneck["id"])
    if not selected_adjustment["is_feasible"]:
        st.warning("该调整后负荷率仍超过100%，可以保存为备选，但不能标记为完全可行。")

    student_reason = st.text_area("选择理由", placeholder="说明为什么选择该产能调整方案。")
    risk_note = st.text_area("风险说明", placeholder="说明能力余量、加班依赖或调整执行风险。")

    if st.button("正式提交产能分析并进入库存策略", type="primary"):
        if identified_bottleneck not in bottleneck_names:
            st.error("请正确识别当前瓶颈工作中心。")
            st.stop()
        if not st.session_state.get(f"capacity_process_viewed_{scenario_id}", False):
            st.error("正式提交前至少需要查看一个工作中心完整计算过程。")
            st.stop()
        if not st.session_state.get(f"capacity_sensitivity_done_{scenario_id}", False):
            st.error("正式提交前至少需要完成一次敏感性分析。")
            st.stop()
        if not student_reason.strip():
            st.error("请填写选择理由。")
            st.stop()
        if not risk_note.strip():
            st.error("请填写风险说明。")
            st.stop()

        changed = service.submit_capacity_analysis(
            scenario_id=scenario_id,
            production_plan_id=int(selected_plan["id"]),
            selected_adjustment=selected_adjustment,
            student_reason=student_reason,
            risk_note=risk_note,
        )
        if changed:
            st.success("产能分析已正式提交，capacity模块版本已更新。")
        else:
            st.info("本次正式结果与上一正式版本一致，版本未重复增加。")
        st.switch_page("views/inventory.py")

st.divider()
st.subheader("批次调度与甘特图")
scheduling_service = SchedulingService()
rule = st.selectbox("调度规则", ["FCFS", "EDD", "SPT"], help="FCFS先到先加工；EDD交货期最早优先；SPT加工时间最短优先。")
schedule = scheduling_service.calculate_schedule(scenario_id, rule=rule)
batch_df = pd.DataFrame(schedule["ordered_batches"])
st.markdown("**批次计划**")
st.dataframe(batch_df, use_container_width=True, hide_index=True)

schedule_df = pd.DataFrame(schedule["schedule_rows"])
if not schedule_df.empty:
    display_df = schedule_df.copy()
    display_df["start_time"] = pd.to_datetime(display_df["start_time"])
    display_df["end_time"] = pd.to_datetime(display_df["end_time"])
    st.markdown("**批次加工顺序**")
    st.dataframe(
        display_df[
            [
                "batch_code",
                "operation_code",
                "operation_name",
                "work_center_name",
                "start_time",
                "end_time",
                "duration_hours",
                "tardiness_hours",
            ]
        ],
        use_container_width=True,
        hide_index=True,
    )
    fig = px.timeline(
        display_df,
        x_start="start_time",
        x_end="end_time",
        y="work_center_name",
        color="batch_code",
        hover_data=["operation_name", "duration_hours", "tardiness_hours"],
        title=f"{rule} 调度甘特图",
    )
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(height=420, margin=dict(l=10, r=10, t=45, b=10))
    st.plotly_chart(fig, use_container_width=True)

metric_cols = st.columns(4)
metric_cols[0].metric("总完工时间(小时)", f"{schedule['makespan_hours']:.2f}")
metric_cols[1].metric("延期批次数", str(schedule["tardy_batch_count"]))
metric_cols[2].metric("平均延期时间(小时)", f"{schedule['average_tardiness_hours']:.2f}")
metric_cols[3].metric("规则", rule)
if st.button("保存调度结果"):
    scheduling_service.save_schedule(scenario_id, schedule)
    st.success("调度结果已保存，可进入报告和Excel导出。")
if schedule["work_center_wait_hours"]:
    wait_df = pd.DataFrame(
        [
            {"工作中心": center, "等待时间(小时)": hours}
            for center, hours in schedule["work_center_wait_hours"].items()
        ]
    )
    st.dataframe(wait_df, use_container_width=True, hide_index=True)

render_module_footer("capacity", "views/material.py", "views/inventory.py")
