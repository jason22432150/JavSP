"""Formatting of session reports, independent of the CLI entry point."""
from dataclasses import dataclass
from typing import List, Tuple

from colorama import Fore, Style


@dataclass
class CrawlerAttemptReport:
    """單一抓取器（站點模組）的嘗試結果，供終端摘要顯示。"""

    site: str
    success: bool
    detail: str = ''


def format_crawl_failure_for_excel(reports: List[CrawlerAttemptReport]) -> str:
    """彙整各站失敗說明，供 Excel「失敗原因」儲存格使用（過長則截斷）。"""
    max_total = 500
    max_each = 120
    bad = [r for r in reports if not r.success]
    if not bad:
        return '未取得資料（無站點失敗細節）'
    parts = []
    for r in bad:
        d = (r.detail or '').strip()
        if len(d) > max_each:
            d = d[: max_each - 3] + '...'
        if d:
            parts.append(f'{r.site}: {d}')
        else:
            parts.append(r.site)
    out = '; '.join(parts)
    if len(out) > max_total:
        out = out[: max_total - 3] + '...'
    return out


def print_crawl_session_summary(
    session: List[Tuple[str, str, List[CrawlerAttemptReport]]],
) -> None:
    """於程式結束整理流程時，在終端印出每部片、各抓取模組的成功／失敗摘要。"""
    if not session:
        return
    sep = '=' * 72
    print()
    print(sep)
    print('抓取結果摘要（各站並發；模組名對應 config 中 crawler.selection）')
    print(sep)
    for dvd_label, data_src, reports in session:
        print(f'\n• 番號 / 識別: {dvd_label}    （data_src={data_src}）')
        ok_sites = [r for r in reports if r.success]
        bad_sites = [r for r in reports if not r.success]
        if ok_sites:
            print('  【成功】有抓到資料：')
            for r in ok_sites:
                if r.detail:
                    disp = r.detail if len(r.detail) <= 100 else r.detail[:97] + '...'
                    print(f'    {Fore.GREEN}- {r.site}:{Style.RESET_ALL} {disp}')
                else:
                    print(f'    {Fore.GREEN}- {r.site}{Style.RESET_ALL}')
        if bad_sites:
            print('  【失敗】：')
            for r in bad_sites:
                print(f'    {Fore.RED}- {r.site}:{Style.RESET_ALL} {r.detail}')
        if not ok_sites and not bad_sites:
            print('  （無抓取站紀錄）')
    print()
    print(sep)
    print()
