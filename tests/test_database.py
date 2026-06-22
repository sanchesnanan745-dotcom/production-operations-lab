from pathlib import Path
from uuid import uuid4

import pytest

from src.config import MODULE_KEYS
from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database


def make_test_db_path() -> Path:
    return Path("data") / f"test_lab_{uuid4().hex}.db"


def create_scenario(repository: ScenarioRepository) -> int:
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name="测试方案",
        objective="验证基础数据复制",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def test_initialize_database_is_idempotent() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    initialize_database(db_path)

    with get_connection(str(db_path)) as connection:
        tables = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        scenario_columns = {
            row["name"]
            for row in connection.execute("PRAGMA table_info(scenarios)").fetchall()
        }

    assert {
        "case_templates",
        "scenarios",
        "module_states",
        "items",
        "bom_lines",
        "work_centers",
        "routing_operations",
        "demand_history",
        "inventory_balances",
        "forecast_runs",
        "forecast_details",
        "production_plans",
        "production_period_plans",
        "material_requirements",
        "purchase_plans",
        "capacity_results",
        "capacity_adjustments",
        "production_batches",
        "schedule_results",
        "execution_events",
        "execution_results",
        "execution_adjustments",
        "inventory_strategies",
        "decision_summaries",
        "report_sections",
    }.issubset(tables)
    assert {"template_id", "objective", "scenario_type", "deleted_at"}.issubset(
        scenario_columns
    )


def test_base_case_template_is_not_inserted_twice() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    initialize_database(db_path)

    with get_connection(str(db_path)) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM case_templates WHERE name = ?",
            ("USB桌面小风扇生产案例",),
        ).fetchone()[0]

    assert count == 1


def test_multiple_case_templates_are_seeded() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)

    templates = repository.list_case_templates()
    template_names = {template["name"] for template in templates}

    assert len(templates) >= 4
    assert "USB桌面小风扇生产案例" in template_names
    assert "学生护眼台灯生产案例" in template_names
    assert "蓝牙音箱装配案例" in template_names
    assert "保温杯包装生产案例" in template_names


def test_create_scenario_success_and_module_states() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)

    scenario_id = create_scenario(repository)
    scenario = repository.get_by_id(scenario_id)
    statuses = repository.get_module_statuses(scenario_id)

    assert scenario is not None
    assert scenario["name"] == "测试方案"
    assert len(statuses) == len(MODULE_KEYS)
    assert statuses["overview"] == "completed"
    assert statuses["forecast"] == "not_started"


def test_create_non_usb_template_success() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = next(
        int(template["id"])
        for template in repository.list_case_templates()
        if template["name"] == "蓝牙音箱装配案例"
    )

    scenario_id = repository.create_from_template(
        template_id=template_id,
        name="音箱案例",
        objective="验证多案例模板",
        scenario_type="基准方案",
        analysis_period=12,
    )

    with get_connection(str(db_path)) as connection:
        product_name = connection.execute(
            """
            SELECT item_name
            FROM items
            WHERE scenario_id = ? AND item_code = 'FG001'
            """,
            (scenario_id,),
        ).fetchone()["item_name"]
        key_item_name = connection.execute(
            """
            SELECT item_name
            FROM items
            WHERE scenario_id = ? AND item_code = 'RM002'
            """,
            (scenario_id,),
        ).fetchone()["item_name"]

    assert product_name == "便携式蓝牙音箱"
    assert key_item_name == "蓝牙主控板"


def test_scenario_context_adjustments_are_applied() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])

    scenario_id = repository.create_from_template(
        template_id=template_id,
        name="情景扰动方案",
        objective="验证情景扰动",
        scenario_type="稳健方案",
        analysis_period=12,
        market_scenario="旺季",
        supply_scenario="关键物料延迟",
        capacity_scenario="检测中心设备检修",
        management_goal="稳交付",
    )

    with get_connection(str(db_path)) as connection:
        demand_7 = connection.execute(
            """
            SELECT actual_demand
            FROM demand_history
            WHERE scenario_id = ? AND period_index = 7
            """,
            (scenario_id,),
        ).fetchone()["actual_demand"]
        key_item = connection.execute(
            """
            SELECT id, lead_time_days
            FROM items
            WHERE scenario_id = ? AND item_code = 'RM002'
            """,
            (scenario_id,),
        ).fetchone()
        key_inventory = connection.execute(
            """
            SELECT in_transit_qty, safety_stock
            FROM inventory_balances
            WHERE scenario_id = ? AND item_id = ?
            """,
            (scenario_id, key_item["id"]),
        ).fetchone()
        wc02 = connection.execute(
            """
            SELECT theoretical_hours, utilization_rate
            FROM work_centers
            WHERE scenario_id = ? AND center_code = 'WC02'
            """,
            (scenario_id,),
        ).fetchone()

    assert demand_7 == 874
    assert key_item["lead_time_days"] == 8
    assert key_inventory["in_transit_qty"] == 70
    assert key_inventory["safety_stock"] >= 66
    assert wc02["theoretical_hours"] == 27.2
    assert round(float(wc02["utilization_rate"]), 2) == 0.80


