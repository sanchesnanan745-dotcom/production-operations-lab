from pathlib import Path


APP_NAME = "生产运作与控制教学实验平台"
CASE_NAME = "USB桌面小风扇"

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
DATABASE_PATH = DATA_DIR / "production_operations_lab.db"

MODULE_KEYS = [
    "overview",
    "forecast",
    "production",
    "material",
    "capacity",
    "inventory",
    "decision",
    "report",
]

MODULE_LABELS = {
    "overview": "1 案例概览",
    "forecast": "2 需求预测",
    "production": "3 生产计划",
    "material": "4 物料需求",
    "capacity": "5 产能分析",
    "inventory": "6 库存策略",
    "decision": "7 综合决策",
    "report": "8 实验报告",
}

MODULE_STATUS_VALUES = {"not_started", "draft", "completed", "stale", "risk"}

MODULE_PAGE_PATHS = {
    "overview": "views/overview.py",
    "forecast": "views/forecast.py",
    "production": "views/production.py",
    "material": "views/material.py",
    "capacity": "views/capacity.py",
    "inventory": "views/inventory.py",
    "decision": "views/decision.py",
    "report": "views/report.py",
}

MODULE_PREREQUISITES = {
    "overview": [],
    "forecast": ["overview"],
    "production": ["forecast"],
    "material": ["production"],
    "capacity": ["production"],
    "inventory": ["material"],
    "decision": ["capacity", "inventory"],
    "report": ["decision"],
}

DOWNSTREAM_DEPENDENCIES = {
    "forecast": ["production", "material", "capacity", "inventory", "decision", "report"],
    "production": ["material", "capacity", "inventory", "decision", "report"],
    "material": ["inventory", "decision", "report"],
    "capacity": ["decision", "report"],
    "inventory": ["decision", "report"],
    "decision": ["report"],
    "overview": [],
    "report": [],
}
