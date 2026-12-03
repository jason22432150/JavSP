"""Offline terminal rendering tests; no external network or real data."""
import io
import logging

import pytest

from javsp.output.console import ConsoleHandler, make_console, single_line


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
