from __future__ import annotations

from typing import Any


TemplateData = dict[str, Any]


USB_FAN_TEMPLATE = {
    "name": "USB桌面小风扇生产案例",
    "product_name": "USB桌面小风扇",
    "description": (
        "面向夏季促销场景的 USB 桌面小风扇生产实验案例，覆盖需求预测、BOM展开、"
        "工艺路线、产能负荷和库存策略。"
    ),
}

USB_FAN_ITEMS = [
    {"item_code": "FG001", "item_name": "USB桌面小风扇", "item_type": "成品", "source_type": "自制", "unit": "台", "unit_cost": 38.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 1},
    {"item_code": "SA001", "item_name": "风扇主体总成", "item_type": "半成品", "source_type": "自制", "unit": "个", "unit_cost": 20.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "SA002", "item_name": "电气总成", "item_type": "半成品", "source_type": "自制", "unit": "个", "unit_cost": 10.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "RM001", "item_name": "塑料外壳", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 4.5, "lead_time_days": 3, "loss_rate": 0.01, "pack_size": 1, "is_key_item": 0},
    {"item_code": "RM002", "item_name": "直流电机", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 9.8, "lead_time_days": 5, "loss_rate": 0.02, "pack_size": 20, "is_key_item": 1},
    {"item_code": "RM003", "item_name": "风扇叶片", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 2.2, "lead_time_days": 3, "loss_rate": 0.015, "pack_size": 1, "is_key_item": 0},
    {"item_code": "RM004", "item_name": "控制开关", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 1.6, "lead_time_days": 4, "loss_rate": 0.01, "pack_size": 1, "is_key_item": 0},
    {"item_code": "RM005", "item_name": "USB电源线", "item_type": "采购件", "source_type": "外购", "unit": "根", "unit_cost": 3.5, "lead_time_days": 4, "loss_rate": 0.005, "pack_size": 1, "is_key_item": 0},
    {"item_code": "PK001", "item_name": "包装盒", "item_type": "包装材料", "source_type": "外购", "unit": "个", "unit_cost": 1.2, "lead_time_days": 2, "loss_rate": 0.03, "pack_size": 1, "is_key_item": 0},
    {"item_code": "PK002", "item_name": "说明书", "item_type": "包装材料", "source_type": "外购", "unit": "份", "unit_cost": 0.25, "lead_time_days": 2, "loss_rate": 0.02, "pack_size": 1, "is_key_item": 0},
]

USB_FAN_BOM_LINES = [
    ("FG001", "SA001", 1, 1, 10),
    ("FG001", "SA002", 1, 1, 20),
    ("FG001", "PK001", 1, 1, 30),
    ("FG001", "PK002", 1, 1, 40),
    ("SA001", "RM001", 1, 2, 10),
    ("SA001", "RM002", 1, 2, 20),
    ("SA001", "RM003", 1, 2, 30),
    ("SA002", "RM004", 1, 2, 10),
    ("SA002", "RM005", 1, 2, 20),
]

USB_FAN_WORK_CENTERS = [
    ("WC01", "装配中心", 1, 8, 12, 96, 0.90, 0.95, 80),
    ("WC02", "检测中心", 1, 8, 4, 32, 0.85, 0.90, 80),
    ("WC03", "包装中心", 1, 8, 5, 40, 0.90, 0.90, 80),
]

USB_FAN_ROUTING = [
    ("FG001", "10", "部件装配", 10, "WC01", 4),
    ("FG001", "20", "整机装配", 20, "WC01", 5),
    ("FG001", "30", "性能检测", 30, "WC02", 3),
    ("FG001", "40", "产品包装", 40, "WC03", 2),
]

USB_FAN_DEMAND_HISTORY = [
    ("1月", 1, 420), ("2月", 2, 450), ("3月", 3, 480), ("4月", 4, 530),
    ("5月", 5, 610), ("6月", 6, 720), ("7月", 7, 760), ("8月", 8, 690),
    ("9月", 9, 570), ("10月", 10, 500), ("11月", 11, 460), ("12月", 12, 490),
]

