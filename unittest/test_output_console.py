"""Offline terminal rendering tests; no external network or real data."""
import io
import logging

import pytest

from javsp.output.console import ConsoleHandler, make_console, single_line
from javsp.output.levels import SUCCESS, log_success


def render(mode, level, message, *, exc_info=None):
    stream = io.StringIO()
    console = make_console(stream=stream, plain=True)
    logger = logging.Logger('test.module', logging.DEBUG)
    logger.addHandler(ConsoleHandler(console, mode))
    logger.log(level, message, exc_info=exc_info)
    return stream.getvalue()


def test_plain_output_is_literal_and_no_ansi():
    output = render('normal', logging.INFO, '[red]測試[/red] \x1b[31m\nnext')
    assert '[red]測試[/red]' in output
    assert '\x1b' not in output
    assert '\\x1b[31m\\x0anext' in output
    assert 'INFO' in output
    assert 'test.module' not in output


@pytest.mark.parametrize('mode,level,visible', [
    ('quiet', logging.INFO, False),
    ('quiet', logging.WARNING, True),
    ('normal', logging.DEBUG, False),
    ('verbose', logging.INFO, True),
    ('debug', logging.DEBUG, True),
])
def test_output_modes(mode, level, visible):
    output = render(mode, level, 'message')
    assert ('message' in output) is visible
    if visible and mode in ('verbose', 'debug'):
        assert 'test.module' in output


@pytest.mark.parametrize('level,label', [
    (logging.INFO, 'INFO'),
    (SUCCESS, 'SUCCESS'),
    (logging.WARNING, 'WARN'),
    (logging.ERROR, 'ERROR'),
])
def test_each_level_has_distinct_label(level, label):
    output = render('normal', level, 'message')
    assert output.split()[1] == label


def test_success_hidden_in_quiet_but_shown_in_normal():
    assert 'message' not in render('quiet', SUCCESS, 'message')
    assert 'message' in render('normal', SUCCESS, 'message')


def test_log_success_uses_success_level_and_caller_location():
    records = []

    class Collect(logging.Handler):
        def emit(self, record):
            records.append(record)

    logger = logging.Logger('test.success', logging.DEBUG)
    logger.addHandler(Collect())
    log_success(logger, '完成 %s', 'x')
    assert records[0].levelno == SUCCESS
    assert logging.getLevelName(SUCCESS) == 'SUCCESS'
    assert records[0].getMessage() == '完成 x'
    assert records[0].funcName == 'test_log_success_uses_success_level_and_caller_location'


def test_console_exception_shows_type_not_traceback():
    try:
        raise ValueError('private exception details')
    except ValueError:
        output = render('normal', logging.ERROR, 'operation failed', exc_info=True)
    assert 'ValueError' in output
    assert 'private exception details' not in output
    assert 'Traceback' not in output


def test_single_line_escapes_controls():
    assert single_line('a\rb\x85c') == 'a\\x0db\\x85c'


def test_no_color_for_redirected_output():
    console = make_console(stream=io.StringIO())
    assert not console.is_terminal
    assert console.color_system is None


def test_output_options_coexist_with_existing_config_flags():
    from javsp.output.options import parse_output_options
    opts = parse_output_options(['-c', 'config.yml', '--output-mode', 'debug',
                                 '--plain', '--no-color', '--oscanner.input_directory', '/tmp'])
    assert opts.output_mode == 'debug'
    assert opts.plain and opts.no_color


def test_output_options_default():
    from javsp.output.options import parse_output_options
    opts = parse_output_options([])
    assert opts.output_mode == 'normal'
    assert not opts.plain and not opts.no_color


def test_invalid_mode_rejected():
    from javsp.output.options import parse_output_options
    with pytest.raises(SystemExit) as error:
        parse_output_options(['--output-mode', 'invalid'])
    assert error.value.code == 2


