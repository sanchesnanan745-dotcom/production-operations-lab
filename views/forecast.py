import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.services.forecast_service import ForecastService
from src.services.state_service import get_current_scenario_id, set_module_draft
from src.ui.components import render_experiment_guide, render_module_footer
from src.ui.layout import render_module_access_guard, render_page_header


MODULE_CODE = "forecast"


METHOD_EXPLANATIONS = {
    "simple_moving_average": "取最近若干期需求的平均值作为预测值，适合波动不大、没有明显趋势的需求。",
    "weighted_moving_average": "给最近几期需求分配不同权重，越近的数据通常权重越高，适合强调近期变化。",
    "simple_exponential_smoothing": "用alpha控制近期需求的影响程度，alpha越大，对最近一期变化越敏感。",
    "linear_trend": "用t=1到n拟合一条直线并外推下一期，适合存在持续上升或下降趋势的需求。",
}


def default_wma_weights(weight_count: int) -> list[float]:
    defaults = {
        2: [0.6, 0.4],
        3: [0.5, 0.3, 0.2],
        4: [0.4, 0.3, 0.2, 0.1],
        5: [0.35, 0.25, 0.2, 0.12, 0.08],
    }
    return defaults[weight_count]


def weight_label(index: int) -> str:
    if index == 0:
        return "权重1：最近一期"
    return f"权重{index + 1}：前{index + 1}期"


def metric_axis_range(values: pd.Series) -> list[float]:
    max_value = float(values.max()) if not values.empty else 0.0
    if max_value <= 0:
        return [0, 1]
    return [0, max_value * 1.22]


def render_metric_bar(metric_df: pd.DataFrame, metric_name: str, text_format: str) -> None:
    single_metric_df = metric_df[metric_df["误差指标"] == metric_name].copy()
    single_metric_df["显示值"] = single_metric_df["数值"].map(lambda value: format(float(value), text_format))
    figure = px.bar(
        single_metric_df,
        x="方案",
        y="数值",
        text="显示值",
        title=f"{metric_name} 对比",
        color_discrete_sequence=["#2563eb"],
    )
    figure.update_traces(textposition="outside", cliponaxis=False)
    figure.update_layout(
        height=420,
        margin=dict(l=10, r=10, t=55, b=95),
        xaxis_tickangle=-22,
        xaxis_title="方案",
        yaxis_title=metric_name,
        yaxis_range=metric_axis_range(single_metric_df["数值"]),
        showlegend=False,
    )
    st.plotly_chart(figure, use_container_width=True)


def default_compare_run_ids(runs: list[dict[str, object]], limit: int = 4) -> list[int]:
    selected_ids: list[int] = []
    seen_methods = set()
    for run in runs:
        method = str(run["method"])
        if method not in seen_methods:
            selected_ids.append(int(run["id"]))
            seen_methods.add(method)
        if len(selected_ids) >= limit:
            return selected_ids
    for run in runs:
        run_id = int(run["id"])
        if run_id not in selected_ids:
            selected_ids.append(run_id)
        if len(selected_ids) >= min(limit, len(runs)):
            break
    return selected_ids


def format_metric(value: float) -> str:
    return f"{value:,.2f}"


def render_run_result(run: dict[str, object]) -> None:
    cols = st.columns(4)
    cols[0].metric("下一期预测值", format_metric(float(run["forecast_value"])))
    cols[1].metric("MAD", format_metric(float(run["mad"])))
    cols[2].metric("MSE", format_metric(float(run["mse"])))
    cols[3].metric("MAPE", f"{float(run['mape']):.2f}%")
    with st.expander("查看计算过程"):
        details_df = pd.DataFrame(run["details"])[
            [
                "period",
                "period_index",
                "actual_value",
                "predicted_value",
                "error",
                "absolute_error",
                "squared_error",
                "percentage_error",
            ]
        ].rename(
            columns={
                "period": "期间",
                "period_index": "序号",
                "actual_value": "实际值",
                "predicted_value": "预测值",
                "error": "误差",
                "absolute_error": "绝对误差",
                "squared_error": "平方误差",
                "percentage_error": "百分比误差",
            }
        )
        st.dataframe(details_df, use_container_width=True, hide_index=True)


