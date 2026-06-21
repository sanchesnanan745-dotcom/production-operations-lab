from pathlib import Path
from uuid import uuid4

import pytest

from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.forecast_service import ForecastService
from src.services.material_service import (
    MaterialService,
    calculate_material_requirement,
    explode_bom,
)
from src.services.production_service import ProductionService, build_preset_plans
from src.services.state_service import complete_module, get_module_state


def make_test_db_path() -> Path:
    return Path("data") / f"test_material_{uuid4().hex}.db"


def create_scenario(db_path: Path) -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name="物料需求测试方案",
        objective="验证物料需求模块",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def create_selected_plan(db_path: Path, scenario_id: int) -> dict[str, object]:
    forecast_service = ForecastService(db_path)
    run = forecast_service.run_method(scenario_id, "simple_moving_average", {"window": 3})
    forecast_service.select_official_forecast(
        scenario_id,
        int(run["id"]),
        float(run["forecast_value"]),
        "选择移动平均。",
        "存在滞后。",
    )
    selected_forecast = forecast_service.get_selected_run(scenario_id)
    assert selected_forecast is not None
    production_service = ProductionService(db_path)
    plan = build_preset_plans(float(selected_forecast["adopted_forecast_value"]))[0]
    production_service.submit_official_plan(
        scenario_id,
        int(selected_forecast["id"]),
        float(selected_forecast["adopted_forecast_value"]),
        str(plan["plan_name"]),
        str(plan["plan_type"]),
        plan,
        "满足目标库存。",
        str(plan["risk_note"]),
    )
    selected_plan = production_service.get_selected_plan(scenario_id)
    assert selected_plan is not None
    return selected_plan


def test_two_level_bom_explosion() -> None:
    bom_lines = [
        {"parent_item_id": 1, "child_item_id": 2, "quantity_per": 2},
        {"parent_item_id": 2, "child_item_id": 3, "quantity_per": 3},
    ]

    exploded = {row["item_id"]: row for row in explode_bom(1, bom_lines)}

    assert exploded[2]["final_usage_per_product"] == 2
    assert exploded[3]["final_usage_per_product"] == 6


def test_multi_path_usage_accumulates() -> None:
    bom_lines = [
        {"parent_item_id": 1, "child_item_id": 2, "quantity_per": 1},
        {"parent_item_id": 1, "child_item_id": 3, "quantity_per": 2},
        {"parent_item_id": 2, "child_item_id": 4, "quantity_per": 3},
        {"parent_item_id": 3, "child_item_id": 4, "quantity_per": 5},
    ]

    exploded = {row["item_id"]: row for row in explode_bom(1, bom_lines)}

    assert exploded[4]["final_usage_per_product"] == 13
    assert len(exploded[4]["paths"]) == 2


def test_bom_cycle_detection() -> None:
    bom_lines = [
        {"parent_item_id": 1, "child_item_id": 2, "quantity_per": 1},
        {"parent_item_id": 2, "child_item_id": 1, "quantity_per": 1},
    ]

    with pytest.raises(ValueError, match="循环"):
        explode_bom(1, bom_lines)


def test_loss_rate_zero() -> None:
    result = calculate_material_requirement(100, 2, 0, 0, 0, 0)

    assert result["basic_gross_requirement"] == 200
    assert result["adjusted_gross_requirement"] == 200


def test_loss_rate_two_percent_rounds_up() -> None:
    result = calculate_material_requirement(100, 1, 0.02, 0, 0, 0)

    assert result["basic_gross_requirement"] == 100
    assert result["adjusted_gross_requirement"] == 103


def test_net_requirement_positive() -> None:
    result = calculate_material_requirement(100, 1, 0, 10, 20, 5)

    assert result["net_requirement"] == 75


def test_net_requirement_zero() -> None:
    result = calculate_material_requirement(100, 1, 0, 120, 10, 5)

    assert result["net_requirement"] == 0


def test_expected_surplus() -> None:
    result = calculate_material_requirement(100, 1, 0, 150, 20, 30)

    assert result["expected_surplus"] == 40


def test_rounding_up() -> None:
    result = calculate_material_requirement(7, 3, 0.1, 0, 0, 0)

    assert result["basic_gross_requirement"] == 21
    assert result["adjusted_gross_requirement"] == 24


def test_submit_material_requirements_and_invalidate_downstream() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    selected_plan = create_selected_plan(db_path, scenario_id)
    service = MaterialService(db_path)

    complete_module(scenario_id, "inventory", {"inventory": 1}, db_path=db_path)
    complete_module(scenario_id, "decision", {"decision": 1}, db_path=db_path)
    complete_module(scenario_id, "report", {"report": 1}, db_path=db_path)

    changed = service.submit_material_requirements(
        scenario_id,
        int(selected_plan["id"]),
        "RM002",
        "毛需求体现BOM用量，净需求进一步扣减库存和在途并加入安全库存。",
        "直流电机采购提前期较长且是关键物料。",
    )

    state = get_module_state(scenario_id, "material", db_path=db_path)
    saved = service.get_saved_requirements(scenario_id)

    assert changed is True
    assert state["status"] in {"completed", "risk"}
    assert len(saved) == 9
    assert get_module_state(scenario_id, "inventory", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "decision", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "report", db_path=db_path)["status"] == "stale"

    with get_connection(str(db_path)) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM material_requirements WHERE scenario_id = ?",
            (scenario_id,),
        ).fetchone()[0]
    assert count == 9
