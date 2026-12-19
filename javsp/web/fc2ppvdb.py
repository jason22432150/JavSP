"""從 FC2CMADB（原 FC2PPVDB）抓取資料。

站點為 Laravel + Inertia SPA，作品資料在 ``data-page`` JSON 中。
女優等欄位為登入後的 deferred props，因此爬蟲會先以 .env 帳密登入。
登入頁有 Cloudflare Turnstile；若密碼登入失敗，可改設 ``FC2CMADB_SESSION``。
"""
from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, List, Optional
from urllib.parse import unquote

import requests

from javsp.web.base import read_proxy
from javsp.web.exceptions import *
from javsp.lib import strftime_to_minutes
from javsp.datatype import MovieInfo
from javsp.cookies import load_cookies_json
from javsp.output.levels import log_success


logger = logging.getLogger(__name__)
base_url = 'https://fc2cmadb.com'

# 與專案根目錄的 cookies/javbus_cookie.json 慣例一致
DEFAULT_COOKIE_PATH = 'cookies/fc2cmadb_cookie.json'

_INERTIA_PAGE_RE = re.compile(
    r'<script[^>]*data-page=["\']app["\'][^>]*>(.*?)</script>',
    re.DOTALL,
)
_session: Optional[requests.Session] = None
_logged_in = False


def _project_root() -> Path:
    """回傳專案根目錄（含 pyproject.toml / .env）。"""
    return Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path | None = None) -> None:
    """簡易載入 .env（不覆蓋已存在的環境變數）。"""
    env_path = path or (_project_root() / '.env')
    if not env_path.is_file():
        return
    try:
        text = env_path.read_text(encoding='utf-8')
    except OSError as e:
        logger.warning('無法讀取 .env: %s', e)
        return
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, _, value = line.partition('=')
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, value)


def _extract_inertia_payload(resp: requests.Response) -> dict[str, Any]:
    """從 Inertia JSON 回應或 HTML 內嵌 data-page 取出頁面 payload。"""
    ctype = (resp.headers.get('Content-Type') or '').lower()
    if 'application/json' in ctype:
        return resp.json()
    match = _INERTIA_PAGE_RE.search(resp.text)
    if not match:
        raise WebsiteError(f'fc2ppvdb: 無法解析 Inertia 頁面資料: {resp.url}')
    return json.loads(match.group(1))


def _inertia_version(payload: dict[str, Any] | None) -> str | None:
    if not payload:
        return None
    return payload.get('version')


def _new_session() -> requests.Session:
    """建立帶預設 Headers / Proxy 的 Session。"""
    session = requests.Session()
    session.headers.update({
        'User-Agent': (
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
            'AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/115.0.0.0 Safari/537.36'
        ),
        'Accept': 'text/html, application/xhtml+xml',
        'Accept-Language': 'ja,en-US;q=0.9,en;q=0.8',
    })
    proxies = read_proxy()
    if proxies:
        session.proxies.update(proxies)
    return session


def _apply_session_cookie(session: requests.Session, value: str) -> None:
    """寫入 fc2cmadb-session Cookie。"""
    session.cookies.set(
        'fc2cmadb-session',
        value,
        domain='.fc2cmadb.com',
        path='/',
    )


def _is_authenticated(payload: dict[str, Any]) -> bool:
    """判斷 Inertia props 是否已登入。"""
    props = payload.get('props') or {}
    auth = props.get('auth') or {}
    user = auth.get('user')
    return bool(user and user.get('id'))


def _probe_auth(session: requests.Session) -> bool:
    """探測目前 Session 是否已登入（不帶 X-Inertia，避免 409）。"""
    probe = session.get(
        f'{base_url}/dashboard',
        timeout=30,
        allow_redirects=True,
    )
    if '/login' in probe.url:
        return False
    try:
        return _is_authenticated(_extract_inertia_payload(probe))
    except (WebsiteError, json.JSONDecodeError, ValueError):
        return False