render_page_header("2 需求预测", "运行多种预测方法，比较误差，并提交正式预测结果。", MODULE_CODE)
if not render_module_access_guard(MODULE_CODE):
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

service = ForecastService()
history = service.get_demand_history(scenario_id)
history_df = pd.DataFrame(history).sort_values("period_index")
runs = service.list_runs(scenario_id)

render_experiment_guide(
    "本页实验指导",
    [
        "先观察历史需求的走势、波动和异常月份，再决定哪些预测方法值得尝试。",
        "至少运行两种不同方法后再做正式选择，避免只凭单一模型直接进入生产计划。",
        "比较方法时重点看MAD、MSE、MAPE和预测曲线形态；误差低不代表一定最适合业务场景。",
        "如果进行人工调整，需要说明市场、促销、季节或订单信息如何影响最终采用值。",
    ],
)

tab_history, tab_methods, tab_compare, tab_decision = st.tabs(
    ["历史数据", "预测方法", "方法对比", "预测决策"]
)

with tab_history:
    st.subheader("12期需求表")
    display_history = history_df.rename(
        columns={
            "period": "期间",
            "period_index": "序号",
            "actual_demand": "实际需求",
        }
    )
    st.dataframe(display_history, use_container_width=True, hide_index=True)

    fig = px.line(
        history_df,
        x="period_index",
        y="actual_demand",
        text="period",
        markers=True,
        labels={"period_index": "期间序号", "actual_demand": "实际需求"},
    )
    fig.update_traces(textposition="top center")
    fig.update_layout(height=330, margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig, use_container_width=True)

    values = history_df["actual_demand"]
    cols = st.columns(4)
    cols[0].metric("平均值", format_metric(float(values.mean())))
    cols[1].metric("最大值", format_metric(float(values.max())))
    cols[2].metric("最小值", format_metric(float(values.min())))
    cols[3].metric("标准差", format_metric(float(values.std(ddof=0))))

    observation = st.text_area(
        "学生数据观察",
        placeholder="例如：需求在6-8月明显升高，可能存在季节性。",
        key=f"forecast_observation_{scenario_id}",
    )
    if st.button("保存观察为草稿", key="save_forecast_observation"):
        set_module_draft(scenario_id, MODULE_CODE)
        st.success("观察已作为页面草稿保存，不会触发下游失效。")
        st.rerun()
    if observation:
        st.caption("该观察目前保存在当前会话中，正式预测结果将在“预测决策”中提交。")

