"""Explicit, conservative cleanup of complete canonical session reports.

No recursive deletion, no traversal of symlinks/reparse points, and no automatic
cleanup during ordinary runs. Intended for a private, inactive report directory.
"""
from dataclasses import dataclass
from datetime import datetime
import json
import math
from pathlib import Path
import re
import stat

from javsp.output.errors import ERRORS
from javsp.output.summary import ItemResult, SessionSummary, report_contents

REPORT_NAMES = frozenset(('summary.txt', 'errors.txt', 'session.json'))
RUN_NAME = re.compile(r'[0-9]{8}T[0-9]{6}Z-[a-z0-9_]{8}')
MAX_REPORT_FILE_BYTES = 8 * 1024 * 1024
DEFAULT_KEEP = 30


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, 'st_file_attributes', 0)
        & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
    )


def _directory(path):
    info = path.lstat()
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError('Report directory is not a regular directory')
    return info


def _stamp(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


@dataclass(frozen=True)
class ReportCandidate:
    name: str
    size: int
    signature: tuple


@dataclass(frozen=True)
class CleanupPlan:
    eligible: int
    skipped: int
    keep: int
    candidates: tuple[ReportCandidate, ...]

    @property
    def bytes_to_remove(self):
        return sum(item.size for item in self.candidates)


def _parse_summary(payload):
    if type(payload) is not dict or payload.get('schema_version') != 1:
        raise ValueError('Unknown report schema')
    total = payload['total']
    elapsed = payload['elapsed_seconds']
    interrupted = payload['interrupted']
    raw = payload['items']
    if (type(total) is not int or total < 0 or type(elapsed) not in (int, float)
            or not math.isfinite(elapsed) or elapsed < 0
            or type(interrupted) is not bool or type(raw) is not list or len(raw) > total):
        raise ValueError('Invalid report metadata')
    items = []
    for index, value in enumerate(raw, 1):
        if type(value) is not dict or type(value.get('index')) is not int or value['index'] != index:
            raise ValueError('Invalid item index')
        status, code = value['status'], value['error_code']
        if (status == 'success' and code == '') or (status == 'failed' and code in ERRORS):
            items.append(ItemResult(index, status, code))
        else:
            raise ValueError('Invalid item status')
    return SessionSummary(total, elapsed, interrupted, tuple(items))


def inspect_report(path):
    """Only recognize exact, unmodified report triplets; fail closed."""
    try:
        if not RUN_NAME.fullmatch(path.name):
            return None
        datetime.strptime(path.name.split('-')[0], '%Y%m%dT%H%M%SZ')
        directory = _directory(path)
        if {child.name for child in path.iterdir()} != REPORT_NAMES:
            return None
        contents, signatures = {}, []
        for name in sorted(REPORT_NAMES):
            file = path / name
            info = file.lstat()
            if (_linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or info.st_size > MAX_REPORT_FILE_BYTES):
                return None
            with file.open('rb') as stream:
                data = stream.read(MAX_REPORT_FILE_BYTES + 1)
            if len(data) != info.st_size or _stamp(file.lstat()) != _stamp(info):
                return None
            contents[name] = data.decode('utf-8')
            signatures.append((name, _stamp(info)))
        parsed = _parse_summary(json.loads(contents['session.json']))
        if contents != report_contents(parsed):
            return None
        return ReportCandidate(path.name, sum(s[1][2] for s in signatures),
                               (_stamp(directory), tuple(signatures)))
    except (OSError, ValueError, KeyError, TypeError, OverflowError):
        return None


def plan_cleanup(root, keep=DEFAULT_KEEP):
    if type(keep) is not int or not 1 <= keep <= 10000:
        raise ValueError('Retention count must be between 1 and 10000')
    root = Path(root)
    try:
        _directory(root)
    except FileNotFoundError:
        return CleanupPlan(0, 0, keep, ())
    valid, skipped = [], 0
    for child in root.iterdir():
        report = inspect_report(child)
        if report is None:
            skipped += 1
        else:
            valid.append(report)
    valid.sort(key=lambda item: item.name, reverse=True)
    return CleanupPlan(len(valid), skipped, keep, tuple(valid[keep:]))


def apply_cleanup(root, plan):
    """Revalidate each candidate; never recursively remove a directory."""
    root = Path(root)
    if not plan.candidates:
        return 0
    _directory(root)
    removed = 0
    for candidate in plan.candidates:
        # The plan can become stale; retain changed entries.
        if not RUN_NAME.fullmatch(candidate.name):
            continue
        directory = root / candidate.name
        if inspect_report(directory) != candidate:
            continue
        for name in sorted(REPORT_NAMES):
            (directory / name).unlink()
        directory.rmdir()
        removed += 1
    return removed


def run_cleanup(console, root, keep=DEFAULT_KEEP, *, apply=False):
    plan = plan_cleanup(root, keep)
    console.print(f'可辨識完整報告：{plan.eligible}｜略過：{plan.skipped}｜保留最新：{plan.keep}')
    console.print(f'預計清理：{len(plan.candidates)} 份｜檔案大小：{plan.bytes_to_remove} bytes')
    for item in plan.candidates:
        console.print(item.name)
    if not apply:
        console.print('僅預覽，未刪除任何檔案。')
        return
    removed = apply_cleanup(root, plan)
    console.print(f'已清理：{removed} 份｜變更後保留：{len(plan.candidates) - removed} 份')
