import sqlite3
from pathlib import Path
from typing import Any

from src.case_data import CASE_TEMPLATE_BY_NAME
from src.config import MODULE_KEYS
from src.db import get_connection
from src.repositories.base_repository import row_to_dict, rows_to_dicts
from src.utils.json_utils import dumps_json


MARKET_SCENARIOS = {
    "平稳": {"description": "保持模板原始需求，适合练习标准流程。"},
    "旺季": {"description": "后6期需求上调，突出备货和产能压力。"},
    "促销": {"description": "最后3期需求明显上调，突出短期订单冲击。"},
    "需求回落": {"description": "最后4期需求下调，突出库存积压风险。"},
}

SUPPLY_SCENARIOS = {
    "正常": {"description": "保持模板原始采购提前期和在途数据。"},
    "关键物料延迟": {"description": "关键采购件提前期增加，在途保障下降。"},
    "包装材料短缺": {"description": "包装材料提前期增加、在途减少并提高安全库存。"},
}

CAPACITY_SCENARIOS = {
    "正常": {"description": "保持模板原始工作中心能力。"},
    "检测中心设备检修": {"description": "检测中心理论工时下降，容易形成瓶颈。"},
    "装配效率下降": {"description": "装配中心效率下降，突出装配负荷风险。"},
}

MANAGEMENT_GOALS = {
    "低成本": {"description": "优先观察成本指标，但需警惕缺货和服务水平下降。"},
    "稳交付": {"description": "优先保证交付和物料保障，允许一定库存和加班成本。"},
    "低库存": {"description": "优先控制期末库存和采购冗余，需关注缺货风险。"},
    "均衡方案": {"description": "在成本、交付、库存和产能之间寻找折中。"},
}


