from pathlib import Path
from typing import Any

import streamlit as st

from src.config import (
    DOWNSTREAM_DEPENDENCIES,
    MODULE_KEYS,
    MODULE_LABELS,
    MODULE_PREREQUISITES,
)
from src.db import get_connection
from src.repositories.scenario_repository import ScenarioRepository
from src.utils.json_utils import dumps_json, loads_json


CURRENT_SCENARIO_KEY = "current_scenario_id"
VALID_FORMAL_STATES = {"completed", "risk"}


def initialize_session_state() -> None:
    st.session_state.setdefault(CURRENT_SCENARIO_KEY, None)


def set_current_scenario(scenario_id: int | None) -> None:
    st.session_state[CURRENT_SCENARIO_KEY] = scenario_id


def get_current_scenario_id() -> int | None:
    value = st.session_state.get(CURRENT_SCENARIO_KEY)
    if value is None:
        return None
    return int(value)


def get_current_scenario() -> dict[str, object] | None:
    scenario_id = get_current_scenario_id()
    if scenario_id is None:
        return None
    return ScenarioRepository().get_by_id(scenario_id)


def get_module_state(
    scenario_id: int, module_code: str, db_path: Path | str | None = None
) -> dict[str, Any]:
    _validate_module_code(module_code)
    with get_connection(str(db_path) if db_path else None) as connection:
        _repair_draft_formal_states_with_connection(connection, scenario_id)
        row = connection.execute(
            """
            SELECT id, scenario_id, module_code, status, version,
                   upstream_snapshot_json, warning_message, updated_at
            FROM module_states
            WHERE scenario_id = ? AND module_code = ?
            """,
            (scenario_id, module_code),
        ).fetchone()
    if row is None:
        raise ValueError(f"模块状态不存在：{module_code}")
    state = dict(row)
    state["upstream_snapshot"] = loads_json(state["upstream_snapshot_json"])
    return state


def set_module_draft(
    scenario_id: int, module_code: str, db_path: Path | str | None = None
) -> None:
    _validate_module_code(module_code)
    with get_connection(str(db_path) if db_path else None) as connection:
        _repair_draft_formal_states_with_connection(connection, scenario_id)
        current = _get_module_state_row(connection, scenario_id, module_code)
        if _has_formal_result(current):
            connection.execute(
                """
                UPDATE module_states
                SET updated_at = CURRENT_TIMESTAMP
                WHERE scenario_id = ? AND module_code = ?
                """,
                (scenario_id, module_code),
            )
            return
        connection.execute(
            """
            UPDATE module_states
            SET status = 'draft',
                warning_message = '',
                updated_at = CURRENT_TIMESTAMP
            WHERE scenario_id = ? AND module_code = ?
            """,
            (scenario_id, module_code),
        )


def complete_module(
    scenario_id: int,
    module_code: str,
    upstream_snapshot: dict[str, Any],
    risk_message: str | None = None,
    db_path: Path | str | None = None,
) -> bool:
    """Save a formal module result.

    Returns True when the submitted formal snapshot differs from the last formal
    snapshot and downstream modules were considered for invalidation.
    """
    _validate_module_code(module_code)
    snapshot_json = dumps_json(upstream_snapshot)
    next_status = "risk" if risk_message else "completed"
    warning_message = risk_message or ""

    with get_connection(str(db_path) if db_path else None) as connection:
        current = _get_module_state_row(connection, scenario_id, module_code)
        changed = snapshot_json != current["upstream_snapshot_json"]
        next_version = int(current["version"]) + 1 if changed else int(current["version"])
        connection.execute(
            """
            UPDATE module_states
            SET status = ?,
                version = ?,
                upstream_snapshot_json = ?,
                warning_message = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE scenario_id = ? AND module_code = ?
            """,
            (
                next_status,
                next_version,
                snapshot_json,
                warning_message,
                scenario_id,
                module_code,
            ),
        )
        if changed:
            _invalidate_downstream_with_connection(
                connection,
                scenario_id,
                module_code,
                f"{MODULE_LABELS[module_code]}正式结果已更新",
            )
    return changed


def mark_module_stale(
    scenario_id: int,
    module_code: str,
    reason: str,
    db_path: Path | str | None = None,
) -> bool:
    _validate_module_code(module_code)
    with get_connection(str(db_path) if db_path else None) as connection:
        return _mark_module_stale_with_connection(
            connection, scenario_id, module_code, reason
        )


def invalidate_downstream(
    scenario_id: int,
    changed_module_code: str,
    reason: str,
    db_path: Path | str | None = None,
) -> list[str]:
    _validate_module_code(changed_module_code)
    with get_connection(str(db_path) if db_path else None) as connection:
        return _invalidate_downstream_with_connection(
            connection, scenario_id, changed_module_code, reason
        )


