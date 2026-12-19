"""啟動時確保本機 ChromeDriver 為 Chrome for Testing Stable 最新版。

僅在 Windows 處理 ``./chromedriver/chromedriver-win64``：
目錄為空或缺 ``chromedriver.exe``，或本機版本落後於 Stable 時，自動下載並解壓。
"""
from __future__ import annotations

import logging
import platform
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Optional, Tuple
from urllib.request import urlretrieve

import requests
from packaging.version import InvalidVersion, Version

from javsp.lib import resource_path
from javsp.output.levels import log_success

logger = logging.getLogger(__name__)

CFT_LAST_KNOWN_GOOD_URL = (
    'https://googlechromelabs.github.io/chrome-for-testing/'
    'last-known-good-versions-with-downloads.json'
)
PLATFORM_WIN64 = 'win64'
DRIVER_DIR_NAME = 'chromedriver-win64'
DRIVER_EXE_NAME = 'chromedriver.exe'
VERSION_FILE_NAME = 'VERSION'


def _chromedriver_root() -> Path:
    """回傳專案（或打包執行目錄）下的 ``chromedriver`` 目錄。"""
    return Path(resource_path('chromedriver'))


def _driver_dir(root: Optional[Path] = None) -> Path:
    """回傳 ``chromedriver/chromedriver-win64`` 路徑。"""
    return (root or _chromedriver_root()) / DRIVER_DIR_NAME


def _version_file(driver_dir: Path) -> Path:
    return driver_dir / VERSION_FILE_NAME


def _driver_exe(driver_dir: Path) -> Path:
    return driver_dir / DRIVER_EXE_NAME


def _is_dir_empty_or_missing(driver_dir: Path) -> bool:
    """目錄不存在、無內容，或缺少 chromedriver.exe 時視為空。"""
    if not driver_dir.is_dir():
        return True
    try:
        if not any(driver_dir.iterdir()):
            return True
    except OSError:
        return True
    return not _driver_exe(driver_dir).is_file()


def _read_local_version(driver_dir: Path) -> Optional[str]:
    """讀取本機 ChromeDriver 版本（優先 VERSION 檔，其次 ``--version``）。"""
    ver_path = _version_file(driver_dir)
    if ver_path.is_file():
        text = ver_path.read_text(encoding='utf-8').strip()
        if text:
            return text

    exe = _driver_exe(driver_dir)
    if not exe.is_file():
        return None
    try:
        completed = subprocess.run(
            [str(exe), '--version'],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        output = (completed.stdout or completed.stderr or '').strip()
        # 例: ChromeDriver 131.0.6778.85 (revision ...)
        for part in output.split():
            try:
                Version(part)
                return part
            except InvalidVersion:
                continue
    except (OSError, subprocess.SubprocessError) as e:
        logger.debug('無法透過 chromedriver --version 取得版本: %s', e)
    return None


def _fetch_stable_win64() -> Tuple[str, str]:
    """查詢 Chrome for Testing Stable 的 win64 chromedriver 版本與下載 URL。"""
    resp = requests.get(CFT_LAST_KNOWN_GOOD_URL, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    stable = data['channels']['Stable']
    version = stable['version']
    downloads = stable.get('downloads', {}).get('chromedriver') or []
    for item in downloads:
        if item.get('platform') == PLATFORM_WIN64 and item.get('url'):
            return version, item['url']
    raise RuntimeError('Chrome for Testing API 未提供 win64 chromedriver 下載連結')


def _needs_download(driver_dir: Path, latest_version: str) -> bool:
    """目錄為空或本機版本不是最新 Stable 時需要下載。"""
    if _is_dir_empty_or_missing(driver_dir):
        return True
    local = _read_local_version(driver_dir)
    if not local:
        return True
    try:
        return Version(local) != Version(latest_version)
    except InvalidVersion:
        return local != latest_version


def _download_and_extract(url: str, root: Path, version: str) -> None:
    """下載 zip 並解壓到 ``chromedriver/``，寫入 VERSION。"""
    root.mkdir(parents=True, exist_ok=True)
    driver_dir = _driver_dir(root)

    with tempfile.TemporaryDirectory(prefix='javsp-chromedriver-') as tmp:
        zip_path = Path(tmp) / 'chromedriver-win64.zip'
        logger.info('正在下載 ChromeDriver %s ...', version)
        urlretrieve(url, str(zip_path))

        extract_dir = Path(tmp) / 'extract'
        extract_dir.mkdir()
        with zipfile.ZipFile(zip_path, 'r') as zf:
            zf.extractall(extract_dir)

        # 官方 zip 頂層為 chromedriver-win64/
        extracted = extract_dir / DRIVER_DIR_NAME
        if not extracted.is_dir():
            # 容錯：zip 可能直接放 exe
            candidates = list(extract_dir.rglob(DRIVER_EXE_NAME))
            if not candidates:
                raise RuntimeError('下載的 zip 中找不到 chromedriver.exe')
            extracted = candidates[0].parent

        if driver_dir.exists():
            shutil.rmtree(driver_dir)
        shutil.move(str(extracted), str(driver_dir))

    _version_file(driver_dir).write_text(version + '\n', encoding='utf-8')
    exe = _driver_exe(driver_dir)
    if not exe.is_file():
        raise RuntimeError(f'解壓後找不到 {exe}')
    log_success(logger, 'ChromeDriver 已安裝至 %s（版本 %s）', driver_dir, version)


def ensure_chromedriver() -> Optional[Path]:
    """確保 Windows 本機 chromedriver-win64 為最新 Stable。

    Returns:
        成功時回傳 ``chromedriver.exe`` 路徑；非 Windows 或失敗時回傳 None。
    """
    if platform.system() != 'Windows':
        logger.debug('非 Windows，略過 ChromeDriver 檢查')
        return None

    root = _chromedriver_root()
    driver_dir = _driver_dir(root)

    try:
        latest_version, download_url = _fetch_stable_win64()
    except Exception as e:
        logger.warning('無法查詢最新 ChromeDriver 版本: %s', e)
        logger.debug(e, exc_info=True)
        return _driver_exe(driver_dir) if _driver_exe(driver_dir).is_file() else None

    if not _needs_download(driver_dir, latest_version):
        logger.info('ChromeDriver 已是最新版 %s', latest_version)
        return _driver_exe(driver_dir)

    try:
        _download_and_extract(download_url, root, latest_version)
        return _driver_exe(driver_dir)
    except Exception as e:
        logger.warning('自動下載 ChromeDriver 失敗: %s', e)
        logger.debug(e, exc_info=True)
        return _driver_exe(driver_dir) if _driver_exe(driver_dir).is_file() else None


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    path = ensure_chromedriver()
    print(path or '未安裝 / 非 Windows')
