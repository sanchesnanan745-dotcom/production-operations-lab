from collections import defaultdict
from pathlib import Path
from typing import Any

from src.db import get_connection
from src.services.production_service import ProductionService
from src.services.state_service import complete_module, get_module_state
from src.utils.json_utils import dumps_json


OVERTIME_COST_PER_HOUR = 80.0
TEMPORARY_CAPACITY_COST_PER_HOUR = 120.0


def calculate_operation_required_hours(plan_qty: float, standard_minutes: float) -> float:
    _validate_non_negative(plan_qty=plan_qty, standard_minutes=standard_minutes)
    return plan_qty * standard_minutes / 60


def calculate_normal_available_hours(
    theoretical_hours: float, utilization_rate: float, efficiency_rate: float
) -> float:
    _validate_non_negative(
        theoretical_hours=theoretical_hours,
        utilization_rate=utilization_rate,
        efficiency_rate=efficiency_rate,
    )
    if utilization_rate > 1:
        raise ValueError("利用率不能超过100%")
    if efficiency_rate > 1:
        raise ValueError("效率不能超过100%")
    return theoretical_hours * utilization_rate * efficiency_rate


def classify_load_status(load_rate: float) -> str:
    if load_rate < 70:
        return "明显闲置"
    if load_rate < 90:
        return "正常"
    if load_rate <= 100:
        return "接近满负荷"
    if load_rate <= 120:
        return "轻度超载"
    return "严重超载"


def calculate_work_center_capacity(
    required_hours: float,
    theoretical_hours: float,
    utilization_rate: float,
    efficiency_rate: float,
    added_capacity_hours: float = 0.0,
) -> dict[str, float | str]:
    _validate_non_negative(
        required_hours=required_hours,
        theoretical_hours=theoretical_hours,
        utilization_rate=utilization_rate,
        efficiency_rate=efficiency_rate,
        added_capacity_hours=added_capacity_hours,
    )
    normal_available_hours = calculate_normal_available_hours(
        theoretical_hours, utilization_rate, efficiency_rate
    )
    total_available_hours = normal_available_hours + added_capacity_hours
    capacity_gap = total_available_hours - required_hours
    load_rate = (
        required_hours / total_available_hours * 100
        if total_available_hours > 0
        else 0.0
    )
    return {
        "required_hours": required_hours,
        "theoretical_hours": theoretical_hours,
        "utilization_rate": utilization_rate,
        "efficiency_rate": efficiency_rate,
        "normal_available_hours": normal_available_hours,
        "added_capacity_hours": added_capacity_hours,
        "total_available_hours": total_available_hours,
        "capacity_gap": capacity_gap,
        "load_rate": load_rate,
        "load_status": classify_load_status(load_rate),
    }


