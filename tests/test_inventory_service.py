from pathlib import Path
from uuid import uuid4

import pytest

from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.forecast_service import ForecastService
from src.services.inventory_service import (
    InventoryService,
    build_replenishment_options,
    calculate_eoq,
    calculate_eoq_metrics,
    calculate_reorder_point,
    calculate_safety_stock,
    has_shortage_conflict,
    packaging_candidates,
    round_up_to_pack,
)
from src.services.material_service import MaterialService
from src.services.production_service import ProductionService, build_preset_plans
from src.services.state_service import complete_module, get_module_state


def make_test_db_path() -> Path:
    return Path("data") / f"test_inventory_{uuid4().hex}.db"


def create_scenario(db_path: Path) -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name="库存策略测试方案",
        objective="验证库存策略模块",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def create_material_requirements(db_path: Path, scenario_id: int) -> dict[str, object]:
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

    material_service = MaterialService(db_path)
    material_service.submit_material_requirements(
        scenario_id,
        int(selected_plan["id"]),
        "RM002",
        "毛需求体现BOM用量，净需求扣减库存和在途并加入安全库存。",
        "直流电机采购提前期较长且是关键物料。",
    )
    context = InventoryService(db_path).get_key_material_context(scenario_id, "RM002")
    assert context is not None
    return context


def test_standard_eoq() -> None:
    assert calculate_eoq(7200, 100, 8) == pytest.approx(424.264, rel=1e-3)


def test_eoq_zero_demand() -> None:
    assert calculate_eoq(0, 100, 8) == 0


def test_eoq_holding_cost_zero_raises() -> None:
    with pytest.raises(ValueError, match="持有成本"):
        calculate_eoq(7200, 100, 0)


def test_packaging_candidates() -> None:
    assert packaging_candidates(424, 20) == (420, 440)


def test_annual_order_count_and_cycle() -> None:
    metrics = calculate_eoq_metrics(7200, 400, 100, 8, 300)

    assert metrics["annual_order_count"] == 18
    assert metrics["average_order_cycle_days"] == pytest.approx(16.6667, rel=1e-4)
    assert metrics["annual_ordering_cost"] == 1800
    assert metrics["annual_cycle_holding_cost"] == 1600


def test_safety_stock() -> None:
    result = calculate_safety_stock(0.95, 4, 5)

    assert result["z_value"] == pytest.approx(1.64485, rel=1e-4)
    assert result["calculated_safety_stock"] == 15


def test_service_level_change_increases_safety_stock() -> None:
    low = calculate_safety_stock(0.90, 4, 5)
    high = calculate_safety_stock(0.99, 4, 5)

    assert high["calculated_safety_stock"] > low["calculated_safety_stock"]


def test_reorder_point() -> None:
    assert calculate_reorder_point(24, 5, 15) == 135


def test_net_requirement_packaging_adjustment() -> None:
    assert round_up_to_pack(423, 20) == 440
    options = build_replenishment_options(423, 424, 20)
    net_option = next(row for row in options if row["strategy_type"] == "net_requirement")

    assert net_option["selected_order_qty"] == 440
    assert net_option["covers_net_requirement"] is True


def test_low_order_quantity_conflict() -> None:
    assert has_shortage_conflict(420, 423) is True
    assert has_shortage_conflict(440, 423) is False


def test_submit_inventory_strategy_and_downstream_invalidation() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    context = create_material_requirements(db_path, scenario_id)
    service = InventoryService(db_path)
    theoretical_eoq = calculate_eoq(7200, 100, 8)
    strategy = next(
        row
        for row in build_replenishment_options(
            float(context["net_requirement"]),
            theoretical_eoq,
            int(context["pack_size"]),
        )
        if row["strategy_type"] == "eoq_up"
    )

    complete_module(scenario_id, "decision", {"decision": 1}, db_path=db_path)
    complete_module(scenario_id, "report", {"report": 1}, db_path=db_path)

    changed = service.submit_inventory_strategy(
        scenario_id=scenario_id,
        context=context,
        strategy=strategy,
        annual_demand=7200,
        ordering_cost=100,
        annual_holding_cost=8,
        working_days_per_year=300,
        service_level=0.95,
        student_reason="EOQ、服务水平和提前期均已分析，选择EOQ向上包装方案。",
        risk_note="关注库存占用和供应提前期。",
    )

    state = get_module_state(scenario_id, "inventory", db_path=db_path)
    saved = service.get_saved_strategies(scenario_id)

    assert changed is True
    assert state["status"] == "completed"
    assert len(saved) == 1
    assert saved[0]["selected_order_qty"] == strategy["selected_order_qty"]
    assert get_module_state(scenario_id, "decision", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "report", db_path=db_path)["status"] == "stale"