def _login_with_password(session: requests.Session, email: str, password: str) -> bool:
    """以帳密嘗試登入。成功回傳 True；CAPTCHA / 驗證失敗回傳 False。"""
    session.get(f'{base_url}/sanctum/csrf-cookie', timeout=30)
    login_resp = session.get(f'{base_url}/login', timeout=30)
    login_resp.raise_for_status()
    login_page = _extract_inertia_payload(login_resp)
    version = _inertia_version(login_page)

    xsrf = session.cookies.get('XSRF-TOKEN')
    if not xsrf:
        raise CredentialError('fc2ppvdb: 缺少 XSRF-TOKEN，無法登入')
    xsrf_token = unquote(xsrf)

    headers = {
        'X-XSRF-TOKEN': xsrf_token,
        'X-Inertia': 'true',
        'X-Requested-With': 'XMLHttpRequest',
        'Content-Type': 'application/json',
        'Origin': base_url,
        'Referer': f'{base_url}/login',
        'Accept': 'text/html, application/xhtml+xml',
    }
    if version:
        headers['X-Inertia-Version'] = version

    # 站點登入表單含 Turnstile token；無 token 時通常會失敗，仍先嘗試帳密
    payload = {
        'email': email,
        'password': password,
        'remember': True,
    }
    session.post(
        f'{base_url}/login',
        json=payload,
        headers=headers,
        timeout=30,
        allow_redirects=True,
    )
    return _probe_auth(session)

def _ensure_session() -> requests.Session:
    """取得共用 Session；優先登入，CAPTCHA 擋下時退回訪客模式。"""
    global _session, _logged_in
    if _session is not None:
        return _session

    _load_dotenv()
    session = _new_session()

    # 1) 環境變數中的 session cookie
    session_cookie = os.environ.get('FC2CMADB_SESSION', '').strip()
    if session_cookie:
        _apply_session_cookie(session, session_cookie)
        logger.debug('fc2ppvdb: 使用 FC2CMADB_SESSION Cookie')

    # 2) Cookie JSON 檔
    file_cookies = load_cookies_json(DEFAULT_COOKIE_PATH)
    if file_cookies:
        session.cookies.update(file_cookies)
        logger.debug('fc2ppvdb: 已載入 %s', DEFAULT_COOKIE_PATH)

    if _probe_auth(session):
        _session = session
        _logged_in = True
        log_success(logger, 'fc2ppvdb: 已以既有 Cookie 登入')
        return session

    # 3) 帳密登入（站點有 Turnstile，純 requests 常會失敗）
    email = os.environ.get('FC2CMADB_EMAIL', '').strip()
    password = os.environ.get('FC2CMADB_PASSWORD', '').strip()
    if email and password:
        if _login_with_password(session, email, password):
            _session = session
            _logged_in = True
            log_success(logger, 'fc2ppvdb: 帳密登入成功')
            return session
        logger.warning(
            'fc2ppvdb: requests 帳密登入失敗（多半是 Turnstile CAPTCHA）'
        )
        # 4) 以 ChromeDriver 開啟瀏覽器登入並匯出 Cookie
        use_chrome = os.environ.get('FC2CMADB_USE_CHROME', '1').strip().lower()
        if use_chrome not in ('0', 'false', 'no'):
            try:
                from javsp.web.fc2cmadb_login import login_and_export_cookies
                cookie_map = login_and_export_cookies(email=email, password=password)
                session = _new_session()
                session.cookies.update(cookie_map)
                if _probe_auth(session):
                    _session = session
                    _logged_in = True
                    log_success(logger, 'fc2ppvdb: ChromeDriver 登入成功')
                    return session
            except Exception as e:
                logger.warning('fc2ppvdb: ChromeDriver 登入失敗: %s', e)
                logger.debug(e, exc_info=True)

        logger.warning(
            'fc2ppvdb: 將以訪客模式抓取基本欄位；女優等需登入資料會缺失。'
            '也可手動執行: python -m javsp.web.fc2cmadb_login'
        )
        session = _new_session()
    else:
        logger.warning(
            'fc2ppvdb: 未設定 FC2CMADB_EMAIL / FC2CMADB_PASSWORD，以訪客模式抓取'
        )

    _session = session
    _logged_in = False
    return session


