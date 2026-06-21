import base64
import html
from pathlib import Path

import streamlit as st

from src.config import APP_NAME, CASE_NAME, MODULE_KEYS, MODULE_LABELS, MODULE_PAGE_PATHS
from src.services.state_service import (
    complete_module,
    get_blocking_prerequisites,
    get_current_scenario,
    get_current_scenario_id,
    get_module_state,
    get_progress,
    is_module_accessible,
    set_module_draft,
)
from src.ui.styles import CUSTOM_CSS
from src.utils.formatters import format_status


def configure_page() -> None:
    st.set_page_config(
        page_title=APP_NAME,
        layout="wide",
        initial_sidebar_state="expanded",
    )


def apply_global_styles() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def render_brand_header() -> None:
    logo_html = get_brand_logo_html()
    st.markdown(
        f"""
        <div class="lab-brandbar">
            <div class="lab-brand-logo">{logo_html}</div>
            <div class="lab-brand-title">生产运作与控制教学实验平台</div>
            <div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def get_brand_logo_html() -> str:
    root = Path(__file__).resolve().parents[2]
    candidates = [
        *sorted((root / "assets").glob("图片1.*")),
        *sorted(root.glob("图片1.*")),
        root / "assets" / "njust_logo.svg",
    ]
    logo_path = next((path for path in candidates if path.is_file()), None)
    if logo_path is None:
        return ""

    if logo_path.suffix.lower() == ".svg":
        return logo_path.read_text(encoding="utf-8")

    mime_type = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".gif": "image/gif",
    }.get(logo_path.suffix.lower(), "image/png")
    encoded = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    return f'<img src="data:{mime_type};base64,{encoded}" alt="南京理工大学校徽">'


def render_top_bar(module_code: str | None = None) -> None:
    scenario = get_current_scenario()
    if scenario is None:
        title = "当前实验：未选择实验方案"
        meta = f"案例：{CASE_NAME} · 请先创建或选择一个实验方案"
        save_status = "未选择"
    else:
        scenario_id = int(scenario["id"])
        current_module_label = "当前模块：未进入实验步骤"
        version_label = "版本：-"
        if module_code in MODULE_KEYS:
            module_state = get_module_state(scenario_id, str(module_code))
            current_module_label = f"当前模块：{MODULE_LABELS[str(module_code)]}"
            version_label = f"版本：v{module_state['version']}"
        progress = get_progress(scenario_id)
        stale_label = (
            f"存在 {progress['stale_count']} 个失效结果"
            if progress["has_stale"]
            else "无失效结果"
        )
        title = f"当前实验：{scenario['name']}"
        meta = (
            f"案例：{scenario['template_name']} · 产品：{scenario['product_name']} "
            f"· {current_module_label} · {version_label} · {stale_label}"
        )
        save_status = "已自动保存"

    st.markdown(
        f"""
        <div class="lab-topbar">
            <div class="lab-topbar-main">
                <div class="lab-topbar-title">{html.escape(title)}</div>
                <div class="lab-topbar-meta">{html.escape(meta)}</div>
            </div>
            <div class="lab-save-status">{html.escape(save_status)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(
    title: str, description: str = "", module_code: str | None = None
) -> None:
    active_module = module_code or infer_module_code_from_title(title)
    render_brand_header()
    render_top_bar(active_module)
    if active_module in MODULE_KEYS:
        render_experiment_progress(active_module)
    st.title(title)
    if description:
        st.caption(description)


def render_placeholder(title: str, description: str = "本页为当前轮次占位页面，后续轮次将补充业务表单、计算和图表。") -> None:
    st.markdown(
        f"""
        <div class="lab-placeholder">
            <strong>{html.escape(title)}</strong><br>
            {html.escape(description)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_current_experiment_guard() -> bool:
    if get_current_scenario() is not None:
        return True
    st.info("请先创建或选择一个实验方案")
    return False


def infer_module_code_from_title(title: str) -> str | None:
    for module_code, label in MODULE_LABELS.items():
        if title.startswith(label):
            return module_code
    return None


def render_experiment_progress(current_module_code: str) -> None:
    scenario_id = get_current_scenario_id()
    if scenario_id is None:
        return
    progress = get_progress(scenario_id)
    st.progress(progress["percent"], text=f"实验进度：{progress['completed_count']}/{progress['total_count']} 步已完成")

    columns = st.columns(len(MODULE_KEYS))
    for column, step in zip(columns, progress["steps"]):
        with column:
            status_label = format_status(step["status"])
            current_marker = "> " if step["module_code"] == current_module_code else ""
            label = f"{current_marker}{step['label']}"
            disabled = not step["accessible"]
            if disabled:
                label = f"[锁定] {label}"
            st.page_link(
                MODULE_PAGE_PATHS[step["module_code"]],
                label=label,
                disabled=disabled,
            )
            st.caption(status_label)
            if disabled:
                st.caption("前置未完成")


def render_module_access_guard(module_code: str) -> bool:
    if not render_current_experiment_guard():
        return False

    scenario_id = get_current_scenario_id()
    if scenario_id is None:
        return False

    state = get_module_state(scenario_id, module_code)
    if state["status"] == "stale":
        st.warning(f"当前结果已失效：{state['warning_message']}。请重新完成本步骤后再用于下游。")

    if is_module_accessible(scenario_id, module_code):
        return True

    blocking = get_blocking_prerequisites(scenario_id, module_code)
    blocking_labels = "、".join(MODULE_LABELS[item] for item in blocking)
    st.info(f"请先完成前置步骤：{blocking_labels}")
    return False


def render_placeholder_module_workflow(
    module_code: str,
    title: str,
    next_page: str | None = None,
) -> None:
    scenario_id = get_current_scenario_id()
    if scenario_id is None:
        return

    state = get_module_state(scenario_id, module_code)
    st.markdown(
        f"""
        <div class="lab-placeholder">
            <strong>{html.escape(title)}</strong><br>
            当前为流程状态演示占位。页面输入可先保存为草稿；只有点击“完成本步骤并继续”才会形成正式结果、比较版本并触发下游失效。
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(
        f"当前状态：{format_status(str(state['status']))} · 当前版本：v{state['version']}"
    )

    col1, col2 = st.columns([1, 2])
    with col1:
        if st.button("保存草稿", key=f"{module_code}_draft"):
            set_module_draft(scenario_id, module_code)
            st.success("草稿已保存。草稿不会触发下游失效。")
            st.rerun()
    with col2:
        if st.button("完成本步骤并继续", key=f"{module_code}_complete", type="primary"):
            changed = complete_module(
                scenario_id,
                module_code,
                {
                    "module_code": module_code,
                    "formal_result": "placeholder",
                    "confirmed": True,
                },
            )
            if changed:
                st.success("正式结果已提交，若下游已有正式结果则已标记为失效。")
            else:
                st.info("正式结果与上一版本一致，版本未重复增加，下游状态未改变。")
            if next_page:
                st.switch_page(next_page)
            st.rerun()
