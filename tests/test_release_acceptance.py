from pathlib import Path
from uuid import uuid4

import pytest

from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.capacity_service import (
    CapacityService,
    apply_capacity_adjustment,
    calculate_normal_available_hours,
)
from src.services.decision_service import DecisionService
from src.services.forecast_service import (
    ForecastService,
    simple_exponential_smoothing,
    simple_moving_average,
    weighted_moving_average,
)
from src.services.inventory_service import (
    InventoryService,
    build_replenishment_options,
    calculate_eoq,
    calculate_safety_stock,
    packaging_candidates,
)
from src.services.material_service import MaterialService, calculate_material_requirement
from src.services.production_service import (
    ProductionService,
    build_preset_plans,
    calculate_production_plan,
)
from src.services.report_service import ReportService
from src.services.state_service import get_module_state


def make_test_db_path() -> Path:
    return Path("data") / f"test_release_{uuid4().hex}.db"


def create_scenario(db_path: Path, name: str = "发布验收方案") -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name=name,
        objective="发布前完整流程验收",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def complete_full_flow(db_path: Path, scenario_id: int) -> dict[str, object]:
    forecast_service = ForecastService(db_path)
    ma_run = forecast_service.run_method(scenario_id, "simple_moving_average", {"window": 3})
    forecast_service.run_method(scenario_id, "simple_exponential_smoothing", {"alpha": 0.3})
    forecast_service.select_official_forecast(
        scenario_id,
        int(ma_run["id"]),
        float(ma_run["forecast_value"]),
        "选择移动平均作为基准预测。",
        "移动平均对趋势变化响应较慢。",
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
        "毛需求由BOM和生产量决定，净需求扣减库存和在途并加入安全库存。",
        "直流电机是关键采购物料。",
    )

    capacity_service = CapacityService(db_path)
    capacity_results = capacity_service.calculate_capacity_results(scenario_id, int(selected_plan["id"]))
    bottleneck = max(capacity_results, key=lambda row: float(row["load_rate"]))
    capacity_service.submit_capacity_analysis(
        scenario_id,
        int(selected_plan["id"]),
        {
            "work_center_id": int(bottleneck["id"]),
            "adjustment_name": "不调整",
            "adjustment_type": "none",
            "parameter_values": {},
            **apply_capacity_adjustment(bottleneck, "none", {}),
        },
        "识别瓶颈并接受当前负荷。",
        "能力余量需要关注。",
    )

    inventory_service = InventoryService(db_path)
    context = inventory_service.get_key_material_context(scenario_id, "RM002")
    assert context is not None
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
    inventory_service.submit_inventory_strategy(
        scenario_id,
        context,
        strategy,
        7200,
        100,
        8,
        300,
        0.95,
        "EOQ与净需求不同，服务水平和提前期会影响安全库存与订货点。",
        "库存占用和供应提前期波动。",
    )

    decision_service = DecisionService(db_path)
    decision_service.submit_decision(
        scenario_id,
        "选择当前基准方案完成综合平衡。",
        "该方案可满足交付并控制风险。",
        ["产能余量较小", "库存占用增加"],
        "后续优化预测和关键物料采购。",
    )

    report_service = ReportService(db_path)
    sections = report_service.build_report_sections(scenario_id)
    report_service.complete_report(
        scenario_id,
        [{**section, "student_content": "发布验收补充说明。"} for section in sections],
    )
    return {"forecast_run": ma_run, "plan": selected_plan}


def test_full_smoke_flow_copy_compare_and_export() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_full_flow(db_path, scenario_id)
    repository = ScenarioRepository(db_path)
    copied_id = repository.duplicate_scenario(scenario_id, "复制方案")
    rows = DecisionService(db_path).build_scenario_comparison([scenario_id, copied_id])
    excel_bytes = ReportService(db_path).build_excel(scenario_id)

    assert get_module_state(scenario_id, "report", db_path=db_path)["status"] == "completed"
    assert len(rows) == 2
    assert len(excel_bytes) > 1000


def test_invalidation_chain_blocks_old_decision() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_full_flow(db_path, scenario_id)
    forecast_service = ForecastService(db_path)
    new_run = forecast_service.run_method(scenario_id, "linear_trend", {})
    forecast_service.select_official_forecast(
        scenario_id,
        int(new_run["id"]),
        float(new_run["forecast_value"]) + 10,
        "改用趋势预测。",
        "趋势预测对异常值敏感。",
    )

    assert get_module_state(scenario_id, "production", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "material", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "capacity", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "inventory", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "decision", db_path=db_path)["status"] == "stale"
    assert DecisionService(db_path).build_decision_summary(scenario_id)["has_severe_conflict"] is True


def test_exception_inputs_are_friendly_errors() -> None:
    with pytest.raises(ValueError, match="历史需求不能为空"):
        simple_moving_average([], 2)
    with pytest.raises(ValueError, match="至少需要2期"):
        from src.services.forecast_service import linear_trend_forecast

        linear_trend_forecast([100])
    with pytest.raises(ValueError, match="窗口"):
        simple_moving_average([1, 2, 3], 5)
    with pytest.raises(ValueError, match="权重之和"):
        weighted_moving_average([1, 2, 3], [0.7, 0.2])
    with pytest.raises(ValueError, match="0<alpha<1"):
        simple_exponential_smoothing([1, 2, 3], 0)
    with pytest.raises(ValueError, match="不能为负数"):
        calculate_production_plan(100, 0, 0, 100, 0, -1, 0)
    with pytest.raises(ValueError, match="加班生产量"):
        calculate_production_plan(100, 0, 0, 100, 10, 100, 11)
    with pytest.raises(ValueError, match="小于1"):
        calculate_material_requirement(100, 1, 1, 0, 0, 0)
    assert calculate_normal_available_hours(100, 0, 1) == 0
    with pytest.raises(ValueError, match="效率不能超过100%"):
        calculate_normal_available_hours(100, 1, 1.01)
    with pytest.raises(ValueError, match="持有成本"):
        calculate_eoq(100, 10, 0)
    with pytest.raises(ValueError, match="服务水平"):
        calculate_safety_stock(1.2, 4, 5)
    with pytest.raises(ValueError, match="包装数量"):
        packaging_candidates(100, 0)


def test_missing_database_and_missing_relation_are_handled() -> None:
    db_path = make_test_db_path()
    initialize_database(db_path)
    assert db_path.exists()
    scenario_id = create_scenario(db_path, "缺失关联测试")
    with get_connection(str(db_path)) as connection:
        connection.execute("DELETE FROM production_plans WHERE scenario_id = ?", (scenario_id,))

    with pytest.raises(ValueError, match="尚未找到正式生产计划"):
        MaterialService(db_path).calculate_requirements_for_plan(scenario_id)