class ScenarioRepository:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None

    def list_case_templates(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT id, name, product_name, description, is_active, created_at
                FROM case_templates
                WHERE is_active = 1
                ORDER BY id
                """
            ).fetchall()
        return rows_to_dicts(rows)

    def get_template_by_id(self, template_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT id, name, product_name, description, is_active, created_at
                FROM case_templates
                WHERE id = ? AND is_active = 1
                """,
                (template_id,),
            ).fetchone()
        return row_to_dict(row)

    def create_from_template(
        self,
        *,
        template_id: int,
        name: str,
        objective: str,
        scenario_type: str,
        analysis_period: int,
        note: str = "",
        market_scenario: str = "平稳",
        supply_scenario: str = "正常",
        capacity_scenario: str = "正常",
        management_goal: str = "均衡方案",
        simulate_failure: bool = False,
    ) -> int:
        with get_connection(self.db_path) as connection:
            template = connection.execute(
                """
                SELECT id, name
                FROM case_templates
                WHERE id = ? AND is_active = 1
                """,
                (template_id,),
            ).fetchone()
            if template is None:
                raise ValueError("案例模板不存在或未启用")

            scenario_context = self._build_scenario_context(
                market_scenario,
                supply_scenario,
                capacity_scenario,
                management_goal,
            )
            cursor = connection.execute(
                """
                INSERT INTO scenarios
                    (
                        template_id, name, objective, scenario_type, analysis_period,
                        status, note, scenario_context_json
                    )
                VALUES (?, ?, ?, ?, ?, 'draft', ?, ?)
                """,
                (
                    template_id,
                    name,
                    objective,
                    scenario_type,
                    analysis_period,
                    note,
                    dumps_json(scenario_context),
                ),
            )
            scenario_id = int(cursor.lastrowid)
            self._copy_template_data(connection, scenario_id, str(template["name"]))
            self._apply_scenario_context(connection, scenario_id, scenario_context)
            if simulate_failure:
                raise RuntimeError("模拟事务失败")
            self._initialize_module_states(connection, scenario_id)
            return scenario_id

    def duplicate_scenario(self, source_scenario_id: int, new_name: str) -> int:
        with get_connection(self.db_path) as connection:
            source = connection.execute(
                """
                SELECT
                    template_id, objective, scenario_type, analysis_period,
                    note, scenario_context_json
                FROM scenarios
                WHERE id = ? AND deleted_at IS NULL
                """,
                (source_scenario_id,),
            ).fetchone()
            if source is None:
                raise ValueError("源实验方案不存在")

            cursor = connection.execute(
                """
                INSERT INTO scenarios
                    (
                        template_id, name, objective, scenario_type,
                        analysis_period, status, note, scenario_context_json
                    )
                VALUES (?, ?, ?, ?, ?, 'draft', ?, ?)
                """,
                (
                    source["template_id"],
                    new_name,
                    source["objective"],
                    source["scenario_type"],
                    source["analysis_period"],
                    source["note"],
                    source["scenario_context_json"],
                ),
            )
            new_scenario_id = int(cursor.lastrowid)
            self._copy_scenario_base_data(connection, source_scenario_id, new_scenario_id)
            self._initialize_module_states(connection, new_scenario_id)
            return new_scenario_id

    def rename(self, scenario_id: int, new_name: str) -> None:
        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                UPDATE scenarios
                SET name = ?
                WHERE id = ? AND deleted_at IS NULL
                """,
                (new_name, scenario_id),
            )

    def soft_delete(self, scenario_id: int) -> None:
        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                UPDATE scenarios
                SET deleted_at = CURRENT_TIMESTAMP
                WHERE id = ? AND deleted_at IS NULL
                """,
                (scenario_id,),
            )

    def list_all(self) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT
                    s.id,
                    s.name,
                    s.objective,
                    s.scenario_type,
                    s.analysis_period,
                    s.status,
                    s.note,
                    s.scenario_context_json,
                    s.created_at,
                    s.updated_at,
                    ct.name AS template_name,
                    ct.product_name,
                    COALESCE(SUM(CASE WHEN ms.status = 'completed' THEN 1 ELSE 0 END), 0)
                        AS completed_steps
                FROM scenarios s
                JOIN case_templates ct ON ct.id = s.template_id
                LEFT JOIN module_states ms ON ms.scenario_id = s.id
                WHERE s.deleted_at IS NULL
                GROUP BY s.id
                ORDER BY s.updated_at DESC, s.id DESC
                """
            ).fetchall()
        return rows_to_dicts(rows)

    def get_by_id(self, scenario_id: int) -> dict[str, Any] | None:
        with get_connection(self.db_path) as connection:
            row = connection.execute(
                """
                SELECT
                    s.id,
                    s.template_id,
                    s.name,
                    s.objective,
                    s.scenario_type,
                    s.analysis_period,
                    s.status,
                    s.note,
                    s.scenario_context_json,
                    s.created_at,
                    s.updated_at,
                    ct.name AS template_name,
                    ct.product_name
                FROM scenarios s
                JOIN case_templates ct ON ct.id = s.template_id
                WHERE s.id = ? AND s.deleted_at IS NULL
                """,
                (scenario_id,),
            ).fetchone()
        return row_to_dict(row)

    def get_module_statuses(self, scenario_id: int) -> dict[str, str]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT module_code, status
                FROM module_states
                WHERE scenario_id = ?
                ORDER BY id
                """,
                (scenario_id,),
            ).fetchall()
        return {str(row["module_code"]): str(row["status"]) for row in rows}

    def get_overview_data(self, scenario_id: int) -> dict[str, Any]:
        with get_connection(self.db_path) as connection:
            scenario = connection.execute(
                """
                SELECT s.*, ct.product_name, ct.description AS template_description
                FROM scenarios s
                JOIN case_templates ct ON ct.id = s.template_id
                WHERE s.id = ? AND s.deleted_at IS NULL
                """,
                (scenario_id,),
            ).fetchone()
            if scenario is None:
                raise ValueError("实验方案不存在")

            items = connection.execute(
                """
                SELECT *
                FROM items
                WHERE scenario_id = ?
                ORDER BY item_code
                """,
                (scenario_id,),
            ).fetchall()
            bom = connection.execute(
                """
                SELECT
                    bl.*,
                    parent.item_code AS parent_code,
                    parent.item_name AS parent_name,
                    child.item_code AS child_code,
                    child.item_name AS child_name
                FROM bom_lines bl
                JOIN items parent ON parent.id = bl.parent_item_id
                JOIN items child ON child.id = bl.child_item_id
                WHERE bl.scenario_id = ? AND bl.is_active = 1
                ORDER BY bl.bom_level, bl.parent_item_id, bl.sequence
                """,
                (scenario_id,),
            ).fetchall()
            work_centers = connection.execute(
                """
                SELECT *
                FROM work_centers
                WHERE scenario_id = ?
                ORDER BY center_code
                """,
                (scenario_id,),
            ).fetchall()
            routing = connection.execute(
                """
                SELECT
                    ro.*,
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
            demand = connection.execute(
                """
                SELECT dh.*
                FROM demand_history dh
                WHERE dh.scenario_id = ?
                ORDER BY dh.period_index
                """,
                (scenario_id,),
            ).fetchall()
            inventory = connection.execute(
                """
                SELECT ib.*, i.item_code, i.item_name
                FROM inventory_balances ib
                JOIN items i ON i.id = ib.item_id
                WHERE ib.scenario_id = ?
                ORDER BY i.item_code
                """,
                (scenario_id,),
            ).fetchall()

        return {
            "scenario": dict(scenario),
            "items": rows_to_dicts(items),
            "bom": rows_to_dicts(bom),
            "work_centers": rows_to_dicts(work_centers),
            "routing": rows_to_dicts(routing),
            "demand": rows_to_dicts(demand),
            "inventory": rows_to_dicts(inventory),
        }

    def _copy_template_data(
        self, connection: sqlite3.Connection, scenario_id: int, template_name: str
    ) -> None:
        template_data = CASE_TEMPLATE_BY_NAME.get(template_name)
        if template_data is None:
            raise ValueError("案例模板数据未配置")

        item_ids: dict[str, int] = {}
        for item in template_data["items"]:
            cursor = connection.execute(
                """
                INSERT INTO items
                    (
                        scenario_id, item_code, item_name, item_type, source_type, unit,
                        unit_cost, lead_time_days, loss_rate, pack_size, is_key_item
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    scenario_id,
                    item["item_code"],
                    item["item_name"],
                    item["item_type"],
                    item["source_type"],
                    item["unit"],
                    item["unit_cost"],
                    item["lead_time_days"],
                    item["loss_rate"],
                    item["pack_size"],
                    item["is_key_item"],
                ),
            )
            item_ids[str(item["item_code"])] = int(cursor.lastrowid)

        for parent_code, child_code, quantity_per, bom_level, sequence in template_data["bom_lines"]:
            connection.execute(
                """
                INSERT INTO bom_lines
                    (
                        scenario_id, parent_item_id, child_item_id, quantity_per,
                        bom_level, sequence, version, is_active
                    )
                VALUES (?, ?, ?, ?, ?, ?, 1, 1)
                """,
                (
                    scenario_id,
                    item_ids[parent_code],
                    item_ids[child_code],
                    quantity_per,
                    bom_level,
                    sequence,
                ),
            )

        work_center_ids: dict[str, int] = {}
        for row in template_data["work_centers"]:
            cursor = connection.execute(
                """
                INSERT INTO work_centers
                    (
                        scenario_id, center_code, center_name, resource_count,
                        hours_per_day, working_days, theoretical_hours,
                        utilization_rate, efficiency_rate, overtime_cost_per_hour, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (scenario_id, *row),
            )
            work_center_ids[row[0]] = int(cursor.lastrowid)

        for product_code, operation_code, operation_name, sequence, center_code, minutes in template_data["routing"]:
            connection.execute(
                """
                INSERT INTO routing_operations
                    (
                        scenario_id, product_item_id, operation_code, operation_name,
                        sequence, work_center_id, standard_minutes, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    scenario_id,
                    item_ids[product_code],
                    operation_code,
                    operation_name,
                    sequence,
                    work_center_ids[center_code],
                    minutes,
                ),
            )

        product_id = item_ids["FG001"]
        for period, period_index, actual_demand in template_data["demand_history"]:
            connection.execute(
                """
                INSERT INTO demand_history
                    (scenario_id, product_item_id, period, period_index, actual_demand, version)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (scenario_id, product_id, period, period_index, actual_demand),
            )

        for item_code, inventory in template_data["inventory"].items():
            connection.execute(
                """
                INSERT INTO inventory_balances
                    (
                        scenario_id, item_id, on_hand_qty, in_transit_qty, safety_stock,
                        average_daily_demand, demand_std_dev, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (scenario_id, item_ids[item_code], *inventory),
            )

    def _build_scenario_context(
        self,
        market_scenario: str,
        supply_scenario: str,
        capacity_scenario: str,
        management_goal: str,
    ) -> dict[str, Any]:
        if market_scenario not in MARKET_SCENARIOS:
            raise ValueError("未知市场情景")
        if supply_scenario not in SUPPLY_SCENARIOS:
            raise ValueError("未知供应情景")
        if capacity_scenario not in CAPACITY_SCENARIOS:
            raise ValueError("未知产能情景")
        if management_goal not in MANAGEMENT_GOALS:
            raise ValueError("未知管理目标")
        return {
            "market_scenario": market_scenario,
            "supply_scenario": supply_scenario,
            "capacity_scenario": capacity_scenario,
            "management_goal": management_goal,
            "descriptions": {
                "market_scenario": MARKET_SCENARIOS[market_scenario]["description"],
                "supply_scenario": SUPPLY_SCENARIOS[supply_scenario]["description"],
                "capacity_scenario": CAPACITY_SCENARIOS[capacity_scenario]["description"],
                "management_goal": MANAGEMENT_GOALS[management_goal]["description"],
            },
            "applied_adjustments": [],
        }

    def _apply_scenario_context(
        self,
        connection: sqlite3.Connection,
        scenario_id: int,
        scenario_context: dict[str, Any],
    ) -> None:
        adjustments: list[str] = []
        adjustments.extend(
            self._apply_market_scenario(
                connection, scenario_id, str(scenario_context["market_scenario"])
            )
        )
        adjustments.extend(
            self._apply_supply_scenario(
                connection, scenario_id, str(scenario_context["supply_scenario"])
            )
        )
        adjustments.extend(
            self._apply_capacity_scenario(
                connection, scenario_id, str(scenario_context["capacity_scenario"])
            )
        )
        adjustments.extend(
            self._apply_management_goal(
                connection, scenario_id, str(scenario_context["management_goal"])
            )
        )
        scenario_context["applied_adjustments"] = adjustments
        connection.execute(
            """
            UPDATE scenarios
            SET scenario_context_json = ?
            WHERE id = ?
            """,
            (dumps_json(scenario_context), scenario_id),
        )

    def _apply_market_scenario(
        self, connection: sqlite3.Connection, scenario_id: int, market_scenario: str
    ) -> list[str]:
        if market_scenario == "平稳":
            return ["市场情景保持模板原始历史需求。"]
        rows = connection.execute(
            """
            SELECT id, period_index, actual_demand
            FROM demand_history
            WHERE scenario_id = ?
            ORDER BY period_index
            """,
            (scenario_id,),
        ).fetchall()
        for row in rows:
            period_index = int(row["period_index"])
            multiplier = 1.0
            if market_scenario == "旺季" and period_index >= 7:
                multiplier = 1.15
            elif market_scenario == "促销" and period_index >= 10:
                multiplier = 1.25
            elif market_scenario == "需求回落" and period_index >= 9:
                multiplier = 0.85
            connection.execute(
                """
                UPDATE demand_history
                SET actual_demand = ?
                WHERE id = ?
                """,
                (round(float(row["actual_demand"]) * multiplier), row["id"]),
            )
        return [f"市场情景“{market_scenario}”已调整历史需求序列。"]

    def _apply_supply_scenario(
        self, connection: sqlite3.Connection, scenario_id: int, supply_scenario: str
    ) -> list[str]:
        if supply_scenario == "正常":
            return ["供应情景保持模板原始提前期和库存数据。"]
        if supply_scenario == "关键物料延迟":
            key_rows = connection.execute(
                """
                SELECT id
                FROM items
                WHERE scenario_id = ? AND is_key_item = 1 AND source_type = '外购'
                """,
                (scenario_id,),
            ).fetchall()
            key_item_ids = [int(row["id"]) for row in key_rows]
            if not key_item_ids:
                return ["关键物料延迟情景未找到外购关键物料，未调整。"]
            connection.executemany(
                """
                UPDATE items
                SET lead_time_days = lead_time_days + 3
                WHERE id = ?
                """,
                [(item_id,) for item_id in key_item_ids],
            )
            connection.executemany(
                """
                UPDATE inventory_balances
                SET in_transit_qty = ROUND(in_transit_qty * 0.7, 0),
                    safety_stock = ROUND(safety_stock * 1.15, 0)
                WHERE scenario_id = ? AND item_id = ?
                """,
                [(scenario_id, item_id) for item_id in key_item_ids],
            )
            return ["关键外购物料提前期增加3天，在途量下降并提高安全库存。"]
        packaging_rows = connection.execute(
            """
            SELECT id
            FROM items
            WHERE scenario_id = ? AND item_type = '包装材料'
            """,
            (scenario_id,),
        ).fetchall()
        packaging_item_ids = [int(row["id"]) for row in packaging_rows]
        connection.executemany(
            """
            UPDATE items
            SET lead_time_days = lead_time_days + 2
            WHERE id = ?
            """,
            [(item_id,) for item_id in packaging_item_ids],
        )
        connection.executemany(
            """
            UPDATE inventory_balances
            SET in_transit_qty = ROUND(in_transit_qty * 0.5, 0),
                safety_stock = ROUND(safety_stock * 1.2, 0)
            WHERE scenario_id = ? AND item_id = ?
            """,
            [(scenario_id, item_id) for item_id in packaging_item_ids],
        )
        return ["包装材料提前期增加2天，在途量下降并提高安全库存。"]

    def _apply_capacity_scenario(
        self, connection: sqlite3.Connection, scenario_id: int, capacity_scenario: str
    ) -> list[str]:
        if capacity_scenario == "正常":
            return ["产能情景保持模板原始工作中心能力。"]
        if capacity_scenario == "检测中心设备检修":
            connection.execute(
                """
                UPDATE work_centers
                SET theoretical_hours = ROUND(theoretical_hours * 0.85, 2),
                    utilization_rate = MAX(0, utilization_rate - 0.05)
                WHERE scenario_id = ? AND center_code = 'WC02'
                """,
                (scenario_id,),
            )
            return ["检测中心理论工时下降15%，利用率下降5个百分点。"]
        connection.execute(
            """
            UPDATE work_centers
            SET efficiency_rate = MAX(0, efficiency_rate - 0.08)
            WHERE scenario_id = ? AND center_code = 'WC01'
            """,
            (scenario_id,),
        )
        return ["装配中心效率下降8个百分点。"]

    def _apply_management_goal(
        self, connection: sqlite3.Connection, scenario_id: int, management_goal: str
    ) -> list[str]:
        if management_goal == "低库存":
            connection.execute(
                """
                UPDATE inventory_balances
                SET safety_stock = ROUND(safety_stock * 0.9, 0)
                WHERE scenario_id = ?
                """,
                (scenario_id,),
            )
            return ["管理目标为低库存：基础安全库存下调10%，需关注缺货风险。"]
        if management_goal == "稳交付":
            connection.execute(
                """
                UPDATE inventory_balances
                SET safety_stock = ROUND(safety_stock * 1.15, 0)
                WHERE scenario_id = ?
                """,
                (scenario_id,),
            )
            return ["管理目标为稳交付：基础安全库存上调15%，需关注库存占用。"]
        if management_goal == "低成本":
            connection.execute(
                """
                UPDATE work_centers
                SET overtime_cost_per_hour = ROUND(overtime_cost_per_hour * 1.1, 2)
                WHERE scenario_id = ?
                """,
                (scenario_id,),
            )
            return ["管理目标为低成本：加班成本上调10%，引导学生谨慎使用加班。"]
        return ["管理目标为均衡方案：不额外调整基础数据。"]

    def _copy_scenario_base_data(
        self,
        connection: sqlite3.Connection,
        source_scenario_id: int,
        target_scenario_id: int,
    ) -> None:
        item_id_map: dict[int, int] = {}
        item_rows = connection.execute(
            """
            SELECT *
            FROM items
            WHERE scenario_id = ?
            ORDER BY id
            """,
            (source_scenario_id,),
        ).fetchall()
        for item in item_rows:
            cursor = connection.execute(
                """
                INSERT INTO items
                    (
                        scenario_id, item_code, item_name, item_type, source_type, unit,
                        unit_cost, lead_time_days, loss_rate, pack_size, is_key_item
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    target_scenario_id,
                    item["item_code"],
                    item["item_name"],
                    item["item_type"],
                    item["source_type"],
                    item["unit"],
                    item["unit_cost"],
                    item["lead_time_days"],
                    item["loss_rate"],
                    item["pack_size"],
                    item["is_key_item"],
                ),
            )
            item_id_map[int(item["id"])] = int(cursor.lastrowid)

        bom_rows = connection.execute(
            """
            SELECT *
            FROM bom_lines
            WHERE scenario_id = ?
            ORDER BY id
            """,
            (source_scenario_id,),
        ).fetchall()
        for bom in bom_rows:
            connection.execute(
                """
                INSERT INTO bom_lines
                    (
                        scenario_id, parent_item_id, child_item_id, quantity_per,
                        bom_level, sequence, version, is_active
                    )
                VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (
                    target_scenario_id,
                    item_id_map[int(bom["parent_item_id"])],
                    item_id_map[int(bom["child_item_id"])],
                    bom["quantity_per"],
                    bom["bom_level"],
                    bom["sequence"],
                    bom["is_active"],
                ),
            )

        work_center_id_map: dict[int, int] = {}
        wc_rows = connection.execute(
            """
            SELECT *
            FROM work_centers
            WHERE scenario_id = ?
            ORDER BY id
            """,
            (source_scenario_id,),
        ).fetchall()
        for wc in wc_rows:
            cursor = connection.execute(
                """
                INSERT INTO work_centers
                    (
                        scenario_id, center_code, center_name, resource_count,
                        hours_per_day, working_days, theoretical_hours,
                        utilization_rate, efficiency_rate, overtime_cost_per_hour, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    target_scenario_id,
                    wc["center_code"],
                    wc["center_name"],
                    wc["resource_count"],
                    wc["hours_per_day"],
                    wc["working_days"],
                    wc["theoretical_hours"],
                    wc["utilization_rate"],
                    wc["efficiency_rate"],
                    wc["overtime_cost_per_hour"],
                ),
            )
            work_center_id_map[int(wc["id"])] = int(cursor.lastrowid)

        routing_rows = connection.execute(
            """
            SELECT *
            FROM routing_operations
            WHERE scenario_id = ?
            ORDER BY id
            """,
            (source_scenario_id,),
        ).fetchall()
        for routing in routing_rows:
            connection.execute(
                """
                INSERT INTO routing_operations
                    (
                        scenario_id, product_item_id, operation_code, operation_name,
                        sequence, work_center_id, standard_minutes, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    target_scenario_id,
                    item_id_map[int(routing["product_item_id"])],
                    routing["operation_code"],
                    routing["operation_name"],
                    routing["sequence"],
                    work_center_id_map[int(routing["work_center_id"])],
                    routing["standard_minutes"],
                ),
            )

        demand_rows = connection.execute(
            """
            SELECT *
            FROM demand_history
            WHERE scenario_id = ?
            ORDER BY id
            """,
            (source_scenario_id,),
        ).fetchall()
        for demand in demand_rows:
            connection.execute(
                """
                INSERT INTO demand_history
                    (scenario_id, product_item_id, period, period_index, actual_demand, version)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                (
                    target_scenario_id,
                    item_id_map[int(demand["product_item_id"])],
                    demand["period"],
                    demand["period_index"],
                    demand["actual_demand"],
                ),
            )

        inventory_rows = connection.execute(
            """
            SELECT *
            FROM inventory_balances
            WHERE scenario_id = ?
            ORDER BY id
            """,
            (source_scenario_id,),
        ).fetchall()
        for inventory in inventory_rows:
            connection.execute(
                """
                INSERT INTO inventory_balances
                    (
                        scenario_id, item_id, on_hand_qty, in_transit_qty, safety_stock,
                        average_daily_demand, demand_std_dev, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    target_scenario_id,
                    item_id_map[int(inventory["item_id"])],
                    inventory["on_hand_qty"],
                    inventory["in_transit_qty"],
                    inventory["safety_stock"],
                    inventory["average_daily_demand"],
                    inventory["demand_std_dev"],
                ),
            )

    def _initialize_module_states(
        self, connection: sqlite3.Connection, scenario_id: int
    ) -> None:
        connection.executemany(
            """
            INSERT INTO module_states
                (
                    scenario_id, module_code, status, version,
                    upstream_snapshot_json, warning_message
                )
            VALUES (?, ?, ?, 1, ?, '')
            """,
            [
                (
                    scenario_id,
                    module_code,
                    "completed" if module_code == "overview" else "not_started",
                    dumps_json({}),
                )
                for module_code in MODULE_KEYS
            ],
        )
