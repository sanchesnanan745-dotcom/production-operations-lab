import pandas as pd
import streamlit as st

from src.case_data import (
    USB_FAN_BOM_LINES,
    USB_FAN_DEMAND_HISTORY,
    USB_FAN_INVENTORY,
    USB_FAN_ITEMS,
    USB_FAN_ROUTING,
    USB_FAN_WORK_CENTERS,
)
from src.repositories.scenario_repository import ScenarioRepository
from src.ui.layout import render_page_header


render_page_header("基础数据", "查看当前系统内置的 USB 桌面小风扇案例模板。")

repository = ScenarioRepository()
templates = repository.list_case_templates()

st.subheader("案例模板")
st.dataframe(pd.DataFrame(templates), use_container_width=True, hide_index=True)

st.subheader("基础物料")
st.dataframe(pd.DataFrame(USB_FAN_ITEMS), use_container_width=True, hide_index=True)

st.subheader("BOM")
bom_df = pd.DataFrame(
    USB_FAN_BOM_LINES,
    columns=["父项编码", "子项编码", "用量", "层级", "顺序"],
)
st.dataframe(bom_df, use_container_width=True, hide_index=True)

st.subheader("工作中心")
wc_df = pd.DataFrame(
    USB_FAN_WORK_CENTERS,
    columns=[
        "编码",
        "名称",
        "资源数",
        "每日工时",
        "工作天数",
        "理论工时",
        "利用率",
        "效率",
        "加班成本",
    ],
)
st.dataframe(wc_df, use_container_width=True, hide_index=True)

st.subheader("工艺路线")
routing_df = pd.DataFrame(
    USB_FAN_ROUTING,
    columns=["产品编码", "工序号", "工序名称", "顺序", "工作中心", "标准分钟"],
)
st.dataframe(routing_df, use_container_width=True, hide_index=True)

st.subheader("历史需求")
demand_df = pd.DataFrame(
    USB_FAN_DEMAND_HISTORY,
    columns=["期间", "期间序号", "实际需求"],
)
st.dataframe(demand_df, use_container_width=True, hide_index=True)

st.subheader("库存")
inventory_df = pd.DataFrame(
    [
        {
            "物料编码": item_code,
            "现有量": values[0],
            "在途量": values[1],
            "安全库存": values[2],
            "日均需求": values[3],
            "日需求标准差": values[4],
        }
        for item_code, values in USB_FAN_INVENTORY.items()
    ]
)
st.dataframe(inventory_df, use_container_width=True, hide_index=True)
