"""Prepare the second candidate in the temporary CI working tree."""
from pathlib import Path

path = Path('pyproject.toml')
content = path.read_text(encoding='utf-8')
changes = {
    'requires-python = ">=3.10,<3.13"': 'requires-python = ">=3.11,<3.13"',
    '"pillow>=12.3.0,<14"': '"pillow>=13.0.0,<14"',
    '"cryptography>=42.0.5,<43.0.0"': '"cryptography>=49.0.0,<50"',
    '"lxml[html-clean]>=5.2.1,<6.0.0"': '"lxml[html-clean]>=6.1.0,<7"',
    '"pytest>=8.1.1,<9.0.0"': '"pytest>=9.0.3,<10"',
}
for old, new in changes.items():
    if content.count(old) != 1:
        raise SystemExit(f'Unexpected dependency constraint: {old}')
    content = content.replace(old, new)
path.write_text(content, encoding='utf-8')
