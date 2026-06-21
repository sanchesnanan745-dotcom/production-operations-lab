from pathlib import Path
from typing import Any

from src.db import get_connection
from src.services.forecast_service import ForecastService
from src.services.state_service import complete_module, get_module_state


DEFAULT_BEGINNING_INVENTORY = 80.0
DEFAULT_TARGET_ENDING_INVENTORY = 50.0
DEFAULT_REGULAR_CAPACITY = 500.0
DEFAULT_MAX_OVERTIME_CAPACITY = 80.0
DEFAULT_REGULAR_UNIT_COST = 30.0
DEFAULT_OVERTIME_UNIT_COST = 42.0
DEFAULT_INVENTORY_UNIT_COST = 3.0
DEFAULT_SHORTAGE_UNIT_COST = 30.0
FLOAT_TOLERANCE = 1e-6


def recommended_production(
    forecast_demand: float,
    target_ending_inventory: float,
    beginning_inventory: float,
) -> float:
    return max(0.0, forecast_demand + target_ending_inventory - beginning_inventory)


def calculate_production_plan(
    forecast_demand: float,
    beginning_inventory: float,
    target_ending_inventory: float,
    regular_capacity: float,
    max_overtime_capacity: float,
    regular_qty: float,
    overtime_qty: float,
    regular_unit_cost: float = DEFAULT_REGULAR_UNIT_COST,
    overtime_unit_cost: float = DEFAULT_OVERTIME_UNIT_COST,
    inventory_unit_cost: float = DEFAULT_INVENTORY_UNIT_COST,
    shortage_unit_cost: float = DEFAULT_SHORTAGE_UNIT_COST,
) -> dict[str, float]:
    _validate_non_negative(
        forecast_demand=forecast_demand,
        beginning_inventory=beginning_inventory,
        target_ending_inventory=target_ending_inventory,
        regular_capacity=regular_capacity,
        max_overtime_capacity=max_overtime_capacity,
        regular_qty=regular_qty,
        overtime_qty=overtime_qty,
        regular_unit_cost=regular_unit_cost,
        overtime_unit_cost=overtime_unit_cost,
        inventory_unit_cost=inventory_unit_cost,
        shortage_unit_cost=shortage_unit_cost,
    )
    if regular_qty > regular_capacity:
        raise ValueError("正常生产量不能超过正常生产能力")
    if overtime_qty > max_overtime_capacity:
        raise ValueError("加班生产量不能超过最大加班能力")
    if regular_qty + overtime_qty > regular_capacity + max_overtime_capacity:
        raise ValueError("计划总产量不能超过总生产能力")

    recommended_qty = recommended_production(
        forecast_demand, target_ending_inventory, beginning_inventory
    )
    total_plan_qty = regular_qty + overtime_qty
    available_qty = beginning_inventory + total_plan_qty
    ending_inventory = max(0.0, available_qty - forecast_demand)
    shortage_qty = max(0.0, forecast_demand - available_qty)
    target_inventory_gap = ending_inventory - target_ending_inventory
    if abs(shortage_qty) <= FLOAT_TOLERANCE:
        shortage_qty = 0.0
    if abs(target_inventory_gap) <= FLOAT_TOLERANCE:
        target_inventory_gap = 0.0
        ending_inventory = target_ending_inventory
    regular_cost = regular_qty * regular_unit_cost
    overtime_cost = overtime_qty * overtime_unit_cost
    inventory_cost = ending_inventory * inventory_unit_cost
    shortage_cost = shortage_qty * shortage_unit_cost
    total_cost = regular_cost + overtime_cost + inventory_cost + shortage_cost

    return {
        "forecast_demand": forecast_demand,
        "beginning_inventory": beginning_inventory,
        "target_ending_inventory": target_ending_inventory,
        "recommended_qty": recommended_qty,
        "regular_capacity": regular_capacity,
        "max_overtime_capacity": max_overtime_capacity,
        "regular_qty": regular_qty,
        "overtime_qty": overtime_qty,
        "total_plan_qty": total_plan_qty,
        "available_qty": available_qty,
        "ending_inventory": ending_inventory,
        "shortage_qty": shortage_qty,
        "target_inventory_gap": target_inventory_gap,
        "regular_unit_cost": regular_unit_cost,
        "overtime_unit_cost": overtime_unit_cost,
        "inventory_unit_cost": inventory_unit_cost,
        "shortage_unit_cost": shortage_unit_cost,
        "regular_cost": regular_cost,
        "overtime_cost": overtime_cost,
        "inventory_cost": inventory_cost,
        "shortage_cost": shortage_cost,
        "total_cost": total_cost,
    }


