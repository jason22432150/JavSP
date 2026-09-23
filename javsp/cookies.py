"""Cookie 檔載入輔助（缺檔或格式異常時回傳空 dict，避免啟動失敗）。"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# javbus 預設 Cookie 路徑（相對執行時 cwd）
DEFAULT_JAVBUS_COOKIE_PATH = 'cookies/javbus_cookie.json'


def load_cookies_json(path: str | Path | None) -> dict[str, Any]:
    """從 JSON 檔載入 Cookie。

    支援兩種格式：
    - 瀏覽器匯出的 list：``[{"name": "...", "value": "..."}, ...]``
    - 直接的 name→value dict

    檔案不存在、無法讀取或格式不符時回傳空 dict，並寫入 debug/warning log。
    """
    if path is None or str(path).strip() == '':
        return {}

    cookie_path = Path(path)
    if not cookie_path.is_file():
        logger.debug('Cookie 檔不存在，略過: %s', cookie_path)
        return {}

    try:
        data = json.loads(cookie_path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as e:
        logger.warning('無法讀取 Cookie 檔 %s: %s', cookie_path, e)
        return {}

    if isinstance(data, list):
        return {
            item['name']: item['value']
            for item in data
            if isinstance(item, dict) and 'name' in item and 'value' in item
        }
    if isinstance(data, dict):
        return data

    logger.warning('Cookie 檔格式不符（需為 list 或 dict）: %s', cookie_path)
    return {}