def test_scenario_item_count_is_correct() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    scenario_id = create_scenario(repository)

    with get_connection(str(db_path)) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM items WHERE scenario_id = ?",
            (scenario_id,),
        ).fetchone()[0]

    assert count == 10


def test_bom_mapping_is_correct() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    scenario_id = create_scenario(repository)

    with get_connection(str(db_path)) as connection:
        rows = connection.execute(
            """
            SELECT parent.item_code AS parent_code, child.item_code AS child_code, bl.quantity_per
            FROM bom_lines bl
            JOIN items parent ON parent.id = bl.parent_item_id
            JOIN items child ON child.id = bl.child_item_id
            WHERE bl.scenario_id = ?
            ORDER BY parent.item_code, child.item_code
            """,
            (scenario_id,),
        ).fetchall()
        pairs = {
            (row["parent_code"], row["child_code"]): row["quantity_per"]
            for row in rows
        }

    assert len(rows) == 9
    assert pairs[("FG001", "SA001")] == 1
    assert pairs[("SA002", "RM005")] == 1


def test_work_centers_and_routing_are_copied() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    scenario_id = create_scenario(repository)

    with get_connection(str(db_path)) as connection:
        wc_count = connection.execute(
            "SELECT COUNT(*) FROM work_centers WHERE scenario_id = ?",
            (scenario_id,),
        ).fetchone()[0]
        routing_rows = connection.execute(
            """
            SELECT ro.operation_code, wc.center_code, ro.standard_minutes
            FROM routing_operations ro
            JOIN work_centers wc ON wc.id = ro.work_center_id
            WHERE ro.scenario_id = ?
            ORDER BY ro.sequence
            """,
            (scenario_id,),
        ).fetchall()

    assert wc_count == 3
    assert len(routing_rows) == 4
    assert routing_rows[0]["center_code"] == "WC01"
    assert routing_rows[-1]["standard_minutes"] == 2


def test_soft_delete_hides_scenario() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    scenario_id = create_scenario(repository)

    repository.soft_delete(scenario_id)

    assert repository.get_by_id(scenario_id) is None
    assert repository.list_all() == []

    with get_connection(str(db_path)) as connection:
        deleted_at = connection.execute(
            "SELECT deleted_at FROM scenarios WHERE id = ?",
            (scenario_id,),
        ).fetchone()["deleted_at"]

    assert deleted_at is not None


def test_duplicate_scenario_copies_base_data_and_resets_modules() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    scenario_id = create_scenario(repository)

    duplicated_id = repository.duplicate_scenario(scenario_id, "复制方案")
    duplicated_statuses = repository.get_module_statuses(duplicated_id)

    with get_connection(str(db_path)) as connection:
        item_count = connection.execute(
            "SELECT COUNT(*) FROM items WHERE scenario_id = ?",
            (duplicated_id,),
        ).fetchone()[0]
        bom_count = connection.execute(
            "SELECT COUNT(*) FROM bom_lines WHERE scenario_id = ?",
            (duplicated_id,),
        ).fetchone()[0]

    assert item_count == 10
    assert bom_count == 9
    assert duplicated_statuses["overview"] == "completed"
    assert duplicated_statuses["forecast"] == "not_started"


def test_transaction_rolls_back_on_failure() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])

    with pytest.raises(RuntimeError):
        repository.create_from_template(
            template_id=template_id,
            name="应回滚方案",
            objective="模拟失败",
            scenario_type="基准方案",
            analysis_period=12,
            note="",
            simulate_failure=True,
        )

    with get_connection(str(db_path)) as connection:
        scenario_count = connection.execute(
            "SELECT COUNT(*) FROM scenarios WHERE name = ?",
            ("应回滚方案",),
        ).fetchone()[0]
        item_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM items i
            JOIN scenarios s ON s.id = i.scenario_id
            WHERE s.name = ?
            """,
            ("应回滚方案",),
        ).fetchone()[0]

    assert scenario_count == 0
    assert item_count == 0
