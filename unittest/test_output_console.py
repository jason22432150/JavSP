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
