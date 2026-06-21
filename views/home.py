import streamlit as st

from src.config import PROJECT_ROOT
from src.ui.layout import render_page_header


render_page_header(
    "课程实验首页",
    "围绕 USB 桌面小风扇案例，完成从需求预测到综合决策的完整生产运作实验。",
)

hero_left, hero_right = st.columns([1.08, 0.92], gap="large")
with hero_left:
    st.markdown(
        """
        <section class="home-hero">
            <div class="home-eyebrow">生产运作与控制 · 本地教学实验</div>
            <h2>把预测、计划、物料、产能和库存放到同一条决策链中理解</h2>
            <p>
                本实验平台面向本科《生产运作与控制》课程。你将以“USB桌面小风扇”为案例，
                亲手完成需求预测、生产计划、BOM展开、产能负荷、EOQ与订货点分析，并在综合决策中
                观察成本、交付、库存和能力之间的取舍。
            </p>
        </section>
        """,
        unsafe_allow_html=True,
    )

    action_cols = st.columns([1, 1, 2])
    with action_cols[0]:
        st.page_link("views/scenario_create.py", label="开始新实验", icon=":material/add_circle:")
    with action_cols[1]:
        st.page_link("views/scenario_list.py", label="我的实验", icon=":material/folder_open:")

with hero_right:
    st.image(str(PROJECT_ROOT / "assets" / "home_operations_lab.svg"), width="stretch")

st.markdown("### 课程实验希望你获得什么")
goal_cols = st.columns(4)
goals = [
    ("看懂需求影响", "理解预测结果如何改变生产数量、库存水平和交付风险。"),
    ("拆清计划逻辑", "区分BOM与工艺路线：一个回答需要什么，一个回答怎么生产。"),
    ("算明关键指标", "掌握毛需求、净需求、EOQ、安全库存和订货点的计算含义。"),
    ("做出综合权衡", "在成本、产能、库存和缺货风险之间形成有依据的方案选择。"),
]
for column, (title, body) in zip(goal_cols, goals):
    with column:
        st.markdown(
            f"""
            <div class="home-goal-card">
                <div class="home-goal-title">{title}</div>
                <div class="home-goal-body">{body}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

st.markdown("### 实验任务路线")
st.markdown(
    """
    <div class="home-flow">
        <span>案例概览</span>
        <span>需求预测</span>
        <span>生产计划</span>
        <span>物料需求</span>
        <span>产能分析</span>
        <span>库存策略</span>
        <span>综合决策</span>
        <span>实验报告</span>
    </div>
    """,
    unsafe_allow_html=True,
)

case_left, case_right = st.columns([1, 1], gap="large")
with case_left:
    st.markdown(
        """
        <div class="home-section-card">
            <h3>预置案例</h3>
            <p>
                平台内置“USB桌面小风扇生产案例”，包含产品结构、物料清单、工艺路线、
                工作中心、历史需求和库存基础数据。基础案例不会被直接修改，每次实验都会复制成独立方案。
            </p>
            <ul>
                <li>产品：USB桌面小风扇</li>
                <li>关键物料：直流电机、风扇叶片、USB电源线</li>
                <li>核心约束：需求波动、物料补货、检测中心产能和库存风险</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

with case_right:
    st.markdown(
        """
        <div class="home-section-card">
            <h3>学习方式</h3>
            <p>
                每个模块都区分草稿和正式结果。只有点击“完成本步骤并继续”后，
                结果才会进入数据库并影响下游模块；当上游正式结果变化时，相关下游结果会被标记为失效。
            </p>
            <ul>
                <li>先观察数据，再选择方法</li>
                <li>先形成方案，再比较风险</li>
                <li>先完成计算，再解释决策理由</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown(
    """
    <div class="home-start-band">
        <div>
            <strong>建议从“开始新实验”进入。</strong>
            <span>如果已经创建过方案，可以在“我的实验”中继续、复制或对比方案。</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)
