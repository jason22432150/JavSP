"""Prepare a candidate dependency upgrade, only in the CI working tree."""
from pathlib import Path

path = Path('pyproject.toml')
content = path.read_text(encoding='utf-8')
changes = {
    '"requests==2.31.0"': '"requests>=2.33.0,<3"',
    '"pillow==10.2.0"': '"pillow>=12.3.0,<14"',
    '"tqdm==4.59.0"': '"tqdm>=4.66.3,<5"',
}
for old, new in changes.items():
    if content.count(old) != 1:
        raise SystemExit(f'Unexpected dependency constraint: {old}')
    content = content.replace(old, new)
path.write_text(content, encoding='utf-8')
