"""Best-effort redaction for human-facing messages and formatted log records."""
import copy
import logging
import re
import sys

from javsp.output.item_log import item_message

REDACTED = '[REDACTED]'

# Remove URL userinfo, all query parameters and fragments (including unknown keys).
_URL = re.compile(r'(?i)\b(?:https?|socks5h?|ftp)://[^\s<>"\x27]+')
_USERINFO = re.compile(r'^([^:]+://)[^/?#]*@')
# Header values may contain several credentials; redact the remainder of the line.
_HEADER = re.compile(
    r'(?im)(?<![\w-])(["\x27]?(?:authorization|proxy-authorization|cookie|set-cookie)["\x27]?\s*[:=]\s*)[^\r\n]*'
)
_KEY = re.compile(
    r'''(?ix)(?<![\w-])(["']?(?:password|passwd|pwd|secret|client[_-]?secret|api[_-]?key|access[_-]?token|refresh[_-]?token|auth[_-]?token|token|session[_-]?id|x[_-]?api[_-]?key)["']?\s*[:=]\s*)'''
    r'''(?:\[REDACTED\]|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s,;}\]]+)'''
)
_AUTH = re.compile(r'(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+')


def _url(match):
    value = _USERINFO.sub(r'\1[REDACTED]@', match.group(0))
    return re.sub(r'[?#].*$', '?[REDACTED]', value)


def redact(value):
    """Redact recognizable forms, not arbitrary unlabeled secret values."""
    text = str(value)
    text = _URL.sub(_url, text)
    text = _HEADER.sub(lambda m: m.group(1) + REDACTED, text)
    text = _KEY.sub(lambda m: m.group(1) + REDACTED, text)
    return _AUTH.sub(lambda m: m.group(1) + ' ' + REDACTED, text)


def escape_controls(value, *, preserve_newlines=False):
    return ''.join(
        f'\\x{ord(char):02x}'
        if (ord(char) < 32 or 127 <= ord(char) <= 159)
        and not (preserve_newlines and char in '\n\t')
        else char
        for char in str(value)
    )


class RedactingFormatter(logging.Formatter):
    """Copy each record so other handlers never receive mutated arguments."""

    def format(self, record):
        safe = copy.copy(record)
        safe.msg = escape_controls(redact(item_message(record)))
        safe.args = ()
        # Do not reuse exception text cached by a different formatter.
        safe.exc_text = None
        return escape_controls(redact(super().format(safe)), preserve_newlines=True)


class SafeHandlerErrors:
    """Avoid logging.handleError's raw message/argument dump on output failures."""

    def handleError(self, record):
        try:
            sys.stderr.write('JavSP: 日誌輸出失敗（詳細訊息已省略）\n')
        except Exception:
            pass
