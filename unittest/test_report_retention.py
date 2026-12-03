"""Offline report retention checks; only synthetic temporary directories."""
import io
import os

import pytest

from javsp.output.console import make_console
from javsp.output.options import parse_output_options
from javsp.output.retention import apply_cleanup, plan_cleanup, run_cleanup
from javsp.output.summary import SessionSummary, write_session_reports


def report(root, name):
    directory = write_session_reports(root, SessionSummary(0, 0.0, False, ()))
    return directory.rename(root / name)


def test_preview_and_apply_keep_newest(tmp_path):
    root = tmp_path / 'reports'
    older = report(root, '20260101T000000Z-aaaaaaaa')
    newest = report(root, '20260102T000000Z-bbbbbbbb')
    stream = io.StringIO()
    run_cleanup(make_console(stream=stream, plain=True), root, 1)
    assert older.exists() and newest.exists()
    assert '未刪除任何檔案' in stream.getvalue()
    plan = plan_cleanup(root, 1)
    assert plan.eligible == 2 and plan.skipped == 0
    assert plan.bytes_to_remove > 0 and len(plan.candidates) == 1
    assert apply_cleanup(root, plan) == 1
    assert not older.exists() and newest.exists()


def test_cleanup_skips_modified_partial_and_unrelated(tmp_path):
    root = tmp_path / 'reports'
    old = report(root, '20260101T000000Z-aaaaaaaa')
    newer = report(root, '20260102T000000Z-bbbbbbbb')
    changed = report(root, '20260103T000000Z-cccccccc')
    partial = report(root, '20260104T000000Z-dddddddd')
    extra = report(root, '20260105T000000Z-eeeeeeee')
    (changed / 'summary.txt').write_text('user edit', encoding='utf-8')
    (partial / 'errors.txt').unlink()
    (extra / 'personal.txt').write_text('keep', encoding='utf-8')
    (root / 'unrelated.txt').write_text('keep', encoding='utf-8')
    plan = plan_cleanup(root, 1)
    assert plan.eligible == 2 and plan.skipped == 4
    assert apply_cleanup(root, plan) == 1
    assert not old.exists() and newer.exists()
    assert all(p.exists() for p in (changed, partial, extra, root / 'unrelated.txt'))


def test_stale_plan_does_not_delete_changed_report(tmp_path):
    root = tmp_path / 'reports'
    older = report(root, '20260101T000000Z-aaaaaaaa')
    report(root, '20260102T000000Z-bbbbbbbb')
    plan = plan_cleanup(root, 1)
    (older / 'errors.txt').write_text('keep this', encoding='utf-8')
    assert apply_cleanup(root, plan) == 0
    assert (older / 'errors.txt').read_text(encoding='utf-8') == 'keep this'


def test_report_symlinks_are_not_followed(tmp_path):
    root = tmp_path / 'reports'
    real = report(root, '20260101T000000Z-aaaaaaaa')
    link = root / '20260102T000000Z-bbbbbbbb'
    try:
        link.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip('Symlink creation not permitted on this runner')
    assert plan_cleanup(root, 1).skipped == 1
    with pytest.raises(ValueError):
        plan_cleanup(link, 1)
    assert real.exists()


def test_report_hardlinks_are_not_removed(tmp_path):
    root = tmp_path / 'reports'
    real = report(root, '20260101T000000Z-aaaaaaaa')
    try:
        os.link(real / 'summary.txt', tmp_path / 'linked.txt')
    except (OSError, NotImplementedError):
        pytest.skip('Hardlink creation not permitted on this runner')
    assert plan_cleanup(root, 1).skipped == 1
    assert real.exists()


def test_missing_root_preview_creates_nothing(tmp_path):
    root = tmp_path / 'reports'
    assert plan_cleanup(root, 1).eligible == 0
    assert not root.exists()


@pytest.mark.parametrize('value', ['0', '-1', '10001', 'not-int'])
def test_invalid_keep_rejected(value):
    with pytest.raises(SystemExit):
        parse_output_options(['--report-cleanup', 'preview', '--report-keep', value])


def test_keep_without_cleanup_and_conflicting_modes_rejected():
    with pytest.raises(SystemExit):
        parse_output_options(['--report-keep', '1'])
    with pytest.raises(SystemExit):
        parse_output_options(['--report-cleanup', 'apply', '--output-demo'])


def test_cleanup_cli_flags():
    options = parse_output_options(['--report-cleanup', 'preview', '--report-keep', '5', '--plain'])
    assert options.report_cleanup == 'preview' and options.report_keep == 5 and options.plain
