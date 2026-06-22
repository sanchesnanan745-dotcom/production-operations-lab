SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS case_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    product_name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS scenarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    objective TEXT NOT NULL DEFAULT '',
    scenario_type TEXT NOT NULL DEFAULT '基准方案',
    analysis_period INTEGER NOT NULL DEFAULT 12,
    status TEXT NOT NULL DEFAULT 'draft',
    note TEXT NOT NULL DEFAULT '',
    scenario_context_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT,
    FOREIGN KEY (template_id) REFERENCES case_templates(id)
);

CREATE TABLE IF NOT EXISTS module_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    module_code TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'not_started',
    version INTEGER NOT NULL DEFAULT 1,
    upstream_snapshot_json TEXT NOT NULL DEFAULT '{}',
    warning_message TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (scenario_id, module_code),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    item_code TEXT NOT NULL,
    item_name TEXT NOT NULL,
    item_type TEXT NOT NULL,
    source_type TEXT NOT NULL,
    unit TEXT NOT NULL,
    unit_cost REAL NOT NULL DEFAULT 0,
    lead_time_days INTEGER NOT NULL DEFAULT 0,
    loss_rate REAL NOT NULL DEFAULT 0,
    pack_size INTEGER NOT NULL DEFAULT 1,
    is_key_item INTEGER NOT NULL DEFAULT 0,
    UNIQUE (scenario_id, item_code),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS bom_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    parent_item_id INTEGER NOT NULL,
    child_item_id INTEGER NOT NULL,
    quantity_per REAL NOT NULL,
    bom_level INTEGER NOT NULL DEFAULT 1,
    sequence INTEGER NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (child_item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS work_centers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    center_code TEXT NOT NULL,
    center_name TEXT NOT NULL,
    resource_count INTEGER NOT NULL DEFAULT 1,
    hours_per_day REAL NOT NULL DEFAULT 8,
    working_days INTEGER NOT NULL DEFAULT 1,
    theoretical_hours REAL NOT NULL DEFAULT 0,
    utilization_rate REAL NOT NULL DEFAULT 1,
    efficiency_rate REAL NOT NULL DEFAULT 1,
    overtime_cost_per_hour REAL NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    UNIQUE (scenario_id, center_code),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS routing_operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    product_item_id INTEGER NOT NULL,
    operation_code TEXT NOT NULL,
    operation_name TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    work_center_id INTEGER NOT NULL,
    standard_minutes REAL NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (product_item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (work_center_id) REFERENCES work_centers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS demand_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    product_item_id INTEGER NOT NULL,
    period TEXT NOT NULL,
    period_index INTEGER NOT NULL,
    actual_demand REAL NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    UNIQUE (scenario_id, product_item_id, period_index),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (product_item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS inventory_balances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    on_hand_qty REAL NOT NULL DEFAULT 0,
    in_transit_qty REAL NOT NULL DEFAULT 0,
    safety_stock REAL NOT NULL DEFAULT 0,
    average_daily_demand REAL NOT NULL DEFAULT 0,
    demand_std_dev REAL NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    UNIQUE (scenario_id, item_id),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS forecast_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    method TEXT NOT NULL,
    parameters_json TEXT NOT NULL DEFAULT '{}',
    forecast_value REAL NOT NULL,
    adopted_forecast_value REAL,
    mad REAL NOT NULL DEFAULT 0,
    mse REAL NOT NULL DEFAULT 0,
    mape REAL NOT NULL DEFAULT 0,
    is_selected INTEGER NOT NULL DEFAULT 0,
    student_reason TEXT NOT NULL DEFAULT '',
    method_limit TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS forecast_details (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    forecast_run_id INTEGER NOT NULL,
    period TEXT NOT NULL,
    period_index INTEGER NOT NULL,
    actual_value REAL,
    predicted_value REAL,
    error REAL,
    absolute_error REAL,
    squared_error REAL,
    percentage_error REAL,
    FOREIGN KEY (forecast_run_id) REFERENCES forecast_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS production_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    forecast_run_id INTEGER NOT NULL,
    adopted_forecast_value REAL NOT NULL,
    plan_name TEXT NOT NULL,
    plan_type TEXT NOT NULL,
    beginning_inventory REAL NOT NULL,
    target_ending_inventory REAL NOT NULL,
    recommended_qty REAL NOT NULL,
    regular_capacity REAL NOT NULL,
    max_overtime_capacity REAL NOT NULL,
    regular_qty REAL NOT NULL,
    overtime_qty REAL NOT NULL,
    total_plan_qty REAL NOT NULL,
    available_qty REAL NOT NULL,
    ending_inventory REAL NOT NULL,
    shortage_qty REAL NOT NULL,
    regular_unit_cost REAL NOT NULL,
    overtime_unit_cost REAL NOT NULL,
    inventory_unit_cost REAL NOT NULL,
    shortage_unit_cost REAL NOT NULL,
    regular_cost REAL NOT NULL,
    overtime_cost REAL NOT NULL,
    inventory_cost REAL NOT NULL,
    shortage_cost REAL NOT NULL,
    total_cost REAL NOT NULL,
    is_selected INTEGER NOT NULL DEFAULT 0,
    decision_reason TEXT NOT NULL DEFAULT '',
    risk_note TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (forecast_run_id) REFERENCES forecast_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS production_period_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    production_plan_id INTEGER NOT NULL,
    period_no INTEGER NOT NULL,
    period_label TEXT NOT NULL,
    forecast_demand REAL NOT NULL,
    beginning_inventory REAL NOT NULL,
    planned_qty REAL NOT NULL,
    regular_qty REAL NOT NULL,
    overtime_qty REAL NOT NULL,
    ending_inventory REAL NOT NULL,
    shortage_qty REAL NOT NULL,
    exceeds_regular_capacity INTEGER NOT NULL DEFAULT 0,
    is_selected INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (production_plan_id, period_no, version),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (production_plan_id) REFERENCES production_plans(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS material_requirements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    production_plan_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    final_usage_per_product REAL NOT NULL,
    basic_gross_requirement REAL NOT NULL,
    loss_rate REAL NOT NULL,
    adjusted_gross_requirement REAL NOT NULL,
    on_hand_qty REAL NOT NULL,
    in_transit_qty REAL NOT NULL,
    safety_stock REAL NOT NULL,
    net_requirement REAL NOT NULL,
    expected_surplus REAL NOT NULL,
    material_status TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (production_plan_id) REFERENCES production_plans(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS purchase_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    material_requirement_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    net_requirement REAL NOT NULL,
    eoq REAL NOT NULL DEFAULT 0,
    suggested_order_qty REAL NOT NULL,
    lead_time_days INTEGER NOT NULL DEFAULT 0,
    demand_date TEXT NOT NULL,
    order_date TEXT NOT NULL,
    expected_arrival_date TEXT NOT NULL,
    is_timely INTEGER NOT NULL DEFAULT 0,
    purchase_status TEXT NOT NULL,
    supplier_name TEXT NOT NULL DEFAULT '默认供应商',
    is_selected INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (material_requirement_id) REFERENCES material_requirements(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS capacity_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    production_plan_id INTEGER NOT NULL,
    work_center_id INTEGER NOT NULL,
    required_hours REAL NOT NULL,
    theoretical_hours REAL NOT NULL,
    utilization_rate REAL NOT NULL,
    efficiency_rate REAL NOT NULL,
    normal_available_hours REAL NOT NULL,
    added_capacity_hours REAL NOT NULL,
    total_available_hours REAL NOT NULL,
    capacity_gap REAL NOT NULL,
    load_rate REAL NOT NULL,
    load_status TEXT NOT NULL,
    is_bottleneck INTEGER NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (production_plan_id) REFERENCES production_plans(id) ON DELETE CASCADE,
    FOREIGN KEY (work_center_id) REFERENCES work_centers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS capacity_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    work_center_id INTEGER NOT NULL,
    adjustment_name TEXT NOT NULL,
    adjustment_type TEXT NOT NULL,
    parameter_values_json TEXT NOT NULL DEFAULT '{}',
    adjusted_capacity REAL NOT NULL,
    adjusted_load_rate REAL NOT NULL,
    adjustment_cost REAL NOT NULL,
    is_feasible INTEGER NOT NULL DEFAULT 0,
    is_selected INTEGER NOT NULL DEFAULT 0,
    student_reason TEXT NOT NULL DEFAULT '',
    risk_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (work_center_id) REFERENCES work_centers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS production_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    production_plan_id INTEGER NOT NULL,
    batch_code TEXT NOT NULL,
    quantity REAL NOT NULL,
    planned_start TEXT NOT NULL,
    due_date TEXT NOT NULL,
    priority INTEGER NOT NULL DEFAULT 1,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (production_plan_id, batch_code, version),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (production_plan_id) REFERENCES production_plans(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS schedule_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    production_plan_id INTEGER NOT NULL,
    batch_code TEXT NOT NULL,
    operation_code TEXT NOT NULL,
    operation_name TEXT NOT NULL,
    work_center_id INTEGER NOT NULL,
    work_center_name TEXT NOT NULL,
    rule_code TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    duration_hours REAL NOT NULL,
    tardiness_hours REAL NOT NULL DEFAULT 0,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (production_plan_id) REFERENCES production_plans(id) ON DELETE CASCADE,
    FOREIGN KEY (work_center_id) REFERENCES work_centers(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS execution_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    target_code TEXT NOT NULL DEFAULT '',
    parameter_json TEXT NOT NULL DEFAULT '{}',
    impact_note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS execution_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    production_plan_id INTEGER NOT NULL,
    period_no INTEGER NOT NULL,
    period_label TEXT NOT NULL,
    planned_qty REAL NOT NULL,
    actual_qty REAL NOT NULL,
    cumulative_completed REAL NOT NULL,
    wip_qty REAL NOT NULL,
    delay_qty REAL NOT NULL,
    deviation_rate REAL NOT NULL,
    alert_message TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (production_plan_id) REFERENCES production_plans(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS execution_adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    adjustment_name TEXT NOT NULL,
    parameter_json TEXT NOT NULL DEFAULT '{}',
    before_metrics_json TEXT NOT NULL DEFAULT '{}',
    after_metrics_json TEXT NOT NULL DEFAULT '{}',
    student_reason TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS inventory_strategies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    item_id INTEGER NOT NULL,
    material_requirement_id INTEGER NOT NULL,
    annual_demand REAL NOT NULL,
    ordering_cost REAL NOT NULL,
    annual_holding_cost REAL NOT NULL,
    working_days_per_year REAL NOT NULL,
    pack_size INTEGER NOT NULL,
    theoretical_eoq REAL NOT NULL,
    rounded_eoq REAL NOT NULL,
    annual_order_count REAL NOT NULL,
    average_order_cycle_days REAL NOT NULL,
    annual_ordering_cost REAL NOT NULL,
    annual_cycle_holding_cost REAL NOT NULL,
    service_level REAL NOT NULL,
    z_value REAL NOT NULL,
    demand_std_dev REAL NOT NULL,
    lead_time_days INTEGER NOT NULL,
    calculated_safety_stock REAL NOT NULL,
    average_daily_demand REAL NOT NULL,
    reorder_point REAL NOT NULL,
    selected_order_qty REAL NOT NULL,
    strategy_type TEXT NOT NULL,
    student_reason TEXT NOT NULL DEFAULT '',
    risk_note TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE CASCADE,
    FOREIGN KEY (material_requirement_id) REFERENCES material_requirements(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS decision_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    delivery_status TEXT NOT NULL,
    material_status TEXT NOT NULL,
    capacity_status TEXT NOT NULL,
    inventory_status TEXT NOT NULL,
    conflict_list_json TEXT NOT NULL DEFAULT '[]',
    final_summary TEXT NOT NULL DEFAULT '',
    decision_reason TEXT NOT NULL DEFAULT '',
    main_risks_json TEXT NOT NULL DEFAULT '[]',
    improvement_direction TEXT NOT NULL DEFAULT '',
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS report_sections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_id INTEGER NOT NULL,
    section_code TEXT NOT NULL,
    title TEXT NOT NULL,
    generated_content TEXT NOT NULL DEFAULT '',
    student_content TEXT NOT NULL DEFAULT '',
    completion_status TEXT NOT NULL DEFAULT 'draft',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (scenario_id, section_code),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TRIGGER IF NOT EXISTS scenarios_touch_updated_at
AFTER UPDATE ON scenarios
FOR EACH ROW
WHEN NEW.updated_at = OLD.updated_at
BEGIN
    UPDATE scenarios
    SET updated_at = CURRENT_TIMESTAMP
    WHERE id = OLD.id;
END;
"""
