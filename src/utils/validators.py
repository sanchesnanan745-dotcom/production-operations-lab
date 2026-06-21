def validate_required_text(value: str, field_name: str) -> str | None:
    if not value or not value.strip():
        return f"{field_name}不能为空"
    return None
