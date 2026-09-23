"""Cookie 載入容錯單元測試。"""
import json
from pathlib import Path

from javsp.cookies import load_cookies_json


def test_load_cookies_missing_file_returns_empty(tmp_path: Path):
    """缺檔時應回傳空 dict，不拋例外。"""
    assert load_cookies_json(tmp_path / 'missing.json') == {}


def test_load_cookies_none_or_empty_returns_empty():
    assert load_cookies_json(None) == {}
    assert load_cookies_json('') == {}
    assert load_cookies_json('   ') == {}


def test_load_cookies_list_format(tmp_path: Path):
    path = tmp_path / 'cookies.json'
    path.write_text(
        json.dumps([{'name': 'sid', 'value': 'abc'}, {'name': 'x', 'value': '1'}]),
        encoding='utf-8',
    )
    assert load_cookies_json(path) == {'sid': 'abc', 'x': '1'}


def test_load_cookies_dict_format(tmp_path: Path):
    path = tmp_path / 'cookies.json'
    path.write_text(json.dumps({'a': '1', 'b': '2'}), encoding='utf-8')
    assert load_cookies_json(path) == {'a': '1', 'b': '2'}


def test_load_cookies_invalid_json_returns_empty(tmp_path: Path):
    path = tmp_path / 'bad.json'
    path.write_text('{not-json', encoding='utf-8')
    assert load_cookies_json(path) == {}
