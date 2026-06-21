import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.ui.components import render_experiment_guide, render_module_footer
from src.services.inventory_service import (
    DEFAULT_ANNUAL_DEMAND,
    DEFAULT_ANNUAL_HOLDING_COST,
    DEFAULT_ORDERING_COST,
    DEFAULT_SERVICE_LEVEL,
    DEFAULT_WORKING_DAYS_PER_YEAR,
    InventoryService,
    build_cost_curve_points,
    build_replenishment_options,
    calculate_eoq,
    calculate_eoq_metrics,
    calculate_reorder_point,
    calculate_safety_stock,
    has_shortage_conflict,
    packaging_candidates,
)
from src.services.state_service import get_current_scenario_id, set_module_draft
from src.ui.layout import render_module_access_guard, render_page_header


MODULE_CODE = "inventory"

COST_TYPE_LABELS = {
    "annual_ordering_cost": "年订货成本",
    "annual_cycle_holding_cost": "年周期库存持有成本",
    "total_relevant_cost": "总相关成本",
}


def fmt(value: float) -> str:
    return f"{value:,.2f}"


def strategy_display_rows(strategies: list[dict[str, object]], net_requirement: float) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "方案": row["strategy_name"],
                "订购数量": row["selected_order_qty"],
                "是否覆盖净需求": "是" if row["covers_net_requirement"] else "否",
                "超出净需求数量": row["excess_qty"],
                "预计库存影响": row["inventory_impact"],
                "EOQ偏差": row["eoq_deviation"],
                "风险": row["risk"],
            }
            for row in strategies
        ]
    )


render_page_header("6 库存策略", "计算 EOQ、安全库存、订货点和补货方案。", MODULE_CODE)
if not render_module_access_guard(MODULE_CODE):
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

service = InventoryService()
context = service.get_key_material_context(scenario_id, "RM002")
if context is None:
    st.warning("尚未找到直流电机的正式物料需求结果。请先在物料需求页面正式提交物料需求。")
    st.stop()

net_requirement = float(context["net_requirement"])
pack_size = int(context["pack_size"] or 20)
lead_time_days = int(context["lead_time_days"] or 5)
average_daily_demand = float(context["average_daily_demand"] or 24)
demand_std_dev = float(context["demand_std_dev"] or 4)

st.caption(
    f"当前关键物料：{context['item_code']} {context['item_name']}，本期净需求 {fmt(net_requirement)}，包装数量 {pack_size}"
)

render_experiment_guide(
    "本页实验指导",
    [
        "库存策略承接物料需求模块，当前重点分析关键物料的采购批量和补货时点。",
        "年需求量、订货成本、持有成本用于EOQ分析；日均需求、需求标准差、提前期用于安全库存和订货点分析。",
        "先理解EOQ回答“订多少更经济”，再理解订货点回答“库存降到多少时该下单”。",
        "最终补货方案要同时考虑本期净需求、包装数量、库存占用和缺货风险。",
    ],
)

tab_key, tab_eoq, tab_safety, tab_reorder, tab_plan = st.tabs(
    ["关键物料", "EOQ分析", "安全库存", "订货点", "补货方案"]
)

with tab_key:
    st.subheader("关键物料")
    st.info(
        "这里展示库存策略的输入来源。净需求来自物料需求模块；包装数量、提前期、日均需求和需求标准差来自基础库存资料。"
        "这些参数不会自动代表最优决策，需要在后续标签页中检验其对批量、库存和风险的影响。"
    )
    cols = st.columns(4)
    cols[0].metric("物料", f"{context['item_code']} {context['item_name']}")
    cols[1].metric("本期净需求", fmt(net_requirement))
    cols[2].metric("包装数量", str(pack_size))
    cols[3].metric("采购提前期", f"{lead_time_days} 天")

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "指标": "现有库存",
                    "数值": context["on_hand_qty"],
                },
                {
                    "指标": "在途数量",
                    "数值": context["in_transit_qty"],
                },
                {
                    "指标": "物料需求安全库存",
                    "数值": context["safety_stock"],
                },
                {
                    "指标": "日均需求",
                    "数值": average_daily_demand,
                },
                {
                    "指标": "日需求标准差",
                    "数值": demand_std_dev,
                },
            ]
        ),
        use_container_width=True,
        hide_index=True,
    )

