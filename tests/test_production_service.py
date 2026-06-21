from pathlib import Path
from uuid import uuid4

import pytest

from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.forecast_service import ForecastService
from src.services.production_service import (
    ProductionService,
    build_preset_plans,
    calculate_production_plan,
    recommended_production,
)
from src.services.state_service import complete_module, get_module_state


def make_test_db_path() -> Path:
    return Path("data") / f"test_production_{uuid4().hex}.db"


def create_scenario(db_path: Path) -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name="生产计划测试方案",
        objective="验证生产计划模块",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def create_selected_forecast(db_path: Path, scenario_id: int) -> dict[str, object]:
    forecast_service = ForecastService(db_path)
    run = forecast_service.run_method(
        scenario_id,
        "simple_moving_average",
        {"window": 3},
    )
    forecast_service.select_official_forecast(
        scenario_id,
        int(run["id"]),
        float(run["forecast_value"]),
        "选择移动平均。",
        "对趋势响应较慢。",
    )
    selected = forecast_service.get_selected_run(scenario_id)
    assert selected is not None
    return selected


def test_recommended_production() -> None:
    assert recommended_production(490, 50, 80) == 460


def test_inventory_greater_than_demand() -> None:
    plan = calculate_production_plan(
        forecast_demand=100,
        beginning_inventory=150,
        target_ending_inventory=20,
        regular_capacity=500,
        max_overtime_capacity=80,
        regular_qty=0,
        overtime_qty=0,
    )

    assert plan["available_qty"] == 150
    assert plan["ending_inventory"] == 50
    assert plan["shortage_qty"] == 0
    assert plan["recommended_qty"] == 0


def test_shortage_occurs() -> None:
    plan = calculate_production_plan(
        forecast_demand=700,
        beginning_inventory=80,
        target_ending_inventory=50,
        regular_capacity=500,
        max_overtime_capacity=80,
        regular_qty=500,
        overtime_qty=80,
    )

    assert plan["available_qty"] == 660
    assert plan["ending_inventory"] == 0
    assert plan["shortage_qty"] == 40


def test_regular_and_overtime_capacity_limits() -> None:
    with pytest.raises(ValueError, match="正常生产量"):
        calculate_production_plan(490, 80, 50, 500, 80, 501, 0)
    with pytest.raises(ValueError, match="加班生产量"):
        calculate_production_plan(490, 80, 50, 500, 80, 500, 81)
    with pytest.raises(ValueError, match="不能为负数"):
        calculate_production_plan(490, 80, 50, 500, 80, -1, 0)


def test_cost_calculation() -> None:
    plan = calculate_production_plan(
        forecast_demand=490,
        beginning_inventory=80,
        target_ending_inventory=50,
        regular_capacity=500,
        max_overtime_capacity=80,
        regular_qty=460,
        overtime_qty=0,
        regular_unit_cost=30,
        overtime_unit_cost=42,
        inventory_unit_cost=3,
        shortage_unit_cost=30,
    )

    assert plan["regular_cost"] == 13800
    assert plan["overtime_cost"] == 0
    assert plan["inventory_cost"] == 150
    assert plan["shortage_cost"] == 0
    assert plan["total_cost"] == 13950


def test_target_inventory_gap() -> None:
    plan = calculate_production_plan(490, 80, 50, 500, 80, 430, 0)

    assert plan["ending_inventory"] == 20
    assert plan["target_inventory_gap"] == -30


def test_target_inventory_gap_ignores_float_noise() -> None:
    plan = calculate_production_plan(
        forecast_demand=483.3333333333333,
        beginning_inventory=80,
        target_ending_inventory=50,
        regular_capacity=500,
        max_overtime_capacity=80,
        regular_qty=453.33333333333326,
        overtime_qty=0,
    )

    assert plan["ending_inventory"] == 50
    assert plan["target_inventory_gap"] == 0
    assert "低于目标" not in build_preset_plans(483.3333333333333)[0]["risk_note"]


def test_three_preset_plans() -> None:
    plans = build_preset_plans(620, 80, 50, 500, 80)
    by_type = {plan["plan_type"]: plan for plan in plans}

    assert len(plans) == 3
    assert by_type["target_inventory"]["regular_qty"] == 500
    assert by_type["target_inventory"]["overtime_qty"] == 80
    assert by_type["regular_only"]["regular_qty"] == 500
    assert by_type["regular_only"]["overtime_qty"] == 0
    assert by_type["early_stock"]["total_plan_qty"] == 580


def test_preset_plans_differ_when_target_requires_overtime() -> None:
    plans = build_preset_plans(531.3518220801, 80, 50, 500, 80)
    by_type = {plan["plan_type"]: plan for plan in plans}

    assert by_type["target_inventory"]["overtime_qty"] > 0
    assert by_type["regular_only"]["overtime_qty"] == 0
    assert by_type["target_inventory"]["ending_inventory"] == 50
    assert by_type["regular_only"]["ending_inventory"] < 50
    assert "当推荐生产量未超过正常能力时" in by_type["regular_only"]["plan_logic"]


def test_submit_official_plan_and_downstream_invalidation() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    selected_forecast = create_selected_forecast(db_path, scenario_id)
    production_service = ProductionService(db_path)

    plans = build_preset_plans(
        float(selected_forecast["adopted_forecast_value"]),
        80,
        50,
        500,
        80,
    )
    plan = plans[0]
    changed = production_service.submit_official_plan(
        scenario_id=scenario_id,
        forecast_run_id=int(selected_forecast["id"]),
        adopted_forecast_value=float(selected_forecast["adopted_forecast_value"]),
        plan_name=str(plan["plan_name"]),
        plan_type=str(plan["plan_type"]),
        plan=plan,
        decision_reason="满足目标库存。",
        risk_note=str(plan["risk_note"]),
    )
    production_state = get_module_state(scenario_id, "production", db_path=db_path)
    selected_plan = production_service.get_selected_plan(scenario_id)

    assert changed is True
    assert production_state["status"] in {"completed", "risk"}
    assert selected_plan is not None
    assert selected_plan["total_plan_qty"] == pytest.approx(plan["total_plan_qty"])

    complete_module(scenario_id, "material", {"material": 1}, db_path=db_path)
    complete_module(scenario_id, "capacity", {"capacity": 1}, db_path=db_path)
    complete_module(scenario_id, "inventory", {"inventory": 1}, db_path=db_path)

    changed_again = production_service.submit_official_plan(
        scenario_id=scenario_id,
        forecast_run_id=int(selected_forecast["id"]),
        adopted_forecast_value=float(selected_forecast["adopted_forecast_value"]),
        plan_name="只使用正常能力",
        plan_type="regular_only",
        plan=plans[1],
        decision_reason="控制加班成本。",
        risk_note=str(plans[1]["risk_note"]),
    )

    assert changed_again is True
    assert get_module_state(scenario_id, "material", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "capacity", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "inventory", db_path=db_path)["status"] == "stale"
