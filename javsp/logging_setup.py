"""File logging configuration, independent of CLI initialization."""
import logging
import os
from logging.handlers import RotatingFileHandler

from javsp.output import levels  # noqa: F401  匯入即登記 SUCCESS 名稱，讓檔案日誌顯示 [SUCCESS]
from javsp.output.sanitize import RedactingFormatter, SafeHandlerErrors

LOG_MAX_BYTES = 10 * 1024 * 1024
LOG_BACKUP_COUNT = 5


class SafeRotatingFileHandler(SafeHandlerErrors, RotatingFileHandler):
    pass


# selenium 的 DEBUG log 會原文印出 send_keys 內容（含帳號密碼），不可隨 root 一起降到 DEBUG
NOISY_THIRD_PARTY_LOGGERS = ('selenium', 'urllib3')


def setup_file_logging(log_name: str = 'JavSP.log') -> str:
    """將 root logger 的檔案輸出寫入 JavSP.log（執行時 cwd 的絕對路徑）。

    須在 ``os.chdir`` 到掃描目錄之前呼叫，使日誌落在啟動目錄（與 Issue 模板約定一致）。
    回傳寫入的絕對路徑。
    """
    log_path = os.path.abspath(log_name)
    root = logging.getLogger()
    # Apply safe levels even if a matching file handler already exists.
    for name in NOISY_THIRD_PARTY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    # 避免重複加入相同路徑的 FileHandler（例如測試重複呼叫）
    for h in root.handlers:
        if isinstance(h, logging.FileHandler):
            try:
                if os.path.abspath(getattr(h, 'baseFilename', '')) == log_path:
                    return log_path
            except OSError:
                pass

    if not root.handlers:
        logging.basicConfig(level=logging.INFO)
        for handler in root.handlers:
            handler.setFormatter(RedactingFormatter('%(levelname)s:%(name)s:%(message)s'))

    file_handler = SafeRotatingFileHandler(log_path, maxBytes=LOG_MAX_BYTES,
                                           backupCount=LOG_BACKUP_COUNT,
                                           encoding='utf-8', errors='backslashreplace')
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        RedactingFormatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s')
    )
    root.addHandler(file_handler)
    if root.level > logging.DEBUG or root.level == logging.NOTSET:
        root.setLevel(logging.DEBUG)
    return log_path


def setup_console_logging(console, mode='normal', *, coordinate_progress=False):
    """Replace the default terminal handler only; preserve file logging."""
    from javsp.output.console import ConsoleHandler

    root = logging.getLogger()
    for handler in root.handlers[:]:
        if type(handler) is logging.StreamHandler or isinstance(handler, ConsoleHandler):
            root.removeHandler(handler)
            handler.close()
    handler = ConsoleHandler(console, mode, coordinate_progress=coordinate_progress)
    root.addHandler(handler)
    return handler
