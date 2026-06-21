import pandas as pd
import plotly.express as px
import streamlit as st

from src.config import MODULE_LABELS, MODULE_KEYS
from src.repositories.scenario_repository import ScenarioRepository
from src.services.state_service import get_current_scenario_id
from src.ui.components import render_experiment_guide, render_metric_card, render_module_footer
from src.ui.layout import render_current_experiment_guard, render_page_header
from src.utils.json_utils import loads_json


render_page_header("1 案例概览", "了解 USB 桌面小风扇案例背景、产品结构和实验任务。")

if not render_current_experiment_guard():
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

repository = ScenarioRepository()
overview = repository.get_overview_data(scenario_id)
scenario = overview["scenario"]
scenario_context = loads_json(scenario.get("scenario_context_json"))
items = overview["items"]
bom = overview["bom"]
work_centers = overview["work_centers"]
routing = overview["routing"]
demand = overview["demand"]
inventory = overview["inventory"]


def render_bom_tree(bom_lines: list[dict[str, object]], item_rows: list[dict[str, object]]) -> None:
    children_by_parent: dict[str, list[dict[str, object]]] = {}
    item_names: dict[str, str] = {}
    item_lookup = {str(item["item_code"]): item for item in item_rows}
    child_codes = set()
    for line in bom_lines:
        parent_code = str(line["parent_code"])
        child_code = str(line["child_code"])
        children_by_parent.setdefault(parent_code, []).append(line)
        item_names[parent_code] = str(line["parent_name"])
        item_names[child_code] = str(line["child_name"])
        child_codes.add(child_code)

    root_codes = [code for code in children_by_parent if code not in child_codes]
    if not root_codes:
        st.info("暂无可展示的BOM结构。")
        return

    def node_html(
        item_code: str,
        level: int = 0,
        cumulative_usage: float = 1.0,
        direct_usage: float | None = None,
    ) -> str:
        children = children_by_parent.get(item_code, [])
        node_class = "bom-root-node" if level == 0 else "bom-child-node"
        item = item_lookup.get(item_code, {})
        unit = str(item.get("unit", ""))
        item_type = str(item.get("item_type", ""))
        source_type = str(item.get("source_type", ""))
        loss_rate = float(item.get("loss_rate", 0) or 0)
        badges = []
        if direct_usage is not None:
            badges.append(f"直接用量 {direct_usage:g}")
        if level > 0:
            badges.append(f"单台累计 {cumulative_usage:g}{unit}")
        if loss_rate > 0:
            badges.append(f"损耗率 {loss_rate:.1%}")
        badge_html = "".join(f'<span class="bom-node-badge">{badge}</span>' for badge in badges)
        html = [
            f'<div class="bom-node-wrap level-{level}">',
            f"""
            <div class="{node_class}">
                <div><strong>{item_code}</strong> {item_names.get(item_code, "")}</div>
                <div class="bom-node-meta">{item_type} · {source_type}</div>
                <div class="bom-node-badges">{badge_html}</div>
            </div>
            """,
        ]
        if children:
            html.append('<div class="bom-children">')
            for child in children:
                child_code = str(child["child_code"])
                quantity_per = float(child["quantity_per"])
                html.append('<div class="bom-branch">')
                html.append(f'<span class="bom-qty">父项用量 × {quantity_per:g}</span>')
                html.append(
                    node_html(
                        child_code,
                        level + 1,
                        cumulative_usage * quantity_per,
                        quantity_per,
                    )
                )
                html.append("</div>")
            html.append("</div>")
        html.append("</div>")
        return "".join(html)

    tree_html = "".join(node_html(root_code) for root_code in root_codes)
    st.markdown(
        f"""
        <style>
        .bom-tree-panel {{
            border: 1px solid #d8dee8;
            border-radius: 10px;
            background: #ffffff;
            padding: 18px 22px;
            overflow-x: auto;
        }}
        .bom-node-wrap {{ margin: 4px 0; }}
        .bom-root-node, .bom-child-node {{
            display: inline-block;
            min-width: 230px;
            padding: 9px 12px;
            border-radius: 8px;
            border: 1px solid #bfdbfe;
            background: #eff6ff;
            color: #0f172a;
            line-height: 1.35;
        }}
        .bom-root-node {{
            border-color: #2563eb;
            background: #dbeafe;
            color: #1d4ed8;
        }}
        .bom-children {{
            margin-left: 52px;
            padding-left: 28px;
            border-left: 2px solid #93c5fd;
        }}
        .bom-branch {{
            position: relative;
            margin: 14px 0;
            padding-left: 24px;
        }}
        .bom-branch::before {{
            content: "";
            position: absolute;
            left: -28px;
            top: 25px;
            width: 42px;
            border-top: 2px solid #93c5fd;
        }}
        .bom-qty {{
            display: inline-block;
            min-width: 92px;
            margin-right: 10px;
            color: #475569;
            font-size: 13px;
            vertical-align: top;
            padding-top: 8px;
        }}
        .bom-node-meta {{
            margin-top: 3px;
            color: #64748b;
            font-size: 12px;
        }}
        .bom-node-badges {{
            margin-top: 7px;
            display: flex;
            flex-wrap: wrap;
            gap: 5px;
        }}
        .bom-node-badge {{
            display: inline-flex;
            padding: 2px 7px;
            border-radius: 999px;
            background: #ffffff;
            border: 1px solid #bfdbfe;
            color: #1e3a8a;
            font-size: 12px;
            font-weight: 600;
        }}
        </style>
        <div class="bom-tree-panel">{tree_html}</div>
        """,
        unsafe_allow_html=True,
    )