USB_FAN_INVENTORY = {
    "RM001": (160, 100, 40, 0, 0),
    "RM002": (120, 100, 50, 24, 4),
    "RM003": (80, 0, 30, 0, 0),
    "RM004": (150, 100, 40, 0, 0),
    "RM005": (150, 100, 40, 0, 0),
    "PK001": (200, 100, 60, 0, 0),
    "PK002": (300, 0, 80, 0, 0),
}


def build_template_data(
    template: dict[str, str],
    items: list[dict[str, Any]],
    bom_lines: list[tuple[str, str, float, int, int]],
    work_centers: list[tuple[Any, ...]],
    routing: list[tuple[Any, ...]],
    demand_history: list[tuple[str, int, float]],
    inventory: dict[str, tuple[float, float, float, float, float]],
) -> TemplateData:
    return {
        "template": template,
        "items": items,
        "bom_lines": bom_lines,
        "work_centers": work_centers,
        "routing": routing,
        "demand_history": demand_history,
        "inventory": inventory,
    }


STUDENT_LAMP_TEMPLATE = {
    "name": "学生护眼台灯生产案例",
    "product_name": "学生护眼台灯",
    "description": (
        "面向开学季学习用品需求的护眼台灯案例，突出LED模组、灯臂装配、老化测试和包装发运之间的协同。"
    ),
}
STUDENT_LAMP_ITEMS = [
    {"item_code": "FG001", "item_name": "学生护眼台灯", "item_type": "成品", "source_type": "自制", "unit": "台", "unit_cost": 86.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 1},
    {"item_code": "SA001", "item_name": "灯体结构总成", "item_type": "半成品", "source_type": "自制", "unit": "套", "unit_cost": 34.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "SA002", "item_name": "照明电控总成", "item_type": "半成品", "source_type": "自制", "unit": "套", "unit_cost": 42.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "RM001", "item_name": "灯座外壳", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 12.0, "lead_time_days": 4, "loss_rate": 0.012, "pack_size": 10, "is_key_item": 0},
    {"item_code": "RM002", "item_name": "LED光源模组", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 18.0, "lead_time_days": 6, "loss_rate": 0.018, "pack_size": 30, "is_key_item": 1},
    {"item_code": "RM003", "item_name": "可调节灯臂", "item_type": "采购件", "source_type": "外购", "unit": "根", "unit_cost": 9.5, "lead_time_days": 5, "loss_rate": 0.012, "pack_size": 10, "is_key_item": 0},
    {"item_code": "RM004", "item_name": "触控开关板", "item_type": "采购件", "source_type": "外购", "unit": "块", "unit_cost": 5.6, "lead_time_days": 5, "loss_rate": 0.015, "pack_size": 20, "is_key_item": 0},
    {"item_code": "RM005", "item_name": "电源适配器", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 11.0, "lead_time_days": 7, "loss_rate": 0.01, "pack_size": 20, "is_key_item": 0},
    {"item_code": "PK001", "item_name": "彩盒彩箱", "item_type": "包装材料", "source_type": "外购", "unit": "个", "unit_cost": 2.6, "lead_time_days": 3, "loss_rate": 0.025, "pack_size": 20, "is_key_item": 0},
    {"item_code": "PK002", "item_name": "保修卡说明书", "item_type": "包装材料", "source_type": "外购", "unit": "份", "unit_cost": 0.35, "lead_time_days": 2, "loss_rate": 0.018, "pack_size": 50, "is_key_item": 0},
]
STUDENT_LAMP_BOM_LINES = [
    ("FG001", "SA001", 1, 1, 10), ("FG001", "SA002", 1, 1, 20), ("FG001", "PK001", 1, 1, 30), ("FG001", "PK002", 1, 1, 40),
    ("SA001", "RM001", 1, 2, 10), ("SA001", "RM003", 1, 2, 20), ("SA002", "RM002", 1, 2, 10), ("SA002", "RM004", 1, 2, 20), ("SA002", "RM005", 1, 2, 30),
]
STUDENT_LAMP_WORK_CENTERS = [
    ("WC01", "装配中心", 1, 8, 10, 80, 0.88, 0.93, 90),
    ("WC02", "老化检测中心", 1, 8, 5, 40, 0.82, 0.88, 95),
    ("WC03", "包装中心", 1, 8, 4, 32, 0.90, 0.92, 80),
]
STUDENT_LAMP_ROUTING = [
    ("FG001", "10", "灯体装配", 10, "WC01", 6),
    ("FG001", "20", "电控装配", 20, "WC01", 5),
    ("FG001", "30", "老化检测", 30, "WC02", 6),
    ("FG001", "40", "包装入库", 40, "WC03", 3),
]
STUDENT_LAMP_DEMAND_HISTORY = [
    ("1月", 1, 260), ("2月", 2, 240), ("3月", 3, 310), ("4月", 4, 340), ("5月", 5, 360), ("6月", 6, 390),
    ("7月", 7, 520), ("8月", 8, 680), ("9月", 9, 720), ("10月", 10, 510), ("11月", 11, 430), ("12月", 12, 380),
]
STUDENT_LAMP_INVENTORY = {
    "RM001": (120, 80, 30, 0, 0), "RM002": (90, 120, 60, 18, 5), "RM003": (100, 60, 35, 0, 0),
    "RM004": (140, 80, 40, 0, 0), "RM005": (80, 100, 45, 0, 0), "PK001": (160, 80, 50, 0, 0), "PK002": (240, 100, 70, 0, 0),
}


