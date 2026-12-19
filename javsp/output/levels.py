"""自訂 log 層級：SUCCESS。

標準 logging 只有 DEBUG/INFO/WARNING/ERROR/CRITICAL。為了讓「流程成功完成」的訊息
能與一般進度（INFO）區分，新增 SUCCESS，數值介於 INFO(20) 與 WARNING(30) 之間：

* ``normal`` / ``verbose`` 模式（門檻 INFO）會顯示。
* ``quiet`` 模式（門檻 WARNING）不顯示，維持「只看警告與錯誤」的語意。
* 檔案日誌（門檻 DEBUG）會以 ``[SUCCESS]`` 寫入，而不是 ``Level 25``。

層級名稱登記是 ``logging`` 的全域狀態，但 ``addLevelName`` 為冪等操作，重複 import 無副作用。
"""
from __future__ import annotations

import logging

SUCCESS = 25
logging.addLevelName(SUCCESS, 'SUCCESS')


def log_success(logger: logging.Logger, msg: str, *args, **kwargs) -> None:
    """以 SUCCESS 層級記錄訊息，用法同 ``logger.info``。

    刻意使用函式而非替 ``logging.Logger`` 動態加 ``success`` 方法，
    避免修改標準函式庫類別，也讓靜態檢查工具能辨識。
    ``stacklevel`` 預設補償此包裝層，讓檔名、行號指向真正的呼叫端。
    """
    if logger.isEnabledFor(SUCCESS):
        kwargs.setdefault('stacklevel', 2)
        logger.log(SUCCESS, msg, *args, **kwargs)
