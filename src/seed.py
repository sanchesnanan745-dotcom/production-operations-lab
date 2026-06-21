from pathlib import Path
import sqlite3

from src.case_data import CASE_TEMPLATE_DATASETS, USB_FAN_TEMPLATE
from src.config import DATA_DIR, MODULE_KEYS
from src.db import get_connection
from src.schema import SCHEMA_SQL


def initialize_database(db_path: Path | None = None) -> None:
    """Create or migrate the local SQLite schema, then seed active templates."""
    target_data_dir = db_path.parent if db_path else DATA_DIR
    target_data_dir.mkdir(parents=True, exist_ok=True)

    with get_connection(str(db_path) if db_path else None) as connection:
        connection.executescript(SCHEMA_SQL)
        _migrate_existing_scenarios(connection)
        _migrate_forecast_runs(connection)
        seed_case_templates(connection)
        _backfill_module_states(connection)


def seed_case_templates(connection: sqlite3.Connection) -> int:
    first_template_id = 0
    for dataset in CASE_TEMPLATE_DATASETS:
        template = dataset["template"]
        row = connection.execute(
            "SELECT id FROM case_templates WHERE name = ?",
            (template["name"],),
        ).fetchone()
        if row is not None:
            template_id = int(row["id"])
            connection.execute(
                """
                UPDATE case_templates
                SET product_name = ?, description = ?, is_active = 1
                WHERE id = ?
                """,
                (template["product_name"], template["description"], template_id),
            )
        else:
            cursor = connection.execute(
                """
                INSERT INTO case_templates (name, product_name, description, is_active)
                VALUES (?, ?, ?, 1)
                """,
                (
                    template["name"],
                    template["product_name"],
                    template["description"],
                ),
            )
            template_id = int(cursor.lastrowid)
        if template["name"] == USB_FAN_TEMPLATE["name"]:
            first_template_id = template_id
    return first_template_id


def _migrate_existing_scenarios(connection: sqlite3.Connection) -> None:
    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(scenarios)").fetchall()
    }
    migrations = {
        "template_id": "ALTER TABLE scenarios ADD COLUMN template_id INTEGER",
        "objective": "ALTER TABLE scenarios ADD COLUMN objective TEXT NOT NULL DEFAULT ''",
        "scenario_type": "ALTER TABLE scenarios ADD COLUMN scenario_type TEXT NOT NULL DEFAULT '基准方案'",
        "analysis_period": "ALTER TABLE scenarios ADD COLUMN analysis_period INTEGER NOT NULL DEFAULT 12",
        "note": "ALTER TABLE scenarios ADD COLUMN note TEXT NOT NULL DEFAULT ''",
        "scenario_context_json": "ALTER TABLE scenarios ADD COLUMN scenario_context_json TEXT NOT NULL DEFAULT '{}'",
        "deleted_at": "ALTER TABLE scenarios ADD COLUMN deleted_at TEXT",
    }
    for column, sql in migrations.items():
        if column not in columns:
            connection.execute(sql)

    template_id = seed_case_templates(connection)
    connection.execute(
        """
        UPDATE scenarios
        SET template_id = ?
        WHERE template_id IS NULL
        """,
        (template_id,),
    )


def _backfill_module_states(connection: sqlite3.Connection) -> None:
    from src.utils.json_utils import dumps_json

    scenario_rows = connection.execute(
        "SELECT id FROM scenarios WHERE deleted_at IS NULL"
    ).fetchall()
    for scenario in scenario_rows:
        existing = {
            row["module_code"]
            for row in connection.execute(
                "SELECT module_code FROM module_states WHERE scenario_id = ?",
                (scenario["id"],),
            ).fetchall()
        }
        missing = [module_code for module_code in MODULE_KEYS if module_code not in existing]
        connection.executemany(
            """
            INSERT INTO module_states
                (scenario_id, module_code, status, version, upstream_snapshot_json, warning_message)
            VALUES (?, ?, ?, 1, ?, '')
            """,
            [
                (
                    scenario["id"],
                    module_code,
                    "completed" if module_code == "overview" else "not_started",
                    dumps_json({}),
                )
                for module_code in missing
            ],
        )


def _migrate_forecast_runs(connection: sqlite3.Connection) -> None:
    tables = {
        row["name"]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    if "forecast_runs" not in tables:
        return

    columns = {
        row["name"]
        for row in connection.execute("PRAGMA table_info(forecast_runs)").fetchall()
    }
    if "adopted_forecast_value" not in columns:
        connection.execute(
            "ALTER TABLE forecast_runs ADD COLUMN adopted_forecast_value REAL"
        )


def ensure_module_state_rows(scenario_id: int, db_path: Path | None = None) -> None:
    from src.config import MODULE_KEYS
    from src.utils.json_utils import dumps_json

    with get_connection(str(db_path) if db_path else None) as connection:
        connection.executemany(
            """
            INSERT OR IGNORE INTO module_states
                (scenario_id, module_code, status, upstream_snapshot_json)
            VALUES (?, ?, ?, ?)
            """,
            [
                (
                    scenario_id,
                    module_code,
                    "completed" if module_code == "overview" else "not_started",
                    dumps_json({}),
                )
                for module_code in MODULE_KEYS
            ],
        )