with tab_methods:
    st.subheader("运行预测方法")
    st.info(
        "预测方法用于从历史需求估计下一期需求。不同方法关注的信息不同：有的强调平滑波动，有的强调近期变化，有的强调趋势。"
    )

    with st.form("simple_moving_average_form"):
        st.markdown("**简单移动平均**")
        st.caption(METHOD_EXPLANATIONS["simple_moving_average"])
        window = st.slider("窗口期", min_value=2, max_value=5, value=3)
        submitted = st.form_submit_button("运行并加入方法对比", type="primary")
        if submitted:
            try:
                run = service.run_method(
                    scenario_id,
                    "simple_moving_average",
                    {"window": int(window)},
                )
                st.success("简单移动平均已加入方法对比。")
                render_run_result(run)
            except ValueError as exc:
                st.error(str(exc))

    with st.form("weighted_moving_average_form"):
        st.markdown("**加权移动平均**")
        st.caption(METHOD_EXPLANATIONS["weighted_moving_average"])
        st.caption("权重按从最近一期到较早一期输入，权重之和必须等于1。例如权重1对应最近一期，权重2对应前两期，权重3对应前三期。")
        weight_count = st.slider("权重数量", min_value=2, max_value=5, value=3)
        weights = []
        weight_cols = st.columns(weight_count)
        default_weights = default_wma_weights(weight_count)
        for index in range(weight_count):
            with weight_cols[index]:
                weights.append(
                    st.number_input(
                        weight_label(index),
                        min_value=0.0,
                        max_value=1.0,
                        value=float(default_weights[index]),
                        step=0.05,
                        key=f"wma_weight_{index}",
                    )
                )
        submitted = st.form_submit_button("运行并加入方法对比", type="primary")
        if submitted:
            try:
                run = service.run_method(
                    scenario_id,
                    "weighted_moving_average",
                    {"weights": [float(weight) for weight in weights]},
                )
                st.success("加权移动平均已加入方法对比。")
                render_run_result(run)
            except ValueError as exc:
                st.error(str(exc))

    with st.form("simple_exponential_smoothing_form"):
        st.markdown("**一次指数平滑**")
        st.caption(METHOD_EXPLANATIONS["simple_exponential_smoothing"])
        alpha = st.slider("alpha", min_value=0.05, max_value=0.95, value=0.3, step=0.05)
        submitted = st.form_submit_button("运行并加入方法对比", type="primary")
        if submitted:
            try:
                run = service.run_method(
                    scenario_id,
                    "simple_exponential_smoothing",
                    {"alpha": float(alpha)},
                )
                st.success("一次指数平滑已加入方法对比。")
                render_run_result(run)
            except ValueError as exc:
                st.error(str(exc))

    with st.form("linear_trend_form"):
        st.markdown("**线性趋势**")
        st.caption(METHOD_EXPLANATIONS["linear_trend"])
        st.caption("该方法没有需要学生手动调整的参数，系统会自动使用 t=1 到 n 的普通最小二乘拟合趋势线。")
        submitted = st.form_submit_button("运行并加入方法对比", type="primary")
        if submitted:
            try:
                run = service.run_method(scenario_id, "linear_trend", {})
                st.success("线性趋势已加入方法对比。")
                render_run_result(run)
            except ValueError as exc:
                st.error(str(exc))

with tab_compare:
    st.subheader("方法对比")
    runs = service.list_runs(scenario_id)
    if not runs:
        st.info("请先在“预测方法”中至少运行一种方法。")
    else:
        compare_df = pd.DataFrame(
            [
                {
                    "运行ID": run["id"],
                    "方法": run["method_label"],
                    "下一期预测值": run["forecast_value"],
                    "MAD": run["mad"],
                    "MSE": run["mse"],
                    "MAPE": run["mape"],
                    "是否正式选择": "是" if run["is_selected"] else "否",
                    "创建时间": run["created_at"],
                }
                for run in runs
            ]
        )
        st.dataframe(compare_df, use_container_width=True, hide_index=True)

        run_by_id = {int(run["id"]): run for run in runs}
        selected_run_ids = st.multiselect(
            "选择进入图表对比的运行方案",
            options=[int(run["id"]) for run in runs],
            default=default_compare_run_ids(runs),
            format_func=lambda run_id: (
                f"#{run_id} {run_by_id[run_id]['method_label']} · "
                f"预测 {float(run_by_id[run_id]['forecast_value']):.2f} · "
                f"MAPE {float(run_by_id[run_id]['mape']):.2f}%"
            ),
            help="表格保留全部运行记录；下方折线图和柱状图只显示这里选中的方案。",
        )
        selected_runs = [run_by_id[run_id] for run_id in selected_run_ids]
        if not selected_runs:
            st.info("请选择至少一个运行方案用于图表对比。当前临时显示最近一次运行，避免图表为空。")
            selected_run_ids = [int(runs[0]["id"])]
            selected_runs = [runs[0]]

        best_run = min(selected_runs, key=lambda item: float(item["mape"]))
        st.success(
            f"所选方案中 MAPE 最低的是：#{best_run['id']} {best_run['method_label']}，MAPE={float(best_run['mape']):.2f}%。"
        )
        st.info("误差最低不一定是唯一正确选择，还需要结合业务场景、趋势变化和方法局限。")

        actual_trace = go.Scatter(
            x=history_df["period_index"],
            y=history_df["actual_demand"],
            mode="lines+markers",
            name="实际值",
        )
        fig = go.Figure(data=[actual_trace])
        for run in selected_runs:
            details = pd.DataFrame(service.get_run(int(run["id"]))["details"]).sort_values("period_index")
            fig.add_trace(
                go.Scatter(
                    x=details["period_index"],
                    y=details["predicted_value"],
                    mode="lines+markers",
                    name=f"#{run['id']} {run['method_label']}",
                )
            )
        fig.update_layout(
            height=360,
            xaxis_title="期间序号",
            yaxis_title="需求",
            margin=dict(l=10, r=10, t=30, b=10),
        )
        st.plotly_chart(fig, use_container_width=True)

        selected_compare_df = compare_df[compare_df["运行ID"].isin(selected_run_ids)].copy()
        selected_compare_df["方案"] = selected_compare_df.apply(
            lambda row: f"#{int(row['运行ID'])} {row['方法']}",
            axis=1,
        )
        metric_df = selected_compare_df.melt(
            id_vars=["运行ID", "方法"],
            value_vars=["MAD", "MSE", "MAPE"],
            var_name="误差指标",
            value_name="数值",
        )
        metric_df["方案"] = metric_df.apply(
            lambda row: f"#{int(row['运行ID'])} {row['方法']}",
            axis=1,
        )
        chart_mad, chart_mape, chart_mse = st.columns(3)
        with chart_mad:
            render_metric_bar(metric_df, "MAD", ".2f")
        with chart_mape:
            render_metric_bar(metric_df, "MAPE", ".2f")
        with chart_mse:
            render_metric_bar(metric_df, "MSE", ".0f")
        st.caption(
            "MAD、MAPE、MSE使用三张独立柱图，并分别按各自数据范围自动调整纵轴比例，避免不同量级互相压缩。"
        )