def is_module_accessible(
    scenario_id: int, module_code: str, db_path: Path | str | None = None
) -> bool:
    _validate_module_code(module_code)
    prerequisites = MODULE_PREREQUISITES[module_code]
    if not prerequisites:
        return True

    with get_connection(str(db_path) if db_path else None) as connection:
        _repair_draft_formal_states_with_connection(connection, scenario_id)
        rows = connection.execute(
            """
            SELECT module_code, status
            FROM module_states
            WHERE scenario_id = ? AND module_code IN ({})
            """.format(",".join("?" for _ in prerequisites)),
            (scenario_id, *prerequisites),
        ).fetchall()

    states = {row["module_code"]: row["status"] for row in rows}
    return all(states.get(module_code) in VALID_FORMAL_STATES for module_code in prerequisites)


def get_progress(
    scenario_id: int, db_path: Path | str | None = None
) -> dict[str, Any]:
    with get_connection(str(db_path) if db_path else None) as connection:
        _repair_draft_formal_states_with_connection(connection, scenario_id)
        rows = connection.execute(
            """
            SELECT module_code, status, version, warning_message, updated_at
            FROM module_states
            WHERE scenario_id = ?
            ORDER BY id
            """,
            (scenario_id,),
        ).fetchall()

    state_by_code = {row["module_code"]: dict(row) for row in rows}
    steps = []
    completed_count = 0
    stale_count = 0
    risk_count = 0

    for module_code in MODULE_KEYS:
        state = state_by_code[module_code]
        status = str(state["status"])
        if status in VALID_FORMAL_STATES:
            completed_count += 1
        if status == "stale":
            stale_count += 1
        if status == "risk":
            risk_count += 1
        steps.append(
            {
                "module_code": module_code,
                "label": MODULE_LABELS[module_code],
                "status": status,
                "version": int(state["version"]),
                "warning_message": state["warning_message"],
                "updated_at": state["updated_at"],
                "accessible": is_module_accessible(scenario_id, module_code, db_path),
            }
        )

    return {
        "steps": steps,
        "completed_count": completed_count,
        "total_count": len(MODULE_KEYS),
        "stale_count": stale_count,
        "risk_count": risk_count,
        "percent": completed_count / len(MODULE_KEYS),
        "has_stale": stale_count > 0,
        "has_risk": risk_count > 0,
    }


def get_blocking_prerequisites(
    scenario_id: int, module_code: str, db_path: Path | str | None = None
) -> list[str]:
    _validate_module_code(module_code)
    prerequisites = MODULE_PREREQUISITES[module_code]
    if not prerequisites:
        return []

    with get_connection(str(db_path) if db_path else None) as connection:
        _repair_draft_formal_states_with_connection(connection, scenario_id)
        rows = connection.execute(
            """
            SELECT module_code, status
            FROM module_states
            WHERE scenario_id = ? AND module_code IN ({})
            """.format(",".join("?" for _ in prerequisites)),
            (scenario_id, *prerequisites),
        ).fetchall()
    states = {row["module_code"]: row["status"] for row in rows}
    return [
        module_code
        for module_code in prerequisites
        if states.get(module_code) not in VALID_FORMAL_STATES
    ]


def _invalidate_downstream_with_connection(
    connection: Any, scenario_id: int, changed_module_code: str, reason: str
) -> list[str]:
    invalidated: list[str] = []
    for module_code in DOWNSTREAM_DEPENDENCIES.get(changed_module_code, []):
        if _mark_module_stale_with_connection(connection, scenario_id, module_code, reason):
            invalidated.append(module_code)
    return invalidated


def _mark_module_stale_with_connection(
    connection: Any, scenario_id: int, module_code: str, reason: str
) -> bool:
    row = _get_module_state_row(connection, scenario_id, module_code)
    if not _has_formal_result(row):
        return False

    connection.execute(
        """
        UPDATE module_states
        SET status = 'stale',
            warning_message = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE scenario_id = ? AND module_code = ?
        """,
        (reason, scenario_id, module_code),
    )
    return True


def _has_formal_result(row: Any) -> bool:
    status = str(row["status"])
    snapshot = str(row["upstream_snapshot_json"])
    if status in {"completed", "risk", "stale"}:
        return True
    return status == "draft" and snapshot not in {"{}", "null", ""}


def _get_module_state_row(connection: Any, scenario_id: int, module_code: str) -> Any:
    row = connection.execute(
        """
        SELECT *
        FROM module_states
        WHERE scenario_id = ? AND module_code = ?
        """,
        (scenario_id, module_code),
    ).fetchone()
    if row is None:
        raise ValueError(f"模块状态不存在：{module_code}")
    return row


def _repair_draft_formal_states_with_connection(connection: Any, scenario_id: int) -> None:
    """Repair rows downgraded by old draft-save behavior.

    Earlier UI draft saves could change a module with a formal snapshot back to
    draft. Such rows still have a version and upstream snapshot, so they should
    remain usable as formal completed results instead of blocking downstream
    modules.
    """
    connection.execute(
        """
        UPDATE module_states
        SET status = 'completed',
            updated_at = CURRENT_TIMESTAMP
        WHERE scenario_id = ?
          AND status = 'draft'
          AND version > 0
          AND COALESCE(upstream_snapshot_json, '') NOT IN ('', '{}', 'null')
        """,
        (scenario_id,),
    )


def _validate_module_code(module_code: str) -> None:
    if module_code not in MODULE_KEYS:
        raise ValueError(f"未知模块代码：{module_code}")
