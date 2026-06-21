from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.capacity_service import CapacityService, apply_capacity_adjustment
from src.services.decision_service import DecisionService
from src.services.forecast_service import ForecastService
from src.services.inventory_service import (
    InventoryService,
    build_replenishment_options,
    calculate_eoq,
)
from src.services.material_service import MaterialService
from src.services.production_service import ProductionService, build_preset_plans
from src.services.report_service import ReportService
from src.services.state_service import get_module_state, get_progress


def main() -> None:
    validation_db = Path("data") / f"teacher_route_validation_{uuid4().hex}.db"
    initialize_database(validation_db)
    repo = ScenarioRepository(validation_db)
    template = repo.list_case_templates()[0]
    scenario_id = repo.create_from_template(
        template_id=int(template["id"]),
        name="教师示范路线-无严重冲突",
        objective="演示预测、计划、物料、产能、库存、综合决策与报告的完整闭环。",
        scenario_type="基准方案",
        analysis_period=12,
        note="课堂演示用。",
        market_scenario="平稳",
        supply_scenario="正常",
        capacity_scenario="正常",
        management_goal="均衡方案",
    )

    forecast_service = ForecastService(validation_db)
    run_sma = forecast_service.run_method(
        scenario_id, "simple_moving_average", {"window": 3}
    )
    run_exp = forecast_service.run_method(
        scenario_id, "simple_exponential_smoothing", {"alpha": 0.3}
    )
    forecast_service.select_official_forecast(
        scenario_id,
        int(run_exp["id"]),
        float(run_exp["forecast_value"]),
        "选择一次指数平滑作为正式预测。该方法保留近期需求变化的影响，误差指标优于3期简单移动平均，也能让生产计划中的正常能力与加班能力差异更明显。",
        "指数平滑对alpha较敏感，且没有显式建模季节性；若需求突然促销或回落，仍可能出现预测偏差。",
    )
    selected_forecast = forecast_service.get_selected_run(scenario_id)
    assert selected_forecast is not None

    production_service = ProductionService(validation_db)
    plan = next(
        row
        for row in build_preset_plans(float(selected_forecast["adopted_forecast_value"]))
        if row["plan_type"] == "target_inventory"
    )
    production_service.submit_official_plan(
        scenario_id,
        int(selected_forecast["id"]),
        float(selected_forecast["adopted_forecast_value"]),
        str(plan["plan_name"]),
        str(plan["plan_type"]),
        plan,
        "选择满足目标库存方案。该方案在不产生缺货的情况下达到目标期末库存，并且不需要加班，适合作为稳定教学示范。",
        "主要风险是预测值偏低时可能压缩安全余量，需要关注关键物料和检测中心负荷。",
    )
    selected_plan = production_service.get_selected_plan(scenario_id)
    assert selected_plan is not None

    material_service = MaterialService(validation_db)
    material_service.submit_material_requirements(
        scenario_id,
        int(selected_plan["id"]),
        "RM002",
        "毛需求由生产数量和BOM最终单台用量决定；净需求在毛需求基础上考虑损耗、现有库存、在途数量和安全库存，因此通常小于或不同于毛需求。",
        "直流电机是关键采购物料，有5天采购提前期、2%损耗率和包装批量约束，若补货不足会直接影响成品装配。",
    )

    capacity_service = CapacityService(validation_db)
    capacity_results = capacity_service.calculate_capacity_results(
        scenario_id, int(selected_plan["id"])
    )
    bottleneck = max(capacity_results, key=lambda row: float(row["load_rate"]))
    selected_adjustment = {
        "work_center_id": int(bottleneck["id"]),
        "adjustment_name": "增加2小时加班",
        "adjustment_type": "overtime",
        "parameter_values": {"overtime_hours": 2.0},
        **apply_capacity_adjustment(
            bottleneck, "overtime", {"overtime_hours": 2.0}
        ),
    }
    capacity_service.submit_capacity_analysis(
        scenario_id,
        int(selected_plan["id"]),
        selected_adjustment,
        "检测中心负荷最高，是当前瓶颈。选择增加2小时加班后，负荷率降到100%以下，能保留一定交付保障。",
        "加班会增加成本，也可能带来人员疲劳和检测质量波动，需要后续跟踪。",
    )

    inventory_service = InventoryService(validation_db)
    context = inventory_service.get_key_material_context(scenario_id, "RM002")
    assert context is not None
    eoq = calculate_eoq(7200, 100, 8)
    strategy = next(
        row
        for row in build_replenishment_options(
            float(context["net_requirement"]), eoq, int(context["pack_size"])
        )
        if row["strategy_type"] == "eoq_down"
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
        "EOQ考虑全年订货成本与持有成本的平衡，本期净需求只反映当前生产计划缺口，因此二者不一定相等。选择EOQ向下包装方案，既覆盖本期净需求，又接近理论EOQ。服务水平提高会增加安全库存，提前期变长会提高订货点。",
        "主要风险是后续需求若继续上升，420件订购量可能很快被消耗；同时需要关注供应提前期波动。",
    )

    decision_service = DecisionService(validation_db)
    summary_before = decision_service.build_decision_summary(scenario_id)
    if summary_before["has_severe_conflict"]:
        raise AssertionError(summary_before["conflicts"])
    decision_service.submit_decision(
        scenario_id,
        "本方案采用一次指数平滑预测，以满足目标库存的生产计划为基础，完成关键物料直流电机补货，并通过检测中心2小时加班增加产能余量。整体上优先保证交付，同时控制库存和加班成本。",
        "选择该组合是因为它没有缺货、关键物料补货覆盖净需求、产能调整后负荷率低于100%，适合展示预测、计划、物料、产能和库存之间的联动关系。",
        ["需求预测存在滞后风险", "直流电机供应提前期波动风险", "检测中心短期加班带来质量管理风险"],
        "后续可比较简单移动平均或线性趋势预测，观察预测值变化如何传导到生产量、物料净需求、产能负荷和库存策略。",
    )

    report_service = ReportService(validation_db)
    sections = report_service.build_report_sections(scenario_id)
    student_text = {
        "purpose": "通过本案例理解需求预测、生产计划、BOM展开、产能负荷和库存策略之间的因果关系。",
        "background": "USB桌面小风扇需求有季节波动，电机等关键物料存在提前期，检测中心可能成为短期瓶颈。",
        "forecast": "本路线先运行两种预测方法，再选择一次指数平滑作为正式预测，便于课堂解释误差指标、参数影响和方法局限。",
        "production": "生产计划选择满足目标库存方案，目标是在不缺货的前提下使用少量加班补足目标库存。",
        "material": "物料需求展示了毛需求、损耗后毛需求和净需求的差异，关键物料选择直流电机。",
        "capacity": "产能分析显示检测中心负荷最高，增加2小时加班后能够避免严重产能冲突。",
        "inventory": "库存策略选择EOQ向下包装方案，订购量覆盖本期净需求，并接近理论EOQ。",
        "decision": "综合结果没有严重冲突，仍需关注指数平滑参数、供应提前期和检测中心加班风险。",
        "conclusion": "该路线可作为课堂基准方案，用于说明各模块如何层层传导并形成综合权衡。",
    }
    for section in sections:
        section["student_content"] = student_text[section["section_code"]]
    report_service.complete_report(scenario_id, sections)

    result = build_result_payload(validation_db, scenario_id, run_sma, run_exp)
    output_path = Path("data") / "teacher_route_validation_result.json"
    output_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def build_result_payload(
    validation_db: Path,
    scenario_id: int,
    run_sma: dict[str, object],
    run_exp: dict[str, object],
) -> dict[str, object]:
    forecast_service = ForecastService(validation_db)
    production_service = ProductionService(validation_db)
    decision_service = DecisionService(validation_db)
    report_service = ReportService(validation_db)
    selected_forecast = forecast_service.get_selected_run(scenario_id) or {}
    selected_plan = production_service.get_selected_plan(scenario_id) or {}
    summary = decision_service.build_decision_summary(scenario_id)
    progress = get_progress(scenario_id, validation_db)
    with get_connection(str(validation_db)) as connection:
        material = connection.execute(
            """
            SELECT i.item_code, i.item_name, mr.net_requirement, mr.material_status
            FROM material_requirements mr
            JOIN items i ON i.id = mr.item_id
            WHERE mr.scenario_id = ? AND i.item_code = 'RM002'
            """,
            (scenario_id,),
        ).fetchone()
        capacity_rows = connection.execute(
            """
            SELECT wc.center_code, wc.center_name, cr.required_hours,
                   cr.total_available_hours, cr.load_rate, cr.load_status,
                   cr.is_bottleneck
            FROM capacity_results cr
            JOIN work_centers wc ON wc.id = cr.work_center_id
            WHERE cr.scenario_id = ?
            ORDER BY cr.load_rate DESC
            """,
            (scenario_id,),
        ).fetchall()
        adjustment = connection.execute(
            """
            SELECT ca.*, wc.center_code, wc.center_name
            FROM capacity_adjustments ca
            JOIN work_centers wc ON wc.id = ca.work_center_id
            WHERE ca.scenario_id = ? AND ca.is_selected = 1
            ORDER BY ca.id DESC
            LIMIT 1
            """,
            (scenario_id,),
        ).fetchone()
        inventory = connection.execute(
            """
            SELECT selected_order_qty, theoretical_eoq, rounded_eoq,
                   calculated_safety_stock, reorder_point,
                   annual_ordering_cost, annual_cycle_holding_cost
            FROM inventory_strategies
            WHERE scenario_id = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (scenario_id,),
        ).fetchone()
    return {
        "validation_db": str(validation_db),
        "scenario_id": scenario_id,
        "forecast_runs": {
            "simple_moving_average_w3": {
                key: run_sma[key] for key in ["forecast_value", "mad", "mse", "mape"]
            },
            "exponential_alpha_0_3": {
                key: run_exp[key] for key in ["forecast_value", "mad", "mse", "mape"]
            },
            "selected": {
                key: selected_forecast.get(key)
                for key in [
                    "method",
                    "forecast_value",
                    "adopted_forecast_value",
                    "mad",
                    "mse",
                    "mape",
                ]
            },
        },
        "production": {
            key: selected_plan.get(key)
            for key in [
                "plan_name",
                "regular_qty",
                "overtime_qty",
                "total_plan_qty",
                "available_qty",
                "ending_inventory",
                "shortage_qty",
                "total_cost",
            ]
        },
        "material_rm002": dict(material) if material else {},
        "capacity_rows": [dict(row) for row in capacity_rows],
        "capacity_selected_adjustment": dict(adjustment) if adjustment else {},
        "inventory": dict(inventory) if inventory else {},
        "decision_conflicts": summary["conflicts"],
        "decision_risks": summary["risks"],
        "report_completion": report_service.calculate_completion(scenario_id),
        "progress": {
            key: progress[key]
            for key in ["completed_count", "total_count", "stale_count", "risk_count", "percent"]
        },
        "module_states": {
            code: get_module_state(scenario_id, code, validation_db)["status"]
            for code in [
                "overview",
                "forecast",
                "production",
                "material",
                "capacity",
                "inventory",
                "decision",
                "report",
            ]
        },
    }


if __name__ == "__main__":
    main()
