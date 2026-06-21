from math import ceil, floor, sqrt
from pathlib import Path
from statistics import NormalDist
from typing import Any

from src.db import get_connection
from src.services.state_service import complete_module, get_module_state


DEFAULT_ANNUAL_DEMAND = 7200.0
DEFAULT_ORDERING_COST = 100.0
DEFAULT_ANNUAL_HOLDING_COST = 8.0
DEFAULT_WORKING_DAYS_PER_YEAR = 300.0
DEFAULT_SERVICE_LEVEL = 0.95


def calculate_eoq(D: float, S: float, H: float) -> float:
    if D < 0:
        raise ValueError("年需求量必须大于等于0")
    if S < 0:
        raise ValueError("单次订货成本必须大于等于0")
    if H <= 0:
        raise ValueError("单位年持有成本必须大于0")
    if D == 0 or S == 0:
        return 0.0
    return sqrt(2 * D * S / H)


def calculate_eoq_metrics(
    annual_demand: float,
    order_qty: float,
    ordering_cost: float,
    annual_holding_cost: float,
    working_days: float,
) -> dict[str, float]:
    _validate_non_negative(
        annual_demand=annual_demand,
        order_qty=order_qty,
        ordering_cost=ordering_cost,
        annual_holding_cost=annual_holding_cost,
        working_days=working_days,
    )
    if annual_holding_cost <= 0:
        raise ValueError("单位年持有成本必须大于0")
    if annual_demand > 0 and order_qty <= 0:
        raise ValueError("订货批量必须大于0")

    annual_order_count = annual_demand / order_qty if order_qty > 0 else 0.0
    average_order_cycle_days = (
        working_days / annual_order_count if annual_order_count > 0 else 0.0
    )
    average_cycle_inventory = order_qty / 2 if order_qty > 0 else 0.0
    annual_ordering_cost = annual_order_count * ordering_cost
    annual_cycle_holding_cost = average_cycle_inventory * annual_holding_cost
    return {
        "annual_order_count": annual_order_count,
        "average_order_cycle_days": average_order_cycle_days,
        "average_cycle_inventory": average_cycle_inventory,
        "annual_ordering_cost": annual_ordering_cost,
        "annual_cycle_holding_cost": annual_cycle_holding_cost,
        "total_relevant_cost": annual_ordering_cost + annual_cycle_holding_cost,
    }


def packaging_candidates(quantity: float, pack_size: int) -> tuple[float, float]:
    if pack_size <= 0:
        raise ValueError("包装数量必须大于0")
    if quantity <= 0:
        return 0.0, float(pack_size)
    down = floor(quantity / pack_size) * pack_size
    up = ceil(quantity / pack_size) * pack_size
    if down == 0:
        down = pack_size
    return float(down), float(up)


def round_up_to_pack(quantity: float, pack_size: int) -> float:
    if pack_size <= 0:
        raise ValueError("包装数量必须大于0")
    if quantity <= 0:
        return 0.0
    return float(ceil(quantity / pack_size) * pack_size)


def calculate_safety_stock(
    service_level: float, demand_std_dev: float, lead_time_days: int
) -> dict[str, float]:
    if not 0 < service_level < 1:
        raise ValueError("服务水平必须在0到1之间")
    _validate_non_negative(
        demand_std_dev=demand_std_dev,
        lead_time_days=float(lead_time_days),
    )
    z_value = NormalDist().inv_cdf(service_level)
    safety_stock = ceil(z_value * demand_std_dev * sqrt(lead_time_days))
    return {
        "service_level": service_level,
        "z_value": z_value,
        "calculated_safety_stock": float(max(0, safety_stock)),
    }


def calculate_reorder_point(
    average_daily_demand: float,
    lead_time_days: int,
    safety_stock: float,
) -> float:
    _validate_non_negative(
        average_daily_demand=average_daily_demand,
        lead_time_days=float(lead_time_days),
        safety_stock=safety_stock,
    )
    return float(ceil(average_daily_demand * lead_time_days + safety_stock))


