import pandas as pd
import plotly.express as px
import streamlit as st
from datetime import date, timedelta

from src.ui.components import render_experiment_guide, render_module_footer
from src.services.material_service import (
    MaterialService,
    calculate_material_requirement,
)
from src.services.purchase_service import PurchaseService
from src.services.state_service import get_current_scenario_id, set_module_draft
from src.ui.layout import render_module_access_guard, render_page_header


MODULE_CODE = "material"


def fmt(value: float) -> str:
    return f"{value:,.2f}"


def render_tree_node(node: dict[str, object], level: int = 0) -> None:
    margin_left = 28 * level
    direct_usage = node.get("direct_usage")
    usage_text = "" if direct_usage is None else f" · 直接用量 {float(direct_usage):g}"
    bullet = "•" if level == 0 else "–"
    st.markdown(
        f"""
        <div style="margin-left:{margin_left}px; margin-bottom:10px;">
            <span style="display:inline-block; width:18px;">{bullet}</span>
            <strong>{node['item_code']} {node['item_name']}</strong>
            <span>（{node['item_type']}，{node['source_type']}）{usage_text}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    for child in node.get("children", []):
        render_tree_node(child, level + 1)


def requirement_display_rows(rows: list[dict[str, object]]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "物料": f"{row['item_code']} {row['item_name']}",
                "类型": row["item_type"],
                "单台用量": row["final_usage_per_product"],
                "基础毛需求": row["basic_gross_requirement"],
                "损耗率": row["loss_rate"],
                "调整后毛需求": row["adjusted_gross_requirement"],
                "现有库存": row["on_hand_qty"],
                "在途数量": row["in_transit_qty"],
                "安全库存": row["safety_stock"],
                "净需求": row["net_requirement"],
                "预计结余": row["expected_surplus"],
                "状态": row["material_status"],
            }
            for row in rows
        ]
    )


def render_calculation_process(row: dict[str, object]) -> None:
    st.markdown("**完整计算过程**")
    st.write(f"生产计划：计划生产量 {fmt(float(row['plan_qty']))}")
    paths = row.get("paths", [])
    if paths:
        st.write("BOM路径：")
        for path in paths:
            st.write(f"- {path['path']}，路径用量 {float(path['usage']):g}")
    st.write(f"最终用量：{float(row['final_usage_per_product']):g}")
    st.write(
        f"基础毛需求 = 生产计划 × 最终用量 = {fmt(float(row['plan_qty']))} × "
        f"{float(row['final_usage_per_product']):g} = {fmt(float(row['basic_gross_requirement']))}"
    )
    st.write(f"损耗率：{float(row['loss_rate']) * 100:.2f}%")
    st.write(f"调整后毛需求：{fmt(float(row['adjusted_gross_requirement']))}")
    st.write(f"库存：{fmt(float(row['on_hand_qty']))}")
    st.write(f"在途：{fmt(float(row['in_transit_qty']))}")
    st.write(f"安全库存：{fmt(float(row['safety_stock']))}")
    st.write(
        "净需求 = max(0, 调整后毛需求 + 安全库存 - 现有库存 - 在途数量) "
        f"= {fmt(float(row['net_requirement']))}"
    )


def build_material_action_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    action_rows = []
    for row in rows:
        status = str(row["material_status"])
        net_requirement = float(row["net_requirement"])
        if status in {"无需补充", "正常补充"} and net_requirement <= 0:
            continue
        if net_requirement > 0:
            suggestion = "进入库存策略制定补货方案，正式订购量应覆盖关键物料净需求。"
        elif status == "高损耗物料":
            suggestion = "关注损耗率对调整后毛需求的放大作用，可在敏感性分析中观察损耗变化。"
        else:
            suggestion = "结合库存、在途和安全库存判断是否需要调整采购或生产安排。"

        if status == "无在途保障":
            suggestion = "没有在途数量支撑，库存策略中应重点关注订货点、提前期和补货数量。"
        elif status == "高需求物料":
            suggestion = "需求量较高，可先检查生产计划数量；若不降低产量，则需要在库存策略中安排足量补货。"
        elif status == "库存紧张":
            suggestion = "库存余量偏低，应在库存策略中确认补货量是否覆盖净需求和安全库存。"

        action_rows.append(
            {
                "物料": f"{row['item_code']} {row['item_name']}",
                "状态": status,
                "净需求": net_requirement,
                "建议处理": suggestion,
            }
        )
    return action_rows


render_page_header("4 物料需求", "展开 BOM，计算毛需求、损耗需求和净需求。", MODULE_CODE)
if not render_module_access_guard(MODULE_CODE):
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

service = MaterialService()
selected_plan = service.get_selected_production_plan(scenario_id)
if selected_plan is None:
    st.warning("尚未找到正式生产计划。请先在生产计划页面正式提交计划。")
    st.stop()

render_experiment_guide(
    "本页实验指导",
    [
        "先查看BOM结构，理解成品、半成品、外购物料之间的父子关系和累计单台用量。",
        "在毛需求页关注生产计划数量、BOM用量和损耗率如何共同决定调整后毛需求。",
        "在净需求页重点看现有库存、在途数量和安全库存如何把毛需求转换为需要补充的数量。",
        "敏感性分析只用于模拟，不会覆盖正式结果；可调整损耗率、安全库存、在途量或生产数量观察净需求变化。",
    ],
)

try:
    bom_data = service.get_bom_data(scenario_id)
    requirements = service.calculate_requirements_for_plan(scenario_id, int(selected_plan["id"]))
except ValueError as exc:
    st.error(str(exc))
    st.stop()

st.caption(
    f"当前正式生产计划：{selected_plan['plan_name']}，计划总产量 {fmt(float(selected_plan['total_plan_qty']))}"
)

tab_bom, tab_gross, tab_net, tab_analysis = st.tabs(
    ["BOM结构", "毛需求计算", "净需求计算", "物料分析"]
)

with tab_bom:
    st.subheader("BOM树形结构")
    for root in bom_data["tree"]:
        render_tree_node(root)

    st.subheader("BOM表格")
    bom_df = pd.DataFrame(bom_data["bom_lines"])[
        [
            "parent_code",
            "parent_name",
            "child_code",
            "child_name",
            "quantity_per",
            "bom_level",
            "sequence",
        ]
    ].rename(
        columns={
            "parent_code": "父项编码",
            "parent_name": "父项名称",
            "child_code": "子项编码",
            "child_name": "子项名称",
            "quantity_per": "直接用量",
            "bom_level": "层级",
            "sequence": "顺序",
        }
    )
    st.dataframe(bom_df, use_container_width=True, hide_index=True)

    item_options = [f"{item['item_code']} {item['item_name']}" for item in bom_data["items"]]
    selected_item_label = st.selectbox("点击节点查看物料信息", item_options)
    selected_item_code = selected_item_label.split(" ", 1)[0]
    selected_item = next(item for item in bom_data["items"] if item["item_code"] == selected_item_code)
    st.json(
        {
            "物料编码": selected_item["item_code"],
            "物料名称": selected_item["item_name"],
            "物料类型": selected_item["item_type"],
            "来源": selected_item["source_type"],
            "单位": selected_item["unit"],
            "损耗率": selected_item["loss_rate"],
            "是否关键物料": "是" if selected_item["is_key_item"] else "否",
        }
    )

with tab_gross:
    st.subheader("毛需求计算")
    gross_df = requirement_display_rows(requirements)[
        ["物料", "类型", "单台用量", "基础毛需求", "损耗率", "调整后毛需求", "状态"]
    ]
    st.dataframe(gross_df, use_container_width=True, hide_index=True)

    fig = px.bar(
        gross_df,
        x="物料",
        y="调整后毛需求",
        color="类型",
        title="调整后毛需求",
    )
    fig.update_layout(height=360, margin=dict(l=10, r=10, t=40, b=10))
    st.plotly_chart(fig, use_container_width=True)

with tab_net:
    st.subheader("净需求计算")
    net_df = requirement_display_rows(requirements)
    st.dataframe(net_df, use_container_width=True, hide_index=True)

    action_rows = build_material_action_rows(requirements)
    if action_rows:
        st.warning(
            "物料模块出现风险并不代表本步骤失败，它表示后续需要通过库存策略安排补货，"
            "或回到生产计划降低产量。请优先关注净需求大于0的关键物料。"
        )
        st.dataframe(pd.DataFrame(action_rows), use_container_width=True, hide_index=True)
    else:
        st.success("当前物料库存、在途和安全库存能够覆盖本期需求。")

    process_options = [f"{row['item_code']} {row['item_name']}" for row in requirements]
    selected_process_label = st.selectbox("选择物料查看计算过程", process_options)
    selected_process_code = selected_process_label.split(" ", 1)[0]
    selected_requirement = next(
        row for row in requirements if row["item_code"] == selected_process_code
    )
    if st.button("查看完整计算过程", type="primary"):
        st.session_state[f"material_process_viewed_{scenario_id}"] = True
    if st.session_state.get(f"material_process_viewed_{scenario_id}", False):
        render_calculation_process(selected_requirement)

with tab_analysis:
    st.subheader("敏感性分析")
    st.info("本次模拟不会修改正式方案。")
    sensitivity_options = [f"{row['item_code']} {row['item_name']}" for row in requirements]
    sensitivity_label = st.selectbox("选择模拟物料", sensitivity_options)
    sensitivity_code = sensitivity_label.split(" ", 1)[0]
    sensitivity_row = next(row for row in requirements if row["item_code"] == sensitivity_code)

    sim_cols = st.columns(4)
    simulated_loss_rate = sim_cols[0].number_input(
        "模拟损耗率",
        min_value=0.0,
        max_value=0.95,
        value=float(sensitivity_row["loss_rate"]),
        step=0.005,
        format="%.3f",
    )
    simulated_safety_stock = sim_cols[1].number_input(
        "模拟安全库存",
        min_value=0.0,
        value=float(sensitivity_row["safety_stock"]),
        step=1.0,
    )
    simulated_in_transit = sim_cols[2].number_input(
        "模拟在途数量",
        min_value=0.0,
        value=float(sensitivity_row["in_transit_qty"]),
        step=1.0,
    )
    simulated_plan_qty = sim_cols[3].number_input(
        "模拟生产数量",
        min_value=0.0,
        value=float(sensitivity_row["plan_qty"]),
        step=1.0,
    )

    if st.button("运行敏感性分析", type="primary"):
        simulation = calculate_material_requirement(
            simulated_plan_qty,
            float(sensitivity_row["final_usage_per_product"]),
            simulated_loss_rate,
            float(sensitivity_row["on_hand_qty"]),
            simulated_in_transit,
            simulated_safety_stock,
        )
        st.session_state[f"material_sensitivity_done_{scenario_id}"] = True
        st.session_state[f"material_sensitivity_result_{scenario_id}"] = simulation
        set_module_draft(scenario_id, MODULE_CODE)
        st.success("敏感性分析已完成，模拟不会覆盖正式值。")

    simulation_result = st.session_state.get(f"material_sensitivity_result_{scenario_id}")
    if simulation_result:
        sim_display = pd.DataFrame(
            [
                {"指标": "调整后毛需求", "正式值": sensitivity_row["adjusted_gross_requirement"], "模拟值": simulation_result["adjusted_gross_requirement"]},
                {"指标": "净需求", "正式值": sensitivity_row["net_requirement"], "模拟值": simulation_result["net_requirement"]},
                {"指标": "预计结余", "正式值": sensitivity_row["expected_surplus"], "模拟值": simulation_result["expected_surplus"]},
            ]
        )
        st.dataframe(sim_display, use_container_width=True, hide_index=True)

    st.subheader("重点物料分析")
    st.info(
        "本小节用于形成物料需求模块的正式分析文字。"
        "系统会保存你对毛需求与净需求差异、关键物料选择原因的说明，后续综合决策和实验报告会引用这些判断。"
    )
    key_item_options = [
        f"{row['item_code']} {row['item_name']}"
        for row in requirements
        if row["item_type"] in {"采购件", "包装材料"}
    ]
    default_key_index = next(
        (
            index
            for index, label in enumerate(key_item_options)
            if label.startswith("RM002 ")
        ),
        0,
    )
    key_item_label = st.selectbox(
        "选择关键库存分析物料",
        options=key_item_options,
        index=default_key_index,
    )
    gross_net_difference = st.text_area(
        "毛需求与净需求差异",
        placeholder="说明为什么毛需求、损耗后毛需求和净需求不同。",
    )
    key_item_reason = st.text_area(
        "关键物料原因",
        placeholder="说明为什么该物料值得重点关注。",
    )

    if st.button("正式提交物料需求并进入产能分析", type="primary"):
        if not st.session_state.get(f"material_process_viewed_{scenario_id}", False):
            st.error("正式提交前至少需要查看一次完整计算过程。")
            st.stop()
        if not st.session_state.get(f"material_sensitivity_done_{scenario_id}", False):
            st.error("正式提交前至少需要完成一次敏感性分析。")
            st.stop()
        if not gross_net_difference.strip():
            st.error("请填写毛需求与净需求差异。")
            st.stop()
        if not key_item_reason.strip():
            st.error("请填写关键物料原因。")
            st.stop()

        key_item_code = key_item_label.split(" ", 1)[0]
        changed = service.submit_material_requirements(
            scenario_id=scenario_id,
            production_plan_id=int(selected_plan["id"]),
            key_item_code=str(key_item_code),
            gross_net_difference=gross_net_difference,
            key_item_reason=key_item_reason,
        )
        if changed:
            st.success("物料需求已正式提交，material模块版本已更新。")
        else:
            st.info("本次正式结果与上一正式版本一致，版本未重复增加。")
        st.switch_page("views/capacity.py")

st.divider()
st.subheader("正式采购计划")
purchase_service = PurchaseService()
saved_requirements = service.get_saved_requirements(scenario_id)
if not saved_requirements:
    st.info("正式提交物料需求后，可在这里根据净需求、EOQ和采购提前期生成采购计划。")
else:
    demand_date = st.date_input("物料需求日期", value=date.today() + timedelta(days=14))
    purchase_rows = purchase_service.build_purchase_plan(scenario_id, demand_date=demand_date)
    purchase_df = pd.DataFrame(purchase_rows)
    if purchase_df.empty:
        st.info("当前没有需要采购计划覆盖的外购物料。")
    else:
        st.dataframe(
            purchase_df[
                [
                    "item_code",
                    "item_name",
                    "net_requirement",
                    "eoq",
                    "suggested_order_qty",
                    "lead_time_days",
                    "demand_date",
                    "order_date",
                    "expected_arrival_date",
                    "is_timely",
                    "purchase_status",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )
        status_counts = purchase_df["purchase_status"].value_counts().to_dict()
        st.caption(
            "；".join(f"{status}：{count}" for status, count in status_counts.items())
        )
        risky = purchase_df[purchase_df["purchase_status"].isin(["可能延误", "数量不足"])]
        if not risky.empty:
            st.error("存在缺料或延期风险，请优先检查下单日期、到货日期和订购量。")
        overstock = purchase_df[purchase_df["purchase_status"] == "库存过量"]
        if not overstock.empty:
            st.warning("部分物料按EOQ或包装倍数订购可能造成过量库存。")
        if st.button("保存正式采购计划", type="primary"):
            purchase_service.save_purchase_plan(scenario_id, purchase_rows, official=True)
            st.success("正式采购计划已保存。")

render_module_footer("material", "views/production.py", "views/capacity.py")
