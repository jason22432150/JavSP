"""Resolve local scan directories without importing network or GUI code eagerly."""
import logging
import os
import platform
from pathlib import Path

logger = logging.getLogger(__name__)


def select_folder(default_dir=''):
    """Open the optional GUI picker; release GUI resources on all paths."""
    try:
        from tkinter import filedialog, Tk, TclError
    except ImportError:
        logger.error('無法開啟視窗，請透過設定檔或命令列指定掃描路徑')
        return None

    window = None
    try:
        window = Tk()
        window.withdraw()
        path = filedialog.askdirectory(initialdir=default_dir, parent=window)
        return os.path.normpath(path) if path else None
    except TclError as exc:
        logger.warning('無法開啟資料夾選擇視窗: %s', exc)
        return None
    finally:
        if window is not None:
            try:
                window.destroy()
            except TclError:
                logger.debug('資料夾選擇視窗已關閉')


def _resolve_directory(value):
    if not value:
        return None
    try:
        path = Path(value).expanduser().resolve(strict=True)
        if path.is_dir():
            return str(path)
    except (OSError, RuntimeError, ValueError):
        pass
    logger.error('無效的掃描資料夾: %s', value)
    return None


def get_scan_dir(cfg_scan_dir: Path | None) -> str | None:
    """Return an existing absolute directory before the caller changes cwd."""
    if cfg_scan_dir is not None:
        return _resolve_directory(cfg_scan_dir)
    if platform.system().lower() == 'windows':
        root = select_folder()
    else:
        from javsp.prompt import prompt
        root = prompt('請輸入要整理的資料夾路徑: ', '要整理的資料夾')
    return _resolve_directory(root)
