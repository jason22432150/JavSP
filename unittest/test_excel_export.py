"""excel_export：列資料與排序邏輯測試。"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from javsp.datatype import Movie, MovieInfo
from javsp.excel_export import ScrapeExcelRecord, record_to_row, sort_scrape_rows
from javsp.config import ExcelSortOrder


def _movie_with_info(
    dvdid: str,
    *,
    title: str = 'T',
    publish_date: str = '',
    score: str = '',
) -> Movie:
    m = Movie(dvdid)
    m.info = MovieInfo(dvdid)
    m.info.title = title
    m.info.publish_date = publish_date
    m.info.score = score
    m.data_src = 'normal'
    m.save_dir = '/tmp/x'
    m.nfo_file = '/tmp/x/a.nfo'
    return m


def test_record_to_row_success():
    m = _movie_with_info('ABC-123', title='你好', publish_date='2020-01-02', score='8.5')
    m.info.actress = ['A', 'B']
    m.info.url = 'https://example.com/x'
    row = record_to_row(ScrapeExcelRecord(m, True, ''))
    assert row['scrape_success'] == '是'
    assert row['fail_reason'] == ''
    assert row['num'] == 'ABC-123'
    assert row['title'] == '你好'
    assert row['publish_date'] == '2020-01-02'
    assert row['score'] == '8.5'
    assert row['actress'] == 'A,B'
    assert row['url'] == 'https://example.com/x'


def test_record_to_row_fail_without_info():
    m = Movie('XYZ-999')
    m.data_src = 'normal'
    row = record_to_row(
        ScrapeExcelRecord(m, False, 'javbus: 站上未找到此番號')
    )
    assert row['scrape_success'] == '否'
    assert 'javbus' in row['fail_reason']
    assert row['num'] == 'XYZ-999'
    assert row['title'] == ''


def test_sort_publish_date_desc_empty_last():
    rows = [
        {'publish_date': '', 'num': 'a'},
        {'publish_date': '2024-01-01', 'num': 'b'},
        {'publish_date': '2020-01-01', 'num': 'c'},
    ]
    out = sort_scrape_rows(rows, 'publish_date', ExcelSortOrder.desc)
    assert [r['num'] for r in out] == ['b', 'c', 'a']


def test_sort_publish_date_asc_empty_last():
    rows = [
        {'publish_date': '2024-01-01', 'num': 'a'},
        {'publish_date': '', 'num': 'b'},
        {'publish_date': '2020-01-01', 'num': 'c'},
    ]
    out = sort_scrape_rows(rows, 'publish_date', ExcelSortOrder.asc)
    assert [r['num'] for r in out] == ['c', 'a', 'b']


def test_sort_score_desc():
    rows = [
        {'score': '7', 'num': 'a'},
        {'score': '', 'num': 'b'},
        {'score': '9.5', 'num': 'c'},
    ]
    out = sort_scrape_rows(rows, 'score', ExcelSortOrder.desc)
    assert [r['num'] for r in out] == ['c', 'a', 'b']


def test_sort_scrape_success_desc():
    rows = [
        {'scrape_success': '是', 'num': 'a'},
        {'scrape_success': '否', 'num': 'b'},
    ]
    out = sort_scrape_rows(rows, 'scrape_success', ExcelSortOrder.desc)
    assert [r['num'] for r in out] == ['a', 'b']


def test_sort_scrape_success_asc():
    rows = [
        {'scrape_success': '是', 'num': 'a'},
        {'scrape_success': '否', 'num': 'b'},
    ]
    out = sort_scrape_rows(rows, 'scrape_success', ExcelSortOrder.asc)
    assert [r['num'] for r in out] == ['b', 'a']
