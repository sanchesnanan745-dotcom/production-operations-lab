from __future__ import annotations

from pathlib import Path
from typing import Any

from src.db import get_connection
from src.services.production_period_service import ProductionPeriodService
from src.services.production_service import ProductionService
from src.utils.json_utils import dumps_json


EVENT_EFFECTS = {
    "工作中心停机": 0.08,
    "物料延期到货": 0.06,
    "实际需求增加": 0.05,
    "工序效率下降": 0.07,
    "产品废品率上升": 0.05,
    "加班时间增加": -0.06,
}

ADJUSTMENT_EFFECTS = {
    "增加加班": 0.08,
    "增加临时设备或人员": 0.1,
    "调整批次顺序": 0.04,
    "延后低优先级批次": 0.03,
    "拆分采购批量": 0.03,
    "使用安全库存": 0.02,
    "降低本期目标库存": 0.02,
    "接受部分延期": 0.0,
}


def simulate_execution(
    period_rows: list[dict[str, Any]],
    events: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    events = events or []
    loss_ratio = sum(EVENT_EFFECTS.get(str(event.get("event_type")), 0.0) for event in events)
    loss_ratio = max(-0.2, min(0.5, loss_ratio))
    cumulative = 0.0
    results = []
    for row in period_rows:
        planned_qty = float(row["planned_qty"])
        actual_qty = max(0.0, planned_qty * (1 - loss_ratio))
        cumulative += actual_qty
        delay_qty = max(0.0, planned_qty - actual_qty)
        deviation_rate = (actual_qty - planned_qty) / planned_qty if planned_qty else 0.0
        alert = ""
        if delay_qty > 0:
            alert = f"{row['period_label']}实际产量低于计划{delay_qty:.0f}台"
        results.append(
            {
                "period_no": int(row["period_no"]),
                "period_label": row["period_label"],
                "planned_qty": planned_qty,
                "actual_qty": actual_qty,
                "cumulative_completed": cumulative,
                "wip_qty": max(0.0, delay_qty * 0.5),
                "delay_qty": delay_qty,
                "deviation_rate": deviation_rate,
                "alert_message": alert,
            }
        )
    return results


def summarize_execution(results: list[dict[str, Any]]) -> dict[str, float]:
    planned = sum(float(row["planned_qty"]) for row in results)
    actual = sum(float(row["actual_qty"]) for row in results)
    delay = sum(float(row["delay_qty"]) for row in results)
    return {
        "planned_qty": planned,
        "actual_qty": actual,
        "delay_qty": delay,
        "completion_rate": actual / planned if planned else 0.0,
    }


def apply_control_adjustment(
    before: dict[str, float],
    adjustment_name: str,
    overtime_cost_per_unit: float = 42.0,
) -> dict[str, float]:
    effect = ADJUSTMENT_EFFECTS.get(adjustment_name, 0.0)
    recovered = before["delay_qty"] * effect
    after_actual = before["actual_qty"] + recovered
    after_delay = max(0.0, before["planned_qty"] - after_actual)
    adjustment_cost = recovered * overtime_cost_per_unit if adjustment_name in {"增加加班", "增加临时设备或人员"} else recovered * 10
    return {
        "完成产量": after_actual,
        "延期数量": after_delay,
        "最大负荷率": max(0.0, 100 - effect * 100),
        "加班成本": adjustment_cost,
        "库存成本": max(0.0, after_actual - before["planned_qty"]) * 3,
        "总成本": adjustment_cost + after_delay * 30,
    }


class ExecutionService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None
        self.production_service = ProductionService(db_path)
        self.period_service = ProductionPeriodService(db_path)

    def get_base_period_plan(self, scenario_id: int) -> list[dict[str, Any]]:
        rows = self.period_service.get_selected_period_plan(scenario_id)
        if rows:
            return rows
        return self.period_service.get_recommended_plan(scenario_id)

    def simulate(
        self,
        scenario_id: int,
        events: list[dict[str, Any]],
        save: bool = False,
    ) -> list[dict[str, Any]]:
        plan = self.production_service.get_selected_plan(scenario_id)
        if plan is None:
            raise ValueError("请先正式提交生产计划")
        period_rows = self.get_base_period_plan(scenario_id)
        results = simulate_execution(period_rows, events)
        if save:
            with get_connection(self.db_path) as connection:
                connection.execute(
                    "DELETE FROM execution_results WHERE scenario_id = ? AND production_plan_id = ?",
                    (scenario_id, plan["id"]),
                )
                connection.executemany(
                    """
                    INSERT INTO execution_results
                        (
                            scenario_id, production_plan_id, period_no, period_label,
                            planned_qty, actual_qty, cumulative_completed, wip_qty,
                            delay_qty, deviation_rate, alert_message
                        )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            scenario_id,
                            plan["id"],
                            row["period_no"],
                            row["period_label"],
                            row["planned_qty"],
                            row["actual_qty"],
                            row["cumulative_completed"],
                            row["wip_qty"],
                            row["delay_qty"],
                            row["deviation_rate"],
                            row["alert_message"],
                        )
                        for row in results
                    ],
                )
                connection.executemany(
                    """
                    INSERT INTO execution_events
                        (scenario_id, event_type, target_code, parameter_json, impact_note)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            scenario_id,
                            event.get("event_type", ""),
                            event.get("target_code", ""),
                            dumps_json(event.get("parameters", {})),
                            event.get("impact_note", ""),
                        )
                        for event in events
                    ],
                )
        return results

    def save_adjustment(
        self,
        scenario_id: int,
        adjustment_name: str,
        before_metrics: dict[str, float],
        after_metrics: dict[str, float],
        student_reason: str = "",
    ) -> None:
        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO execution_adjustments
                    (
                        scenario_id, adjustment_name, parameter_json,
                        before_metrics_json, after_metrics_json, student_reason
                    )
                VALUES (?, ?, '{}', ?, ?, ?)
                """,
                (
                    scenario_id,
                    adjustment_name,
                    dumps_json(before_metrics),
                    dumps_json(after_metrics),
                    student_reason,
                ),
            )