with tab_decision:
    st.subheader("预测决策")
    runs = service.list_runs(scenario_id)
    if len({run["method"] for run in runs}) < 2:
        st.warning("正式提交前，请至少成功运行两种不同预测方法。")
        st.stop()

    run_options = [int(run["id"]) for run in runs]
    selected_run_id = st.selectbox(
        "选择一个正式预测运行",
        options=run_options,
        format_func=lambda run_id: next(
            f"{run['method_label']} · 预测值 {float(run['forecast_value']):.2f} · MAPE {float(run['mape']):.2f}%"
            for run in runs
            if int(run["id"]) == int(run_id)
        ),
    )
    selected_run = service.get_run(int(selected_run_id))

    use_model_value = st.radio(
        "正式采用值",
        options=["使用模型预测值", "输入人工调整值"],
        horizontal=True,
    )
    model_value = float(selected_run["forecast_value"])
    if use_model_value == "使用模型预测值":
        adopted_value = model_value
        adjustment_reason = ""
        st.metric("正式采用预测值", format_metric(adopted_value))
    else:
        adopted_value = st.number_input(
            "人工调整值",
            min_value=0.0,
            value=float(round(model_value, 2)),
            step=1.0,
        )
        adjustment_reason = st.text_area("人工调整原因", placeholder="说明为什么需要偏离模型预测值。")

    student_reason = st.text_area("选择理由", placeholder="说明为什么选择该预测方法或该正式采用值。")
    method_limit = st.text_area("方法局限", placeholder="说明该方法可能忽略的趋势、季节性或异常因素。")

    if st.button("正式提交预测结果并进入生产计划", type="primary"):
        if use_model_value == "输入人工调整值" and not adjustment_reason.strip():
            st.error("人工调整时必须填写调整原因。")
            st.stop()
        if not student_reason.strip():
            st.error("请填写选择理由。")
            st.stop()
        if not method_limit.strip():
            st.error("请填写方法局限。")
            st.stop()

        reason_text = student_reason.strip()
        if adjustment_reason.strip():
            reason_text = f"{reason_text}\n\n人工调整原因：{adjustment_reason.strip()}"

        changed = service.select_official_forecast(
            scenario_id=scenario_id,
            forecast_run_id=int(selected_run_id),
            adopted_forecast_value=float(adopted_value),
            student_reason=reason_text,
            method_limit=method_limit.strip(),
        )
        if changed:
            st.success("预测结果已正式提交，forecast模块版本已更新。")
        else:
            st.info("本次正式结果与上一正式版本一致，版本未重复增加。")
        st.switch_page("views/production.py")

render_module_footer("forecast", "views/overview.py", "views/production.py")