BLUETOOTH_SPEAKER_TEMPLATE = {
    "name": "蓝牙音箱装配案例",
    "product_name": "便携式蓝牙音箱",
    "description": (
        "面向电商促销和礼品订单的蓝牙音箱装配案例，突出电子件供应、声学测试能力和包装备货决策。"
    ),
}
BLUETOOTH_SPEAKER_ITEMS = [
    {"item_code": "FG001", "item_name": "便携式蓝牙音箱", "item_type": "成品", "source_type": "自制", "unit": "台", "unit_cost": 118.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 1},
    {"item_code": "SA001", "item_name": "箱体声学总成", "item_type": "半成品", "source_type": "自制", "unit": "套", "unit_cost": 48.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "SA002", "item_name": "电子控制总成", "item_type": "半成品", "source_type": "自制", "unit": "套", "unit_cost": 55.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "RM001", "item_name": "音箱外壳", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 15.0, "lead_time_days": 5, "loss_rate": 0.012, "pack_size": 10, "is_key_item": 0},
    {"item_code": "RM002", "item_name": "蓝牙主控板", "item_type": "采购件", "source_type": "外购", "unit": "块", "unit_cost": 24.0, "lead_time_days": 8, "loss_rate": 0.02, "pack_size": 25, "is_key_item": 1},
    {"item_code": "RM003", "item_name": "扬声器单元", "item_type": "采购件", "source_type": "外购", "unit": "只", "unit_cost": 8.0, "lead_time_days": 6, "loss_rate": 0.015, "pack_size": 50, "is_key_item": 0},
    {"item_code": "RM004", "item_name": "锂电池组", "item_type": "采购件", "source_type": "外购", "unit": "组", "unit_cost": 19.0, "lead_time_days": 7, "loss_rate": 0.012, "pack_size": 20, "is_key_item": 0},
    {"item_code": "RM005", "item_name": "Type-C充电线", "item_type": "采购件", "source_type": "外购", "unit": "根", "unit_cost": 3.0, "lead_time_days": 4, "loss_rate": 0.006, "pack_size": 50, "is_key_item": 0},
    {"item_code": "PK001", "item_name": "礼盒彩盒", "item_type": "包装材料", "source_type": "外购", "unit": "个", "unit_cost": 3.2, "lead_time_days": 3, "loss_rate": 0.025, "pack_size": 20, "is_key_item": 0},
    {"item_code": "PK002", "item_name": "说明书合格证", "item_type": "包装材料", "source_type": "外购", "unit": "份", "unit_cost": 0.32, "lead_time_days": 2, "loss_rate": 0.018, "pack_size": 50, "is_key_item": 0},
]
BLUETOOTH_SPEAKER_BOM_LINES = [
    ("FG001", "SA001", 1, 1, 10), ("FG001", "SA002", 1, 1, 20), ("FG001", "PK001", 1, 1, 30), ("FG001", "PK002", 1, 1, 40),
    ("SA001", "RM001", 1, 2, 10), ("SA001", "RM003", 2, 2, 20), ("SA002", "RM002", 1, 2, 10), ("SA002", "RM004", 1, 2, 20), ("SA002", "RM005", 1, 2, 30),
]
BLUETOOTH_SPEAKER_WORK_CENTERS = [
    ("WC01", "电子装配中心", 1, 8, 9, 72, 0.90, 0.92, 100),
    ("WC02", "声学检测中心", 1, 8, 4, 32, 0.80, 0.88, 110),
    ("WC03", "包装中心", 1, 8, 4, 32, 0.88, 0.92, 85),
]
BLUETOOTH_SPEAKER_ROUTING = [
    ("FG001", "10", "箱体装配", 10, "WC01", 5),
    ("FG001", "20", "电控装配", 20, "WC01", 6),
    ("FG001", "30", "声学测试", 30, "WC02", 5),
    ("FG001", "40", "包装发运", 40, "WC03", 3),
]
BLUETOOTH_SPEAKER_DEMAND_HISTORY = [
    ("1月", 1, 300), ("2月", 2, 320), ("3月", 3, 350), ("4月", 4, 370), ("5月", 5, 410), ("6月", 6, 450),
    ("7月", 7, 470), ("8月", 8, 490), ("9月", 9, 520), ("10月", 10, 650), ("11月", 11, 760), ("12月", 12, 690),
]
BLUETOOTH_SPEAKER_INVENTORY = {
    "RM001": (130, 90, 35, 0, 0), "RM002": (80, 100, 55, 20, 6), "RM003": (260, 120, 80, 0, 0),
    "RM004": (90, 100, 45, 0, 0), "RM005": (180, 100, 60, 0, 0), "PK001": (150, 90, 50, 0, 0), "PK002": (300, 100, 80, 0, 0),
}