with tab_eoq:
    st.subheader("EOQ分析")
    st.info(
        "EOQ用于寻找年度订货成本和持有成本之间的平衡点。"
        "操作时可以调整年需求量、单次订货成本和单位年持有成本，观察理论EOQ、包装候选和总相关成本如何变化。"
    )
    st.code("EOQ = sqrt(2 × 年需求量 × 单次订货成本 ÷ 单位年持有成本)", language="text")
    with st.form("inventory_parameter_form"):
        pcols = st.columns(4)
        annual_demand = pcols[0].number_input(
            "年需求量",
            min_value=0.0,
            value=DEFAULT_ANNUAL_DEMAND,
            step=100.0,
        )
        ordering_cost = pcols[1].number_input(
            "单次订货成本",
            min_value=0.0,
            value=DEFAULT_ORDERING_COST,
            step=10.0,
        )
        annual_holding_cost = pcols[2].number_input(
            "单位年持有成本",
            min_value=0.01,
            value=DEFAULT_ANNUAL_HOLDING_COST,
            step=0.5,
        )
        working_days = pcols[3].number_input(
            "年工作日",
            min_value=1.0,
            value=DEFAULT_WORKING_DAYS_PER_YEAR,
            step=10.0,
        )
        refresh_parameters = st.form_submit_button("刷新库存参数", type="primary")
    if refresh_parameters:
        set_module_draft(scenario_id, MODULE_CODE)
        st.success("库存参数已作为草稿刷新。草稿不会触发下游失效。")

    theoretical_eoq = calculate_eoq(annual_demand, ordering_cost, annual_holding_cost)
    eoq_down, eoq_up = packaging_candidates(theoretical_eoq, pack_size)
    rounded_eoq = eoq_up
    eoq_metrics = calculate_eoq_metrics(
        annual_demand, rounded_eoq, ordering_cost, annual_holding_cost, working_days
    )

    mcols = st.columns(4)
    mcols[0].metric("理论EOQ", fmt(theoretical_eoq))
    mcols[1].metric("向下包装候选", fmt(eoq_down))
    mcols[2].metric("向上包装候选", fmt(eoq_up))
    mcols[3].metric("总相关成本", fmt(eoq_metrics["total_relevant_cost"]))

    metric_df = pd.DataFrame(
        [
            {"指标": "年订货次数", "数值": eoq_metrics["annual_order_count"]},
            {"指标": "平均订货周期", "数值": eoq_metrics["average_order_cycle_days"]},
            {"指标": "年订货成本", "数值": eoq_metrics["annual_ordering_cost"]},
            {"指标": "年周期库存持有成本", "数值": eoq_metrics["annual_cycle_holding_cost"]},
        ]
    )
    st.dataframe(metric_df, use_container_width=True, hide_index=True)

    curve_df = pd.DataFrame(
        build_cost_curve_points(
            annual_demand,
            ordering_cost,
            annual_holding_cost,
            working_days,
            theoretical_eoq,
        )
    )
    curve_long = curve_df.melt(
        id_vars="order_qty",
        value_vars=[
            "annual_ordering_cost",
            "annual_cycle_holding_cost",
            "total_relevant_cost",
        ],
        var_name="成本类型",
        value_name="成本",
    )
    curve_long["成本类型"] = curve_long["成本类型"].map(COST_TYPE_LABELS)
    fig = px.line(
        curve_long,
        x="order_qty",
        y="成本",
        color="成本类型",
        title="EOQ成本曲线",
        labels={"order_qty": "订货批量", "成本": "成本", "成本类型": "成本类型"},
    )
    fig.update_layout(height=380, margin=dict(l=10, r=10, t=45, b=10))
    st.plotly_chart(fig, use_container_width=True)

