from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd

from src.db import get_connection
from src.services.production_service import FLOAT_TOLERANCE, ProductionService
from src.services.state_service import get_module_state


def generate_period_plan(
    forecast_demand: float,
    beginning_inventory: float,
    total_plan_qty: float,
    regular_capacity: float,
    max_overtime_capacity: float,
    periods: int = 4,
) -> list[dict[str, Any]]:
    if periods <= 0:
        raise ValueError("periods must be positive")
    for value in [
        forecast_demand,
        beginning_inventory,
        total_plan_qty,
        regular_capacity,
        max_overtime_capacity,
    ]:
        if value < 0:
            raise ValueError("quantity cannot be negative")
    weekly_demand = forecast_demand / periods
    base_qty = int(total_plan_qty // periods)
    remainder = int(round(total_plan_qty - base_qty * periods))
    weekly_regular_capacity = regular_capacity / periods
    rows: list[dict[str, Any]] = []
    inventory = beginning_inventory
    for period_no in range(1, periods + 1):
        planned_qty = float(base_qty + (1 if period_no <= remainder else 0))
        regular_qty = min(planned_qty, weekly_regular_capacity)
        overtime_qty = max(0.0, planned_qty - regular_qty)
        available_qty = inventory + planned_qty
        ending_inventory = max(0.0, available_qty - weekly_demand)
        shortage_qty = max(0.0, weekly_demand - available_qty)
        rows.append(
            {
                "period_no": period_no,
                "period_label": f"第{period_no}周",
                "forecast_demand": weekly_demand,
                "beginning_inventory": inventory,
                "planned_qty": planned_qty,
                "regular_qty": regular_qty,
                "overtime_qty": overtime_qty,
                "ending_inventory": ending_inventory,
                "shortage_qty": shortage_qty,
                "exceeds_regular_capacity": planned_qty > weekly_regular_capacity,
                "capacity_warning": "超过正常产能" if planned_qty > weekly_regular_capacity else "",
            }
        )
        inventory = ending_inventory
    return rows


def recalculate_period_plan(
    rows: list[dict[str, Any]],
    regular_capacity: float,
    max_overtime_capacity: float,
) -> list[dict[str, Any]]:
    if not rows:
        return []
    periods = len(rows)
    weekly_regular_capacity = regular_capacity / periods
    weekly_overtime_capacity = max_overtime_capacity / periods
    inventory = float(rows[0]["beginning_inventory"])
    recalculated: list[dict[str, Any]] = []
    for source in rows:
        planned_qty = float(source["planned_qty"])
        if planned_qty < 0:
            raise ValueError("分期计划产量不能为负数")
        forecast_demand = float(source["forecast_demand"])
        regular_qty = min(planned_qty, weekly_regular_capacity)
        overtime_qty = max(0.0, planned_qty - regular_qty)
        available_qty = inventory + planned_qty
        ending_inventory = max(0.0, available_qty - forecast_demand)
        shortage_qty = max(0.0, forecast_demand - available_qty)
        exceeds_regular_capacity = planned_qty > weekly_regular_capacity
        warning = ""
        if exceeds_regular_capacity:
            warning = "超过正常产能"
        if overtime_qty > weekly_overtime_capacity + FLOAT_TOLERANCE:
            warning = "超过分期加班能力"
        row = {
            **source,
            "beginning_inventory": inventory,
            "planned_qty": planned_qty,
            "regular_qty": regular_qty,
            "overtime_qty": overtime_qty,
            "ending_inventory": ending_inventory,
            "shortage_qty": shortage_qty,
            "exceeds_regular_capacity": exceeds_regular_capacity,
            "capacity_warning": warning,
        }
        recalculated.append(row)
        inventory = ending_inventory
    return recalculated


def period_plan_to_excel(rows: list[dict[str, Any]]) -> bytes:
    output = BytesIO()
    pd.DataFrame(rows).to_excel(output, index=False)
    return output.getvalue()


class ProductionPeriodService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None
        self.production_service = ProductionService(db_path)

    def get_recommended_plan(self, scenario_id: int) -> list[dict[str, Any]]:
        plan = self.production_service.get_selected_plan(scenario_id)
        if plan is None:
            return []
        return generate_period_plan(
            forecast_demand=float(plan["adopted_forecast_value"]),
            beginning_inventory=float(plan["beginning_inventory"]),
            total_plan_qty=float(plan["total_plan_qty"]),
            regular_capacity=float(plan["regular_capacity"]),
            max_overtime_capacity=float(plan["max_overtime_capacity"]),
        )

    def get_selected_period_plan(self, scenario_id: int) -> list[dict[str, Any]]:
        plan = self.production_service.get_selected_plan(scenario_id)
        if plan is None:
            return []
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM production_period_plans
                WHERE scenario_id = ? AND production_plan_id = ? AND is_selected = 1
                ORDER BY period_no
                """,
                (scenario_id, plan["id"]),
            ).fetchall()
        return [dict(row) for row in rows]

    def save_period_plan(
        self,
        scenario_id: int,
        rows: list[dict[str, Any]],
        official: bool = False,
    ) -> list[dict[str, Any]]:
        plan = self.production_service.get_selected_plan(scenario_id)
        if plan is None:
            raise ValueError("请先正式提交生产计划")
        total = sum(float(row["planned_qty"]) for row in rows)
        if abs(total - float(plan["total_plan_qty"])) > FLOAT_TOLERANCE:
            raise ValueError("分期计划总产量必须等于正式生产计划总产量")
        rows = recalculate_period_plan(
            rows,
            float(plan["regular_capacity"]),
            float(plan["max_overtime_capacity"]),
        )
        state = get_module_state(scenario_id, "production", self.db_path)
        with get_connection(self.db_path) as connection:
            if official:
                connection.execute(
                    """
                    UPDATE production_period_plans
                    SET is_selected = 0
                    WHERE scenario_id = ? AND production_plan_id = ?
                    """,
                    (scenario_id, plan["id"]),
                )
            connection.executemany(
                """
                INSERT INTO production_period_plans
                    (
                        scenario_id, production_plan_id, period_no, period_label,
                        forecast_demand, beginning_inventory, planned_qty,
                        regular_qty, overtime_qty, ending_inventory, shortage_qty,
                        exceeds_regular_capacity, is_selected, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scenario_id,
                        plan["id"],
                        row["period_no"],
                        row["period_label"],
                        row["forecast_demand"],
                        row["beginning_inventory"],
                        row["planned_qty"],
                        row["regular_qty"],
                        row["overtime_qty"],
                        row["ending_inventory"],
                        row["shortage_qty"],
                        1 if row["exceeds_regular_capacity"] else 0,
                        1 if official else 0,
                        state["version"],
                    )
                    for row in rows
                ],
            )
        return rows
