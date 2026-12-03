"""Bounded human-facing summaries and privacy-minimized session reports."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile

from rich.table import Table
from rich.text import Text

from javsp.output.errors import ERRORS


@dataclass(frozen=True)
class ItemResult:
    index: int
    status: str
    error_code: str = ''


@dataclass(frozen=True)
class SessionSummary:
    total: int
    elapsed_seconds: float
    interrupted: bool
    items: tuple[ItemResult, ...]

    @property
    def succeeded(self):
        return sum(item.status == 'success' for item in self.items)

    @property
    def failed(self):
        return len(self.items) - self.succeeded

    @property
    def remaining(self):
        return self.total - len(self.items)

    @property
    def error_counts(self):
        return Counter(item.error_code for item in self.items if item.status == 'failed')


def build_summary(total, records, elapsed, *, interrupted=False):
    """Use committed result records only; never infer success from progress."""
    if total < 0 or len(records) > total:
        raise ValueError('Invalid session counts')
    items = tuple(
        ItemResult(index, 'success' if record.scrape_success else 'failed',
                   '' if record.scrape_success else
                   record.error_code if record.error_code in ERRORS else 'E9001')
        for index, record in enumerate(records, 1)
    )
    return SessionSummary(total, max(0.0, round(elapsed, 2)), interrupted, items)


def summary_lines(summary):
    status = ('執行中斷' if summary.interrupted else
              '執行結束，部分項目需要處理' if summary.failed or summary.remaining
              else '執行完成')
    lines = [status,
             f'總數：{summary.total}｜成功：{summary.succeeded}｜失敗：{summary.failed}｜未完成：{summary.remaining}',
             f'總耗時：{summary.elapsed_seconds:.2f} 秒']
    for code, count in sorted(summary.error_counts.items(), key=lambda pair: (-pair[1], pair[0])):
        lines.append(f'{code} {ERRORS[code].title}：{count} 次')
    return lines


def render_summary(console, summary):
    """Plain text for redirected output; compact Rich table on a terminal."""
    lines = summary_lines(summary)
    if not console.is_terminal:
        for line in lines:
            console.print(Text(line), soft_wrap=True)
        return
    console.print(Text(lines[0], style='yellow' if summary.failed or summary.remaining or summary.interrupted else 'green'))
    table = Table(show_header=True, expand=False)
    for label in ('總數', '成功', '失敗', '未完成'):
        table.add_column(label, justify='right')
    table.add_row(str(summary.total), Text(str(summary.succeeded), style='green'),
                  Text(str(summary.failed), style='red'), str(summary.remaining))
    console.print(table)
    for line in lines[2:]:
        console.print(Text(line), soft_wrap=True)


def report_contents(summary: SessionSummary) -> dict[str, str]:
    """Canonical report content, also used to verify cleanup candidates."""
    payload = {
        'schema_version': 1,
        'total': summary.total,
        'succeeded': summary.succeeded,
        'failed': summary.failed,
        'remaining': summary.remaining,
        'elapsed_seconds': summary.elapsed_seconds,
        'interrupted': summary.interrupted,
        'errors': dict(summary.error_counts),
        'items': [asdict(item) for item in summary.items],
    }
    errors = ['錯誤清單（項目序號依本次完成紀錄排序）']
    for item in summary.items:
        if item.status == 'failed':
            info = ERRORS[item.error_code]
            errors.append(f'#{item.index} [{info.code}] {info.title}｜建議：{info.advice}')
    if len(errors) == 1:
        errors.append('無失敗紀錄')
    return {
        'summary.txt': '\n'.join(summary_lines(summary)) + '\n',
        'errors.txt': '\n'.join(errors) + '\n',
        'session.json': json.dumps(payload, ensure_ascii=False, indent=2) + '\n',
    }


def write_session_reports(root: Path, summary: SessionSummary) -> Path:
    """Write unique run directory; no source filenames, URLs or raw exception text."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    prefix = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-')
    directory = Path(tempfile.mkdtemp(prefix=prefix, dir=root))
    for name, text in report_contents(summary).items():
        with (directory / name).open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(text)
    return directory
