from io import BytesIO
from pathlib import Path
from uuid import uuid4

from openpyxl import load_workbook
import pytest

from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.capacity_service import CapacityService, apply_capacity_adjustment
from src.services.decision_service import DecisionService, ReportService
from src.services.forecast_service import ForecastService
from src.services.inventory_service import InventoryService, build_replenishment_options, calculate_eoq
from src.services.material_service import MaterialService
from src.services.production_service import ProductionService, build_preset_plans
from src.services.state_service import get_module_state, mark_module_stale


def make_test_db_path() -> Path:
    return Path("data") / f"test_decision_{uuid4().hex}.db"


def create_scenario(db_path: Path, name: str = "综合决策测试方案") -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name=name,
        objective="验证综合决策与报告模块",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def complete_to_inventory(db_path: Path, scenario_id: int) -> None:
    forecast_service = ForecastService(db_path)
    run = forecast_service.run_method(scenario_id, "simple_moving_average", {"window": 3})
    forecast_service.select_official_forecast(
        scenario_id,
        int(run["id"]),
        float(run["forecast_value"]),
        "选择移动平均作为稳健预测。",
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
        "满足目标库存并控制缺货。",
        "产能余量需持续观察。",
    )
    selected_plan = production_service.get_selected_plan(scenario_id)
    assert selected_plan is not None

    material_service = MaterialService(db_path)
    material_service.submit_material_requirements(
        scenario_id,
        int(selected_plan["id"]),
        "RM002",
        "毛需求由BOM和生产量决定，净需求进一步扣减库存和在途并加入安全库存。",
        "直流电机是关键采购物料，提前期较长。",
    )

    capacity_service = CapacityService(db_path)
    capacity_results = capacity_service.calculate_capacity_results(
        scenario_id, int(selected_plan["id"])
    )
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
        "检测中心负荷最高，是当前瓶颈。",
        "需关注检测能力余量。",
    )

    inventory_service = InventoryService(db_path)
    context = inventory_service.get_key_material_context(scenario_id, "RM002")
    assert context is not None
    eoq = calculate_eoq(7200, 100, 8)
    strategy = next(
        row
        for row in build_replenishment_options(
            float(context["net_requirement"]),
            eoq,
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
        "EOQ不等于本期净需求，服务水平影响安全库存，提前期影响订货点，选择EOQ向上包装。",
        "关注库存占用和供应提前期波动。",
    )


def complete_decision(db_path: Path, scenario_id: int) -> None:
    DecisionService(db_path).submit_decision_summary(
        scenario_id,
        "本方案在满足交付的前提下控制加班和库存。",
        "预测、生产、采购和产能结果之间较为协调。",
        ["需求波动风险", "供应提前期风险"],
        "后续可优化预测模型并跟踪关键物料供应。",
    )


def test_conflict_identification_purchase_shortage() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    with get_connection(str(db_path)) as connection:
        connection.execute(
            "UPDATE inventory_strategies SET selected_order_qty = 1 WHERE scenario_id = ?",
            (scenario_id,),
        )

    conflicts = DecisionService(db_path).build_decision_context(scenario_id)["conflicts"]

    assert any(item["message"] == "正式订购量低于关键物料净需求" for item in conflicts)


def test_stale_module_blocks_completion() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    mark_module_stale(scenario_id, "inventory", "测试失效", db_path=db_path)

    conflicts = DecisionService(db_path).build_decision_context(scenario_id)["conflicts"]

    assert any("库存策略" in item["message"] and item["blocks_completion"] for item in conflicts)


def test_capacity_overload_blocks_completion() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    with get_connection(str(db_path)) as connection:
        connection.execute(
            "UPDATE capacity_adjustments SET adjusted_load_rate = 110 WHERE scenario_id = ?",
            (scenario_id,),
        )

    conflicts = DecisionService(db_path).build_decision_context(scenario_id)["conflicts"]

    assert any(item["message"] == "调整后最高负荷率仍大于100%" for item in conflicts)


def test_scenario_comparison_data() -> None:
    db_path = make_test_db_path()
    scenario_one = create_scenario(db_path, "方案A")
    scenario_two = create_scenario(db_path, "方案B")
    complete_to_inventory(db_path, scenario_one)
    complete_to_inventory(db_path, scenario_two)

    rows = DecisionService(db_path).build_scenario_comparison([scenario_one, scenario_two])

    assert len(rows) == 2
    assert {"预测方法", "正式预测值", "计划生产量", "正式订购量", "风险数量"}.issubset(rows[0])


def test_report_completion() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    complete_decision(db_path, scenario_id)

    payload = ReportService(db_path).build_report_payload(scenario_id)

    assert payload["completion"]["percent"] == 1
    assert payload["completion"]["missing"] == []


def test_excel_sheets() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    complete_decision(db_path, scenario_id)

    excel_bytes = ReportService(db_path).build_excel_bytes(scenario_id)
    workbook = load_workbook(BytesIO(excel_bytes), read_only=True)

    assert {
        "基本信息",
        "历史需求",
        "预测结果",
        "生产计划",
        "BOM",
        "物料需求",
        "产能分析",
        "库存策略",
        "综合决策",
    }.issubset(set(workbook.sheetnames))


def test_html_report_generation() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    complete_decision(db_path, scenario_id)

    html = ReportService(db_path).build_html_report(scenario_id)

    assert "<!doctype html>" in html.lower()
    assert "实验报告" in html
    assert "物料需求" in html


def test_complete_report_sets_state() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    complete_decision(db_path, scenario_id)

    changed = ReportService(db_path).complete_report(scenario_id)

    assert changed is True
    assert get_module_state(scenario_id, "report", db_path=db_path)["status"] == "completed"


def test_completed_report_does_not_conflict_with_its_own_version() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_to_inventory(db_path, scenario_id)
    complete_decision(db_path, scenario_id)

    ReportService(db_path).complete_report(scenario_id)
    conflicts = DecisionService(db_path).build_decision_context(scenario_id)["conflicts"]

    assert not any(item["code"] == "report_version_mismatch" for item in conflicts)
