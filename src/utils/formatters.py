def format_status(status: str) -> str:
    labels = {
        "not_started": "未开始",
        "draft": "草稿",
        "completed": "已完成",
        "stale": "需更新",
        "risk": "已完成（有风险）",
    }
    return labels.get(status, status)


def format_bool(value: int | bool) -> str:
    return "是" if bool(value) else "否"


def format_quantity(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.0f}"


def format_hours(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.2f}"


def format_percent(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.1f}%"


def format_rate(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value) * 100:,.1f}%"


def format_money(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.2f}"


def format_error(value: float | int | None) -> str:
    if value is None:
        return "-"
    return f"{float(value):,.2f}"
