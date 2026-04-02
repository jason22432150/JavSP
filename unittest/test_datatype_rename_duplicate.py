"""測試整理時目標檔已存在：可選「集中」重複影片資料夾。"""
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from javsp.datatype import Movie

# Windows：與 cwd 不同磁碟機的 tempfile 會讓 os.path.relpath(src) 失敗（已於程式內容錯處理），測試仍放在專案磁碟機較穩
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def _cfg_with_dup_folder(folder: Path | None) -> MagicMock:
    m = MagicMock()
    m.summarizer.path.duplicate_video_folder = folder
    return m


def test_rename_duplicate_goes_to_central_folder():
    with tempfile.TemporaryDirectory(dir=_REPO_ROOT) as tmp:
        central = os.path.join(tmp, 'all_duplicates')
        save = os.path.join(tmp, '[ABC-123] t')
        os.makedirs(save)
        existing = os.path.join(save, 'ABC-123.mp4')
        with open(existing, 'wb') as f:
            f.write(b'first')

        src_dir = os.path.join(tmp, 'incoming')
        os.makedirs(src_dir)
        src = os.path.join(src_dir, 'old.mp4')
        with open(src, 'wb') as f:
            f.write(b'second')

        movie = Movie('ABC-123')
        movie.files = [src]
        movie.save_dir = save
        movie.basename = 'ABC-123'

        with patch('javsp.datatype.Cfg', return_value=_cfg_with_dup_folder(Path(central))):
            movie.rename_files(use_hardlink=False)

        dup_path = os.path.join(central, 'ABC-123.mp4')
        assert os.path.isfile(dup_path)
        with open(dup_path, 'rb') as f:
            assert f.read() == b'second'
        with open(existing, 'rb') as f:
            assert f.read() == b'first'


def test_rename_duplicate_numbered_when_central_has_same_name():
    with tempfile.TemporaryDirectory(dir=_REPO_ROOT) as tmp:
        central = os.path.join(tmp, 'all_duplicates')
        os.makedirs(central)
        existing_in_pool = os.path.join(central, 'ABC-123.mp4')
        with open(existing_in_pool, 'wb') as f:
            f.write(b'pool')

        save = os.path.join(tmp, '[ABC-123] t')
        os.makedirs(save)
        existing_main = os.path.join(save, 'ABC-123.mp4')
        with open(existing_main, 'wb') as f:
            f.write(b'main')

        src_dir = os.path.join(tmp, 'incoming')
        os.makedirs(src_dir)
        src = os.path.join(src_dir, 'old.mp4')
        with open(src, 'wb') as f:
            f.write(b'third')

        movie = Movie('ABC-123')
        movie.files = [src]
        movie.save_dir = save
        movie.basename = 'ABC-123'

        with patch('javsp.datatype.Cfg', return_value=_cfg_with_dup_folder(Path(central))):
            movie.rename_files(use_hardlink=False)

        third_path = os.path.join(central, 'ABC-123 (2).mp4')
        assert os.path.isfile(third_path)
        with open(third_path, 'rb') as f:
            assert f.read() == b'third'


def test_rename_duplicate_raises_when_central_disabled():
    with tempfile.TemporaryDirectory(dir=_REPO_ROOT) as tmp:
        save = os.path.join(tmp, '[ABC-123] t')
        os.makedirs(save)
        existing = os.path.join(save, 'ABC-123.mp4')
        with open(existing, 'wb') as f:
            f.write(b'x')

        src_dir = os.path.join(tmp, 'incoming')
        os.makedirs(src_dir)
        src = os.path.join(src_dir, 'old.mp4')
        with open(src, 'wb') as f:
            f.write(b'y')

        movie = Movie('ABC-123')
        movie.files = [src]
        movie.save_dir = save
        movie.basename = 'ABC-123'

        with patch('javsp.datatype.Cfg', return_value=_cfg_with_dup_folder(None)):
            with pytest.raises(FileExistsError):
                movie.rename_files(use_hardlink=False)
