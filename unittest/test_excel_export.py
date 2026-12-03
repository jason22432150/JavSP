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


def test_invalid_scores_last_in_both_orders():
    rows = [{'score': value} for value in ('bad', '8.5', None, '0', '3', '11')]
    for order, expected in [
        (ExcelSortOrder.asc, ['3', '8.5']),
        (ExcelSortOrder.desc, ['8.5', '3']),
    ]:
        result = sort_scrape_rows(rows, 'score', order)
        assert [row['score'] for row in result] == expected + ['bad', None, '0', '11']


def test_invalid_dates_last_in_both_orders():
    rows = [{'publish_date': value} for value in ('not a date', '2024-01-01', None, '2020-01-01', '2024-02-30')]
    for order, expected in [
        (ExcelSortOrder.asc, ['2020-01-01', '2024-01-01']),
        (ExcelSortOrder.desc, ['2024-01-01', '2020-01-01']),
    ]:
        result = sort_scrape_rows(rows, 'publish_date', order)
        assert [row['publish_date'] for row in result] == expected + ['not a date', None, '2024-02-30']


def _report_config(path):
    from types import SimpleNamespace

    return SimpleNamespace(excel_report=SimpleNamespace(
        enabled=True, output_path=str(path), sheet_name='Report: Test',
        sort_by='num', sort_order=ExcelSortOrder.asc, auto_filter=True,
    ))


def test_workbook_writes_external_text_as_text(tmp_path, monkeypatch):
    from openpyxl import load_workbook
    import javsp.excel_export as exporter

    path = tmp_path / 'report.xlsx'
    monkeypatch.setattr(exporter, 'Cfg', lambda: _report_config(path))
    movie = _movie_with_info('TEST-001', title='=1+1')
    movie.info.producer = 'test\x00value'
    assert exporter.write_scrape_excel([ScrapeExcelRecord(movie, True)]) == str(path)
    wb = load_workbook(path)
    try:
        ws = wb.active
        assert ws.title == 'Report_ Test'
        assert ws['E2'].value == '=1+1'
        assert ws['E2'].data_type == 's'
        assert ws['I2'].value == 'testvalue'
    finally:
        wb.close()


def test_failed_workbook_write_preserves_existing_report(tmp_path, monkeypatch):
    import pytest
    from openpyxl import Workbook
    import javsp.excel_export as exporter

    path = tmp_path / 'report.xlsx'
    path.write_bytes(b'previous report')
    monkeypatch.setattr(exporter, 'Cfg', lambda: _report_config(path))

    def fail_save(self, filename):
        from pathlib import Path
        Path(filename).write_bytes(b'partial')
        raise OSError('simulated write failure')

    monkeypatch.setattr(Workbook, 'save', fail_save)
    with pytest.raises(OSError, match='simulated write failure'):
        exporter.write_scrape_excel([ScrapeExcelRecord(_movie_with_info('TEST-001'), True)])
    assert path.read_bytes() == b'previous report'
    assert list(tmp_path.iterdir()) == [path]
