"""Stable, user-facing error descriptions; independent of processing logic."""
from dataclasses import dataclass
import errno


@dataclass(frozen=True)
class ErrorInfo:
    code: str
    title: str
    advice: str


ERRORS = {
    'E1001': ErrorInfo('E1001', '設定驗證失敗', '檢查設定檔中標示的欄位及型別。'),
    'E1002': ErrorInfo('E1002', '未選擇有效目錄', '確認目錄存在且可讀取，或重新選擇。'),
    'E1003': ErrorInfo('E1003', '未找到符合條件的項目', '確認掃描目錄及篩選設定。'),
    'E2001': ErrorInfo('E2001', '檔案或目錄權限不足', '確認目前帳號、目錄權限及掛載設定。'),
    'E2002': ErrorInfo('E2002', '檔案已存在', '檢查目的檔案，避免覆蓋既有資料。'),
    'E2003': ErrorInfo('E2003', '找不到檔案或目錄', '確認路徑及儲存裝置是否仍可存取。'),
    'E2004': ErrorInfo('E2004', '儲存空間不足', '確認剩餘容量及磁碟配額。'),
    'E2005': ErrorInfo('E2005', '檔案系統為唯讀', '確認掛載狀態及目的目錄是否可寫入。'),
    'E2006': ErrorInfo('E2006', '檔案系統操作失敗', '確認路徑、儲存裝置及系統日誌。'),
    'E2007': ErrorInfo('E2007', '輸出路徑驗證失敗', '檢查命名規則與路徑長度限制。'),
    'E4001': ErrorInfo('E4001', '缺少必要資料', '查看完整日誌確認缺少的欄位。'),
    'E4002': ErrorInfo('E4002', '資料處理未完成', '查看完整日誌確認失敗的處理步驟。'),
    'E5001': ErrorInfo('E5001', '圖片處理未完成', '查看完整日誌確認錯誤細節。'),
    'E6001': ErrorInfo('E6001', '報表輸出失敗', '確認報表路徑、權限與完整日誌。'),
    'E9001': ErrorInfo('E9001', '未預期的內部錯誤', '查看完整日誌及例外類型，必要時回報問題。'),
}


class StepFailure(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code


def classify_error(exc: BaseException, *, fallback='E9001') -> ErrorInfo:
    """Do not infer causes from arbitrary exception messages."""
    if isinstance(exc, StepFailure):
        return ERRORS[exc.code]
    if isinstance(exc, PermissionError):
        return ERRORS['E2001']
    if isinstance(exc, FileExistsError):
        return ERRORS['E2002']
    if isinstance(exc, FileNotFoundError):
        return ERRORS['E2003']
    if isinstance(exc, OSError):
        if exc.errno in (errno.ENOSPC, getattr(errno, 'EDQUOT', -1)):
            return ERRORS['E2004']
        if exc.errno == errno.EROFS:
            return ERRORS['E2005']
        return ERRORS['E2006']
    return ERRORS[fallback]


def format_error(info: ErrorInfo, *, stage: str, action: str) -> str:
    return (f'[{info.code}] {info.title}｜步驟：{stage}｜'
            f'建議：{info.advice}｜結果：{action}')


def log_error(logger, info: ErrorInfo, *, stage: str, action: str, exc=None) -> None:
    """Keep raw exception details out of ordinary console errors."""
    logger.error('%s', format_error(info, stage=stage, action=action))
    if exc is not None:
        logger.debug('[%s] 技術資訊：%s', info.code, type(exc).__name__,
                     exc_info=(type(exc), exc, exc.__traceback__))
