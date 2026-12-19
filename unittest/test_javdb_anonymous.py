"""JavDB 未登入模式的離線測試：搜尋限流冷卻與 FC2 詳情頁退回搜尋卡片。"""
from types import SimpleNamespace

import lxml.html
import pytest

from javsp.datatype import MovieInfo
from javsp.web import javdb
from javsp.web.exceptions import CredentialError, SiteBlocked

SEARCH_HTML = """
<html><body>
<a class="box" href="https://javdb.com/v/9DKwyE" title="FC2 卡片標題">
  <div class="cover"><img src="https://c0.jdbstatic.com/covers/9d/9DKwyE.jpg"></div>
  <div class="video-title"><strong>FC2-4078787</strong> 卡片標題</div>
  <div class="score"><span class="value"><span class="score-stars"></span>4.5分, 由10人評價</span></div>
  <div class="meta">
    2024-06-01
  </div>
</a>
</body></html>
"""


class FakeRequest:
    """依 URL 回傳預先設定的回應，並記錄呼叫次數。"""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []
        self.cookies = {}

    def get(self, url, delay_raise=False):
        self.calls.append(url)
        for key, factory in self.routes.items():
            if key in url:
                return factory(url)
        raise AssertionError(f'未預期的請求: {url}')

    def head(self, url):
        return SimpleNamespace(status_code=200)


def redirect_to_login(url):
    return SimpleNamespace(status_code=200, history=[object()], url='https://javdb.com/login', text='')


def ok_html(text):
    def factory(url):
        return SimpleNamespace(status_code=200, history=[], url=url, text=text, encoding='utf-8')
    return factory


@pytest.fixture(autouse=True)
def anonymous(monkeypatch):
    """模擬沒有任何瀏覽器 Cookies、且冷卻狀態歸零。"""
    monkeypatch.setattr(javdb, 'cookies_pool', [], raising=False)
    monkeypatch.setattr(javdb, '_search_blocked_until', 0.0)
    monkeypatch.setattr(javdb, 'base_url', 'https://javdb.com')


def test_search_redirect_starts_cooldown_and_skips_later_requests(monkeypatch):
    fake = FakeRequest({'/search': redirect_to_login})
    monkeypatch.setattr(javdb, 'request', fake)

    with pytest.raises(SiteBlocked, match='搜尋次數已達上限'):
        javdb.parse_data(MovieInfo('SSIS-001'))
    assert javdb._search_blocked_until > 0

    with pytest.raises(SiteBlocked, match='冷卻中'):
        javdb.parse_data(MovieInfo('SSIS-002'))
    assert len(fake.calls) == 1, '冷卻期間不應再發出搜尋請求'


def test_cooldown_expires(monkeypatch):
    fake = FakeRequest({'/search': ok_html('<html><body></body></html>')})
    monkeypatch.setattr(javdb, 'request', fake)
    monkeypatch.setattr(javdb, '_search_blocked_until', 1.0)  # 早已過期

    with pytest.raises(javdb.MovieNotFoundError):
        javdb.parse_data(MovieInfo('SSIS-001'))
    assert len(fake.calls) == 1


def test_detail_redirect_raises_credential_error(monkeypatch):
    monkeypatch.setattr(javdb, 'request', FakeRequest({'/v/': redirect_to_login}))

    with pytest.raises(CredentialError):
        javdb.get_html_wrapper('https://javdb.com/v/9DKwyE')
    assert javdb._search_blocked_until == 0.0, '詳情頁需登入不應觸發搜尋冷卻'


def test_fc2_detail_login_falls_back_to_search_card(monkeypatch):
    monkeypatch.setattr(javdb, 'request', FakeRequest({
        '/search': ok_html(SEARCH_HTML),
        '/v/': redirect_to_login,
    }))

    movie = MovieInfo('FC2-4078787')
    javdb.parse_data(movie)

    assert movie.url == 'https://javdb.com/v/9DKwyE'
    assert movie.title == 'FC2 卡片標題'
    assert movie.cover == 'https://c0.jdbstatic.com/covers/9d/9DKwyE.jpg'
    assert movie.score == '9.00'
    assert movie.publish_date == '2024-06-01'


def test_parse_actress_anonymous_class_marker():
    """未登入頁面：只有 actor-female 是女優，無標記者為男優。"""
    span = lxml.html.fragment_fromstring(
        '<span class="value"><a class="actor-female" href="/actors/A5yq">葵つかさ</a>, '
        '<a class="actor-female" href="/actors/AGR0">乙白さやか</a>, <a href="/actors/8VNb9">平田司</a></span>'
    )
    assert javdb.parse_actress(span) == ['葵つかさ', '乙白さやか']


def test_parse_actress_logged_in_symbols():
    """已登入頁面：依 ♀/♂ 符號判斷，無符號者保守視為女優。"""
    span = lxml.html.fragment_fromstring(
        '<span class="value"><a href="/actors/a">女優A</a><strong class="symbol female">♀</strong>'
        '<a href="/actors/b">男優B</a><strong class="symbol male">♂</strong>'
        '<a href="/actors/c">不明C</a></span>'
    )
    assert javdb.parse_actress(span) == ['女優A', '不明C']