def _fetch_article_payload(session: requests.Session, fc2_id: str) -> dict[str, Any]:
    """取得作品頁 Inertia props（含登入後 deferred 的 actresses）。

    首次請求不帶 ``X-Inertia``，避免缺少 Version 時回 409；改從 HTML 內嵌 JSON 解析。
    """
    url = f'{base_url}/articles/{fc2_id}'
    resp = session.get(url, timeout=30, allow_redirects=True)
    if resp.status_code == 404:
        raise MovieNotFoundError(__name__, f'FC2-{fc2_id}')
    if resp.status_code == 429:
        raise SiteBlocked('fc2ppvdb: 觸發速率限制 (HTTP 429)，請稍後再試')
    if '/login' in resp.url:
        raise CredentialError('fc2ppvdb: 存取作品頁被導向登入')

    page = _extract_inertia_payload(resp)
    if page.get('component') == 'Error' or (page.get('props') or {}).get('status') == 404:
        raise MovieNotFoundError(__name__, f'FC2-{fc2_id}')

    props = page.get('props') or {}
    article = props.get('article')
    if not article:
        raise MovieNotFoundError(__name__, f'FC2-{fc2_id}')

    # 女優為 deferred prop：登入後再發 partial 請求（需帶 Inertia Version）
    actresses = props.get('actresses')
    if actresses is None and _is_authenticated(page):
        version = _inertia_version(page)
        partial_headers = {
            'X-Inertia': 'true',
            'X-Requested-With': 'XMLHttpRequest',
            'Accept': 'text/html, application/xhtml+xml',
            'Referer': url,
            'X-Inertia-Partial-Data': 'actresses',
            'X-Inertia-Partial-Component': page.get('component') or 'Articles/Show',
        }
        if version:
            partial_headers['X-Inertia-Version'] = version
        partial = session.get(url, headers=partial_headers, timeout=30)
        try:
            partial_page = _extract_inertia_payload(partial)
            actresses = (partial_page.get('props') or {}).get('actresses')
        except (WebsiteError, json.JSONDecodeError, ValueError) as e:
            logger.debug('fc2ppvdb: 取得 actresses deferred props 失敗: %s', e)

    return {
        'url': url,
        'article': article,
        'actresses': actresses or [],
    }


def _prefer_larger_cover(url: str | None) -> str | None:
    """FC2 縮圖路徑含 w276 時，嘗試換成較大尺寸。"""
    if not url:
        return None
    return url.replace('/w276/', '/w1200/')


def get_list_first(items: List | None):
    """回傳 list 第一個元素，空則 None。"""
    return items[0] if items else None


def parse_data(movie: MovieInfo):
    """解析指定番号的影片資料。"""
    id_uc = movie.dvdid.upper()
    if not id_uc.startswith('FC2-'):
        raise ValueError('Invalid FC2 number: ' + movie.dvdid)
    fc2_id = id_uc.replace('FC2-', '')

    session = _ensure_session()
    data = _fetch_article_payload(session, fc2_id)
    article = data['article']
    actresses = data['actresses']

    if article.get('not_found'):
        raise MovieNotFoundError(__name__, id_uc)

    title = article.get('title')
    duration_str = article.get('duration')
    publish_date = article.get('release_date')
    writer = article.get('writer') or {}
    publisher = writer.get('name') if isinstance(writer, dict) else None
    tags = article.get('tags') or []
    genre = [t.get('name') for t in tags if isinstance(t, dict) and t.get('name')]
    actress = [
        a.get('name') for a in actresses
        if isinstance(a, dict) and a.get('name')
    ]

    censored = article.get('censored')
    if censored == '無':
        uncensored = True
    elif censored == '有':
        uncensored = False
    else:
        uncensored = None

    cover = _prefer_larger_cover(article.get('image_url'))
    # 預覽影片：部分作品在 affiliate_links 中
    preview_video = None
    for link in article.get('affiliate_links') or []:
        if not isinstance(link, dict):
            continue
        href = link.get('url') or link.get('href') or link.get('link')
        label = str(link.get('name') or link.get('title') or '')
        if href and ('サンプル' in label or 'sample' in label.lower() or 'preview' in label.lower()):
            preview_video = href
            break
        if href and preview_video is None:
            preview_video = href

    movie.dvdid = id_uc
    movie.url = data['url']
    movie.title = title
    movie.genre = genre or None
    movie.actress = actress or None
    if duration_str:
        try:
            movie.duration = str(strftime_to_minutes(duration_str))
        except ValueError:
            logger.debug('fc2ppvdb: 無法解析時長 %r', duration_str)
    movie.publish_date = publish_date
    movie.publisher = publisher
    movie.uncensored = uncensored
    movie.preview_pics = None
    movie.preview_video = preview_video
    movie.cover = cover


if __name__ == "__main__":
    import pretty_errors
    pretty_errors.configure(display_link=True)
    logger.root.handlers[1].level = logging.DEBUG

    movie = MovieInfo('FC2-4497837')
    try:
        parse_data(movie)
        print(movie)
    except CrawlerError as e:
        logger.error(e, exc_info=1)
