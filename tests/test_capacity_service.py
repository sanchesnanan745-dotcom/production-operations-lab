from pathlib import Path
from uuid import uuid4

import pytest

from src.repositories.scenario_repository import ScenarioRepository
from src.db import get_connection
from src.seed import initialize_database
from src.services.capacity_service import (
    CapacityService,
    aggregate_capacity_requirements,
    apply_capacity_adjustment,
    calculate_normal_available_hours,
    calculate_operation_required_hours,
    calculate_work_center_capacity,
    classify_load_status,
)
from src.services.forecast_service import ForecastService
from src.services.production_service import ProductionService, build_preset_plans
from src.services.state_service import complete_module, get_module_state


def make_test_db_path() -> Path:
    return Path("data") / f"test_capacity_{uuid4().hex}.db"


def create_scenario(db_path: Path) -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name="产能分析测试方案",
        objective="验证产能分析模块",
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


def test_operation_required_hours() -> None:
    assert calculate_operation_required_hours(120, 5) == 10


def test_same_work_center_is_aggregated() -> None:
    work_centers = [
        {
            "id": 1,
            "center_code": "WC01",
            "center_name": "装配中心",
            "theoretical_hours": 96,
            "utilization_rate": 0.9,
            "efficiency_rate": 0.95,
        }
    ]
    operations = [
        {"work_center_id": 1, "operation_name": "部件装配", "sequence": 10, "standard_minutes": 4},
        {"work_center_id": 1, "operation_name": "整机装配", "sequence": 20, "standard_minutes": 5},
    ]

    results = aggregate_capacity_requirements(100, work_centers, operations)

    assert len(results) == 1
    assert results[0]["required_hours"] == pytest.approx(15)
    assert len(results[0]["operations"]) == 2


def test_normal_available_hours() -> None:
    assert calculate_normal_available_hours(96, 0.9, 0.95) == pytest.approx(82.08)


def test_zero_capacity_is_safe() -> None:
    result = calculate_work_center_capacity(10, 0, 0, 0)

    assert result["total_available_hours"] == 0
    assert result["load_rate"] == 0
    assert result["capacity_gap"] == -10


def test_load_rate() -> None:
    result = calculate_work_center_capacity(50, 100, 0.8, 1)

    assert result["total_available_hours"] == 80
    assert result["load_rate"] == pytest.approx(62.5)


@pytest.mark.parametrize(
    ("load_rate", "status"),
    [
        (69.99, "明显闲置"),
        (70, "正常"),
        (89.99, "正常"),
        (90, "接近满负荷"),
        (100, "接近满负荷"),
        (100.01, "轻度超载"),
        (120, "轻度超载"),
        (120.01, "严重超载"),
    ],
)
def test_load_status_boundaries(load_rate: float, status: str) -> None:
    assert classify_load_status(load_rate) == status


def test_bottleneck_detection() -> None:
    work_centers = [
        {"id": 1, "center_code": "A", "center_name": "A", "theoretical_hours": 10, "utilization_rate": 1, "efficiency_rate": 1},
        {"id": 2, "center_code": "B", "center_name": "B", "theoretical_hours": 10, "utilization_rate": 1, "efficiency_rate": 1},
    ]
    operations = [
        {"work_center_id": 1, "operation_name": "A", "sequence": 1, "standard_minutes": 6},
        {"work_center_id": 2, "operation_name": "B", "sequence": 2, "standard_minutes": 9},
    ]

    results = aggregate_capacity_requirements(100, work_centers, operations)
    by_code = {row["center_code"]: row for row in results}

    assert by_code["A"]["is_bottleneck"] is False
    assert by_code["B"]["is_bottleneck"] is True


def test_overtime_adjustment() -> None:
    base = calculate_work_center_capacity(12, 10, 1, 1)

    result = apply_capacity_adjustment(base, "overtime", {"overtime_hours": 2})

    assert result["adjusted_capacity"] == 12
    assert result["adjusted_load_rate"] == 100
    assert result["adjustment_cost"] == 160
    assert result["is_feasible"] is True


def test_efficiency_adjustment() -> None:
    base = calculate_work_center_capacity(9, 10, 1, 0.8)

    result = apply_capacity_adjustment(base, "efficiency", {"efficiency_rate": 0.9})

    assert result["adjusted_capacity"] == 9
    assert result["adjusted_load_rate"] == 100


def test_combined_adjustment() -> None:
    base = calculate_work_center_capacity(12, 10, 1, 0.9)

    result = apply_capacity_adjustment(
        base,
        "combined",
        {"overtime_hours": 1, "temporary_hours": 1, "efficiency_rate": 1},
    )

    assert result["adjusted_capacity"] == 12
    assert result["adjusted_load_rate"] == 100
    assert result["adjustment_cost"] == 200


def test_submit_capacity_analysis_risk_status_and_downstream_invalidation() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    selected_plan = create_selected_plan(db_path, scenario_id)
    with get_connection(str(db_path)) as connection:
        connection.execute(
            """
            UPDATE production_plans
            SET total_plan_qty = 520
            WHERE id = ?
            """,
            (selected_plan["id"],),
        )
    service = CapacityService(db_path)
    results = service.calculate_capacity_results(scenario_id, int(selected_plan["id"]))
    bottleneck = max(results, key=lambda row: float(row["load_rate"]))
    selected_adjustment = {
        "work_center_id": int(bottleneck["id"]),
        "adjustment_name": "不调整",
        "adjustment_type": "none",
        "parameter_values": {},
        **apply_capacity_adjustment(bottleneck, "none", {}),
    }

    complete_module(scenario_id, "decision", {"decision": 1}, db_path=db_path)
    complete_module(scenario_id, "report", {"report": 1}, db_path=db_path)

    changed = service.submit_capacity_analysis(
        scenario_id,
        int(selected_plan["id"]),
        selected_adjustment,
        "检测中心是当前瓶颈，暂不调整用于观察风险。",
        "能力余量较小。",
    )

    state = get_module_state(scenario_id, "capacity", db_path=db_path)
    saved = service.get_saved_results(scenario_id)

    assert changed is True
    assert state["status"] == "risk"
    assert state["warning_message"] == "能力余量较小"
    assert len(saved) == 3
    assert get_module_state(scenario_id, "decision", db_path=db_path)["status"] == "stale"
    assert get_module_state(scenario_id, "report", db_path=db_path)["status"] == "stale"