THERMOS_CUP_TEMPLATE = {
    "name": "保温杯包装生产案例",
    "product_name": "不锈钢保温杯",
    "description": (
        "面向团购礼品和零售补货的保温杯包装生产案例，突出外购杯体、密封件、检漏工序和包装材料保障。"
    ),
}
THERMOS_CUP_ITEMS = [
    {"item_code": "FG001", "item_name": "不锈钢保温杯", "item_type": "成品", "source_type": "自制", "unit": "个", "unit_cost": 62.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 1},
    {"item_code": "SA001", "item_name": "杯体总成", "item_type": "半成品", "source_type": "自制", "unit": "套", "unit_cost": 38.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "SA002", "item_name": "附件包装总成", "item_type": "半成品", "source_type": "自制", "unit": "套", "unit_cost": 12.0, "lead_time_days": 0, "loss_rate": 0.0, "pack_size": 1, "is_key_item": 0},
    {"item_code": "RM001", "item_name": "不锈钢杯身", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 22.0, "lead_time_days": 6, "loss_rate": 0.012, "pack_size": 20, "is_key_item": 0},
    {"item_code": "RM002", "item_name": "真空内胆", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 18.5, "lead_time_days": 7, "loss_rate": 0.018, "pack_size": 20, "is_key_item": 1},
    {"item_code": "RM003", "item_name": "杯盖组件", "item_type": "采购件", "source_type": "外购", "unit": "套", "unit_cost": 7.2, "lead_time_days": 5, "loss_rate": 0.015, "pack_size": 20, "is_key_item": 0},
    {"item_code": "RM004", "item_name": "硅胶密封圈", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 0.8, "lead_time_days": 4, "loss_rate": 0.025, "pack_size": 100, "is_key_item": 0},
    {"item_code": "RM005", "item_name": "杯刷附件", "item_type": "采购件", "source_type": "外购", "unit": "个", "unit_cost": 1.5, "lead_time_days": 3, "loss_rate": 0.01, "pack_size": 50, "is_key_item": 0},
    {"item_code": "PK001", "item_name": "礼品包装盒", "item_type": "包装材料", "source_type": "外购", "unit": "个", "unit_cost": 2.0, "lead_time_days": 3, "loss_rate": 0.03, "pack_size": 50, "is_key_item": 0},
    {"item_code": "PK002", "item_name": "说明书吊牌", "item_type": "包装材料", "source_type": "外购", "unit": "份", "unit_cost": 0.28, "lead_time_days": 2, "loss_rate": 0.018, "pack_size": 100, "is_key_item": 0},
]
THERMOS_CUP_BOM_LINES = [
    ("FG001", "SA001", 1, 1, 10), ("FG001", "SA002", 1, 1, 20), ("FG001", "PK001", 1, 1, 30), ("FG001", "PK002", 1, 1, 40),
    ("SA001", "RM001", 1, 2, 10), ("SA001", "RM002", 1, 2, 20), ("SA001", "RM003", 1, 2, 30), ("SA001", "RM004", 2, 2, 40), ("SA002", "RM005", 1, 2, 10),
]
THERMOS_CUP_WORK_CENTERS = [
    ("WC01", "装配中心", 1, 8, 11, 88, 0.90, 0.94, 80),
    ("WC02", "检漏检测中心", 1, 8, 5, 40, 0.82, 0.90, 100),
    ("WC03", "包装中心", 1, 8, 5, 40, 0.90, 0.93, 80),
]
THERMOS_CUP_ROUTING = [
    ("FG001", "10", "杯体装配", 10, "WC01", 4),
    ("FG001", "20", "附件配套", 20, "WC01", 3),
    ("FG001", "30", "检漏检测", 30, "WC02", 4),
    ("FG001", "40", "礼盒包装", 40, "WC03", 3),
]
THERMOS_CUP_DEMAND_HISTORY = [
    ("1月", 1, 520), ("2月", 2, 480), ("3月", 3, 450), ("4月", 4, 430), ("5月", 5, 410), ("6月", 6, 390),
    ("7月", 7, 420), ("8月", 8, 460), ("9月", 9, 550), ("10月", 10, 620), ("11月", 11, 700), ("12月", 12, 760),
]
THERMOS_CUP_INVENTORY = {
    "RM001": (180, 120, 60, 0, 0), "RM002": (140, 120, 70, 26, 5), "RM003": (160, 100, 55, 0, 0),
    "RM004": (300, 200, 120, 0, 0), "RM005": (220, 100, 60, 0, 0), "PK001": (180, 120, 70, 0, 0), "PK002": (360, 200, 100, 0, 0),
}