def test_console_setup_replaces_default_and_preserves_file(tmp_path, monkeypatch):
    from javsp.logging_setup import setup_console_logging
    root = logging.RootLogger(logging.DEBUG)
    old = logging.StreamHandler(io.StringIO())
    file_handler = logging.FileHandler(tmp_path / 'file.log', encoding='utf-8')
    root.addHandler(old)
    root.addHandler(file_handler)
    monkeypatch.setattr('javsp.logging_setup.logging.getLogger', lambda: root)
    try:
        stream = io.StringIO()
        console = make_console(stream=stream, plain=True)
        setup_console_logging(console, 'normal')
        setup_console_logging(console, 'quiet')
        root.info('file-only')
        root.warning('important')
        file_handler.flush()
        assert old not in root.handlers
        assert len([h for h in root.handlers if isinstance(h, ConsoleHandler)]) == 1
        assert 'file-only' not in stream.getvalue()
        assert 'important' in stream.getvalue()
        assert 'file-only' in (tmp_path / 'file.log').read_text(encoding='utf-8')
    finally:
        for handler in root.handlers[:]:
            root.removeHandler(handler)
            handler.close()


def test_legacy_adapter_import_preserves_builtin_print():
    import builtins
    import importlib
    original = builtins.print
    adapter = importlib.import_module('javsp.print')
    importlib.reload(adapter)
    assert builtins.print is original


def test_explicit_legacy_adapter_preserves_print_parameters():
    from javsp.print import flex_print
    stream = io.StringIO()
    flex_print('a', 'b', sep='|', end='!', file=stream, flush=True)
    assert stream.getvalue() == 'a|b!'


def test_literal_write_line_preserves_stdout_and_escapes_controls(capsys):
    from javsp.output.console import write_line
    write_line('[red]測試[/red]\x1b[2J\nnext')
    write_line()
    output = capsys.readouterr()
    assert output.out == '[red]測試[/red]\\x1b[2J\\x0anext\n\n'
    assert output.err == ''


def test_literal_write_line_coordinates_existing_progress(monkeypatch):
    from contextlib import contextmanager
    from tqdm import tqdm
    from javsp.output.console import write_line
    stream = io.StringIO()
    events = []

    @contextmanager
    def guard(*, file):
        assert file is stream
        events.append('before')
        yield
        events.append('after')

    monkeypatch.setattr(tqdm, 'external_write_mode', guard)
    write_line('message', stream=stream)
    assert events == ['before', 'after']
    assert stream.getvalue() == 'message\n'


