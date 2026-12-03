"""Prepare the final targeted security candidate in the CI working tree."""
from pathlib import Path

path = Path('pyproject.toml')
content = path.read_text(encoding='utf-8')
changes = {
    'requires-python = ">=3.11,<3.13"': 'requires-python = ">=3.11.5,<3.13"',
    '"cryptography>=49.0.0,<50"': '"cryptography>=50.0.0,<51"',
    '"cx-freeze>=7.2.2,<8.0.0"': '"cx-freeze>=8.0.0,<10"',
    '"packaging>=24.0,<25.0"': '"packaging>=24.0,<27"',
}
for old, new in changes.items():
    if content.count(old) != 1:
        raise SystemExit(f'Unexpected dependency constraint: {old}')
    content = content.replace(old, new)
path.write_text(content, encoding='utf-8')
