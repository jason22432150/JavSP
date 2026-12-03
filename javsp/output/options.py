"""Output flags shared by the existing configuration parser and CLI entry."""
from argparse import ArgumentParser, ArgumentTypeError


def _retention_count(value):
    try:
        count = int(value)
    except ValueError:
        raise ArgumentTypeError('請輸入 1 至 10000 的整數') from None
    if not 1 <= count <= 10000:
        raise ArgumentTypeError('請輸入 1 至 10000 的整數')
    return count


def add_output_arguments(parser: ArgumentParser) -> None:
    parser.add_argument('--output-mode', choices=('quiet', 'normal', 'verbose', 'debug'),
                        default='normal', help='輸出模式：簡潔、標準、詳細、除錯（預設 normal）')
    standalone = parser.add_mutually_exclusive_group()
    standalone.add_argument('--output-demo', action='store_true',
                            help='預覽虛構日誌及摘要，不處理檔案或連線')
    standalone.add_argument('--report-cleanup', choices=('preview', 'apply'),
                            help='預覽或清理啟動目錄內的完整歷史報告')
    parser.add_argument('--report-keep', type=_retention_count,
                        help='保留最新報告份數（預設 30，需搭配 --report-cleanup）')
    parser.add_argument('--plain', action='store_true', help='純文字輸出，不使用顏色或動態進度')
    parser.add_argument('--no-color', action='store_true', help='停用終端機色彩')


def parse_output_options(argv=None):
    parser = ArgumentParser(add_help=False, allow_abbrev=False)
    add_output_arguments(parser)
    options, _ = parser.parse_known_args(argv)
    if options.report_keep is not None and options.report_cleanup is None:
        parser.error('--report-keep 需搭配 --report-cleanup')
    return options