def test_main_import_keeps_builtin_print_in_fresh_process():
    import subprocess
    import sys
    result = subprocess.run([sys.executable, '-c',
        'import builtins; original = builtins.print; import javsp.__main__; '
        'import javsp.print; assert builtins.print is original'],
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


def test_batch_progress_counts_only_completed_items():
    from javsp.output.progress import BatchProgress
    stream = io.StringIO()
    progress = BatchProgress(make_console(stream=stream, plain=True), 3)
    progress.start()
    try:
        progress.begin_item(2)
        progress.set_description('step')
        progress.update()
        progress.finish_item(True)
        progress.begin_item(2)
        progress.finish_item(False)
        progress.begin_item(2)
        progress.update()
        assert (progress.completed, progress.succeeded, progress.failed) == (2, 1, 1)
    finally:
        progress.stop()
    assert stream.getvalue() == ''


def test_batch_progress_rejects_double_finish():
    from javsp.output.progress import BatchProgress
    progress = BatchProgress(make_console(stream=io.StringIO(), plain=True), 1)
    progress.begin_item(1)
    progress.finish_item(True)
    with pytest.raises(RuntimeError):
        progress.finish_item(True)
    with pytest.raises(RuntimeError):
        progress.begin_item(1)


def test_batch_progress_uses_shared_console_and_literal_description():
    from rich.console import Console
    from javsp.output.progress import BatchProgress
    stream = io.StringIO()
    console = Console(file=stream, force_terminal=True, color_system=None, width=100)
    progress = BatchProgress(console, 2)
    progress.begin_item(3)
    progress.set_description('[bold]測試[/bold]\x1b[2J')
    with console.capture() as capture:
        console.print(progress._display.get_renderable())
    rendered = capture.get()
    assert '整體進度' in rendered
    assert '[bold]測試[/bold]' in rendered
    assert '\\x1b[2J' in rendered


def test_legacy_progress_sink_preserves_counters(monkeypatch):
    from javsp.output import progress
    from javsp.web.base import DownloadProgressBar
    monkeypatch.setattr(progress, '_legacy_stream', None)
    progress.suppress_legacy_progress()
    with DownloadProgressBar(total=4, miniters=1, mininterval=0) as bar:
        bar.update(2)
        assert bar.n == 2
        assert bar.format_dict['total'] == 4
        assert bar.format_dict['elapsed'] >= 0


@pytest.mark.parametrize('error,expected', [
    (PermissionError('private path'), 'E2001'),
    (FileExistsError('private path'), 'E2002'),
    (FileNotFoundError('private path'), 'E2003'),
    (OSError(__import__('errno').ENOSPC, 'disk full'), 'E2004'),
    (OSError(__import__('errno').EROFS, 'readonly'), 'E2005'),
    (OSError('other'), 'E2006'),
    (RuntimeError('permission denied'), 'E9001'),
])
def test_error_classification_uses_types_not_message(error, expected):
    from javsp.output.errors import classify_error
    assert classify_error(error).code == expected


def test_explicit_step_error_and_fallback():
    from javsp.output.errors import StepFailure, classify_error
    assert classify_error(StepFailure('E4001', 'detail')).code == 'E4001'
    assert classify_error(ValueError('detail'), fallback='E6001').code == 'E6001'
    assert classify_error(PermissionError(), fallback='E6001').code == 'E2001'


def test_friendly_error_does_not_claim_file_integrity():
    from javsp.output.errors import classify_error, format_error
    text = format_error(classify_error(PermissionError('secret path')),
                        stage='寫入檔案', action='停止此項目')
    assert all(part in text for part in ('E2001', '權限不足', '寫入檔案', '建議', '停止此項目'))
    assert 'secret path' not in text
    assert '原始檔案安全' not in text


def test_error_log_separates_friendly_message_and_debug_details():
    from javsp.output.errors import classify_error, log_error
    stream = io.StringIO()
    logger = logging.Logger('test.error', logging.DEBUG)
    logger.addHandler(ConsoleHandler(make_console(stream=stream, plain=True), 'normal'))
    detail = io.StringIO()
    handler = logging.StreamHandler(detail)
    handler.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    try:
        raise PermissionError('test private detail')
    except PermissionError as exc:
        log_error(logger, classify_error(exc), stage='輸出報表',
                  action='停止執行', exc=exc)
    assert 'E2001' in stream.getvalue()
    assert 'test private detail' not in stream.getvalue()
    assert 'Traceback' not in stream.getvalue()
    assert 'test private detail' in detail.getvalue()


def test_progress_retains_current_step_without_rendering():
    from javsp.output.progress import BatchProgress
    progress = BatchProgress(make_console(stream=io.StringIO(), plain=True), 1)
    progress.begin_item(2)
    progress.set_description('寫入報表')
    assert progress.current_step == '寫入報表'
    progress.finish_item(False)


def _result(success, code='', detail='private detail'):
    from types import SimpleNamespace
    return SimpleNamespace(scrape_success=success, error_code=code, fail_reason=detail)


def test_summary_counts_and_unknown_error_fallback():
    from javsp.output.summary import build_summary
    result = build_summary(5, [_result(True), _result(False, 'E2001'),
                               _result(False, 'E2001'), _result(False, 'unknown')], 2.5,
                           interrupted=True)
    assert (result.succeeded, result.failed, result.remaining) == (1, 3, 1)
    assert result.error_counts == {'E2001': 2, 'E9001': 1}
    assert result.interrupted and result.elapsed_seconds == 2.5


def test_summary_rejects_impossible_counts():
    from javsp.output.summary import build_summary
    with pytest.raises(ValueError):
        build_summary(0, [_result(True)], 0)


def test_plain_summary_has_no_ansi_or_raw_exception():
    from javsp.output.summary import build_summary, render_summary
    stream = io.StringIO()
    render_summary(make_console(stream=stream, plain=True),
                   build_summary(2, [_result(True), _result(False, 'E2001')], 0.3))
    output = stream.getvalue()
    assert all(x in output for x in ('成功：1', '失敗：1', '未完成：0', 'E2001'))
    assert 'private detail' not in output and '\x1b' not in output


def test_session_reports_are_unique_and_minimized(tmp_path):
    import json
    from javsp.output.summary import build_summary, write_session_reports
    summary = build_summary(3, [_result(True), _result(False, 'E2002')], 1)
    first = write_session_reports(tmp_path / 'reports', summary)
    second = write_session_reports(tmp_path / 'reports', summary)
    assert first != second
    assert sorted(p.name for p in first.iterdir()) == ['errors.txt', 'session.json', 'summary.txt']
    data = json.loads((first / 'session.json').read_text(encoding='utf-8'))
    assert data['schema_version'] == 1 and data['remaining'] == 1
    assert data['items'][1] == {'index': 2, 'status': 'failed', 'error_code': 'E2002'}
    assert 'E2002' in (first / 'errors.txt').read_text(encoding='utf-8')
    assert all('private detail' not in p.read_text(encoding='utf-8') for p in first.iterdir())


def test_empty_session_and_interrupted_status():
    from javsp.output.summary import build_summary, summary_lines
    result = build_summary(3, [], 1, interrupted=True)
    assert result.remaining == 3 and result.failed == 0
    assert summary_lines(result)[0] == '執行中斷'


def test_report_root_not_directory(tmp_path):
    from javsp.output.summary import build_summary, write_session_reports
    target = tmp_path / 'file'
    target.write_text('keep', encoding='utf-8')
    with pytest.raises(OSError):
        write_session_reports(target, build_summary(0, [], 0))
    assert target.read_text(encoding='utf-8') == 'keep'


@pytest.mark.parametrize('message,secret', [
    ('Authorization: Bearer sample-auth-123', 'sample-auth-123'),
    ("{'Cookie': 'sid=sample-cookie; other=value'}", 'sample-cookie'),
    ('Set-Cookie: sid=sample-set; Secure', 'sample-set'),
    ('password="sample secret with spaces"', 'sample secret with spaces'),
    ("{'api_key': 'sample-key'}", 'sample-key'),
    ('access_token=sample-access', 'sample-access'),
    ('https://alice:sample-pass@example.invalid/resource?unrecognized=sample-query#frag', 'sample-pass'),
    ('https://example.invalid/resource?unrecognized=sample-query#frag', 'sample-query'),
    ('Bearer sample-bearer-123', 'sample-bearer-123'),
])
def test_redaction_patterns(message, secret):
    from javsp.output.sanitize import redact
    sanitized = redact(message)
    assert secret not in sanitized
    assert '[REDACTED]' in sanitized


def test_debug_console_redacts_formatted_arguments():
    output = render('debug', logging.DEBUG, 'password=sample-secret')
    assert 'sample-secret' not in output and '[REDACTED]' in output
    assert 'DEBUG' in output


def test_redacting_formatter_preserves_record_and_sanitizes_exception():
    from javsp.output.sanitize import RedactingFormatter
    import sys
    try:
        raise ValueError('token=sample-exception')
    except ValueError:
        record = logging.LogRecord('test', logging.ERROR, __file__, 1,
                                   'api_key=%s', ('sample-argument',), sys.exc_info())
    formatted = RedactingFormatter('%(message)s').format(record)
    assert 'sample-argument' not in formatted and 'sample-exception' not in formatted
    assert 'Traceback' in formatted and 'ValueError' in formatted
    assert record.args == ('sample-argument',) and record.exc_text is None


def test_file_rotation_and_redaction(tmp_path, monkeypatch):
    from javsp import logging_setup
    from logging.handlers import RotatingFileHandler
    root = logging.RootLogger(logging.DEBUG)
    root.addHandler(logging.NullHandler())
    noisy = {name: logging.Logger(name) for name in logging_setup.NOISY_THIRD_PARTY_LOGGERS}
    monkeypatch.setattr(logging_setup.logging, 'getLogger',
                        lambda name=None: root if name is None else noisy[name])
    monkeypatch.setattr(logging_setup, 'LOG_MAX_BYTES', 256)
    monkeypatch.setattr(logging_setup, 'LOG_BACKUP_COUNT', 2)
    target = tmp_path / 'JavSP.log'
    try:
        logging_setup.setup_file_logging(target)
        logging_setup.setup_file_logging(target)
        handlers = [h for h in root.handlers if isinstance(h, RotatingFileHandler)]
        assert len(handlers) == 1
        for index in range(20):
            root.info('event %s password=sample-file-secret %s', index, 'x' * 100)
        handlers[0].flush()
        logs = sorted(tmp_path.glob('JavSP.log*'))
        assert len(logs) == 3
        assert all('sample-file-secret' not in p.read_text(encoding='utf-8') for p in logs)
        assert 'event 19' in target.read_text(encoding='utf-8')
    finally:
        for handler in root.handlers[:]:
            root.removeHandler(handler)
            handler.close()


def test_handler_failure_does_not_dump_original_record(capsys):
    from javsp.output.sanitize import SafeHandlerErrors
    record = logging.LogRecord('test', logging.ERROR, __file__, 1,
                               'secret=%s', ('sample-handler-secret',), None)
    SafeHandlerErrors().handleError(record)
    output = capsys.readouterr().err
    assert '日誌輸出失敗' in output and 'sample-handler-secret' not in output


def test_direct_output_redacts_known_credentials(capsys):
    from javsp.output.console import write_line
    write_line('token=sample-direct-secret')
    assert 'sample-direct-secret' not in capsys.readouterr().out


@pytest.mark.parametrize('mode', ['quiet', 'normal', 'verbose', 'debug'])
def test_output_demo_is_synthetic_and_respects_mode(mode):
    from javsp.output.demo import render_demo
    stream = io.StringIO()
    render_demo(make_console(stream=stream, plain=True), mode)
    output = stream.getvalue()
    assert 'E2001' in output and '成功：1' in output and '失敗：1' in output
    assert ('INFO' in output) == (mode != 'quiet')
    assert ('DEBUG' in output) == (mode == 'debug')
    assert '\x1b' not in output



def test_redaction_is_idempotent():
    from javsp.output.sanitize import redact
    value = 'password=example-secret token=another-secret'
    once = redact(value)
    assert once == 'password=[REDACTED] token=[REDACTED]'
    assert redact(once) == once


def test_item_log_boundaries_file_and_console(tmp_path, monkeypatch):
    from javsp import logging_setup
    from javsp.output.item_log import item_log_scope

    root = logging.RootLogger(logging.DEBUG)
    stream = io.StringIO()
    noisy = {name: logging.Logger(name) for name in logging_setup.NOISY_THIRD_PARTY_LOGGERS}
    monkeypatch.setattr(logging_setup.logging, 'getLogger',
                        lambda name=None: root if name is None else noisy[name])
    target = tmp_path / 'items.log'
    try:
        logging_setup.setup_file_logging(target)
        logging_setup.setup_console_logging(make_console(stream=stream, plain=True), 'normal')
        root.info('startup')
        with item_log_scope(root, 1, 2, 'TEST-001'):
            root.info('first info')
            root.warning('first warning')
            root.debug('private debug')
        with pytest.raises(ValueError):
            with item_log_scope(root, 2, 2, 'TEST-002'):
                root.error('second error token=sample-secret')
                raise ValueError('synthetic failure')
        root.info('summary')
        for output in (stream.getvalue(), target.read_text(encoding='utf-8')):
            lines = output.splitlines()
            assert sum('開始項目' in line for line in lines) == 2
            assert sum('結束項目' in line for line in lines) == 2
            assert '[1/2｜TEST-001]' in next(line for line in lines if 'first warning' in line)
            assert '[2/2｜TEST-002]' in next(line for line in lines if 'second error' in line)
            assert '[2/2｜TEST-002]' in next(line for line in lines if '結束項目' in line and 'TEST-002' in line)
            assert 'TEST-' not in next(line for line in lines if 'startup' in line)
            assert 'TEST-' not in next(line for line in lines if 'summary' in line)
            assert 'sample-secret' not in output
        assert 'private debug' not in stream.getvalue()
        assert '[1/2｜TEST-001] private debug' in target.read_text(encoding='utf-8')
    finally:
        for handler in root.handlers[:]:
            root.removeHandler(handler)
            handler.close()


def test_item_log_quiet_and_control_escaping():
    from javsp.output.item_log import item_log_scope

    stream = io.StringIO()
    logger = logging.Logger('test.item', logging.DEBUG)
    logger.addHandler(ConsoleHandler(make_console(stream=stream, plain=True), 'quiet'))
    with item_log_scope(logger, 1, 1, 'TEST-001\x1b\n'):
        logger.info('hidden')
        logger.error('visible')
    output = stream.getvalue()
    assert '開始項目' not in output and '結束項目' not in output and 'hidden' not in output
    assert r'[1/1｜TEST-001\x1b\x0a] visible' in output
    assert '\x1b' not in output


def test_timed_out_crawler_keeps_original_item_label(monkeypatch):
    import sys
    import threading
    from datetime import timedelta
    from types import SimpleNamespace
    from javsp import __main__ as main
    from javsp.output.item_log import item_log_scope

    stream = io.StringIO()
    logger = logging.Logger('test.crawler', logging.DEBUG)
    logger.addHandler(ConsoleHandler(make_console(stream=stream, plain=True), 'normal'))
    monkeypatch.setattr(main, 'logger', logger)
    release = threading.Event()
    finished = threading.Event()
    threads = []
    def parser(info):
        threads.append(threading.current_thread())
        try:
            if release.wait(5):
                logger.warning('late crawler warning')
        finally:
            finished.set()

    monkeypatch.setitem(sys.modules, 'javsp.web.testsite', SimpleNamespace(parse_data=parser))
    cfg = SimpleNamespace(
        crawler=SimpleNamespace(selection={'normal': [SimpleNamespace(value='testsite')]}),
        network=SimpleNamespace(retry=1, timeout=timedelta(seconds=0)),
    )
    monkeypatch.setattr(main, 'Cfg', lambda: cfg)
    try:
        with item_log_scope(logger, 1, 2, 'TEST-001'):
            _, reports = main.parallel_crawler(main.Movie('TEST-001'))
            assert reports and not reports[0].success
        with item_log_scope(logger, 2, 2, 'TEST-002'):
            release.set()
            assert finished.wait(5)
            logger.error('second item error')
        lines = stream.getvalue().splitlines()
        assert '[1/2｜TEST-001] late crawler warning' in next(line for line in lines if 'late crawler warning' in line)
        assert '[2/2｜TEST-002] second item error' in next(line for line in lines if 'second item error' in line)
    finally:
        release.set()
        for thread in threads:
            thread.join(5)


def test_batch_item_boundaries_on_early_continue_and_exception(monkeypatch):
    from types import SimpleNamespace
    from javsp import __main__ as main

    stream = io.StringIO()
    console = make_console(stream=stream, plain=True)
    logger = logging.Logger('test.batch', logging.DEBUG)
    logger.addHandler(ConsoleHandler(console, 'normal'))
    monkeypatch.setattr(main, 'logger', logger)
    cfg = SimpleNamespace(
        translator=SimpleNamespace(engine=None),
        summarizer=SimpleNamespace(extra_fanarts=SimpleNamespace(enabled=False), move_files=False),
        crawler=SimpleNamespace(selection={'normal': []}),
    )
    monkeypatch.setattr(main, 'Cfg', lambda: cfg)
    first, second = main.Movie('TEST-001'), main.Movie('TEST-002')
    first.files = ['first.mp4']
    second.files = ['second.mp4']
    def crawler(movie):
        if movie is second:
            raise ValueError('synthetic failure')
        return {}, []
    monkeypatch.setattr(main, 'parallel_crawler', crawler)
    results = main.RunNormalMode([first, second], show_progress=False, console=console)
    assert len(results) == 2 and not any(result.scrape_success for result in results)
    output = stream.getvalue()
    assert output.count('開始項目') == 2 and output.count('結束項目') == 2
    assert output.index('[1/2｜TEST-001] ═') < output.index('first.mp4')
    assert output.index('first.mp4') < output.index('[2/2｜TEST-002] ═')
    assert '[2/2｜TEST-002]' in next(line for line in output.splitlines() if 'ERROR' in line and 'TEST-002' in line)
