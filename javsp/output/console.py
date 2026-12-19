"""Terminal presentation only; no global print or logger mutation on import."""
from __future__ import annotations

import logging
from contextlib import nullcontext
import os
import sys
from typing import TextIO

from rich.console import Console
from rich.text import Text

from javsp.output.sanitize import redact, escape_controls, SafeHandlerErrors
from javsp.output.item_log import item_message
from javsp.output.levels import SUCCESS

LABEL_WIDTH = len('SUCCESS')

MODE_LEVELS = {
    'quiet': logging.WARNING,
    'normal': logging.INFO,
    'verbose': logging.INFO,
    'debug': logging.DEBUG,
}


def single_line(value: object) -> str:
    """Display external data literally and prevent terminal control injection."""
    return escape_controls(redact(value))


def make_console(*, stream: TextIO | None = None, plain: bool = False,
                 no_color: bool = False) -> Console:
    stream = sys.stderr if stream is None else stream
    interactive = not plain and bool(getattr(stream, 'isatty', lambda: False)())
    color = interactive and not no_color and 'NO_COLOR' not in os.environ
    return Console(file=stream, force_terminal=False if not interactive else None,
                   force_interactive=False if not interactive else None,
                   color_system='auto' if color else None, no_color=not color,
                   markup=False, highlight=False, emoji=False)


class ConsoleHandler(SafeHandlerErrors, logging.Handler):
    """Concise human-facing output; detailed tracebacks belong in the file log."""

    def __init__(self, console: Console, mode: str = 'normal', *, coordinate_progress=False):
        super().__init__(MODE_LEVELS[mode])
        self.console = console
        self.mode = mode
        self.coordinate_progress = coordinate_progress
        self.clock = logging.Formatter(datefmt='%H:%M:%S')

    def emit(self, record: logging.LogRecord) -> None:
        try:
            label, style = (
                ('FATAL', 'bold red') if record.levelno >= logging.CRITICAL else
                ('ERROR', 'red') if record.levelno >= logging.ERROR else
                ('WARN', 'yellow') if record.levelno >= logging.WARNING else
                ('SUCCESS', 'green') if record.levelno >= SUCCESS else
                ('INFO', 'cyan') if record.levelno >= logging.INFO else
                ('DEBUG', 'dim')
            )
            text = Text()
            text.append(self.clock.formatTime(record, '%H:%M:%S') + '  ', style='dim')
            # 以最長標籤 SUCCESS 的寬度對齊，確保各層級的訊息欄位一致
            text.append(f'{label:<{LABEL_WIDTH}} ', style=style)
            if self.mode in ('verbose', 'debug'):
                text.append(single_line(record.name) + ': ', style='dim')
            text.append(single_line(item_message(record)))
            # Exception text and locals can contain sensitive data; show only the type.
            if record.exc_info and record.exc_info[0]:
                text.append(' (' + single_line(record.exc_info[0].__name__) + ')', style='dim')
            if self.coordinate_progress:
                from tqdm import tqdm
                context = tqdm.external_write_mode(file=self.console.file)
            else:
                context = nullcontext()
            with context:
                self.console.print(text, soft_wrap=True)
        except Exception:
            self.handleError(record)


def write_line(value: object = '', *, stream: TextIO | None = None) -> None:
    """Write one literal stdout line without changing builtins or injecting controls."""
    from javsp.print import flex_print

    stream = sys.stdout if stream is None else stream
    flex_print(single_line(value), file=stream)