def build_preset_plans(
    forecast_demand: float,
    beginning_inventory: float = DEFAULT_BEGINNING_INVENTORY,
    target_ending_inventory: float = DEFAULT_TARGET_ENDING_INVENTORY,
    regular_capacity: float = DEFAULT_REGULAR_CAPACITY,
    max_overtime_capacity: float = DEFAULT_MAX_OVERTIME_CAPACITY,
    regular_unit_cost: float = DEFAULT_REGULAR_UNIT_COST,
    overtime_unit_cost: float = DEFAULT_OVERTIME_UNIT_COST,
    inventory_unit_cost: float = DEFAULT_INVENTORY_UNIT_COST,
    shortage_unit_cost: float = DEFAULT_SHORTAGE_UNIT_COST,
) -> list[dict[str, Any]]:
    recommended_qty = recommended_production(
        forecast_demand, target_ending_inventory, beginning_inventory
    )
    total_capacity = regular_capacity + max_overtime_capacity

    presets = [
        ("target_inventory", "满足目标库存", min(recommended_qty, total_capacity)),
        ("regular_only", "只使用正常能力", min(recommended_qty, regular_capacity)),
        ("early_stock", "提前备货", min(recommended_qty + 32, total_capacity)),
    ]
    descriptions = {
        "target_inventory": "优先满足预测需求和目标期末库存，超过正常能力时使用加班。",
        "regular_only": "不使用加班；当推荐生产量未超过正常能力时，会与满足目标库存方案相同。",
        "early_stock": "在推荐生产量基础上额外备货32台，但不超过总能力。",
    }
    plans: list[dict[str, Any]] = []
    for plan_type, plan_name, total_qty in presets:
        regular_qty, overtime_qty = split_regular_overtime(
            total_qty, regular_capacity, max_overtime_capacity
        )
        calculation = calculate_production_plan(
            forecast_demand,
            beginning_inventory,
            target_ending_inventory,
            regular_capacity,
            max_overtime_capacity,
            regular_qty,
            overtime_qty,
            regular_unit_cost,
            overtime_unit_cost,
            inventory_unit_cost,
            shortage_unit_cost,
        )
        plans.append(
            {
                "plan_type": plan_type,
                "plan_name": plan_name,
                "plan_logic": descriptions[plan_type],
                **calculation,
                "risk_note": build_risk_note(calculation),
            }
        )
    return plans


def split_regular_overtime(
    total_qty: float, regular_capacity: float, max_overtime_capacity: float
) -> tuple[float, float]:
    capped_total = min(total_qty, regular_capacity + max_overtime_capacity)
    regular_qty = min(capped_total, regular_capacity)
    overtime_qty = min(max(0.0, capped_total - regular_qty), max_overtime_capacity)
    return regular_qty, overtime_qty


def build_risk_note(plan: dict[str, float]) -> str:
    risks = []
    if plan["shortage_qty"] > FLOAT_TOLERANCE:
        risks.append(f"预计缺货 {plan['shortage_qty']:.0f} 台")
    if plan["target_inventory_gap"] < -FLOAT_TOLERANCE:
        risks.append(f"期末库存低于目标 {abs(plan['target_inventory_gap']):.0f} 台")
    if plan["target_inventory_gap"] > max(30.0, plan["target_ending_inventory"]):
        risks.append(f"期末库存明显高于目标 {plan['target_inventory_gap']:.0f} 台")
    if plan["overtime_qty"] > FLOAT_TOLERANCE:
        risks.append(f"需要加班生产 {plan['overtime_qty']:.0f} 台")
    return "；".join(risks) if risks else "无明显风险"