with tab_safety:
    st.subheader("安全库存")
    st.info(
        "安全库存用于吸收提前期内的需求波动。服务水平越高，Z值通常越大，安全库存和持有成本也会增加；"
        "分析时要说明为什么选择某个服务水平，而不是只追求最高服务水平。"
    )
    service_options = {
        "90%": 0.90,
        "95%": 0.95,
        "97.5%": 0.975,
        "99%": 0.99,
        "自定义": None,
    }
    selected_service_label = st.selectbox("服务水平", list(service_options), index=1)
    if service_options[selected_service_label] is None:
        service_level = st.number_input(
            "自定义服务水平",
            min_value=0.5,
            max_value=0.999,
            value=DEFAULT_SERVICE_LEVEL,
            step=0.005,
            format="%.3f",
        )
    else:
        service_level = float(service_options[selected_service_label])

    safety = calculate_safety_stock(service_level, demand_std_dev, lead_time_days)
    base_safety = calculate_safety_stock(0.90, demand_std_dev, lead_time_days)
    safety_holding_change = (
        safety["calculated_safety_stock"] - base_safety["calculated_safety_stock"]
    ) * annual_holding_cost

    scols = st.columns(4)
    scols[0].metric("服务水平", f"{service_level:.1%}")
    scols[1].metric("Z值", fmt(safety["z_value"]))
    scols[2].metric("安全库存", fmt(safety["calculated_safety_stock"]))
    scols[3].metric("相对90%持有成本变化", fmt(safety_holding_change))
    if service_level >= 0.99:
        st.warning("服务水平很高，缺货风险降低，但安全库存和持有成本明显上升。")
    elif service_level >= 0.95:
        st.info("服务水平较稳健，适合关键物料，但仍需关注库存资金占用。")
    else:
        st.warning("服务水平偏低，库存占用较少，但缺货风险更高。")

with tab_reorder:
    st.subheader("订货点")
    st.info(
        "订货点由提前期需求和安全库存组成。请观察日均需求、提前期和服务水平变化后，订货点会如何移动，"
        "并思考过早或过晚下单分别带来什么风险。"
    )
    lead_time_demand = average_daily_demand * lead_time_days
    reorder_point = calculate_reorder_point(
        average_daily_demand,
        lead_time_days,
        safety["calculated_safety_stock"],
    )
    rcols = st.columns(4)
    rcols[0].metric("日均需求", fmt(average_daily_demand))
    rcols[1].metric("提前期需求", fmt(lead_time_demand))
    rcols[2].metric("安全库存", fmt(safety["calculated_safety_stock"]))
    rcols[3].metric("订货点", fmt(reorder_point))
    st.info("EOQ决定“订多少”，订货点决定“什么时候订”。")

    days = list(range(0, lead_time_days + 6))
    inventory_line = [max(0.0, reorder_point - average_daily_demand * day) for day in days]
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=days, y=inventory_line, mode="lines+markers", name="预计库存"))
    fig.add_hline(y=reorder_point, line_dash="dash", line_color="#2563eb", annotation_text="订货点")
    fig.add_hline(y=safety["calculated_safety_stock"], line_dash="dot", line_color="#f59e0b", annotation_text="安全库存")
    fig.update_layout(
        title="简化库存变化图",
        xaxis_title="天数",
        yaxis_title="库存数量",
        height=360,
        margin=dict(l=10, r=10, t=45, b=10),
    )
    st.plotly_chart(fig, use_container_width=True)

