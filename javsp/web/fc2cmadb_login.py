"""以本機 ChromeDriver 開啟 FC2CMADB、登入並匯出 Cookie。

流程：
1. 使用 ``chromedriver/chromedriver-win64/chromedriver.exe``
2. 開啟登入頁，填入 ``.env`` 的帳密
3. 若出現 Turnstile CAPTCHA，請在瀏覽器手動完成後點「ログイン」
4. 登入成功後將 Cookie 寫入 ``cookies/fc2cmadb_cookie.json``
"""
from __future__ import annotations

import json
import logging
import os
import random
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

from javsp.chromedriver_manager import ensure_chromedriver
from javsp.web.fc2ppvdb import (
    DEFAULT_COOKIE_PATH,
    _load_dotenv,
    _project_root,
    base_url,
)

logger = logging.getLogger(__name__)

LOGIN_URL = f'{base_url}/login'
LOGIN_WAIT_SECONDS = 180


def _require_selenium():
    """延遲匯入 selenium，未安裝時給出明確錯誤。"""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.wait import WebDriverWait
    except ImportError as e:
        raise ImportError(
            '需要安裝 selenium：請執行 `uv add "selenium>=4.15,<5"`'
        ) from e
    return webdriver, Options, Service, By, EC, WebDriverWait


def _find_chrome_binary() -> Path:
    """尋找 Chrome 執行檔；可用環境變數 ``CHROME_PATH`` 指定。"""
    candidates: list[str] = []
    env_path = os.environ.get('CHROME_PATH', '').strip()
    if env_path:
        candidates.append(env_path)
    for var in ('PROGRAMFILES', 'PROGRAMFILES(X86)', 'LOCALAPPDATA'):
        base = os.environ.get(var)
        if base:
            candidates.append(os.path.join(base, 'Google', 'Chrome', 'Application', 'chrome.exe'))
    which = shutil.which('chrome') or shutil.which('google-chrome')
    if which:
        candidates.append(which)
    for c in candidates:
        if Path(c).is_file():
            return Path(c)
    raise FileNotFoundError('找不到 Chrome，請安裝 Google Chrome 或設定環境變數 CHROME_PATH')


def _find_free_port() -> int:
    """取得本機可用的 remote debugging port。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _launch_plain_chrome(port: int, url: str, headless: bool = False) -> subprocess.Popen:
    """以一般模式啟動 Chrome 並開啟指定網址。

    使用獨立 profile（``cookies/chrome_profile``），登入狀態與信任分數可跨次保留，
    也不會影響使用者日常的 Chrome。
    """
    profile_dir = _project_root() / 'cookies' / 'chrome_profile'
    profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        str(_find_chrome_binary()),
        f'--remote-debugging-port={port}',
        '--remote-debugging-address=127.0.0.1',
        f'--user-data-dir={profile_dir}',
        '--lang=ja-JP',
        '--window-size=1200,900',
        '--no-first-run',
        '--no-default-browser-check',
    ]
    if headless:
        args.append('--headless=new')
    args.append(url)
    return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _wait_debug_port(port: int, timeout: float = 20) -> None:
    """等待 Chrome 的 remote debugging port 可連線。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                return
        except OSError:
            time.sleep(0.3)
    raise TimeoutError(f'Chrome remote debugging port {port} 在 {timeout} 秒內未就緒')


def _stop_process(proc: subprocess.Popen) -> None:
    """結束 Chrome 程序；逾時則強制終止。"""
    if proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _cookie_output_path() -> Path:
    """Cookie 輸出路徑（相對專案根目錄）。"""
    path = Path(DEFAULT_COOKIE_PATH)
    if not path.is_absolute():
        path = _project_root() / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _dismiss_age_gate(driver, By, timeout: float = 5) -> None:
    """若出現年齡確認彈窗則點「18歳以上です」。"""
    try:
        from selenium.webdriver.support.wait import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        wait = WebDriverWait(driver, timeout)
        btn = wait.until(
            EC.element_to_be_clickable(
                (By.XPATH, "//button[contains(., '18歳以上')]")
            )
        )
        btn.click()
        logger.info('已通過年齡確認')
    except Exception:
        logger.debug('未偵測到年齡確認彈窗（可略過）')


def _save_cookies(cookies: list[dict[str, Any]], path: Path) -> Path:
    """將 Selenium cookies 存成 load_cookies_json 可讀的 list 格式。"""
    export = [
        {
            'name': c['name'],
            'value': c['value'],
            'domain': c.get('domain', ''),
            'path': c.get('path', '/'),
            'secure': bool(c.get('secure')),
            'httpOnly': bool(c.get('httpOnly')),
            'expiry': c.get('expiry'),
        }
        for c in cookies
        if c.get('name') and c.get('value') is not None
    ]
    path.write_text(json.dumps(export, ensure_ascii=False, indent=2), encoding='utf-8')
    return path


def _auth_user_id_from_page(driver) -> Any:
    """從 Inertia data-page JSON 讀取已登入使用者 id（未登入為 None）。"""
    try:
        return driver.execute_script(
            """
            const el = document.querySelector('script[data-page="app"]')
                || document.querySelector('script[data-page]');
            if (!el) return null;
            try {
              const data = JSON.parse(el.textContent);
              const user = data && data.props && data.props.auth && data.props.auth.user;
              return user && user.id ? user.id : null;
            } catch (e) {
              return null;
            }
            """
        )
    except Exception:
        return None


