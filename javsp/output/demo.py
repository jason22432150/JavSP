"""Synthetic CLI output preview; no files, configuration validation or network work."""
import logging
from types import SimpleNamespace

from javsp.output.console import ConsoleHandler
from javsp.output.errors import ERRORS, log_error
from javsp.output.summary import build_summary, render_summary


def render_demo(console, mode):
    logger = logging.Logger('javsp.demo', logging.DEBUG)
    handler = ConsoleHandler(console, mode)
    logger.addHandler(handler)
    try:
        console.print('JavSP 輸出預覽（虛構資料）')
        logger.debug('預覽模式：不執行實際工作')
        logger.info('開始測試輸出')
        logger.warning('測試警告：目的檔案已存在')
        log_error(logger, ERRORS['E2001'], stage='測試寫入',
                  action='模擬項目失敗；未操作任何檔案')
        records = [SimpleNamespace(scrape_success=True, error_code=''),
                   SimpleNamespace(scrape_success=False, error_code='E2001')]
        render_summary(console, build_summary(2, records, 0.0))
    finally:
        logger.removeHandler(handler)
        handler.close()
