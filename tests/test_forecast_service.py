from pathlib import Path
from uuid import uuid4

import pytest

from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.forecast_service import (
    ForecastService,
    calculate_error_metrics,
    linear_trend_forecast,
    simple_exponential_smoothing,
    simple_moving_average,
    weighted_moving_average,
)
from src.services.state_service import complete_module, get_module_state


def make_test_db_path() -> Path:
    return Path("data") / f"test_forecast_{uuid4().hex}.db"


def create_scenario(db_path: Path) -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name="预测测试方案",
        objective="验证需求预测模块",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def test_simple_moving_average() -> None:
    result = simple_moving_average([10, 20, 30, 40], 2)

    assert result["details"][0]["predicted_value"] is None
    assert result["details"][2]["predicted_value"] == 15
    assert result["next_forecast"] == 35
    assert result["mad"] == 15
    assert result["mse"] == 225
    assert result["mape"] == 43.75


def test_weighted_moving_average() -> None:
    result = weighted_moving_average([10, 20, 30], [0.7, 0.3])

    assert result["details"][2]["predicted_value"] == pytest.approx(17)
    assert result["next_forecast"] == pytest.approx(27)


def test_weight_error() -> None:
    with pytest.raises(ValueError, match="权重之和"):
        weighted_moving_average([10, 20, 30], [0.7, 0.2])


def test_simple_exponential_smoothing() -> None:
    result = simple_exponential_smoothing([100, 120, 130], 0.5)

    assert result["details"][0]["predicted_value"] == 100
    assert result["details"][1]["predicted_value"] == 100
    assert result["details"][2]["predicted_value"] == 110
    assert result["next_forecast"] == 120


def test_alpha_boundary() -> None:
    with pytest.raises(ValueError, match="0<alpha<1"):
        simple_exponential_smoothing([100, 120], 0)
    with pytest.raises(ValueError, match="0<alpha<1"):
        simple_exponential_smoothing([100, 120], 1)


def test_linear_trend_forecast() -> None:
    result = linear_trend_forecast([10, 20, 30])

    assert result["details"][0]["predicted_value"] == pytest.approx(10)
    assert result["details"][1]["predicted_value"] == pytest.approx(20)
    assert result["details"][2]["predicted_value"] == pytest.approx(30)
    assert result["next_forecast"] == pytest.approx(40)


def test_error_metrics_mad_mse_mape() -> None:
    metrics = calculate_error_metrics([100, 200], [90, 180])

    assert metrics["mad"] == 15
    assert metrics["mse"] == 250
    assert metrics["mape"] == 10


def test_mape_skips_zero_actual() -> None:
    metrics = calculate_error_metrics([100, 200, 0], [90, 180, 10])

    assert metrics["mad"] == pytest.approx(40 / 3)
    assert metrics["mse"] == 200
    assert metrics["mape"] == 10


def test_formal_submit_and_version_change() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    service = ForecastService(db_path)
    run = service.run_method(scenario_id, "simple_moving_average", {"window": 3})

    state_before = get_module_state(scenario_id, "forecast", db_path=db_path)
    changed = service.select_official_forecast(
        scenario_id,
        int(run["id"]),
        float(run["forecast_value"]),
        "选择移动平均作为基准预测。",
        "对快速变化趋势反应较慢。",
    )
    state_after = get_module_state(scenario_id, "forecast", db_path=db_path)
    selected = service.get_selected_run(scenario_id)

    assert changed is True
    assert state_after["version"] == state_before["version"] + 1
    assert selected is not None
    assert selected["adopted_forecast_value"] == pytest.approx(run["forecast_value"])

    changed_again = service.select_official_forecast(
        scenario_id,
        int(run["id"]),
        float(run["forecast_value"]),
        "选择移动平均作为基准预测。",
        "对快速变化趋势反应较慢。",
    )
    state_final = get_module_state(scenario_id, "forecast", db_path=db_path)

    assert changed_again is False
    assert state_final["version"] == state_after["version"]


def test_two_method_completion_condition() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    service = ForecastService(db_path)

    assert service.has_two_methods(scenario_id) is False

    service.run_method(scenario_id, "simple_moving_average", {"window": 3})
    assert service.has_two_methods(scenario_id) is False

    service.run_method(scenario_id, "linear_trend", {})
    assert service.has_two_methods(scenario_id) is True


def test_forecast_submit_invalidates_completed_downstream() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    service = ForecastService(db_path)

    run_a = service.run_method(scenario_id, "simple_moving_average", {"window": 3})
    service.select_official_forecast(
        scenario_id,
        int(run_a["id"]),
        float(run_a["forecast_value"]),
        "首次选择。",
        "局限说明。",
    )
    complete_module(scenario_id, "production", {"plan": 1}, db_path=db_path)

    run_b = service.run_method(scenario_id, "linear_trend", {})
    service.select_official_forecast(
        scenario_id,
        int(run_b["id"]),
        float(run_b["forecast_value"]),
        "改用趋势法。",
        "可能放大趋势。",
    )

    production_state = get_module_state(scenario_id, "production", db_path=db_path)
    assert production_state["status"] == "stale"


def test_forecast_details_are_saved() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)
    service = ForecastService(db_path)

    run = service.run_method(scenario_id, "linear_trend", {})

    with get_connection(str(db_path)) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM forecast_details WHERE forecast_run_id = ?",
            (run["id"],),
        ).fetchone()[0]

    assert count == 12
