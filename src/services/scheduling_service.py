from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from src.db import get_connection
from src.services.capacity_service import CapacityService
from src.services.production_service import ProductionService


WORKDAY_START = 8


def generate_batches(
    total_qty: float,
    start_time: datetime,
    batch_count: int = 5,
    due_interval_days: int = 2,
) -> list[dict[str, Any]]:
    if batch_count <= 0:
        raise ValueError("batch count must be positive")
    base_qty = int(total_qty // batch_count)
    remainder = int(round(total_qty - base_qty * batch_count))
    rows = []
    for index in range(batch_count):
        qty = float(base_qty + (1 if index < remainder else 0))
        rows.append(
            {
                "batch_code": chr(ord("A") + index),
                "quantity": qty,
                "planned_start": start_time.isoformat(timespec="minutes"),
                "due_date": (start_time + timedelta(days=(index + 1) * due_interval_days)).isoformat(timespec="minutes"),
                "priority": index + 1,
            }
        )
    return rows


def sort_batches(batches: list[dict[str, Any]], rule: str) -> list[dict[str, Any]]:
    if rule == "EDD":
        return sorted(batches, key=lambda row: (row["due_date"], row["priority"]))
    if rule == "SPT":
        return sorted(batches, key=lambda row: (float(row["quantity"]), row["priority"]))
    return sorted(batches, key=lambda row: (row["planned_start"], row["priority"]))


def schedule_batches(
    batches: list[dict[str, Any]],
    operations: list[dict[str, Any]],
    rule: str = "FCFS",
) -> dict[str, Any]:
    ordered_batches = sort_batches(batches, rule)
    work_center_available: dict[int, datetime] = {}
    batch_available: dict[str, datetime] = {}
    schedule_rows: list[dict[str, Any]] = []
    work_center_wait: dict[str, float] = {}

    for batch in ordered_batches:
        batch_code = str(batch["batch_code"])
        batch_available[batch_code] = datetime.fromisoformat(batch["planned_start"])
        due = datetime.fromisoformat(batch["due_date"])
        for operation in sorted(operations, key=lambda row: int(row["sequence"])):
            center_id = int(operation["work_center_id"])
            center_name = str(operation["center_name"])
            earliest = batch_available[batch_code]
            center_ready = work_center_available.get(center_id, earliest)
            start = max(earliest, center_ready)
            wait_hours = max(0.0, (start - earliest).total_seconds() / 3600)
            work_center_wait[center_name] = work_center_wait.get(center_name, 0.0) + wait_hours
            duration_hours = float(batch["quantity"]) * float(operation["standard_minutes"]) / 60
            end = start + timedelta(hours=duration_hours)
            tardiness_hours = max(0.0, (end - due).total_seconds() / 3600)
            row = {
                "batch_code": batch_code,
                "quantity": float(batch["quantity"]),
                "operation_code": operation["operation_code"],
                "operation_name": operation["operation_name"],
                "work_center_id": center_id,
                "work_center_name": center_name,
                "rule_code": rule,
                "sequence": int(operation["sequence"]),
                "start_time": start,
                "end_time": end,
                "duration_hours": duration_hours,
                "tardiness_hours": tardiness_hours,
                "due_date": due,
            }
            schedule_rows.append(row)
            batch_available[batch_code] = end
            work_center_available[center_id] = end

    completion_times = {
        row["batch_code"]: row["end_time"]
        for row in schedule_rows
    }
    tardy_batches = [
        batch
        for batch in ordered_batches
        if completion_times[str(batch["batch_code"])] > datetime.fromisoformat(batch["due_date"])
    ]
    tardiness_values = [
        max(
            0.0,
            (
                completion_times[str(batch["batch_code"])]
                - datetime.fromisoformat(batch["due_date"])
            ).total_seconds()
            / 3600,
        )
        for batch in ordered_batches
    ]
    makespan = (
        (max(completion_times.values()) - min(row["start_time"] for row in schedule_rows)).total_seconds()
        / 3600
        if schedule_rows
        else 0.0
    )
    return {
        "rule_code": rule,
        "schedule_rows": schedule_rows,
        "makespan_hours": makespan,
        "tardy_batch_count": len(tardy_batches),
        "average_tardiness_hours": sum(tardiness_values) / len(tardiness_values)
        if tardiness_values
        else 0.0,
        "work_center_wait_hours": work_center_wait,
        "ordered_batches": ordered_batches,
    }


class SchedulingService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None
        self.production_service = ProductionService(db_path)
        self.capacity_service = CapacityService(db_path)

    def build_default_batches(self, scenario_id: int) -> list[dict[str, Any]]:
        plan = self.production_service.get_selected_plan(scenario_id)
        if plan is None:
            return []
        start = datetime.now().replace(hour=WORKDAY_START, minute=0, second=0, microsecond=0)
        return generate_batches(float(plan["total_plan_qty"]), start)

    def calculate_schedule(self, scenario_id: int, rule: str = "FCFS") -> dict[str, Any]:
        batches = self.build_default_batches(scenario_id)
        operations = self.capacity_service.get_capacity_input_data(scenario_id)["routing_operations"]
        return schedule_batches(batches, operations, rule=rule)

    def save_schedule(self, scenario_id: int, schedule: dict[str, Any]) -> None:
        plan = self.production_service.get_selected_plan(scenario_id)
        if plan is None:
            raise ValueError("请先正式提交生产计划")
        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                DELETE FROM schedule_results
                WHERE scenario_id = ? AND production_plan_id = ? AND rule_code = ?
                """,
                (scenario_id, plan["id"], schedule["rule_code"]),
            )
            connection.executemany(
                """
                INSERT INTO schedule_results
                    (
                        scenario_id, production_plan_id, batch_code,
                        operation_code, operation_name, work_center_id,
                        work_center_name, rule_code, sequence, start_time,
                        end_time, duration_hours, tardiness_hours
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scenario_id,
                        plan["id"],
                        row["batch_code"],
                        row["operation_code"],
                        row["operation_name"],
                        row["work_center_id"],
                        row["work_center_name"],
                        row["rule_code"],
                        row["sequence"],
                        row["start_time"].isoformat(timespec="minutes"),
                        row["end_time"].isoformat(timespec="minutes"),
                        row["duration_hours"],
                        row["tardiness_hours"],
                    )
                    for row in schedule["schedule_rows"]
                ],
            )
