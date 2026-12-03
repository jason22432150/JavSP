"""Compatibility adapter for explicit callers; never replaces builtins.print."""
import builtins
import sys

from tqdm import tqdm

__all__ = ['TqdmOut', 'flex_print']


def flex_print(*args, **kwargs):
    """Preserve Python print's parameters while coordinating active tqdm bars."""
    stream = kwargs.get('file')
    stream = sys.stdout if stream is None else stream
    with tqdm.external_write_mode(file=stream):
        builtins.print(*args, **kwargs)


class TqdmOut:
    """Legacy stream adapter for explicit callers only."""

    @classmethod
    def write(cls, s, file=None, nolock=False):
        tqdm.write(s, file=file, end='', nolock=nolock)

    @classmethod
    def flush(cls):
        sys.stdout.flush()
