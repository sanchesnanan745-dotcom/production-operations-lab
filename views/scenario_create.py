import streamlit as st

from src.repositories.scenario_repository import (
    CAPACITY_SCENARIOS,
    MANAGEMENT_GOALS,
    MARKET_SCENARIOS,
    SUPPLY_SCENARIOS,
    ScenarioRepository,
)
from src.services.state_service import set_current_scenario
from src.ui.components import render_experiment_guide
from src.ui.layout import render_page_header
from src.utils.validators import validate_required_text


render_page_header("开始新实验", "从预置案例复制一份独立的实验方案。")

repository = ScenarioRepository()
templates = repository.list_case_templates()

if not templates:
    st.error("暂无可用案例模板，请先检查数据库初始化。")
    st.stop()

template_by_label = {
    f"{template['name']} · {template['product_name']}": template for template in templates
}

st.subheader("预置案例")
selected_template_label = st.selectbox("选择实验案例", options=list(template_by_label))
template = template_by_label[selected_template_label]
with st.container(border=True):
    st.markdown(f"**{template['name']}**")
    st.caption(f"产品：{template['product_name']}")
    with st.expander("查看案例简介", expanded=True):
        st.write(template["description"])
        st.write(
            "系统会把所选案例复制为独立实验方案；后续情景参数只作用于本次方案，"
            "不会修改基础模板。"
        )

render_experiment_guide(
    "情景参数说明",
    [
        "市场情景会影响复制后方案中的历史需求序列，进而影响预测结果和生产计划。",
        "供应情景会影响采购提前期、在途数量或安全库存，进而影响物料净需求和库存策略。",
        "产能情景会影响工作中心可用能力，进而影响瓶颈识别和调整方案。",
        "管理目标会轻度改变基础约束，并在概览、综合决策和报告中作为方案分析背景。",
    ],
)

st.subheader("实验方案信息")
with st.form("scenario_create_form"):
    name = st.text_input("方案名称", placeholder="例如：第1组 USB风扇基准方案")
    objective = st.text_area(
        "实验目的",
        placeholder="例如：理解需求预测变化对生产计划、物料需求和产能负荷的影响。",
    )
    scenario_type = st.selectbox(
        "方案类型",
        options=["基准方案", "稳健方案", "低成本方案", "自定义方案"],
    )
    analysis_period = st.number_input(
        "分析周期（月）",
        min_value=1,
        max_value=24,
        value=12,
        step=1,
    )
    scenario_cols = st.columns(4)
    with scenario_cols[0]:
        market_scenario = st.selectbox(
            "市场情景",
            options=list(MARKET_SCENARIOS),
            help="影响历史需求走势，改变预测和计划压力。",
        )
        st.caption(MARKET_SCENARIOS[market_scenario]["description"])
    with scenario_cols[1]:
        supply_scenario = st.selectbox(
            "供应情景",
            options=list(SUPPLY_SCENARIOS),
            help="影响采购提前期、在途量和安全库存。",
        )
        st.caption(SUPPLY_SCENARIOS[supply_scenario]["description"])
    with scenario_cols[2]:
        capacity_scenario = st.selectbox(
            "产能情景",
            options=list(CAPACITY_SCENARIOS),
            help="影响工作中心理论工时、利用率或效率。",
        )
        st.caption(CAPACITY_SCENARIOS[capacity_scenario]["description"])
    with scenario_cols[3]:
        management_goal = st.selectbox(
            "管理目标",
            options=list(MANAGEMENT_GOALS),
            index=list(MANAGEMENT_GOALS).index("均衡方案"),
            help="作为方案评价导向，影响少量基础约束。",
        )
        st.caption(MANAGEMENT_GOALS[management_goal]["description"])
    note = st.text_area("备注", placeholder="可填写小组成员、课堂批次或实验假设。")
    submitted = st.form_submit_button("使用此案例创建实验", type="primary")

if submitted:
    error = validate_required_text(name, "方案名称")
    if error:
        st.error(error)
    else:
        scenario_id = repository.create_from_template(
            template_id=int(template["id"]),
            name=name.strip(),
            objective=objective.strip(),
            scenario_type=scenario_type,
            analysis_period=int(analysis_period),
            note=note.strip(),
            market_scenario=market_scenario,
            supply_scenario=supply_scenario,
            capacity_scenario=capacity_scenario,
            management_goal=management_goal,
        )
        set_current_scenario(scenario_id)
        st.success("实验方案已创建，基础数据已复制到当前方案。")
        st.switch_page("views/overview.py")
