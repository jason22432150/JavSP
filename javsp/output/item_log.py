"""Per-item log identity for synchronous handlers and copied crawler contexts."""
from contextlib import contextmanager
from contextvars import ContextVar

_item = ContextVar('javsp_log_item', default=None)
_SEPARATOR = '═' * 24


@contextmanager
def item_log_scope(logger, index, total, movie_id):
    """Keep a stable item label even if a crawler later changes the movie ID."""
    token = _item.set(f'[{index}/{total}｜{movie_id or "未辨識番號"}]')
    try:
        logger.info('%s 開始項目 %s', _SEPARATOR, _SEPARATOR)
        yield
    finally:
        try:
            logger.info('%s 結束項目 %s', _SEPARATOR, _SEPARATOR)
        finally:
            _item.reset(token)


def item_message(record):
    """Add the originating item to the message without changing the LogRecord."""
    label = _item.get()
    message = record.getMessage()
    return f'{label} {message}' if label else message
