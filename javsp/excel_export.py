"""刮削結果匯出為 Excel（openpyxl）。"""
from __future__ import annotations

import logging
import os
import re
import tempfile
from datetime import date
from dataclasses import dataclass
from typing import Any, Dict, List

from javsp.config import Cfg, ExcelSortOrder
from javsp.datatype import Movie
from javsp.output.levels import log_success

logger = logging.getLogger(__name__)


@dataclass
class ScrapeExcelRecord:
    """單部影片在 Excel 報表中的一筆紀錄（含刮削成敗）。"""

    movie: Movie
    scrape_success: bool
    fail_reason: str = ''
    error_code: str = ''  # Internal summary metadata; existing Excel columns unchanged.


# 內部欄位鍵 → （表頭顯示名, 寫入順序）
_EXCEL_COLUMNS: List[tuple[str, str]] = [
    ('num', '番號'),
    ('scrape_success', '是否成功'),
    ('fail_reason', '失敗原因'),
    ('data_src', '資料來源'),
    ('title', '標題'),
    ('publish_date', '發行日期'),
    ('score', '評分'),
    ('actress', '女優'),
    ('producer', '片商'),
    ('publisher', '發行商'),
    ('serial', '系列'),
    ('director', '導演'),
    ('duration', '時長'),
    ('genre', '類型'),
    ('save_dir', '儲存資料夾'),
    ('url', '頁面 URL'),
    ('nfo_file', 'NFO 路徑'),
]


def _join_list(val: Any) -> str:
    if val is None:
        return ''
    if isinstance(val, list):
        return ','.join(str(x) for x in val if x is not None)
    return str(val)


def _empty_row() -> Dict[str, Any]:
    return {k: '' for k, _ in _EXCEL_COLUMNS}


def record_to_row(rec: ScrapeExcelRecord) -> Dict[str, Any]:
    """將單筆紀錄轉成寫入 Excel 的一列字典。"""
    row = _empty_row()
    row['scrape_success'] = '是' if rec.scrape_success else '否'
    row['fail_reason'] = (rec.fail_reason or '').strip() if not rec.scrape_success else ''

    m = rec.movie
    info = m.info
    if info is not None:
        row['num'] = info.dvdid or info.cid or m.dvdid or m.cid or ''
        row['data_src'] = m.data_src or ''
        row['title'] = info.title or ''
        row['publish_date'] = (info.publish_date or '').strip()
        row['score'] = info.score if info.score is not None else ''
        row['actress'] = _join_list(info.actress)
        row['producer'] = info.producer or ''
        row['publisher'] = info.publisher or ''
        row['serial'] = info.serial or ''
        row['director'] = info.director or ''
        row['duration'] = info.duration or ''
        row['genre'] = _join_list(info.genre_norm or info.genre)
        row['save_dir'] = m.save_dir or ''
        row['url'] = info.url or ''
        row['nfo_file'] = m.nfo_file or ''
    else:
        row['num'] = m.dvdid or m.cid or ''
        row['data_src'] = m.data_src or ''
    return row


_SCORE_NUM = re.compile(r'^-?\d+(\.\d+)?$')


def _parse_score(raw: str) -> float | None:
    s = str(raw).strip().replace(',', '.')
    if not _SCORE_NUM.fullmatch(s):
        return None
    score = float(s)
    return score if 0 < score <= 10 else None


def _is_empty_date(val: str) -> bool:
    """無發行日或佔位日期視為空，排序時固定置於最後。"""
    try:
        date.fromisoformat(str(val or '').strip())
        return False
    except ValueError:
        return True


