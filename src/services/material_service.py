from collections import defaultdict
from math import ceil
from pathlib import Path
from typing import Any

from src.db import get_connection
from src.services.production_service import ProductionService
from src.services.state_service import complete_module, get_module_state


NET_REQUIREMENT_ITEM_TYPES = {"采购件", "包装材料"}


def build_bom_tree(
    items: list[dict[str, Any]], bom_lines: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    item_by_id = {int(item["id"]): item for item in items}
    _validate_bom_lines(bom_lines, set(item_by_id))

    child_ids = {int(line["child_item_id"]) for line in bom_lines}
    roots = [item_id for item_id in item_by_id if item_id not in child_ids]
    children_by_parent = _children_by_parent(bom_lines)

    def build_node(item_id: int, path: tuple[int, ...]) -> dict[str, Any]:
        if item_id in path:
            raise ValueError("BOM存在循环引用")
        item = item_by_id[item_id]
        node = {
            **item,
            "children": [],
        }
        for line in children_by_parent.get(item_id, []):
            child_node = build_node(int(line["child_item_id"]), (*path, item_id))
            child_node["quantity_per"] = float(line["quantity_per"])
            child_node["direct_usage"] = float(line["quantity_per"])
            node["children"].append(child_node)
        return node

    return [build_node(root_id, tuple()) for root_id in roots]


def explode_bom(
    root_product_id: int, bom_lines: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    _validate_bom_lines(bom_lines)
    children_by_parent = _children_by_parent(bom_lines)
    results_by_item: dict[int, dict[str, Any]] = {}

    def visit(
        parent_id: int,
        multiplier: float,
        path: tuple[int, ...],
        path_labels: tuple[str, ...],
    ) -> None:
        if parent_id in path:
            raise ValueError("BOM存在循环引用")
        for line in children_by_parent.get(parent_id, []):
            child_id = int(line["child_item_id"])
            quantity_per = float(line["quantity_per"])
            usage = multiplier * quantity_per
            next_path = (*path, parent_id)
            child_path_labels = (*path_labels, str(child_id))
            item_result = results_by_item.setdefault(
                child_id,
                {
                    "item_id": child_id,
                    "final_usage_per_product": 0.0,
                    "paths": [],
                },
            )
            item_result["final_usage_per_product"] += usage
            item_result["paths"].append(
                {
                    "path_item_ids": [*path, parent_id, child_id],
                    "path": " > ".join(child_path_labels),
                    "usage": usage,
                    "direct_quantity_per": quantity_per,
                }
            )
            visit(child_id, usage, next_path, child_path_labels)

    visit(int(root_product_id), 1.0, tuple(), (str(root_product_id),))
    return sorted(results_by_item.values(), key=lambda row: int(row["item_id"]))


def calculate_material_requirement(
    plan_qty: float,
    final_usage_per_product: float,
    loss_rate: float,
    on_hand_qty: float,
    in_transit_qty: float,
    safety_stock: float,
) -> dict[str, float]:
    _validate_non_negative(
        plan_qty=plan_qty,
        final_usage_per_product=final_usage_per_product,
        loss_rate=loss_rate,
        on_hand_qty=on_hand_qty,
        in_transit_qty=in_transit_qty,
        safety_stock=safety_stock,
    )
    if loss_rate >= 1:
        raise ValueError("损耗率必须小于1")

    basic_gross_requirement = plan_qty * final_usage_per_product
    adjusted_gross_requirement = ceil(
        basic_gross_requirement / (1 - loss_rate)
    )
    net_requirement = max(
        0.0,
        adjusted_gross_requirement + safety_stock - on_hand_qty - in_transit_qty,
    )
    expected_surplus = max(
        0.0,
        on_hand_qty + in_transit_qty - adjusted_gross_requirement - safety_stock,
    )
    return {
        "basic_gross_requirement": basic_gross_requirement,
        "adjusted_gross_requirement": float(adjusted_gross_requirement),
        "net_requirement": net_requirement,
        "expected_surplus": expected_surplus,
    }


def classify_material_status(
    requirement: dict[str, float],
    item: dict[str, Any],
) -> str:
    if requirement["net_requirement"] <= 0:
        return "无需补充"
    if float(item.get("loss_rate", 0)) >= 0.02:
        return "高损耗物料"
    if requirement["adjusted_gross_requirement"] >= 500:
        return "高需求物料"
    if requirement["in_transit_qty"] <= 0:
        return "无在途保障"
    if requirement["expected_surplus"] <= 0:
        return "库存紧张"
    return "正常补充"


class MaterialService:
    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = str(db_path) if db_path else None
        self.production_service = ProductionService(db_path)

    def get_selected_production_plan(self, scenario_id: int) -> dict[str, Any] | None:
        return self.production_service.get_selected_plan(scenario_id)

    def get_bom_data(self, scenario_id: int) -> dict[str, Any]:
        with get_connection(self.db_path) as connection:
            item_rows = connection.execute(
                """
                SELECT *
                FROM items
                WHERE scenario_id = ?
                ORDER BY item_code
                """,
                (scenario_id,),
            ).fetchall()
            bom_rows = connection.execute(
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
                ORDER BY bl.bom_level, parent.item_code, bl.sequence
                """,
                (scenario_id,),
            ).fetchall()
        items = [dict(row) for row in item_rows]
        bom_lines = [dict(row) for row in bom_rows]
        return {
            "items": items,
            "bom_lines": bom_lines,
            "tree": build_bom_tree(items, bom_lines),
        }

    def calculate_requirements_for_plan(
        self, scenario_id: int, production_plan_id: int | None = None
    ) -> list[dict[str, Any]]:
        plan = self.get_selected_production_plan(scenario_id)
        if plan is None:
            raise ValueError("尚未找到正式生产计划")
        if production_plan_id is not None and int(plan["id"]) != int(production_plan_id):
            raise ValueError("生产计划不是当前正式选择")

        data = self.get_bom_data(scenario_id)
        item_by_id = {int(item["id"]): item for item in data["items"]}
        root_product = next(
            item for item in data["items"] if item["item_code"] == "FG001"
        )
        exploded = explode_bom(int(root_product["id"]), data["bom_lines"])
        inventory_by_item = self._get_inventory_by_item(scenario_id)
        plan_qty = float(plan["total_plan_qty"])

        requirements: list[dict[str, Any]] = []
        for row in exploded:
            item = item_by_id[int(row["item_id"])]
            inventory = inventory_by_item.get(
                int(row["item_id"]),
                {
                    "on_hand_qty": 0.0,
                    "in_transit_qty": 0.0,
                    "safety_stock": 0.0,
                },
            )
            is_net_item = item["item_type"] in NET_REQUIREMENT_ITEM_TYPES
            requirement = calculate_material_requirement(
                plan_qty,
                float(row["final_usage_per_product"]),
                float(item["loss_rate"]),
                float(inventory["on_hand_qty"]) if is_net_item else 0.0,
                float(inventory["in_transit_qty"]) if is_net_item else 0.0,
                float(inventory["safety_stock"]) if is_net_item else 0.0,
            )
            if not is_net_item:
                requirement["net_requirement"] = 0.0
                requirement["expected_surplus"] = 0.0
            enriched = {
                **row,
                **item,
                "production_plan_id": int(plan["id"]),
                "plan_qty": plan_qty,
                "on_hand_qty": float(inventory["on_hand_qty"]) if is_net_item else 0.0,
                "in_transit_qty": float(inventory["in_transit_qty"]) if is_net_item else 0.0,
                "safety_stock": float(inventory["safety_stock"]) if is_net_item else 0.0,
                **requirement,
            }
            enriched["material_status"] = classify_material_status(enriched, item)
            requirements.append(enriched)
        return requirements

    def submit_material_requirements(
        self,
        scenario_id: int,
        production_plan_id: int,
        key_item_code: str,
        gross_net_difference: str,
        key_item_reason: str,
    ) -> bool:
        requirements = self.calculate_requirements_for_plan(
            scenario_id, production_plan_id
        )
        current_state = get_module_state(scenario_id, "material", self.db_path)
        with get_connection(self.db_path) as connection:
            connection.execute(
                """
                DELETE FROM material_requirements
                WHERE scenario_id = ? AND production_plan_id = ?
                """,
                (scenario_id, production_plan_id),
            )
            connection.executemany(
                """
                INSERT INTO material_requirements
                    (
                        scenario_id, production_plan_id, item_id,
                        final_usage_per_product, basic_gross_requirement,
                        loss_rate, adjusted_gross_requirement, on_hand_qty,
                        in_transit_qty, safety_stock, net_requirement,
                        expected_surplus, material_status, version
                    )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scenario_id,
                        production_plan_id,
                        row["item_id"],
                        row["final_usage_per_product"],
                        row["basic_gross_requirement"],
                        row["loss_rate"],
                        row["adjusted_gross_requirement"],
                        row["on_hand_qty"],
                        row["in_transit_qty"],
                        row["safety_stock"],
                        row["net_requirement"],
                        row["expected_surplus"],
                        row["material_status"],
                        current_state["version"],
                    )
                    for row in requirements
                ],
            )

        snapshot = {
            "production_plan_id": production_plan_id,
            "key_item_code": key_item_code,
            "requirement_count": len(requirements),
            "total_net_requirement": round(
                sum(float(row["net_requirement"]) for row in requirements), 6
            ),
            "gross_net_difference": gross_net_difference.strip(),
            "key_item_reason": key_item_reason.strip(),
        }
        risk_message = self._build_module_risk_message(requirements)
        return complete_module(
            scenario_id,
            "material",
            snapshot,
            risk_message=risk_message,
            db_path=self.db_path,
        )

    def get_saved_requirements(self, scenario_id: int) -> list[dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT mr.*, i.item_code, i.item_name, i.item_type, i.source_type, i.unit
                FROM material_requirements mr
                JOIN items i ON i.id = mr.item_id
                WHERE mr.scenario_id = ?
                ORDER BY i.item_code
                """,
                (scenario_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def _get_inventory_by_item(self, scenario_id: int) -> dict[int, dict[str, Any]]:
        with get_connection(self.db_path) as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM inventory_balances
                WHERE scenario_id = ?
                """,
                (scenario_id,),
            ).fetchall()
        return {int(row["item_id"]): dict(row) for row in rows}

    def _build_module_risk_message(self, requirements: list[dict[str, Any]]) -> str | None:
        risky = [
            row
            for row in requirements
            if row["material_status"] in {"库存紧张", "高需求物料", "无在途保障"}
        ]
        if not risky:
            return None
        examples = "；".join(
            f"{row['item_code']}{row['item_name']}({row['material_status']}，净需求{float(row['net_requirement']):.0f})"
            for row in risky[:3]
        )
        suffix = "等" if len(risky) > 3 else ""
        return (
            f"{len(risky)}项物料存在补充或保障风险：{examples}{suffix}。"
            "这表示物料需求已完成但需要在库存策略中安排补货，或回到生产计划调整产量。"
        )


