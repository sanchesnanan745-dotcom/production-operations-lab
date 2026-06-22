from __future__ import annotations

from datetime import date, datetime, timedelta
from math import ceil
from pathlib import Path
from typing import Any

from src.db import get_connection


def round_up_to_pack(qty: float, pack_size: int) -> float:
    if qty <= 0:
        return 0.0
    if pack_size <= 1:
        return ceil(qty)
    return float(ceil(qty / pack_size) * pack_size)


def classify_purchase_status(
    net_requirement: float,
    suggested_order_qty: float,
    eoq: float,
    order_date: date,
    expected_arrival_date: date,
    demand_date: date,
    today: date | None = None,
) -> str:
    today = today or date.today()
    if net_requirement <= 0:
        return "正常"
    if suggested_order_qty < net_requirement:
        return "数量不足"
    if order_date < today:
        return "可能延误"
    if expected_arrival_date > demand_date:
        return "可能延误"
    if eoq > 0 and suggested_order_qty > max(net_requirement * 1.5, eoq * 1.2):
        return "库存过量"
    return "待采购"


def build_purchase_plan_row(
    requirement: dict[str, Any],
    demand_date: date,
    today: date | None = None,
) -> dict[str, Any]:
    net_requirement = float(requirement["net_requirement"])
    lead_time_days = int(requirement.get("lead_time_days") or 0)
    pack_size = int(requirement.get("pack_size") or 1)
    eoq = float(requirement.get("theoretical_eoq") or requirement.get("eoq") or 0)
    base_qty = max(net_requirement, eoq if eoq > 0 and net_requirement > 0 else 0)
    suggested_order_qty = round_up_to_pack(base_qty, pack_size)
    order_date = demand_date - timedelta(days=lead_time_days)
    expected_arrival_date = order_date + timedelta(days=lead_time_days)
    status = classify_purchase_status(
        net_requirement,
        suggested_order_qty,
        eoq,
        order_date,
        expected_arrival_date,
        demand_date,
        today=today,
    )
    return {
        "material_requirement_id": int(requirement["id"]),
        "item_id": int(requirement["item_id"]),
        "item_code": requirement["item_code"],
        "item_name": requirement["item_name"],
        "net_requirement": net_requirement,
        "eoq": eoq,
        "suggested_order_qty": suggested_order_qty,
        "lead_time_days": lead_time_days,
        "demand_date": demand_date.isoformat(),
        "order_date": order_date.isoformat(),
        "expected_arrival_date": expected_arrival_date.isoformat(),
        "is_timely": expected_arrival_date <= demand_date,
        "purchase_status": status,
        "supplier_name": "默认供应商",
    }


class PurchaseService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None

    def build_purchase_plan(
        self,
        scenario_id: int,
        demand_date: date | None = None,
        today: date | None = None,
    ) -> list[dict[str, Any]]:
        demand_date = demand_date or (date.today() + timedelta(days=14))
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT
                    mr.*,
                    i.item_code,
                    i.item_name,
                    i.lead_time_days,
                    i.pack_size,
                    COALESCE(inv.theoretical_eoq, 0) AS theoretical_eoq
                FROM material_requirements mr
                JOIN items i ON i.id = mr.item_id
                LEFT JOIN inventory_strategies inv
                    ON inv.material_requirement_id = mr.id
                WHERE mr.scenario_id = ?
                  AND i.item_type IN ('采购件', '包装材料')
                ORDER BY i.item_code
                """,
                (scenario_id,),
            ).fetchall()
        return [
            build_purchase_plan_row(dict(row), demand_date=demand_date, today=today)
            for row in rows
        ]

    def save_purchase_plan(
        self,
        scenario_id: int,
        rows: list[dict[str, Any]],
        official: bool = True,
    ) -> None:
        with get_connection(self.db_path) as connection:
            if official:
                connection.execute(
                    "UPDATE purchase_plans SET is_selected = 0 WHERE scenario_id = ?",
                    (scenario_id,),
                )
            connection.executemany(
                """
                INSERT INTO purchase_plans
                    (
                        scenario_id, material_requirement_id, item_id,
                        net_requirement, eoq, suggested_order_qty,
                        lead_time_days, demand_date, order_date,
                        expected_arrival_date, is_timely, purchase_status,
                        supplier_name, is_selected
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scenario_id,
                        row["material_requirement_id"],
                        row["item_id"],
                        row["net_requirement"],
                        row["eoq"],
                        row["suggested_order_qty"],
                        row["lead_time_days"],
                        row["demand_date"],
                        row["order_date"],
                        row["expected_arrival_date"],
                        1 if row["is_timely"] else 0,
                        row["purchase_status"],
                        row.get("supplier_name", "默认供应商"),
                        1 if official else 0,
                    )
                    for row in rows
                ],
            )

    def get_selected_purchase_plan(self, scenario_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT pp.*, i.item_code, i.item_name
                FROM purchase_plans pp
                JOIN items i ON i.id = pp.item_id
                WHERE pp.scenario_id = ? AND pp.is_selected = 1
                ORDER BY i.item_code
                """,
                (scenario_id,),
            ).fetchall()
        return [dict(row) for row in rows]
