from datetime import date, datetime, timedelta

import pytest

from src.services.execution_service import apply_control_adjustment, simulate_execution, summarize_execution
from src.services.production_period_service import generate_period_plan, recalculate_period_plan
from src.services.purchase_service import build_purchase_plan_row, classify_purchase_status, round_up_to_pack
from src.services.scheduling_service import generate_batches, schedule_batches


def test_generate_period_plan_sums_to_total_qty() -> None:
    rows = generate_period_plan(
        forecast_demand=520,
        beginning_inventory=80,
        total_plan_qty=490,
        regular_capacity=500,
        max_overtime_capacity=80,
    )

    assert len(rows) == 4
    assert sum(row["planned_qty"] for row in rows) == 490
    assert rows[0]["period_label"] == "第1周"


def test_recalculate_period_plan_inventory_and_shortage() -> None:
    rows = generate_period_plan(600, 0, 400, 500, 80)
    rows[0]["planned_qty"] = 10
    rows[1]["planned_qty"] = 130
    rows[2]["planned_qty"] = 130
    rows[3]["planned_qty"] = 130

    recalculated = recalculate_period_plan(rows, 500, 80)

    assert recalculated[0]["shortage_qty"] == 140
    assert recalculated[-1]["planned_qty"] == 130


def test_round_up_to_pack() -> None:
    assert round_up_to_pack(424, 20) == 440
    assert round_up_to_pack(0, 20) == 0


def test_purchase_plan_statuses() -> None:
    demand_date = date(2026, 7, 10)
    row = build_purchase_plan_row(
        {
            "id": 1,
            "item_id": 2,
            "item_code": "RM002",
            "item_name": "直流电机",
            "net_requirement": 118,
            "lead_time_days": 5,
            "pack_size": 20,
            "theoretical_eoq": 0,
        },
        demand_date=demand_date,
        today=date(2026, 7, 1),
    )

    assert row["suggested_order_qty"] == 120
    assert row["order_date"] == "2026-07-05"
    assert row["purchase_status"] == "待采购"
    assert classify_purchase_status(100, 80, 0, demand_date, demand_date, demand_date) == "数量不足"


def test_schedule_batches_edd_orders_by_due_date() -> None:
    start = datetime(2026, 7, 1, 8, 0)
    batches = generate_batches(250, start, batch_count=3)
    batches[0]["due_date"] = (start + timedelta(days=5)).isoformat(timespec="minutes")
    batches[1]["due_date"] = (start + timedelta(days=1)).isoformat(timespec="minutes")
    operations = [
        {
            "sequence": 1,
            "operation_code": "10",
            "operation_name": "装配",
            "work_center_id": 1,
            "center_name": "装配中心",
            "standard_minutes": 6,
        }
    ]

    result = schedule_batches(batches, operations, rule="EDD")

    assert result["ordered_batches"][0]["batch_code"] == "B"
    assert result["makespan_hours"] > 0


def test_execution_simulation_and_adjustment() -> None:
    periods = generate_period_plan(400, 80, 360, 400, 80)
    results = simulate_execution(periods, [{"event_type": "工作中心停机"}])
    before = summarize_execution(results)
    after = apply_control_adjustment(before, "增加加班")

    assert before["actual_qty"] < before["planned_qty"]
    assert after["完成产量"] > before["actual_qty"]
    assert after["延期数量"] < before["delay_qty"]