def build_cost_curve_points(
    annual_demand: float,
    ordering_cost: float,
    annual_holding_cost: float,
    working_days: float,
    theoretical_eoq: float,
    point_count: int = 16,
) -> list[dict[str, float]]:
    if point_count < 6:
        raise ValueError("成本曲线至少需要6个点")
    upper = max(theoretical_eoq * 2.0, annual_demand / 6 if annual_demand else 100.0, 100.0)
    step = upper / point_count
    points = []
    for index in range(1, point_count + 1):
        order_qty = max(1.0, step * index)
        metrics = calculate_eoq_metrics(
            annual_demand, order_qty, ordering_cost, annual_holding_cost, working_days
        )
        points.append(
            {
                "order_qty": order_qty,
                "annual_ordering_cost": metrics["annual_ordering_cost"],
                "annual_cycle_holding_cost": metrics["annual_cycle_holding_cost"],
                "total_relevant_cost": metrics["total_relevant_cost"],
            }
        )
    return points


def build_replenishment_options(
    net_requirement: float,
    theoretical_eoq: float,
    pack_size: int,
    custom_qty: float | None = None,
) -> list[dict[str, Any]]:
    eoq_down, eoq_up = packaging_candidates(theoretical_eoq, pack_size)
    options = [
        ("net_requirement", "净需求方案", round_up_to_pack(net_requirement, pack_size)),
        ("eoq_down", "EOQ向下包装方案", eoq_down),
        ("eoq_up", "EOQ向上包装方案", eoq_up),
    ]
    if custom_qty is not None:
        options.append(("custom", "自定义方案", float(custom_qty)))

    rows = []
    for strategy_type, strategy_name, order_qty in options:
        covers_net_requirement = order_qty >= net_requirement
        rows.append(
            {
                "strategy_type": strategy_type,
                "strategy_name": strategy_name,
                "selected_order_qty": order_qty,
                "covers_net_requirement": covers_net_requirement,
                "excess_qty": max(0.0, order_qty - net_requirement),
                "inventory_impact": order_qty - net_requirement,
                "eoq_deviation": order_qty - theoretical_eoq,
                "risk": _build_replenishment_risk(
                    order_qty, net_requirement, theoretical_eoq, pack_size
                ),
            }
        )
    return rows


def has_shortage_conflict(order_qty: float, net_requirement: float) -> bool:
    return order_qty < net_requirement