def _is_logged_in(driver) -> bool:
    """依 Inertia auth.user 或 URL 判斷是否已登入。"""
    user_id = _auth_user_id_from_page(driver)
    if user_id:
        return True
    url = (driver.current_url or '').lower()
    # 登入成功後通常會離開 /login
    if '/login' in url:
        return False
    # 尚無 data-page 時，以離開登入頁 + 仍在本站作為弱訊號
    return 'fc2cmadb.com' in url and '/login' not in url


def _try_click_login(driver, By) -> None:
    """嘗試點擊ログイン按鈕。"""
    try:
        login_btn = driver.find_element(
            By.XPATH,
            "//button[@type='submit' or contains(., 'ログイン') or contains(., 'Log in')]",
        )
        if login_btn.is_enabled():
            login_btn.click()
            logger.info('已點擊ログイン')
    except Exception as e:
        logger.debug('尚無法點ログイン: %s', e)


def login_and_export_cookies(
    email: str | None = None,
    password: str | None = None,
    wait_seconds: int = LOGIN_WAIT_SECONDS,
    headless: bool = False,
) -> dict[str, str]:
    """開啟 Chrome、登入 FC2CMADB，並匯出 Cookie。

    Returns:
        name→value 的 cookie dict（給 requests 使用）。
    """
    webdriver, Options, Service, By, EC, WebDriverWait = _require_selenium()

    _load_dotenv()
    email = (email or os.environ.get('FC2CMADB_EMAIL', '')).strip()
    password = (password or os.environ.get('FC2CMADB_PASSWORD', '')).strip()
    if not email or not password:
        raise ValueError('請在 .env 設定 FC2CMADB_EMAIL / FC2CMADB_PASSWORD')

    driver_path = ensure_chromedriver()
    if driver_path is None or not Path(driver_path).is_file():
        raise FileNotFoundError(
            '找不到 chromedriver.exe，請確認 chromedriver/chromedriver-win64/'
        )

    # 以一般方式啟動 Chrome（不經 chromedriver），載入登入頁後才讓 Selenium 接上去，
    # 避免 Turnstile 在頁面載入時偵測到 navigator.webdriver 等自動化特徵。
    port = _find_free_port()
    chrome_proc = _launch_plain_chrome(port, LOGIN_URL, headless)

    options = Options()
    options.debugger_address = f'127.0.0.1:{port}'
    service = Service(executable_path=str(driver_path))
    try:
        _wait_debug_port(port)
        # 留時間讓 Turnstile 在「未被自動化控制」的狀態下完成初始化
        time.sleep(random.uniform(3.0, 5.0))
        driver = webdriver.Chrome(service=service, options=options)
    except Exception:
        _stop_process(chrome_proc)
        raise

    try:
        logger.info('已開啟 %s', LOGIN_URL)
        _dismiss_age_gate(driver, By)

        wait = WebDriverWait(driver, 30)
        email_el = wait.until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, 'input[type="email"], input[name="email"], input#email')
            )
        )
        password_el = wait.until(
            EC.presence_of_element_located(
                (By.CSS_SELECTOR, 'input[type="password"], input[name="password"], input#password')
            )
        )

        email_el.clear()
        email_el.send_keys(email)
        password_el.clear()
        password_el.send_keys(password)
        logger.info('已填入帳號密碼，等待 Turnstile / 手動登入（最多 %s 秒）…', wait_seconds)
        print(
            '\n=== FC2CMADB 登入 ===\n'
            '已自動填入帳密。若出現 CAPTCHA，請在瀏覽器完成驗證後點「ログイン」。\n'
            f'腳本會等待最多 {wait_seconds} 秒直到登入成功。\n'
        )

        _try_click_login(driver, By)

        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            if _is_logged_in(driver) and _auth_user_id_from_page(driver):
                break
            # 仍在登入頁時，CAPTCHA 完成後再試點一次
            if '/login' in (driver.current_url or ''):
                _try_click_login(driver, By)
            time.sleep(1.5)
        else:
            raise TimeoutError(
                f'等待 {wait_seconds} 秒仍未登入成功。'
                '請確認 CAPTCHA 已完成並已點ログイン。'
            )

        time.sleep(1)
        cookies = driver.get_cookies()
        out = _cookie_output_path()
        _save_cookies(cookies, out)

        cookie_map = {c['name']: c['value'] for c in cookies}
        logger.info('已匯出 %d 個 Cookie → %s', len(cookies), out)
        print(f'登入成功，Cookie 已寫入: {out}')
        return cookie_map
    finally:
        # debuggerAddress 模式下 driver.quit() 不會關閉瀏覽器，需另行結束程序
        try:
            driver.quit()
        finally:
            _stop_process(chrome_proc)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.INFO,
        format='%(levelname)s %(name)s: %(message)s',
    )
    result = login_and_export_cookies()
    # 不印出 cookie 值，只列名稱
    print('Cookie keys:', sorted(result.keys()))