def sort_scrape_rows(
    rows: List[Dict[str, Any]],
    sort_by: str,
    order: ExcelSortOrder,
) -> List[Dict[str, Any]]:
    """依設定欄位排序；日期與評分欄位將空值／無效值置於最後。"""
    if not rows:
        return rows
    descending = order == ExcelSortOrder.desc

    if sort_by == 'scrape_success':
        # 升序：否（失敗）在前；降序：是（成功）在前
        out = list(rows)
        out.sort(key=lambda r: r.get('scrape_success') == '是', reverse=descending)
        return out

    if sort_by == 'publish_date':
        dated = [r for r in rows if not _is_empty_date(str(r.get('publish_date', '')))]
        nodate = [r for r in rows if _is_empty_date(str(r.get('publish_date', '')))]
        dated.sort(key=lambda r: str(r.get('publish_date', '')), reverse=descending)
        return dated + nodate

    if sort_by == 'score':
        scored = []
        nosc = []
        for r in rows:
            score = _parse_score(str(r.get('score', '')))
            if score is None:
                nosc.append(r)
            else:
                scored.append((score, r))
        scored.sort(key=lambda pair: pair[0], reverse=descending)
        return [r for _, r in scored] + nosc

    def str_key(r: Dict[str, Any]) -> str:
        v = r.get(sort_by, '')
        return str(v) if v is not None else ''

    out = list(rows)
    out.sort(key=str_key, reverse=descending)
    return out


def write_scrape_excel(records: List[ScrapeExcelRecord]) -> str | None:
    """
    將本批次處理過的影片紀錄寫入設定中的 xlsx 檔（含刮削失敗列）。

    Returns:
        寫入的絕對路徑；未啟用或無資料時回傳 None。
    """
    cfg = Cfg().excel_report
    if not cfg.enabled:
        return None
    if not records:
        logger.info('Excel 報表：無任何影片紀錄，略過寫入')
        return None

    try:
        from openpyxl import Workbook
        from openpyxl.utils import get_column_letter
    except ImportError as e:
        logger.error('Excel 報表需要 openpyxl，請執行 uv sync 安裝依賴: %s', e)
        return None

    rows = [record_to_row(r) for r in records]
    rows = sort_scrape_rows(rows, cfg.sort_by, cfg.sort_order)

    out_rel = cfg.output_path.strip() or 'JavSP_scrape_report.xlsx'
    out_abs = os.path.abspath(out_rel)
    parent = os.path.dirname(out_abs)
    if parent:
        os.makedirs(parent, exist_ok=True)

    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r'[\\/*?:\[\]\\\\]', '_', cfg.sheet_name or 'Sheet')[:31] or 'Sheet'

    headers = [c[1] for c in _EXCEL_COLUMNS]
    ws.append(headers)

    keys = [c[0] for c in _EXCEL_COLUMNS]
    for row_idx, r in enumerate(rows, start=2):
        for col_idx, k in enumerate(keys, start=1):
            value = r.get(k, '')
            if isinstance(value, str):
                # Strip characters prohibited by the XLSX XML format.
                value = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', value)[:32767]
            cell = ws.cell(row=row_idx, column=col_idx, value=value)
            if isinstance(value, str):
                # Metadata is data, not executable spreadsheet formulas.
                cell.data_type = 's'

    if cfg.auto_filter and ws.max_row >= 1:
        last_col = get_column_letter(len(headers))
        ws.auto_filter.ref = f'A1:{last_col}{ws.max_row}'

    ws.freeze_panes = 'A2'

    for idx, (_, _title) in enumerate(_EXCEL_COLUMNS, start=1):
        letter = get_column_letter(idx)
        ws.column_dimensions[letter].width = min(48, max(10, len(_title) + 2))

    # Write a temporary workbook on the same filesystem before replacing the report.
    fd, temp_path = tempfile.mkstemp(prefix='.javsp-report-', suffix='.xlsx', dir=parent)
    os.close(fd)
    try:
        wb.save(temp_path)
        os.replace(temp_path, out_abs)
    finally:
        wb.close()
        if os.path.exists(temp_path):
            os.unlink(temp_path)
    ok = sum(1 for r in records if r.scrape_success)
    fail = len(records) - ok
    log_success(logger, 'Excel 報表已寫入: %s（共 %s 列，成功 %s、失敗 %s）', out_abs, len(rows), ok, fail)
    return out_abs
