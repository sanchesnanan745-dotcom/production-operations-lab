from pathlib import Path
from uuid import uuid4

from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.seed import initialize_database
from src.services.state_service import (
    complete_module,
    get_module_state,
    get_progress,
    set_module_draft,
)


def make_test_db_path() -> Path:
    return Path("data") / f"test_state_{uuid4().hex}.db"


def create_scenario(db_path: Path) -> int:
    initialize_database(db_path)
    repository = ScenarioRepository(db_path)
    template_id = int(repository.list_case_templates()[0]["id"])
    return repository.create_from_template(
        template_id=template_id,
        name="状态测试方案",
        objective="验证状态服务",
        scenario_type="基准方案",
        analysis_period=12,
        note="",
    )


def complete_downstream_modules(db_path: Path, scenario_id: int) -> None:
    for module_code in [
        "production",
        "material",
        "capacity",
        "inventory",
        "decision",
        "report",
    ]:
        complete_module(
            scenario_id,
            module_code,
            {"module": module_code, "value": 1},
            db_path=db_path,
        )


def test_forecast_formal_change_invalidates_downstream() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    complete_downstream_modules(db_path, scenario_id)

    complete_module(scenario_id, "forecast", {"forecast": 2}, db_path=db_path)

    for module_code in [
        "production",
        "material",
        "capacity",
        "inventory",
        "decision",
        "report",
    ]:
        state = get_module_state(scenario_id, module_code, db_path=db_path)
        assert state["status"] == "stale"
        assert "需求预测" in state["warning_message"]


def test_saving_draft_before_formal_submit_marks_module_draft() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    set_module_draft(scenario_id, "forecast", db_path=db_path)

    forecast_state = get_module_state(scenario_id, "forecast", db_path=db_path)
    assert forecast_state["status"] == "draft"


def test_saving_draft_after_formal_submit_does_not_downgrade_or_invalidate() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    complete_module(scenario_id, "production", {"plan": 1}, db_path=db_path)

    set_module_draft(scenario_id, "forecast", db_path=db_path)

    production_state = get_module_state(scenario_id, "production", db_path=db_path)
    forecast_state = get_module_state(scenario_id, "forecast", db_path=db_path)
    assert forecast_state["status"] == "completed"
    assert production_state["status"] == "completed"


def test_legacy_draft_with_formal_snapshot_is_repaired() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    with get_connection(str(db_path)) as connection:
        connection.execute(
            """
            UPDATE module_states
            SET status = 'draft'
            WHERE scenario_id = ? AND module_code = 'forecast'
            """,
            (scenario_id,),
        )

    progress = get_progress(scenario_id, db_path=db_path)
    forecast_state = get_module_state(scenario_id, "forecast", db_path=db_path)

    assert forecast_state["status"] == "completed"
    assert progress["completed_count"] == 2
    assert _step(progress, "production")["accessible"] is True


def test_unchanged_formal_submit_does_not_increment_version() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    first_state = get_module_state(scenario_id, "forecast", db_path=db_path)

    changed = complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    second_state = get_module_state(scenario_id, "forecast", db_path=db_path)

    assert changed is False
    assert second_state["version"] == first_state["version"]


def test_production_change_does_not_invalidate_forecast() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    complete_module(scenario_id, "production", {"plan": 1}, db_path=db_path)
    complete_module(scenario_id, "production", {"plan": 2}, db_path=db_path)

    forecast_state = get_module_state(scenario_id, "forecast", db_path=db_path)
    assert forecast_state["status"] == "completed"


def test_not_started_downstream_is_not_marked_stale() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    complete_module(scenario_id, "forecast", {"forecast": 2}, db_path=db_path)

    production_state = get_module_state(scenario_id, "production", db_path=db_path)
    assert production_state["status"] == "not_started"


def test_progress_calculation_is_correct() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    initial_progress = get_progress(scenario_id, db_path=db_path)
    assert initial_progress["completed_count"] == 1
    assert initial_progress["total_count"] == 8
    assert initial_progress["percent"] == 1 / 8
    assert _step(initial_progress, "forecast")["accessible"] is True
    assert _step(initial_progress, "production")["accessible"] is False

    complete_module(scenario_id, "forecast", {"forecast": 1}, db_path=db_path)
    next_progress = get_progress(scenario_id, db_path=db_path)
    assert next_progress["completed_count"] == 2
    assert _step(next_progress, "production")["accessible"] is True


def test_risk_state_counts_as_completed_progress() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    complete_module(
        scenario_id,
        "forecast",
        {"forecast": 1},
        risk_message="预测误差偏高",
        db_path=db_path,
    )

    progress = get_progress(scenario_id, db_path=db_path)
    forecast_step = _step(progress, "forecast")

    assert forecast_step["status"] == "risk"
    assert progress["completed_count"] == 2
    assert progress["risk_count"] == 1
    assert _step(progress, "production")["accessible"] is True


def test_manual_db_visibility_for_state_rows() -> None:
    db_path = make_test_db_path()
    scenario_id = create_scenario(db_path)

    with get_connection(str(db_path)) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM module_states WHERE scenario_id = ?",
            (scenario_id,),
        ).fetchone()[0]

    assert count == 8


def _step(progress: dict[str, object], module_code: str) -> dict[str, object]:
    steps = progress["steps"]
    assert isinstance(steps, list)
    return next(step for step in steps if step["module_code"] == module_code)
