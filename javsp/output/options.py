"""Output flags shared by the existing configuration parser and CLI entry."""
from argparse import ArgumentParser


def add_output_arguments(parser: ArgumentParser) -> None:
    parser.add_argument('--output-mode', choices=('quiet', 'normal', 'verbose', 'debug'),
                        default='normal', help='輸出模式：簡潔、標準、詳細、除錯（預設 normal）')
    parser.add_argument('--output-demo', action='store_true',
                        help='預覽虛構日誌及摘要，不處理檔案或連線')
    parser.add_argument('--plain', action='store_true', help='純文字輸出，不使用顏色或動態進度')
    parser.add_argument('--no-color', action='store_true', help='停用終端機色彩')


def parse_output_options(argv=None):
    parser = ArgumentParser(add_help=False, allow_abbrev=False)
    add_output_arguments(parser)
    options, _ = parser.parse_known_args(argv)
    return options