def _children_by_parent(bom_lines: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    children: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for line in bom_lines:
        children[int(line["parent_item_id"])].append(line)
    return children


def _validate_bom_lines(
    bom_lines: list[dict[str, Any]], item_ids: set[int] | None = None
) -> None:
    seen_pairs: set[tuple[int, int]] = set()
    for line in bom_lines:
        parent_id = int(line["parent_item_id"])
        child_id = int(line["child_item_id"])
        quantity_per = float(line["quantity_per"])
        if quantity_per <= 0:
            raise ValueError("BOM用量必须大于0")
        if item_ids is not None and (parent_id not in item_ids or child_id not in item_ids):
            raise ValueError("BOM引用了不存在的物料")
        pair = (parent_id, child_id)
        if pair in seen_pairs:
            raise ValueError("BOM存在重复父子关系")
        seen_pairs.add(pair)

    children_by_parent = _children_by_parent(bom_lines)

    def detect_cycle(item_id: int, path: tuple[int, ...]) -> None:
        if item_id in path:
            raise ValueError("BOM存在循环引用")
        for child in children_by_parent.get(item_id, []):
            detect_cycle(int(child["child_item_id"]), (*path, item_id))

    for parent_id in children_by_parent:
        detect_cycle(parent_id, tuple())


def _validate_non_negative(**values: float) -> None:
    if any(value < 0 for value in values.values()):
        raise ValueError("数量和损耗率不能为负数")
