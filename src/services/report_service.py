from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import MODULE_KEYS
from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.services.decision_service import DecisionService
from src.services.state_service import complete_module, get_module_state
from src.utils.json_utils import loads_json


REPORT_SECTIONS = [
    ("purpose", "实验目的"),
    ("background", "案例背景"),
    ("forecast", "需求预测分析"),
    ("production", "生产计划分析"),
    ("material", "物料需求分析"),
    ("capacity", "产能负荷分析"),
    ("inventory", "库存策略分析"),
    ("decision", "综合方案评价"),
    ("conclusion", "实验结论"),
]


class ReportService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None
        self.decision_service = DecisionService(db_path)
        self.scenario_repository = ScenarioRepository(db_path)

    def collect_report_data(self, scenario_id: int) -> dict[str, Any]:
        overview = self.scenario_repository.get_overview_data(scenario_id)
        decision = self.decision_service.build_decision_summary(scenario_id)
        with get_connection(self.db_path) as connection:
            forecast_rows = connection.execute(
                """
                SELECT *
                FROM forecast_runs
                WHERE scenario_id = ?
                ORDER BY created_at DESC, id DESC
                """,
                (scenario_id,),
            ).fetchall()
            production_rows = connection.execute(
                "SELECT * FROM production_plans WHERE scenario_id = ? ORDER BY created_at DESC, id DESC",
                (scenario_id,),
            ).fetchall()
            material_rows = connection.execute(
                """
                SELECT mr.*, i.item_code, i.item_name
                FROM material_requirements mr
                JOIN items i ON i.id = mr.item_id
                WHERE mr.scenario_id = ?
                ORDER BY i.item_code
                """,
                (scenario_id,),
            ).fetchall()
            capacity_rows = connection.execute(
                """
                SELECT cr.*, wc.center_code, wc.center_name
                FROM capacity_results cr
                JOIN work_centers wc ON wc.id = cr.work_center_id
                WHERE cr.scenario_id = ?
                ORDER BY wc.center_code
                """,
                (scenario_id,),
            ).fetchall()
            inventory_rows = connection.execute(
                """
                SELECT inv.*, i.item_code, i.item_name
                FROM inventory_strategies inv
                JOIN items i ON i.id = inv.item_id
                WHERE inv.scenario_id = ?
                ORDER BY inv.created_at DESC, inv.id DESC
                """,
                (scenario_id,),
            ).fetchall()
            decision_rows = connection.execute(
                "SELECT * FROM decision_summaries WHERE scenario_id = ? ORDER BY created_at DESC, id DESC",
                (scenario_id,),
            ).fetchall()
            module_rows = connection.execute(
                "SELECT module_code, status, version, warning_message FROM module_states WHERE scenario_id = ? ORDER BY id",
                (scenario_id,),
            ).fetchall()
            period_rows = connection.execute(
                "SELECT * FROM production_period_plans WHERE scenario_id = ? ORDER BY production_plan_id, period_no",
                (scenario_id,),
            ).fetchall()
            purchase_rows = connection.execute(
                """
                SELECT pp.*, i.item_code, i.item_name
                FROM purchase_plans pp
                JOIN items i ON i.id = pp.item_id
                WHERE pp.scenario_id = ?
                ORDER BY i.item_code
                """,
                (scenario_id,),
            ).fetchall()
            schedule_rows = connection.execute(
                "SELECT * FROM schedule_results WHERE scenario_id = ? ORDER BY rule_code, batch_code, sequence",
                (scenario_id,),
            ).fetchall()
            execution_rows = connection.execute(
                "SELECT * FROM execution_results WHERE scenario_id = ? ORDER BY period_no",
                (scenario_id,),
            ).fetchall()
            execution_event_rows = connection.execute(
                "SELECT * FROM execution_events WHERE scenario_id = ? ORDER BY created_at, id",
                (scenario_id,),
            ).fetchall()
            execution_adjustment_rows = connection.execute(
                "SELECT * FROM execution_adjustments WHERE scenario_id = ? ORDER BY created_at DESC, id DESC",
                (scenario_id,),
            ).fetchall()
        return {
            "overview": overview,
            "decision": decision,
            "forecast": [dict(row) for row in forecast_rows],
            "production": [dict(row) for row in production_rows],
            "material": [dict(row) for row in material_rows],
            "capacity": [dict(row) for row in capacity_rows],
            "inventory": [dict(row) for row in inventory_rows],
            "decision_rows": [dict(row) for row in decision_rows],
            "modules": [dict(row) for row in module_rows],
            "period_production": [dict(row) for row in period_rows],
            "purchase": [dict(row) for row in purchase_rows],
            "schedule": [dict(row) for row in schedule_rows],
            "execution": [dict(row) for row in execution_rows],
            "execution_events": [dict(row) for row in execution_event_rows],
            "execution_adjustments": [dict(row) for row in execution_adjustment_rows],
        }

    def build_report_sections(self, scenario_id: int) -> list[dict[str, Any]]:
        data = self.collect_report_data(scenario_id)
        scenario = data["overview"]["scenario"]
        scenario_context = loads_json(scenario.get("scenario_context_json"))
        context_text = ""
        if isinstance(scenario_context, dict) and scenario_context:
            context_text = (
                f"本方案情景设定：市场情景为{scenario_context.get('market_scenario', '平稳')}，"
                f"供应情景为{scenario_context.get('supply_scenario', '正常')}，"
                f"产能情景为{scenario_context.get('capacity_scenario', '正常')}，"
                f"管理目标为{scenario_context.get('management_goal', '均衡方案')}。"
            )
        latest_forecast = next((row for row in data["forecast"] if row["is_selected"]), data["forecast"][0] if data["forecast"] else {})
        latest_production = next((row for row in data["production"] if row["is_selected"]), data["production"][0] if data["production"] else {})
        latest_inventory = data["inventory"][0] if data["inventory"] else {}
        latest_decision = data["decision_rows"][0] if data["decision_rows"] else {}
        generated = {
            "purpose": f"本实验以{scenario['product_name']}为对象，理解预测、生产、物料、产能、库存与综合决策之间的联动关系。",
            "background": f"{scenario['template_description']} {context_text}".strip(),
            "forecast": f"正式预测方法：{latest_forecast.get('method', '')}；正式预测值：{latest_forecast.get('adopted_forecast_value') or latest_forecast.get('forecast_value', '')}；MAPE：{latest_forecast.get('mape', '')}。",
            "production": f"正式计划产量：{latest_production.get('total_plan_qty', '')}；期末库存：{latest_production.get('ending_inventory', '')}；缺货量：{latest_production.get('shortage_qty', '')}。",
            "material": f"物料需求共{len(data['material'])}项，最大净需求：{max([float(row['net_requirement']) for row in data['material']], default=0):.2f}。",
            "capacity": f"产能分析共{len(data['capacity'])}个工作中心，最高负荷率：{max([float(row['load_rate']) for row in data['capacity']], default=0):.2f}%。",
            "inventory": f"正式订购量：{latest_inventory.get('selected_order_qty', '')}；EOQ：{latest_inventory.get('theoretical_eoq', '')}；安全库存：{latest_inventory.get('calculated_safety_stock', '')}；订货点：{latest_inventory.get('reorder_point', '')}。",
            "decision": f"交付状态：{latest_decision.get('delivery_status', '')}；物料状态：{latest_decision.get('material_status', '')}；产能状态：{latest_decision.get('capacity_status', '')}；库存状态：{latest_decision.get('inventory_status', '')}。",
            "conclusion": "请结合成本、交付、库存和产能约束，形成最终实验结论。",
        }
        existing = self.get_saved_sections(scenario_id)
        sections = []
        for code, title in REPORT_SECTIONS:
            sections.append(
                {
                    "section_code": code,
                    "title": title,
                    "generated_content": generated[code],
                    "student_content": existing.get(code, {}).get("student_content", ""),
                    "completion_status": existing.get(code, {}).get("completion_status", "draft"),
                }
            )
        return sections

    def save_report_sections(self, scenario_id: int, sections: list[dict[str, Any]]) -> None:
        with get_connection(self.db_path) as connection:
            connection.executemany(
                """
                INSERT INTO report_sections
                    (scenario_id, section_code, title, generated_content, student_content, completion_status, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(scenario_id, section_code) DO UPDATE SET
                    title = excluded.title,
                    generated_content = excluded.generated_content,
                    student_content = excluded.student_content,
                    completion_status = excluded.completion_status,
                    updated_at = CURRENT_TIMESTAMP
                """,
                [
                    (
                        scenario_id,
                        row["section_code"],
                        row["title"],
                        row["generated_content"],
                        row.get("student_content", ""),
                        "completed" if row.get("student_content", "").strip() else "draft",
                    )
                    for row in sections
                ],
            )

    def build_report_payload(self, scenario_id: int) -> dict[str, Any]:
        return {
            "sections": self.build_report_sections(scenario_id),
            "completion": self.calculate_completion(scenario_id),
        }

    def build_excel_bytes(self, scenario_id: int) -> bytes:
        return self.build_excel(scenario_id)

    def complete_report(
        self, scenario_id: int, sections: list[dict[str, Any]] | None = None
    ) -> bool:
        sections = sections or self.build_report_sections(scenario_id)
        self.save_report_sections(scenario_id, sections)
        snapshot = {
            "section_count": len(sections),
            "module_versions": {
                code: get_module_state(scenario_id, code, self.db_path)["version"]
                for code in MODULE_KEYS
            },
        }
        return complete_module(scenario_id, "report", snapshot, db_path=self.db_path)

    def get_saved_sections(self, scenario_id: int) -> dict[str, dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM report_sections WHERE scenario_id = ?",
                (scenario_id,),
            ).fetchall()
        return {row["section_code"]: dict(row) for row in rows}

    def calculate_completion(self, scenario_id: int) -> dict[str, Any]:
        data = self.collect_report_data(scenario_id)
        forecast = next((row for row in data["forecast"] if row["is_selected"]), {})
        production = next((row for row in data["production"] if row["is_selected"]), {})
        inventory = data["inventory"][0] if data["inventory"] else {}
        decision = data["decision_rows"][0] if data["decision_rows"] else {}
        checks = [
            ("预测选择理由", bool(forecast.get("student_reason"))),
            ("预测方法不足", bool(forecast.get("method_limit"))),
            ("生产计划理由", bool(production.get("decision_reason"))),
            ("生产风险", bool(production.get("risk_note"))),
            ("毛需求与净需求解释", bool(data["decision"].get("key_material"))),
            ("瓶颈分析", bool(data["decision"].get("bottleneck"))),
            ("产能调整风险", bool(data["decision"].get("capacity_adjustment", {}).get("risk_note"))),
            ("EOQ与净需求差异", bool(inventory.get("student_reason"))),
            ("补货方案理由", bool(inventory.get("student_reason"))),
            ("综合结论", bool(decision.get("final_summary"))),
        ]
        missing = [name for name, ok in checks if not ok]
        percent = (len(checks) - len(missing)) / len(checks)
        return {
            "percent": percent,
            "completed_count": len(checks) - len(missing),
            "total_count": len(checks),
            "missing": missing,
        }

    def build_excel(self, scenario_id: int) -> bytes:
        data = self.collect_report_data(scenario_id)
        output = BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            pd.DataFrame([data["overview"]["scenario"]]).to_excel(writer, sheet_name="基本信息", index=False)
            pd.DataFrame(data["overview"]["demand"]).to_excel(writer, sheet_name="历史需求", index=False)
            pd.DataFrame(data["forecast"]).to_excel(writer, sheet_name="预测结果", index=False)
            pd.DataFrame(data["production"]).to_excel(writer, sheet_name="生产计划", index=False)
            pd.DataFrame(data["period_production"]).to_excel(writer, sheet_name="分期生产计划", index=False)
            pd.DataFrame(data["overview"]["bom"]).to_excel(writer, sheet_name="BOM", index=False)
            pd.DataFrame(data["material"]).to_excel(writer, sheet_name="物料需求", index=False)
            pd.DataFrame(data["purchase"]).to_excel(writer, sheet_name="正式采购计划", index=False)
            pd.DataFrame(data["capacity"]).to_excel(writer, sheet_name="产能分析", index=False)
            pd.DataFrame(data["schedule"]).to_excel(writer, sheet_name="调度结果", index=False)
            pd.DataFrame(data["inventory"]).to_excel(writer, sheet_name="库存策略", index=False)
            pd.DataFrame(data["execution"]).to_excel(writer, sheet_name="执行监控结果", index=False)
            pd.DataFrame(data["execution_events"]).to_excel(writer, sheet_name="异常事件", index=False)
            pd.DataFrame(data["execution_adjustments"]).to_excel(writer, sheet_name="调整前后对比", index=False)
            pd.DataFrame(data["decision_rows"]).to_excel(writer, sheet_name="综合决策", index=False)
        return output.getvalue()

    def build_html_report(self, scenario_id: int, sections: list[dict[str, Any]] | None = None) -> str:
        data = self.collect_report_data(scenario_id)
        scenario = data["overview"]["scenario"]
        sections = sections or self.build_report_sections(scenario_id)
        body = "\n".join(
            f"<section><h2>{row['title']}</h2><p>{row['generated_content']}</p><p>{row.get('student_content', '')}</p></section>"
            for row in sections
        )
        return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>{scenario['name']} - 实验报告</title>
<style>
body {{ font-family: Arial, 'Microsoft YaHei', sans-serif; margin: 32px; color: #111827; }}
h1 {{ color: #1d4ed8; }}
h2 {{ border-bottom: 1px solid #dbeafe; padding-bottom: 6px; }}
section {{ page-break-inside: avoid; margin-bottom: 24px; }}
table {{ border-collapse: collapse; width: 100%; }}
td, th {{ border: 1px solid #e5e7eb; padding: 6px 8px; }}
@media print {{ body {{ margin: 18mm; }} }}
</style>
</head>
<body>
<h1>生产运作与控制教学实验报告</h1>
<p><strong>实验方案：</strong>{scenario['name']}　<strong>产品：</strong>{scenario['product_name']}</p>
{body}
</body>
</html>"""