class ProductionService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None
        self.forecast_service = ForecastService(db_path)

    def get_selected_forecast(self, scenario_id: int) -> dict[str, Any] | None:
        return self.forecast_service.get_selected_run(scenario_id)

    def get_selected_plan(self, scenario_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT *
                FROM production_plans
                WHERE scenario_id = ? AND is_selected = 1
                ORDER BY id DESC
                LIMIT 1
                """,
                (scenario_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_plans(self, scenario_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM production_plans
                WHERE scenario_id = ?
                ORDER BY created_at DESC, id DESC
                """,
                (scenario_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def submit_official_plan(
        self,
        scenario_id: int,
        forecast_run_id: int,
        adopted_forecast_value: float,
        plan_name: str,
        plan_type: str,
        plan: dict[str, float],
        decision_reason: str,
        risk_note: str,
    ) -> bool:
        current_state = get_module_state(scenario_id, "production", self.db_path)
        with get_connection(self.db_path) as connection:
            connection.execute(
                "UPDATE production_plans SET is_selected = 0 WHERE scenario_id = ?",
                (scenario_id,),
            )
            cursor = connection.execute(
                """
                INSERT INTO production_plans
                    (
                        scenario_id, forecast_run_id, adopted_forecast_value,
                        plan_name, plan_type, beginning_inventory,
                        target_ending_inventory, recommended_qty, regular_capacity,
                        max_overtime_capacity, regular_qty, overtime_qty,
                        total_plan_qty, available_qty, ending_inventory, shortage_qty,
                        regular_unit_cost, overtime_unit_cost, inventory_unit_cost,
                        shortage_unit_cost, regular_cost, overtime_cost,
                        inventory_cost, shortage_cost, total_cost, is_selected,
                        decision_reason, risk_note, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    scenario_id,
                    forecast_run_id,
                    adopted_forecast_value,
                    plan_name,
                    plan_type,
                    plan["beginning_inventory"],
                    plan["target_ending_inventory"],
                    plan["recommended_qty"],
                    plan["regular_capacity"],
                    plan["max_overtime_capacity"],
                    plan["regular_qty"],
                    plan["overtime_qty"],
                    plan["total_plan_qty"],
                    plan["available_qty"],
                    plan["ending_inventory"],
                    plan["shortage_qty"],
                    plan["regular_unit_cost"],
                    plan["overtime_unit_cost"],
                    plan["inventory_unit_cost"],
                    plan["shortage_unit_cost"],
                    plan["regular_cost"],
                    plan["overtime_cost"],
                    plan["inventory_cost"],
                    plan["shortage_cost"],
                    plan["total_cost"],
                    decision_reason,
                    risk_note,
                    current_state["version"],
                ),
            )
            plan_id = int(cursor.lastrowid)

        snapshot = {
            "production_plan_id": plan_id,
            "forecast_run_id": forecast_run_id,
            "adopted_forecast_value": round(float(adopted_forecast_value), 6),
            "plan_type": plan_type,
            "beginning_inventory": round(float(plan["beginning_inventory"]), 6),
            "target_ending_inventory": round(float(plan["target_ending_inventory"]), 6),
            "regular_qty": round(float(plan["regular_qty"]), 6),
            "overtime_qty": round(float(plan["overtime_qty"]), 6),
            "total_plan_qty": round(float(plan["total_plan_qty"]), 6),
        }
        risk_message = risk_note if plan["shortage_qty"] > FLOAT_TOLERANCE else None
        return complete_module(
            scenario_id,
            "production",
            snapshot,
            risk_message=risk_message,
            db_path=self.db_path,
        )


def _validate_non_negative(**values: float) -> None:
    negative_names = [name for name, value in values.items() if value < 0]
    if negative_names:
        raise ValueError("数量和成本参数不能为负数")
