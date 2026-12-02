"""Offline tests for the extracted CLI support modules."""
import logging
from unittest.mock import patch

from javsp.logging_setup import NOISY_THIRD_PARTY_LOGGERS, setup_file_logging
from javsp.reporting import (
    CrawlerAttemptReport,
    format_crawl_failure_for_excel,
    print_crawl_session_summary,
)


def test_file_logging_idempotent_and_protects_sensitive_loggers(tmp_path):
    root = logging.RootLogger(logging.INFO)
    root.addHandler(logging.NullHandler())
    noisy = {name: logging.Logger(name, logging.DEBUG)
             for name in NOISY_THIRD_PARTY_LOGGERS}

    def get_logger(name=None):
        return root if name is None else noisy[name]

    path = tmp_path / 'test.log'
    with patch('javsp.logging_setup.logging.getLogger', side_effect=get_logger):
        try:
            assert setup_file_logging(path) == str(path)
            noisy['selenium'].setLevel(logging.DEBUG)
            assert setup_file_logging(path) == str(path)
            handlers = [h for h in root.handlers if isinstance(h, logging.FileHandler)]
            assert len(handlers) == 1
            assert all(log.level == logging.WARNING for log in noisy.values())
            root.debug('test message')
            handlers[0].flush()
            assert 'test message' in path.read_text(encoding='utf-8')
        finally:
            for handler in root.handlers[:]:
                root.removeHandler(handler)
                handler.close()


def test_failure_summary_omits_successful_entries():
    reports = [
        CrawlerAttemptReport('source_a', True, 'ignored'),
        CrawlerAttemptReport('source_b', False, ' unavailable '),
        CrawlerAttemptReport('source_c', False),
    ]
    assert format_crawl_failure_for_excel(reports) == 'source_b: unavailable; source_c'


def test_failure_summary_length_limits():
    reports = [CrawlerAttemptReport(f'source_{i}', False, 'x' * 200)
               for i in range(10)]
    result = format_crawl_failure_for_excel(reports)
    assert len(result) == 500
    assert result.endswith('...')
    assert 'x' * 118 not in result


def test_empty_session_has_no_output(capsys):
    print_crawl_session_summary([])
    assert capsys.readouterr().out == ''


def test_session_summary_includes_status(capsys):
    print_crawl_session_summary([
        ('TEST-001', 'generic', [
            CrawlerAttemptReport('source_a', True),
            CrawlerAttemptReport('source_b', False, 'offline'),
        ])
    ])
    output = capsys.readouterr().out
    assert all(value in output for value in ('TEST-001', 'source_a', 'source_b', 'offline'))
