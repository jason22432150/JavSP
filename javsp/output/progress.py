"""Batch progress presentation; no processing or network responsibilities."""
from __future__ import annotations

from rich.progress import (
    Progress, TextColumn, BarColumn, MofNCompleteColumn,
    TimeElapsedColumn, TimeRemainingColumn,
)

from javsp.output.console import single_line


class _DiscardProgressOutput:
    """Suppress legacy rendering while allowing its counters to keep running."""

    def write(self, value):
        return len(value)

    def flush(self):
        pass

    def isatty(self):
        return False


_legacy_stream = None


def suppress_legacy_progress() -> None:
    """CLI opt-in: legacy progress renderers keep metrics but produce no text."""
    global _legacy_stream
    _legacy_stream = _DiscardProgressOutput()


def legacy_progress_stream():
    return _legacy_stream


class BatchProgress:
    """One Rich display for batch totals and the active item's steps."""

    def __init__(self, console, total: int, *, enabled: bool = True):
        self.total = total
        self.succeeded = 0
        self.failed = 0
        self._active = False
        self.current_step = '準備處理'
        self._started = False
        self._display = Progress(
            TextColumn('{task.description}', markup=False),
            BarColumn(),
            MofNCompleteColumn(),
            TimeElapsedColumn(),
            TimeRemainingColumn(),
            console=console,
            disable=not (enabled and console.is_terminal),
            transient=True,
            redirect_stdout=False,
            redirect_stderr=False,
            refresh_per_second=4,
        )
        self._batch = self._display.add_task(self._description(), total=total)
        self._item = self._display.add_task('處理步驟', total=1, visible=False)

    @property
    def completed(self) -> int:
        return self.succeeded + self.failed

    def _description(self) -> str:
        return f'整體進度｜成功 {self.succeeded}｜失敗 {self.failed}'

    def start(self) -> None:
        if not self._started:
            self._display.start()
            self._started = True

    def stop(self) -> None:
        if self._started:
            self._display.stop()
            self._started = False
        self._active = False

    def begin_item(self, total_steps: int) -> None:
        if self._active or self.completed >= self.total:
            raise RuntimeError('Invalid progress item lifecycle')
        self.current_step = '準備處理'
        self._display.reset(self._item, total=total_steps, completed=0,
                            description=self.current_step, visible=True)
        self._active = True

    def set_description(self, text: str) -> None:
        if self._active:
            self.current_step = single_line(text)
            self._display.update(self._item, description=self.current_step)

    def update(self, advance: int = 1) -> None:
        if self._active:
            self._display.advance(self._item, advance)

    def finish_item(self, success: bool) -> None:
        if not self._active:
            raise RuntimeError('No active progress item')
        if success:
            self.succeeded += 1
        else:
            self.failed += 1
        self._active = False
        self._display.update(self._item, visible=False)
        self._display.update(self._batch, completed=self.completed,
                             description=self._description())
