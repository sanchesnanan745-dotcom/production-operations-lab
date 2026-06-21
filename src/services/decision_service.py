from pathlib import Path
from typing import Any

from src.config import MODULE_LABELS
from src.db import get_connection
from src.services.state_service import complete_module, get_module_state
from src.utils.json_utils import dumps_json, loads_json


UPSTREAM_DECISION_MODULES = ["forecast", "production", "material", "capacity", "inventory"]


def classify_status(ok: bool, risk: bool = False) -> str:
    if not ok:
        return "冲突"
    return "风险" if risk else "正常"


class DecisionService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None

    def build_decision_summary(self, scenario_id: int) -> dict[str, Any]:
        data = self._load_decision_data(scenario_id)
        conflicts = identify_conflicts(data)
        risks = build_risk_list(data, conflicts)
        capacity_load = float(
            data.get("capacity_adjustment", {}).get("adjusted_load_rate")
            or data.get("max_load_rate")
            or 0
        )
        production = data.get("production") or {}
        inventory = data.get("inventory") or {}
        key_material = data.get("key_material") or {}
        return {
            **data,
            "delivery_status": classify_status(float(production.get("shortage_qty") or 0) <= 0),
            "material_status": classify_status(
                float(inventory.get("selected_order_qty") or 0)
                >= float(key_material.get("net_requirement") or 0),
                float(key_material.get("net_requirement") or 0) > 0,
            ),
            "capacity_status": classify_status(capacity_load <= 100, capacity_load >= 98),
            "inventory_status": classify_status(
                bool(inventory),
                float(inventory.get("selected_order_qty") or 0)
                < float(inventory.get("rounded_eoq") or 0),
            ),
            "conflicts": conflicts,
            "risks": risks,
            "has_severe_conflict": any(item["blocks_completion"] for item in conflicts),
            "cost_summary": {
                "production_total_cost": float(production.get("total_cost") or 0),
                "capacity_adjustment_cost": float(data.get("capacity_adjustment", {}).get("adjustment_cost") or 0),
                "annual_ordering_cost": float(inventory.get("annual_ordering_cost") or 0),
                "annual_cycle_holding_cost": float(inventory.get("annual_cycle_holding_cost") or 0),
            },
        }

    def build_decision_context(self, scenario_id: int) -> dict[str, Any]:
        return self.build_decision_summary(scenario_id)

    def submit_decision_summary(
        self,
        scenario_id: int,
        final_summary: str,
        decision_reason: str,
        main_risks: list[str],
        improvement_direction: str,
    ) -> bool:
        return self.submit_decision(
            scenario_id,
            final_summary,
            decision_reason,
            main_risks,
            improvement_direction,
        )

    def submit_decision(
        self,
        scenario_id: int,
        final_summary: str,
        decision_reason: str,
        main_risks: list[str],
        improvement_direction: str,
    ) -> bool:
        summary = self.build_decision_summary(scenario_id)
        if summary["has_severe_conflict"]:
            raise ValueError("存在严重冲突，不能完成综合决策")
        current_state = get_module_state(scenario_id, "decision", self.db_path)
        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO decision_summaries
                    (
                        scenario_id, delivery_status, material_status,
                        capacity_status, inventory_status, conflict_list_json,
                        final_summary, decision_reason, main_risks_json,
                        improvement_direction, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scenario_id,
                    summary["delivery_status"],
                    summary["material_status"],
                    summary["capacity_status"],
                    summary["inventory_status"],
                    dumps_json(summary["conflicts"]),
                    final_summary.strip(),
                    decision_reason.strip(),
                    dumps_json([risk.strip() for risk in main_risks if risk.strip()]),
                    improvement_direction.strip(),
                    current_state["version"],
                ),
            )
        snapshot = {
            "summary": final_summary.strip(),
            "decision_reason": decision_reason.strip(),
            "main_risks": [risk.strip() for risk in main_risks if risk.strip()],
            "improvement_direction": improvement_direction.strip(),
            "module_versions": {
                code: get_module_state(scenario_id, code, self.db_path)["version"]
                for code in UPSTREAM_DECISION_MODULES
            },
        }
        return complete_module(
            scenario_id,
            "decision",
            snapshot,
            risk_message="存在综合决策风险" if summary["risks"] else None,
            db_path=self.db_path,
        )

    def get_latest_decision(self, scenario_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM decision_summaries
                WHERE scenario_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 1
                """,
                (scenario_id,),
            ).fetchone()
        if row is None:
            return None
        result = dict(row)
        result["conflict_list"] = loads_json(result["conflict_list_json"])
        result["main_risks"] = loads_json(result["main_risks_json"])
        return result

    def build_scenario_comparison(self, scenario_ids: list[int]) -> list[dict[str, Any]]:
        return [self._build_comparison_row(scenario_id) for scenario_id in scenario_ids]

    def _build_comparison_row(self, scenario_id: int) -> dict[str, Any]:
        data = self._load_decision_data(scenario_id)
        scenario = data.get("scenario") or {}
        forecast = data.get("forecast") or {}
        production = data.get("production") or {}
        bottleneck = data.get("bottleneck") or {}
        adjustment = data.get("capacity_adjustment") or {}
        inventory = data.get("inventory") or {}
        conflicts = identify_conflicts(data)
        return {
            "scenario_id": scenario_id,
            "方案名称": scenario.get("name", f"方案{scenario_id}"),
            "预测方法": forecast.get("method", ""),
            "正式预测值": forecast.get("adopted_forecast_value") or forecast.get("forecast_value") or 0,
            "MAPE": forecast.get("mape") or 0,
            "计划生产量": production.get("total_plan_qty") or 0,
            "加班量": production.get("overtime_qty") or 0,
            "期末库存": production.get("ending_inventory") or 0,
            "缺货量": production.get("shortage_qty") or 0,
            "最大物料净需求": data.get("max_net_requirement") or 0,
            "瓶颈工作中心": bottleneck.get("center_name", ""),
            "最大负荷率": adjustment.get("adjusted_load_rate") or data.get("max_load_rate") or 0,
            "产能调整成本": adjustment.get("adjustment_cost") or 0,
            "EOQ": inventory.get("theoretical_eoq") or 0,
            "安全库存": inventory.get("calculated_safety_stock") or 0,
            "订货点": inventory.get("reorder_point") or 0,
            "正式订购量": inventory.get("selected_order_qty") or 0,
            "计划相关成本": production.get("total_cost") or 0,
            "风险数量": len(conflicts) + len(build_risk_list(data, conflicts)),
        }

    def _load_decision_data(self, scenario_id: int) -> dict[str, Any]:
        with get_connection(self.db_path) as connection:
            scenario = connection.execute(
                """
                SELECT s.*, ct.product_name, ct.name AS template_name
                FROM scenarios s
                JOIN case_templates ct ON ct.id = s.template_id
                WHERE s.id = ?
                """,
                (scenario_id,),
            ).fetchone()
            module_rows = connection.execute(
                """
                SELECT module_code, status, version, upstream_snapshot_json, warning_message
                FROM module_states
                WHERE scenario_id = ?
                """,
                (scenario_id,),
            ).fetchall()
            forecast = connection.execute(
                """
                SELECT *
                FROM forecast_runs
                WHERE scenario_id = ? AND is_selected = 1
                ORDER BY id DESC
                LIMIT 1
                """,
                (scenario_id,),
            ).fetchone()
            production = connection.execute(
                """
                SELECT *
                FROM production_plans
                WHERE scenario_id = ? AND is_selected = 1
                ORDER BY id DESC
                LIMIT 1
                """,
                (scenario_id,),
            ).fetchone()
            material_rows = connection.execute(
                """
                SELECT mr.*, i.item_code, i.item_name, i.is_key_item
                FROM material_requirements mr
                JOIN items i ON i.id = mr.item_id
                WHERE mr.scenario_id = ?
                ORDER BY mr.net_requirement DESC
                """,
                (scenario_id,),
            ).fetchall()
            capacity_rows = connection.execute(
                """
                SELECT cr.*, wc.center_code, wc.center_name
                FROM capacity_results cr
                JOIN work_centers wc ON wc.id = cr.work_center_id
                WHERE cr.scenario_id = ?
                ORDER BY cr.load_rate DESC
                """,
                (scenario_id,),
            ).fetchall()
            capacity_adjustment = connection.execute(
                """
                SELECT ca.*, wc.center_code, wc.center_name
                FROM capacity_adjustments ca
                JOIN work_centers wc ON wc.id = ca.work_center_id
                WHERE ca.scenario_id = ? AND ca.is_selected = 1
                ORDER BY ca.created_at DESC, ca.id DESC
                LIMIT 1
                """,
                (scenario_id,),
            ).fetchone()
            inventory = connection.execute(
                """
                SELECT inv.*, i.item_code, i.item_name, mr.net_requirement
                FROM inventory_strategies inv
                JOIN items i ON i.id = inv.item_id
                JOIN material_requirements mr ON mr.id = inv.material_requirement_id
                WHERE inv.scenario_id = ?
                ORDER BY inv.created_at DESC, inv.id DESC
                LIMIT 1
                """,
                (scenario_id,),
            ).fetchone()
        modules = {row["module_code"]: dict(row) for row in module_rows}
        materials = [dict(row) for row in material_rows]
        capacity = [dict(row) for row in capacity_rows]
        key_material = next(
            (row for row in materials if row.get("is_key_item")),
            materials[0] if materials else {},
        )
        bottleneck = next(
            (row for row in capacity if int(row.get("is_bottleneck") or 0) == 1),
            capacity[0] if capacity else {},
        )
        return {
            "scenario": dict(scenario) if scenario else {},
            "modules": modules,
            "forecast": dict(forecast) if forecast else {},
            "production": dict(production) if production else {},
            "materials": materials,
            "key_material": key_material,
            "max_net_requirement": max([float(row["net_requirement"]) for row in materials], default=0.0),
            "capacity_results": capacity,
            "bottleneck": bottleneck,
            "max_load_rate": max([float(row["load_rate"]) for row in capacity], default=0.0),
            "capacity_adjustment": dict(capacity_adjustment) if capacity_adjustment else {},
            "inventory": dict(inventory) if inventory else {},
        }


def identify_conflicts(data: dict[str, Any]) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    modules = data.get("modules", {})
    production = data.get("production") or {}
    inventory = data.get("inventory") or {}
    key_material = data.get("key_material") or {}
    adjustment = data.get("capacity_adjustment") or {}
    net_requirement = float(key_material.get("net_requirement") or 0)
    order_qty = float(inventory.get("selected_order_qty") or 0)
    load_rate = float(adjustment.get("adjusted_load_rate") or data.get("max_load_rate") or 0)

    if inventory and order_qty < net_requirement:
        conflicts.append(
            _conflict(
                "purchase_shortage",
                "严重",
                "正式订购量低于关键物料净需求",
                "返回库存策略，选择覆盖关键物料净需求的补货方案；若确实接受缺口，需要在补货方案中明确说明理由。",
            )
        )
    if load_rate > 100:
        conflicts.append(
            _conflict(
                "capacity_overload",
                "严重",
                "调整后最高负荷率仍大于100%",
                "返回产能分析，增加加班或临时能力、提高效率；也可以回到生产计划降低计划产量。",
            )
        )
    if float(production.get("shortage_qty") or 0) > 0 and not _shortage_accepted(production):
        conflicts.append(
            _conflict(
                "production_shortage",
                "严重",
                "正式生产计划存在缺货但未明确接受缺货",
                "返回生产计划，增加正常或加班产量；如果教学上允许缺货，需要在生产计划理由或风险中明确写明接受缺货。",
            )
        )
    stale_modules = [code for code in UPSTREAM_DECISION_MODULES if modules.get(code, {}).get("status") == "stale"]
    if stale_modules:
        labels = "、".join(MODULE_LABELS.get(code, code) for code in stale_modules)
        conflicts.append(
            _conflict(
                "stale_upstream",
                "严重",
                f"上游模块结果已失效：{labels}",
                "返回这些模块重新正式提交，避免综合决策继续引用旧结果。",
            )
        )
    if not inventory:
        conflicts.append(
            _conflict(
                "missing_inventory",
                "严重",
                "库存策略没有正式结果",
                "先进入库存策略模块，完成EOQ、安全库存、订货点和补货方案后再提交综合决策。",
            )
        )
    if inventory and float(inventory.get("reorder_point") or 0) < float(inventory.get("calculated_safety_stock") or 0):
        conflicts.append(
            _conflict(
                "invalid_reorder_point",
                "严重",
                "订货点低于安全库存",
                "返回库存策略检查日均需求、提前期和服务水平，订货点应至少覆盖安全库存。",
            )
        )
    if net_requirement > 0 and order_qty == 0:
        conflicts.append(
            _conflict(
                "zero_order_for_net_requirement",
                "严重",
                "关键物料净需求大于0但订购量为0",
                "返回库存策略选择净需求方案、EOQ包装方案或自定义补货方案，不能让关键物料无补货安排。",
            )
        )
    report_state = modules.get("report")
    if report_state and _report_version_mismatch(report_state, modules):
        conflicts.append(
            _conflict(
                "report_version_mismatch",
                "严重",
                "报告引用的数据版本不是当前正式版本",
                "重新进入实验报告页面生成并完成报告，使报告引用最新版本数据。",
            )
        )
    return conflicts


def build_risk_list(data: dict[str, Any], conflicts: list[dict[str, Any]]) -> list[str]:
    risks = []
    production = data.get("production") or {}
    inventory = data.get("inventory") or {}
    adjustment = data.get("capacity_adjustment") or {}
    load_rate = float(adjustment.get("adjusted_load_rate") or data.get("max_load_rate") or 0)
    if load_rate >= 98:
        risks.append("产能余量较小")
    if float(production.get("overtime_qty") or 0) > 0:
        risks.append("生产计划依赖加班")
    if inventory and float(inventory.get("selected_order_qty") or 0) > float(inventory.get("net_requirement") or 0):
        risks.append("补货量高于本期净需求，可能增加库存占用")
    if any(item["code"] == "stale_upstream" for item in conflicts):
        risks.append("部分结果需要重新确认后再进入报告")
    return risks


def recommend_scenario(comparison_rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not comparison_rows:
        return None
    return min(
        comparison_rows,
        key=lambda row: (
            float(row.get("风险数量") or 0),
            float(row.get("缺货量") or 0),
            float(row.get("最大负荷率") or 0),
            float(row.get("计划相关成本") or 0),
        ),
    )


def _conflict(
    code: str, severity: str, message: str, action: str = ""
) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "message": message,
        "action": action,
        "blocks_completion": severity == "严重",
    }


def _shortage_accepted(production: dict[str, Any]) -> bool:
    text = f"{production.get('decision_reason', '')} {production.get('risk_note', '')}"
    return "接受" in text or "允许" in text


def _report_version_mismatch(report_state: dict[str, Any], modules: dict[str, Any]) -> bool:
    snapshot = loads_json(report_state.get("upstream_snapshot_json"))
    if not isinstance(snapshot, dict) or "module_versions" not in snapshot:
        return False
    for code, version in snapshot["module_versions"].items():
        if code == "report":
            continue
        if int(version) != int(modules.get(code, {}).get("version", 0)):
            return True
    return False


def __getattr__(name: str) -> Any:
    if name == "ReportService":
        from src.services.report_service import ReportService

        return ReportService
    raise AttributeError(name)
