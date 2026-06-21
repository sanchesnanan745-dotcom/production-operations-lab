import streamlit as st
import streamlit.components.v1 as components

from src.ui.components import render_experiment_guide, render_module_footer
from src.services.report_service import ReportService
from src.services.state_service import get_current_scenario_id
from src.ui.layout import render_module_access_guard, render_page_header


MODULE_CODE = "report"


render_page_header("8 实验报告", "汇总输入、计算、图表和实验反思。", MODULE_CODE)
if not render_module_access_guard(MODULE_CODE):
    st.stop()

scenario_id = get_current_scenario_id()
if scenario_id is None:
    st.stop()

service = ReportService()
sections = service.build_report_sections(scenario_id)
completion = service.calculate_completion(scenario_id)

render_experiment_guide(
    "本页实验指导",
    [
        "实验报告用于把各模块的计算结果转化为管理分析，而不是只复制表格数字。",
        "先查看完成度和缺失项，补齐预测理由、生产风险、物料解释、瓶颈分析、库存策略和综合结论。",
        "系统生成内容是只读参考，学生补充分析应解释为什么这样决策、还有哪些风险、下一轮如何改进。",
        "导出HTML后可以用浏览器打印为PDF；Excel导出用于保存本次实验的结构化数据。",
    ],
)

st.subheader("报告完成度")
st.progress(completion["percent"], text=f"{completion['completed_count']}/{completion['total_count']} 项检查已完成")
if completion["missing"]:
    st.warning("缺失项：" + "、".join(completion["missing"]))
else:
    st.success("报告关键检查项已完整。")

tab_edit, tab_preview, tab_export = st.tabs(["章节编辑", "打印预览", "导出"])

with tab_edit:
    edited_sections = []
    for section in sections:
        with st.expander(section["title"], expanded=section["section_code"] in {"purpose", "decision", "conclusion"}):
            st.markdown("**系统生成内容（只读）**")
            st.info(section["generated_content"])
            student_content = st.text_area(
                "学生补充分析",
                value=section.get("student_content", ""),
                key=f"report_section_{section['section_code']}",
                height=120,
            )
            edited_sections.append({**section, "student_content": student_content})

    save_cols = st.columns(2)
    with save_cols[0]:
        if st.button("保存报告草稿"):
            service.save_report_sections(scenario_id, edited_sections)
            st.success("报告草稿已保存。")
            st.rerun()
    with save_cols[1]:
        if st.button("完成实验报告", type="primary"):
            service.complete_report(scenario_id, edited_sections)
            st.success("实验报告已完成。")
            st.rerun()

with tab_preview:
    preview_sections = [
        {**section, "student_content": st.session_state.get(f"report_section_{section['section_code']}", section.get("student_content", ""))}
        for section in sections
    ]
    html_report = service.build_html_report(scenario_id, preview_sections)
    st.caption("下方为适合浏览器打印的报告页面预览。")
    components.html(html_report, height=760, scrolling=True)

with tab_export:
    export_sections = [
        {**section, "student_content": st.session_state.get(f"report_section_{section['section_code']}", section.get("student_content", ""))}
        for section in sections
    ]
    excel_bytes = service.build_excel(scenario_id)
    html_report = service.build_html_report(scenario_id, export_sections)

    st.download_button(
        "下载实验数据Excel",
        data=excel_bytes,
        file_name="production_operations_lab_data.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    st.download_button(
        "下载结构化HTML报告",
        data=html_report.encode("utf-8"),
        file_name="production_operations_lab_report.html",
        mime="text/html",
    )
    st.info("需要PDF时，请打开下载后的HTML报告，使用浏览器打印功能另存为PDF。")

render_module_footer("report", "views/decision.py", None)