CASE_TEMPLATE_DATASETS: list[TemplateData] = [
    build_template_data(USB_FAN_TEMPLATE, USB_FAN_ITEMS, USB_FAN_BOM_LINES, USB_FAN_WORK_CENTERS, USB_FAN_ROUTING, USB_FAN_DEMAND_HISTORY, USB_FAN_INVENTORY),
    build_template_data(STUDENT_LAMP_TEMPLATE, STUDENT_LAMP_ITEMS, STUDENT_LAMP_BOM_LINES, STUDENT_LAMP_WORK_CENTERS, STUDENT_LAMP_ROUTING, STUDENT_LAMP_DEMAND_HISTORY, STUDENT_LAMP_INVENTORY),
    build_template_data(BLUETOOTH_SPEAKER_TEMPLATE, BLUETOOTH_SPEAKER_ITEMS, BLUETOOTH_SPEAKER_BOM_LINES, BLUETOOTH_SPEAKER_WORK_CENTERS, BLUETOOTH_SPEAKER_ROUTING, BLUETOOTH_SPEAKER_DEMAND_HISTORY, BLUETOOTH_SPEAKER_INVENTORY),
    build_template_data(THERMOS_CUP_TEMPLATE, THERMOS_CUP_ITEMS, THERMOS_CUP_BOM_LINES, THERMOS_CUP_WORK_CENTERS, THERMOS_CUP_ROUTING, THERMOS_CUP_DEMAND_HISTORY, THERMOS_CUP_INVENTORY),
]

CASE_TEMPLATE_BY_NAME = {
    dataset["template"]["name"]: dataset for dataset in CASE_TEMPLATE_DATASETS
}
