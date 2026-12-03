"""Offline smoke check of the source, frozen or Docker CLI output preview."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--packaged', action='store_true')
    group.add_argument('--docker', action='store_true')
    options = parser.parse_args()
    if options.packaged:
        executable = Path('dist', 'JavSP.exe' if os.name == 'nt' else 'JavSP').resolve()
        command = [str(executable)]
    elif options.docker:
        command = ['docker', 'run', '--rm', '--network', 'none', 'javsp-ci:local']
    else:
        command = [sys.executable, '-m', 'javsp']
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    for mode in ('normal', 'quiet', 'debug'):
        # Empty working directory: the preview must not create logs or reports.
        with tempfile.TemporaryDirectory() as cwd:
            result = subprocess.run(command + ['--output-demo', '--plain', '--output-mode', mode],
                                    cwd=cwd, env=env, capture_output=True, timeout=60)
            assert result.returncode == 0, (f'{mode}: exit {result.returncode}\n' + (result.stdout + result.stderr).decode('utf-8', errors='replace'))
            output = (result.stdout + result.stderr).decode('utf-8')
            assert '\x1b' not in output, repr(output)
            assert 'E2001' in output and '成功：1' in output and '失敗：1' in output, output
            assert ('DEBUG' in output) == (mode == 'debug'), output
            assert ('INFO' in output) == (mode != 'quiet'), output
            assert not list(Path(cwd).iterdir()), 'Preview created unexpected files'
    print('Synthetic output verified: normal, quiet, debug; no ANSI or local files')


if __name__ == '__main__':
    main()