with tab_plan:
    st.subheader("补货方案")
    st.info(
        "补货方案把EOQ、包装数量和本期净需求放在一起比较。"
        "重点看订购数量是否覆盖净需求、超出净需求多少、偏离EOQ多少，以及这些差异带来的库存占用或缺货风险。"
    )
    custom_qty = st.number_input(
        "自定义订购数量",
        min_value=0.0,
        value=max(eoq_up, net_requirement),
        step=float(pack_size),
    )
    strategies = build_replenishment_options(
        net_requirement,
        theoretical_eoq,
        pack_size,
        custom_qty,
    )
    strategy_df = strategy_display_rows(strategies, net_requirement)
    st.dataframe(strategy_df, use_container_width=True, hide_index=True)

    selected_strategy_name = st.selectbox(
        "最终选择哪种补货方案",
        options=[str(row["strategy_name"]) for row in strategies],
    )
    selected_strategy = next(
        row for row in strategies if row["strategy_name"] == selected_strategy_name
    )
    conflict = has_shortage_conflict(
        float(selected_strategy["selected_order_qty"]), net_requirement
    )
    accept_shortage = False
    shortage_reason = ""
    if conflict:
        st.error("正式订购量低于净需求，存在严重冲突。默认不允许正式提交。")
        accept_shortage = st.checkbox("接受物料缺口")
        shortage_reason = st.text_area("接受物料缺口理由")

    st.subheader("学生分析")
    st.info(
        "学生分析用于说明最终补货方案的管理含义。"
        "这些文字会作为库存策略正式结果的一部分保存，并在综合决策和实验报告中解释你的选择。"
    )
    eoq_vs_net_reason = st.text_area(
        "EOQ为什么不等于本期净需求",
        placeholder="说明经济批量关注年度订货与持有成本，而本期净需求关注当前缺口。",
    )
    service_level_reason = st.text_area(
        "服务水平变化如何影响安全库存",
        placeholder="说明服务水平提高会提升Z值并增加安全库存。",
    )
    lead_time_reason = st.text_area(
        "提前期变化如何影响订货点",
        placeholder="说明提前期越长，提前期需求越大，订货点越高。",
    )
    final_reason = st.text_area("选择理由", placeholder="说明为什么选择当前补货方案。")
    risk_note = st.text_area("主要风险", placeholder="说明库存占用、缺货、提前期或供应风险。")

    if st.button("正式提交库存策略并进入综合决策", type="primary"):
        if conflict and (not accept_shortage or not shortage_reason.strip()):
            st.error("低于净需求的方案必须明确接受物料缺口并填写理由。")
            st.stop()
        required_texts = [
            eoq_vs_net_reason,
            service_level_reason,
            lead_time_reason,
            final_reason,
            risk_note,
        ]
        if any(not text.strip() for text in required_texts):
            st.error("请完整填写库存策略分析、选择理由和主要风险。")
            st.stop()
        combined_reason = (
            f"EOQ与净需求：{eoq_vs_net_reason.strip()}\n"
            f"服务水平影响：{service_level_reason.strip()}\n"
            f"提前期影响：{lead_time_reason.strip()}\n"
            f"方案选择：{final_reason.strip()}"
        )
        combined_risk = risk_note.strip()
        if conflict:
            combined_risk = f"{combined_risk}；接受物料缺口：{shortage_reason.strip()}"

        changed = service.submit_inventory_strategy(
            scenario_id=scenario_id,
            context=context,
            strategy=selected_strategy,
            annual_demand=annual_demand,
            ordering_cost=ordering_cost,
            annual_holding_cost=annual_holding_cost,
            working_days_per_year=working_days,
            service_level=service_level,
            student_reason=combined_reason,
            risk_note=combined_risk,
        )
        if changed:
            st.success("库存策略已正式提交，inventory模块版本已更新。")
        else:
            st.info("本次正式结果与上一正式版本一致，版本未重复增加。")
        st.switch_page("views/decision.py")

render_module_footer("inventory", "views/capacity.py", "views/decision.py")