class InventoryService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None

    def get_key_material_context(
        self, scenario_id: int, item_code: str = "RM002"
    ) -> dict[str, Any] | None:
        with get_connection(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT
                    mr.*,
                    i.item_code,
                    i.item_name,
                    i.item_type,
                    i.source_type,
                    i.unit,
                    i.pack_size,
                    i.lead_time_days,
                    ib.average_daily_demand,
                    ib.demand_std_dev
                FROM material_requirements mr
                JOIN items i ON i.id = mr.item_id
                LEFT JOIN inventory_balances ib ON ib.item_id = i.id
                WHERE mr.scenario_id = ? AND i.item_code = ?
                ORDER BY mr.created_at DESC, mr.id DESC
                LIMIT 1
                """,
                (scenario_id, item_code),
            ).fetchone()
        return dict(row) if row is not None else None

    def submit_inventory_strategy(
        self,
        scenario_id: int,
        context: dict[str, Any],
        strategy: dict[str, Any],
        annual_demand: float,
        ordering_cost: float,
        annual_holding_cost: float,
        working_days_per_year: float,
        service_level: float,
        student_reason: str,
        risk_note: str,
    ) -> bool:
        pack_size = int(context["pack_size"])
        lead_time_days = int(context["lead_time_days"])
        average_daily_demand = float(context["average_daily_demand"])
        demand_std_dev = float(context["demand_std_dev"])
        theoretical_eoq = calculate_eoq(annual_demand, ordering_cost, annual_holding_cost)
        rounded_eoq = float(strategy["selected_order_qty"])
        metrics = calculate_eoq_metrics(
            annual_demand,
            rounded_eoq,
            ordering_cost,
            annual_holding_cost,
            working_days_per_year,
        )
        safety = calculate_safety_stock(service_level, demand_std_dev, lead_time_days)
        reorder_point = calculate_reorder_point(
            average_daily_demand,
            lead_time_days,
            safety["calculated_safety_stock"],
        )
        current_state = get_module_state(scenario_id, "inventory", self.db_path)
        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                INSERT INTO inventory_strategies
                    (
                        scenario_id, item_id, material_requirement_id,
                        annual_demand, ordering_cost, annual_holding_cost,
                        working_days_per_year, pack_size, theoretical_eoq,
                        rounded_eoq, annual_order_count,
                        average_order_cycle_days, annual_ordering_cost,
                        annual_cycle_holding_cost, service_level, z_value,
                        demand_std_dev, lead_time_days,
                        calculated_safety_stock, average_daily_demand,
                        reorder_point, selected_order_qty, strategy_type,
                        student_reason, risk_note, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scenario_id,
                    context["item_id"],
                    context["id"],
                    annual_demand,
                    ordering_cost,
                    annual_holding_cost,
                    working_days_per_year,
                    pack_size,
                    theoretical_eoq,
                    rounded_eoq,
                    metrics["annual_order_count"],
                    metrics["average_order_cycle_days"],
                    metrics["annual_ordering_cost"],
                    metrics["annual_cycle_holding_cost"],
                    service_level,
                    safety["z_value"],
                    demand_std_dev,
                    lead_time_days,
                    safety["calculated_safety_stock"],
                    average_daily_demand,
                    reorder_point,
                    rounded_eoq,
                    strategy["strategy_type"],
                    student_reason.strip(),
                    risk_note.strip(),
                    current_state["version"],
                ),
            )

        snapshot = {
            "item_id": int(context["item_id"]),
            "material_requirement_id": int(context["id"]),
            "net_requirement": round(float(context["net_requirement"]), 6),
            "strategy_type": strategy["strategy_type"],
            "selected_order_qty": round(rounded_eoq, 6),
            "service_level": round(service_level, 6),
            "reorder_point": round(reorder_point, 6),
            "student_reason": student_reason.strip(),
            "risk_note": risk_note.strip(),
        }
        risk_message = (
            "正式订购量低于本期净需求"
            if has_shortage_conflict(rounded_eoq, float(context["net_requirement"]))
            else None
        )
        return complete_module(
            scenario_id,
            "inventory",
            snapshot,
            risk_message=risk_message,
            db_path=self.db_path,
        )

    def get_saved_strategies(self, scenario_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT inv.*, i.item_code, i.item_name
                FROM inventory_strategies inv
                JOIN items i ON i.id = inv.item_id
                WHERE inv.scenario_id = ?
                ORDER BY inv.created_at DESC, inv.id DESC
                """,
                (scenario_id,),
            ).fetchall()
        return [dict(row) for row in rows]


def _build_replenishment_risk(
    order_qty: float, net_requirement: float, theoretical_eoq: float, pack_size: int
) -> str:
    if order_qty < net_requirement:
        return "低于净需求，存在物料缺口"
    if order_qty == 0:
        return "无订购量"
    risks = []
    if order_qty - net_requirement > max(pack_size, net_requirement * 0.3):
        risks.append("可能增加库存占用")
    if theoretical_eoq > 0 and abs(order_qty - theoretical_eoq) / theoretical_eoq > 0.25:
        risks.append("偏离EOQ较多")
    return "；".join(risks) if risks else "风险较低"


def _validate_non_negative(**values: float) -> None:
    if any(value < 0 for value in values.values()):
        raise ValueError("库存参数不能为负数")