render_experiment_guide(
    "本页实验指导",
    [
        "先浏览产品、BOM、工艺路线、工作中心、历史需求和库存数据，建立完整案例背景。",
        "观察BOM时重点区分直接用量和单台累计用量；半成品会继续向下展开到外购物料。",
        "观察工艺路线时思考它和BOM的区别：BOM说明需要什么物料，工艺路线说明经过哪些工序。",
        "进入下一步前，先判断哪些数据可能影响后续预测、生产、物料和产能分析。",
    ],
)

st.subheader("产品介绍")
st.write(scenario["template_description"])

if isinstance(scenario_context, dict) and scenario_context:
    st.subheader("本方案情景设定")
    context_cols = st.columns(4)
    context_cols[0].metric("市场情景", str(scenario_context.get("market_scenario", "平稳")))
    context_cols[1].metric("供应情景", str(scenario_context.get("supply_scenario", "正常")))
    context_cols[2].metric("产能情景", str(scenario_context.get("capacity_scenario", "正常")))
    context_cols[3].metric("管理目标", str(scenario_context.get("management_goal", "均衡方案")))
    adjustments = scenario_context.get("applied_adjustments", [])
    if adjustments:
        with st.expander("查看本方案已应用的数据扰动", expanded=False):
            for adjustment in adjustments:
                st.write(f"- {adjustment}")

metric_cols = st.columns(4)
with metric_cols[0]:
    render_metric_card("产品", str(scenario["product_name"]))
with metric_cols[1]:
    render_metric_card("物料数量", str(len(items)))
with metric_cols[2]:
    render_metric_card("BOM 行数", str(len(bom)))
with metric_cols[3]:
    render_metric_card("分析周期", f"{scenario['analysis_period']} 月")

st.subheader("BOM 树")
render_bom_tree(bom, items)

st.subheader("生产流程")
routing_df = pd.DataFrame(routing)[
    ["operation_code", "operation_name", "center_name", "standard_minutes"]
].rename(
    columns={
        "operation_code": "工序号",
        "operation_name": "工序名称",
        "center_name": "工作中心",
        "standard_minutes": "标准工时（分钟/台）",
    }
)
st.dataframe(routing_df, use_container_width=True, hide_index=True)

st.subheader("工作中心")
work_center_df = pd.DataFrame(work_centers)[
    [
        "center_code",
        "center_name",
        "theoretical_hours",
        "utilization_rate",
        "efficiency_rate",
        "overtime_cost_per_hour",
    ]
].rename(
    columns={
        "center_code": "编码",
        "center_name": "名称",
        "theoretical_hours": "理论工时",
        "utilization_rate": "利用率",
        "efficiency_rate": "效率",
        "overtime_cost_per_hour": "加班成本（元/小时）",
    }
)
st.dataframe(work_center_df, use_container_width=True, hide_index=True)

st.subheader("12期历史需求概览")
demand_df = pd.DataFrame(demand)[["period", "actual_demand"]].rename(
    columns={"period": "期间", "actual_demand": "实际需求"}
)
fig = px.line(demand_df, x="期间", y="实际需求", markers=True)
fig.update_layout(height=320, margin=dict(l=10, r=10, t=30, b=10))
st.plotly_chart(fig, use_container_width=True)
st.dataframe(demand_df, use_container_width=True, hide_index=True)

st.subheader("库存概览")
inventory_df = pd.DataFrame(inventory)[
    ["item_code", "item_name", "on_hand_qty", "in_transit_qty", "safety_stock"]
].rename(
    columns={
        "item_code": "物料编码",
        "item_name": "物料名称",
        "on_hand_qty": "现有量",
        "in_transit_qty": "在途量",
        "safety_stock": "安全库存",
    }
)
st.dataframe(inventory_df, use_container_width=True, hide_index=True)

st.subheader("本次实验完整流程")
flow = pd.DataFrame(
    [{"步骤": MODULE_LABELS[key], "模块代码": key} for key in MODULE_KEYS]
)
st.dataframe(flow, use_container_width=True, hide_index=True)

if st.button("开始需求预测", type="primary"):
    st.switch_page("views/forecast.py")

render_module_footer("overview", "views/scenario_list.py", "views/forecast.py")
