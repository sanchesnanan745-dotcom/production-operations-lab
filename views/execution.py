from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from src.services.execution_service import (
    ExecutionService,
    apply_control_adjustment,
    summarize_execution,
)
from src.services.state_service import get_current_scenario_id
from src.ui.components import render_module_footer
from src.ui.layout import render_page_header


render_page_header("生产执行与监控", "把正式生产计划转化为模拟执行结果，观察异常与控制措施的影响。", "capacity")

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.warning("请先创建或选择一个实验方案。")
    st.stop()

service = ExecutionService()

st.subheader("异常事件设置")
event_options = [
    "工作中心停机",
    "物料延期到货",
    "实际需求增加",
    "工序效率下降",
    "产品废品率上升",
    "加班时间增加",
]
selected_events = st.multiselect(
    "选择一个或多个异常事件",
    event_options,
    default=["工作中心停机", "物料延期到货"],
)
event_rows = []
for event_type in selected_events:
    cols = st.columns(3)
    target = cols[0].text_input(f"{event_type}对象", value="检测中心" if event_type == "工作中心停机" else "RM002", key=f"target_{event_type}")
    value = cols[1].number_input(f"{event_type}影响值", min_value=0.0, value=2.0, step=0.5, key=f"value_{event_type}")
    note = cols[2].text_input(f"{event_type}说明", value="", key=f"note_{event_type}")
    event_rows.append(
        {
            "event_type": event_type,
            "target_code": target,
            "parameters": {"value": value},
            "impact_note": note,
        }
    )

if st.button("运行执行模拟", type="primary"):
    results = service.simulate(scenario_id, event_rows, save=True)
    st.session_state[f"execution_results_{scenario_id}"] = results
else:
    results = st.session_state.get(f"execution_results_{scenario_id}", service.simulate(scenario_id, event_rows, save=False))

result_df = pd.DataFrame(results)
st.subheader("执行结果")
st.dataframe(result_df, use_container_width=True, hide_index=True)

if not result_df.empty:
    fig1 = px.bar(
        result_df,
        x="period_label",
        y=["planned_qty", "actual_qty"],
        barmode="group",
        title="计划产量与实际产量对比图",
    )
    st.plotly_chart(fig1, use_container_width=True)

    result_df["cumulative_plan"] = result_df["planned_qty"].cumsum()
    fig2 = px.line(
        result_df,
        x="period_label",
        y=["cumulative_plan", "cumulative_completed"],
        markers=True,
        title="累计计划与累计完成量对比图",
    )
    st.plotly_chart(fig2, use_container_width=True)

    fig3 = px.area(
        result_df,
        x="period_label",
        y=["wip_qty", "delay_qty"],
        title="在制品与延期量变化图",
    )
    st.plotly_chart(fig3, use_container_width=True)

st.subheader("异常提示")
alerts = [row["alert_message"] for row in results if row.get("alert_message")]
for alert in alerts:
    st.warning(alert)
for event in event_rows:
    if event["event_type"] == "工作中心停机":
        st.info("检测中心停机可能造成预计完工时间延迟。")
    if event["event_type"] == "物料延期到货":
        st.info("电机延期到货可能造成后续批次无法按计划开工。")

st.subheader("调整方案")
adjustment = st.selectbox(
    "选择控制措施",
    [
        "增加加班",
        "增加临时设备或人员",
        "调整批次顺序",
        "延后低优先级批次",
        "拆分采购批量",
        "使用安全库存",
        "降低本期目标库存",
        "接受部分延期",
    ],
)
before = summarize_execution(results)
after = apply_control_adjustment(before, adjustment)
compare_rows = [
    {"指标": "完成产量", "调整前": before["actual_qty"], "调整后": after["完成产量"], "变化": after["完成产量"] - before["actual_qty"]},
    {"指标": "延期数量", "调整前": before["delay_qty"], "调整后": after["延期数量"], "变化": after["延期数量"] - before["delay_qty"]},
    {"指标": "最大负荷率", "调整前": 100.0, "调整后": after["最大负荷率"], "变化": after["最大负荷率"] - 100.0},
    {"指标": "加班成本", "调整前": 0.0, "调整后": after["加班成本"], "变化": after["加班成本"]},
    {"指标": "库存成本", "调整前": 0.0, "调整后": after["库存成本"], "变化": after["库存成本"]},
    {"指标": "总成本", "调整前": before["delay_qty"] * 30, "调整后": after["总成本"], "变化": after["总成本"] - before["delay_qty"] * 30},
]
st.dataframe(pd.DataFrame(compare_rows), use_container_width=True, hide_index=True)
reason = st.text_area("控制措施理由")
if st.button("保存调整方案"):
    service.save_adjustment(scenario_id, adjustment, before, after, reason)
    st.success("生产执行调整方案已保存。")

render_module_footer("capacity", "views/capacity.py", "views/decision.py")
