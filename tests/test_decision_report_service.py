from io import BytesIO
from pathlib import Path
from uuid import uuid4

from openpyxl import load_workbook
import pytest

from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.capacity_service import CapacityService, apply_capacity_adjustment
from src.services.decision_service import DecisionService, identify_conflicts, recommend_scenario
from src.services.forecast_service import ForecastService
from src.services.inventory_service import InventoryService, build_replenishment_options, calculate_eoq
from src.services.material_service import MaterialService
from src.services.production_service import ProductionService, build_preset_plans
from src.services.report_service import ReportService
from src.services.state_service import complete_module, get_module_state, mark_module_stale


def make_test_db_path() -> Path:
    return Path("data") / f"test_decision_report_{uuid4().hex}.db"


def create_scenario(db_path: Path, name: str = "综合决策测试方案") -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name=name,
        objective="验证综合决策和报告模块",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def complete_until_inventory(db_path: Path, scenario_id: int) -> None:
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

    capacity_service = CapacityService(db_path)
    capacity_results = capacity_service.calculate_capacity_results(scenario_id, int(selected_plan["id"]))
    bottleneck = max(capacity_results, key=lambda row: float(row["load_rate"]))
    capacity_adjustment = {
        "work_center_id": int(bottleneck["id"]),
        "adjustment_name": "不调整",
        "adjustment_type": "none",
        "parameter_values": {},
        **apply_capacity_adjustment(bottleneck, "none", {}),
    }
    capacity_service.submit_capacity_analysis(
        scenario_id,
        int(selected_plan["id"]),
        capacity_adjustment,
        "识别检测中心为主要瓶颈。",
        "能力余量需要持续关注。",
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
        "EOQ用于平衡年度订货与持有成本，和本期净需求不同。",
        "关注库存占用和供应提前期。",
    )


def test_conflict_identification_purchase_shortage() -> None:
    conflicts = identify_conflicts(
        {
            "modules": {},
            "production": {},
            "inventory": {"selected_order_qty": 10, "reorder_point": 20, "calculated_safety_stock": 10},
            "key_material": {"net_requirement": 20},
            "capacity_adjustment": {"adjusted_load_rate": 80},
        }
    )

    assert any(item["code"] == "purchase_shortage" for item in conflicts)


def test_stale_module_blocks_decision_completion() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_until_inventory(db_path, scenario_id)
    mark_module_stale(scenario_id, "material", "测试失效", db_path=db_path)

    service = DecisionService(db_path)
    summary = service.build_decision_summary(scenario_id)

    assert any(item["code"] == "stale_upstream" for item in summary["conflicts"])
    with pytest.raises(ValueError, match="严重冲突"):
        service.submit_decision(
            scenario_id,
            "最终方案。",
            "选择理由。",
            ["产能风险", "库存风险"],
            "继续优化。",
        )


def test_capacity_over_100_blocks_decision() -> None:
    summary = {
        "modules": {},
        "production": {},
        "inventory": {"selected_order_qty": 100, "reorder_point": 20, "calculated_safety_stock": 10},
        "key_material": {"net_requirement": 20},
        "capacity_adjustment": {"adjusted_load_rate": 101},
    }

    assert any(item["code"] == "capacity_overload" for item in identify_conflicts(summary))


def test_scenario_comparison_data_and_recommendation() -> None:
    db_path = make_test_db_path()
    scenario_one = create_scenario(db_path, "方案一")
    scenario_two = create_scenario(db_path, "方案二")
    complete_until_inventory(db_path, scenario_one)
    complete_until_inventory(db_path, scenario_two)

    rows = DecisionService(db_path).build_scenario_comparison([scenario_one, scenario_two])
    recommendation = recommend_scenario(rows)

    assert len(rows) == 2
    assert {"正式预测值", "计划生产量", "正式订购量", "风险数量"}.issubset(rows[0])
    assert recommendation is not None


def test_report_completion_excel_and_html() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_until_inventory(db_path, scenario_id)
    decision_service = DecisionService(db_path)
    decision_service.submit_decision(
        scenario_id,
        "最终采用稳健补货和当前生产计划。",
        "该方案兼顾交付、库存和产能约束。",
        ["产能余量较小", "库存占用增加"],
        "后续提高预测精度并优化采购批量。",
    )
    report_service = ReportService(db_path)

    completion = report_service.calculate_completion(scenario_id)
    excel_bytes = report_service.build_excel(scenario_id)
    html = report_service.build_html_report(scenario_id)

    workbook = load_workbook(BytesIO(excel_bytes), read_only=True)

    assert completion["percent"] > 0.7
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
    assert "<html" in html
    assert "生产运作与控制教学实验报告" in html
    assert get_module_state(scenario_id, "decision", db_path=db_path)["status"] in {"completed", "risk"}


def test_report_version_mismatch_conflict() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    complete_until_inventory(db_path, scenario_id)
    complete_module(
        scenario_id,
        "report",
        {"module_versions": {"forecast": 1}},
        db_path=db_path,
    )
    with get_connection(str(db_path)) as connection:
        connection.execute(
            "UPDATE module_states SET version = 2 WHERE scenario_id = ? AND module_code = 'forecast'",
            (scenario_id,),
        )

    summary = DecisionService(db_path).build_decision_summary(scenario_id)

    assert any(item["code"] == "report_version_mismatch" for item in summary["conflicts"])