def aggregate_capacity_requirements(
    plan_qty: float,
    work_centers: list[dict[str, Any]],
    routing_operations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    operations_by_center: dict[int, list[dict[str, Any]]] = defaultdict(list)
    required_by_center: dict[int, float] = defaultdict(float)
    for operation in routing_operations:
        center_id = int(operation["work_center_id"])
        required_hours = calculate_operation_required_hours(
            plan_qty, float(operation["standard_minutes"])
        )
        operation_row = {
            **operation,
            "required_hours": required_hours,
        }
        operations_by_center[center_id].append(operation_row)
        required_by_center[center_id] += required_hours

    results: list[dict[str, Any]] = []
    for work_center in work_centers:
        center_id = int(work_center["id"])
        calculation = calculate_work_center_capacity(
            required_hours=required_by_center.get(center_id, 0.0),
            theoretical_hours=float(work_center["theoretical_hours"]),
            utilization_rate=float(work_center["utilization_rate"]),
            efficiency_rate=float(work_center["efficiency_rate"]),
        )
        results.append(
            {
                **work_center,
                **calculation,
                "operations": sorted(
                    operations_by_center.get(center_id, []),
                    key=lambda row: int(row["sequence"]),
                ),
            }
        )
    return mark_bottlenecks(results)


def mark_bottlenecks(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not results:
        return []
    max_load_rate = max(float(row["load_rate"]) for row in results)
    for row in results:
        row["is_bottleneck"] = abs(float(row["load_rate"]) - max_load_rate) < 1e-9
    return results


def apply_capacity_adjustment(
    base_result: dict[str, Any],
    adjustment_type: str,
    parameters: dict[str, float],
) -> dict[str, Any]:
    required_hours = float(base_result["required_hours"])
    theoretical_hours = float(base_result["theoretical_hours"])
    utilization_rate = float(base_result["utilization_rate"])
    efficiency_rate = float(base_result["efficiency_rate"])
    added_capacity = 0.0
    adjustment_cost = 0.0

    if adjustment_type == "none":
        pass
    elif adjustment_type == "overtime":
        overtime_hours = max(0.0, float(parameters.get("overtime_hours", 0.0)))
        added_capacity = overtime_hours
        adjustment_cost = overtime_hours * OVERTIME_COST_PER_HOUR
    elif adjustment_type == "temporary_capacity":
        temporary_hours = max(0.0, float(parameters.get("temporary_hours", 0.0)))
        added_capacity = temporary_hours
        adjustment_cost = temporary_hours * TEMPORARY_CAPACITY_COST_PER_HOUR
    elif adjustment_type == "utilization":
        utilization_rate = float(parameters["utilization_rate"])
    elif adjustment_type == "efficiency":
        efficiency_rate = float(parameters["efficiency_rate"])
    elif adjustment_type == "reduce_quantity":
        reduction_ratio = max(0.0, min(1.0, float(parameters.get("reduction_ratio", 0.0))))
        required_hours = required_hours * (1 - reduction_ratio)
    elif adjustment_type == "combined":
        added_capacity = max(0.0, float(parameters.get("overtime_hours", 0.0)))
        adjustment_cost = added_capacity * OVERTIME_COST_PER_HOUR
        if "temporary_hours" in parameters:
            temporary_hours = max(0.0, float(parameters["temporary_hours"]))
            added_capacity += temporary_hours
            adjustment_cost += temporary_hours * TEMPORARY_CAPACITY_COST_PER_HOUR
        utilization_rate = float(parameters.get("utilization_rate", utilization_rate))
        efficiency_rate = float(parameters.get("efficiency_rate", efficiency_rate))
        if "reduction_ratio" in parameters:
            reduction_ratio = max(0.0, min(1.0, float(parameters["reduction_ratio"])))
            required_hours = required_hours * (1 - reduction_ratio)
    else:
        raise ValueError("未知产能调整类型")

    adjusted = calculate_work_center_capacity(
        required_hours=required_hours,
        theoretical_hours=theoretical_hours,
        utilization_rate=utilization_rate,
        efficiency_rate=efficiency_rate,
        added_capacity_hours=added_capacity,
    )
    return {
        "adjusted_capacity": adjusted["total_available_hours"],
        "adjusted_load_rate": adjusted["load_rate"],
        "adjustment_cost": adjustment_cost,
        "is_feasible": float(adjusted["load_rate"]) <= 100,
        "load_status": adjusted["load_status"],
        "parameters": parameters,
    }


def build_default_adjustments(bottleneck_result: dict[str, Any]) -> list[dict[str, Any]]:
    defaults = [
        ("不调整", "none", {}),
        ("增加2小时加班", "overtime", {"overtime_hours": 2.0}),
        ("效率提高到95%", "efficiency", {"efficiency_rate": 0.95}),
        ("加班1小时且效率提高到92%", "combined", {"overtime_hours": 1.0, "efficiency_rate": 0.92}),
    ]
    adjustments = []
    for name, adjustment_type, parameters in defaults:
        result = apply_capacity_adjustment(bottleneck_result, adjustment_type, parameters)
        adjustments.append(
            {
                "adjustment_name": name,
                "adjustment_type": adjustment_type,
                "parameter_values": parameters,
                **result,
            }
        )
    return adjustments


class CapacityService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None
        self.production_service = ProductionService(db_path)

    def get_selected_production_plan(self, scenario_id: int) -> dict[str, Any] | None:
        return self.production_service.get_selected_plan(scenario_id)

    def get_capacity_input_data(self, scenario_id: int) -> dict[str, Any]:
        with get_connection(self.db_path) as connection:
            work_centers = connection.execute(
                """
                SELECT *
                FROM work_centers
                WHERE scenario_id = ?
                ORDER BY center_code
                """,
                (scenario_id,),
            ).fetchall()
            operations = connection.execute(
                """
                SELECT
                    ro.*,
                    wc.center_code,
                    wc.center_name,
                    i.item_code AS product_code,
                    i.item_name AS product_name
                FROM routing_operations ro
                JOIN work_centers wc ON wc.id = ro.work_center_id
                JOIN items i ON i.id = ro.product_item_id
                WHERE ro.scenario_id = ?
                ORDER BY ro.sequence
                """,
                (scenario_id,),
            ).fetchall()
        return {
            "work_centers": [dict(row) for row in work_centers],
            "routing_operations": [dict(row) for row in operations],
        }

    def calculate_capacity_results(
        self, scenario_id: int, production_plan_id: int | None = None
    ) -> list[dict[str, Any]]:
        plan = self.get_selected_production_plan(scenario_id)
        if plan is None:
            raise ValueError("尚未找到正式生产计划")
        if production_plan_id is not None and int(plan["id"]) != int(production_plan_id):
            raise ValueError("生产计划不是当前正式选择")
        input_data = self.get_capacity_input_data(scenario_id)
        return aggregate_capacity_requirements(
            float(plan["total_plan_qty"]),
            input_data["work_centers"],
            input_data["routing_operations"],
        )

    def submit_capacity_analysis(
        self,
        scenario_id: int,
        production_plan_id: int,
        selected_adjustment: dict[str, Any],
        student_reason: str,
        risk_note: str,
    ) -> bool:
        results = self.calculate_capacity_results(scenario_id, production_plan_id)
        current_state = get_module_state(scenario_id, "capacity", self.db_path)
        work_center_id = int(selected_adjustment["work_center_id"])

        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                DELETE FROM capacity_results
                WHERE scenario_id = ? AND production_plan_id = ?
                """,
                (scenario_id, production_plan_id),
            )
            connection.execute(
                """
                UPDATE capacity_adjustments
                SET is_selected = 0
                WHERE scenario_id = ?
                """,
                (scenario_id,),
            )
            connection.executemany(
                """
                INSERT INTO capacity_results
                    (
                        scenario_id, production_plan_id, work_center_id,
                        required_hours, theoretical_hours, utilization_rate,
                        efficiency_rate, normal_available_hours,
                        added_capacity_hours, total_available_hours,
                        capacity_gap, load_rate, load_status, is_bottleneck,
                        version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scenario_id,
                        production_plan_id,
                        row["id"],
                        row["required_hours"],
                        row["theoretical_hours"],
                        row["utilization_rate"],
                        row["efficiency_rate"],
                        row["normal_available_hours"],
                        row["added_capacity_hours"],
                        row["total_available_hours"],
                        row["capacity_gap"],
                        row["load_rate"],
                        row["load_status"],
                        1 if row["is_bottleneck"] else 0,
                        current_state["version"],
                    )
                    for row in results
                ],
            )
            connection.execute(
                """
                INSERT INTO capacity_adjustments
                    (
                        scenario_id, work_center_id, adjustment_name,
                        adjustment_type, parameter_values_json,
                        adjusted_capacity, adjusted_load_rate, adjustment_cost,
                        is_feasible, is_selected, student_reason, risk_note
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    scenario_id,
                    work_center_id,
                    selected_adjustment["adjustment_name"],
                    selected_adjustment["adjustment_type"],
                    dumps_json(selected_adjustment.get("parameter_values", {})),
                    selected_adjustment["adjusted_capacity"],
                    selected_adjustment["adjusted_load_rate"],
                    selected_adjustment["adjustment_cost"],
                    1 if selected_adjustment["is_feasible"] else 0,
                    student_reason.strip(),
                    risk_note.strip(),
                ),
            )

        final_highest_load = self._highest_load_after_adjustment(results, selected_adjustment)
        snapshot = {
            "production_plan_id": production_plan_id,
            "work_center_id": work_center_id,
            "adjustment_name": selected_adjustment["adjustment_name"],
            "adjustment_type": selected_adjustment["adjustment_type"],
            "adjusted_load_rate": round(float(selected_adjustment["adjusted_load_rate"]), 6),
            "highest_load_rate": round(final_highest_load, 6),
            "student_reason": student_reason.strip(),
            "risk_note": risk_note.strip(),
        }
        risk_message = "能力余量较小" if final_highest_load >= 98 else None
        return complete_module(
            scenario_id,
            "capacity",
            snapshot,
            risk_message=risk_message,
            db_path=self.db_path,
        )

    def get_saved_results(self, scenario_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT cr.*, wc.center_code, wc.center_name
                FROM capacity_results cr
                JOIN work_centers wc ON wc.id = cr.work_center_id
                WHERE cr.scenario_id = ?
                ORDER BY wc.center_code
                """,
                (scenario_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _highest_load_after_adjustment(
        self, results: list[dict[str, Any]], selected_adjustment: dict[str, Any]
    ) -> float:
        selected_center_id = int(selected_adjustment["work_center_id"])
        load_rates = []
        for row in results:
            if int(row["id"]) == selected_center_id:
                load_rates.append(float(selected_adjustment["adjusted_load_rate"]))
            else:
                load_rates.append(float(row["load_rate"]))
        return max(load_rates) if load_rates else 0.0


def _validate_non_negative(**values: float) -> None:
    if any(value < 0 for value in values.values()):
        raise ValueError("工时和能力参数不能为负数")
