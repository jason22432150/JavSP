import json
from pathlib import Path

def load_cookies_json(path: str) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, list):
        return {item["name"]: item["value"] for item in data if "name" in item and "value" in item}
    if isinstance(data, dict):
        return data
    return {}

# javbus_cookies = load_cookies_json("/path/to/your/export.json")