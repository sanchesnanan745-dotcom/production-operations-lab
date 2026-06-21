import json
from typing import Any


def dumps_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def loads_json(value: str | None) -> Any:
    if not value:
        return {}
    return json.loads(value)
