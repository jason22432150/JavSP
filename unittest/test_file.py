import os
import sys
import random
import string
import pytest
from shutil import rmtree


sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from javsp.file import scan_movies


tmp_folder = 'TMP_' + ''.join(random.choices(string.ascii_uppercase, k=6))
DEFAULT_SIZE = 512*2**20    # 512 MiB


@pytest.fixture(autouse=True)
def _scanner_minimum_size_232mib(monkeypatch):
    """掃描測試假設「大廣告仍低於門檻」；與使用者 config.yml 解耦，固定 232MiB。

    ConfZ/Pydantic 設定為 frozen，不可直接 setattr，改以 model_copy 後替換 file 模組內的 Cfg。
    """
    from javsp.config import Cfg
    import javsp.file as file_mod

    cfg = Cfg()
    patched = cfg.model_copy(
        update={
            'scanner': cfg.scanner.model_copy(
                update={'minimum_size': 232 * 1024 * 1024}
            )
        }
    )
    monkeypatch.setattr(file_mod, 'Cfg', lambda: patched)


def touch_file_size(path: str, size_bytes: int):
    with open(path, 'wb') as f:
        f.seek(size_bytes - 1)
        f.write(b'\0')

@pytest.fixture
def prepare_files(files):
    """按照指定的文件列表创建对应的文件，并在测试完成后删除它们

    Args:
        files (list of tuple): 文件列表，仅接受相对路径
    """
    if not isinstance(files, dict):
        files = {i:DEFAULT_SIZE for i in files}
    for name, size in files.items():
        path = os.path.join(tmp_folder, name)
        folder = os.path.split(path)[0]
        if folder and (not os.path.exists(folder)):
            os.makedirs(folder)
        touch_file_size(path, size)
    yield
    rmtree(tmp_folder)
    return


# 同時符合「忽略資料夾名稱」與「內含 .nfo」時，不得對 dirnames 重複 remove（曾導致 ValueError）
@pytest.mark.parametrize(
    'files',
    [{'#不要掃描/dummy.nfo': 1, 'ABC-123.mp4': DEFAULT_SIZE}],
)
def test_scan_movies__ignored_dir_with_nfo_no_double_remove(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'


# 根文件夹下的单个影片文件
@pytest.mark.parametrize('files', [('ABC-123.mp4',)])
def test_single_movie(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 1
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'ABC-123.mp4'


# 多个分片以数字排序: 012
@pytest.mark.parametrize('files', [('ABC-123-0.mp4','ABC-123-1.mp4','ABC-123- 2.mp4')])
def test_scan_movies__012(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 3
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'ABC-123-0.mp4'
    assert basenames[1] == 'ABC-123-1.mp4'
    assert basenames[2] == 'ABC-123- 2.mp4'


# 多个分片以数字排序: 123
@pytest.mark.parametrize('files', [('ABC-123.1.mp4','ABC-123. 2.mp4','ABC-123.3.mp4')])
def test_scan_movies__123(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 3
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'ABC-123.1.mp4'
    assert basenames[1] == 'ABC-123. 2.mp4'
    assert basenames[2] == 'ABC-123.3.mp4'


# 多个分片以字母排序
@pytest.mark.parametrize('files', [('ABC-123-A.mp4','ABC-123-B.mp4','ABC-123- C .mp4')])
def test_scan_movies__abc(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 3
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'ABC-123-A.mp4'
    assert basenames[1] == 'ABC-123-B.mp4'
    assert basenames[2] == 'ABC-123- C .mp4'


# 多个分片以.CDx编号
@pytest.mark.parametrize('files', [('ABC-123.CD1.mp4','ABC-123.CD2 .mp4','ABC-123.CD3.mp4')])
def test_scan_movies__cdx(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 3
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'ABC-123.CD1.mp4'
    assert basenames[1] == 'ABC-123.CD2 .mp4'
    assert basenames[2] == 'ABC-123.CD3.mp4'


@pytest.mark.parametrize('files', [('abc123cd1.mp4','abc123cd2.mp4')])
def test_scan_movies__cdx_without_delimeter(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 2
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'abc123cd1.mp4'
    assert basenames[1] == 'abc123cd2.mp4'


# 文件夹以番号命名，分片位于文件夹内且无番号信息
@pytest.mark.parametrize('files', [('ABC-123/CD1.mp4','ABC-123/CD2 .mp4','ABC-123/CD3.mp4')])
def test_scan_movies__from_folder(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 3
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'CD1.mp4'
    assert basenames[1] == 'CD2 .mp4'
    assert basenames[2] == 'CD3.mp4'


# 分片以多位数字编号
@pytest.mark.parametrize('files', [('ABC-123.01.mp4','ABC-123.02.mp4','ABC-123.03.mp4')])
def test_scan_movies__0x123(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 3
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'ABC-123.01.mp4'
    assert basenames[1] == 'ABC-123.02.mp4'
    assert basenames[2] == 'ABC-123.03.mp4'


# 无效: 没有可以匹配到番号的文件
@pytest.mark.parametrize('files', [('什么也没有.mp4',)])
def test_scan_movies__nothing(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 0


# 无效: 在CWD下没有可以匹配到番号的文件
@pytest.mark.parametrize('files', [('什么也没有.mp4',)])
def test_scan_movies__nothing_in_cwd(prepare_files):
    cwd = os.getcwd()
    os.chdir(tmp_folder)
    try:
        movies = scan_movies('.')
    finally:
        os.chdir(cwd)
    assert len(movies) == 0


# 无效：多个分片命名杂乱
@pytest.mark.parametrize('files', [('ABC-123-1.mp4','ABC-123-第2部分.mp4','ABC-123-3.mp4')])
def test_scan_movies__strange_names(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 0


# 无效：同一影片的分片和非分片混合
@pytest.mark.parametrize('files', [('ABC-123.mp4','ABC-123-1.mp4','ABC-123-2.mp4')])
def test_scan_movies__mix_slices(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 0


# 无效：多个分片位于不同文件夹
@pytest.mark.parametrize('files', [('ABC-123.CD1.mp4','sub/ABC-123.CD2.mp4','ABC-123.CD3.mp4')])
def test_scan_movies__wrong_structure(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 0


# 无效：分片的起始编号不合法
@pytest.mark.parametrize('files', [('ABC-123.CD2.mp4','ABC-123.CD3.mp4','ABC-123.CD4.mp4')])
def test_scan_movies__wrong_initial_id(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 0


# 无效：分片的编号不连续
@pytest.mark.parametrize('files', [('ABC-123.CD1.mp4','ABC-123.CD3.mp4','ABC-123.CD4.mp4')])
def test_scan_movies__not_consecutive(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 0


# 无效：分片的编号重复
@pytest.mark.parametrize('files', [('ABC-123-1.mp4','ABC-123-1 .mp4','ABC-123-3.mp4')])
def test_scan_movies__duplicate_index(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 0


# 混合有效和无效数据
@pytest.mark.parametrize('files', [('DEF-456/movie.mp4', 'ABC-123.1.mp4','sub/ABC-123.2.mp4','ABC-123.3.mp4')])
def test_scan_movies__mix_data(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'DEF-456'
    assert len(movies[0].files) == 1
    basenames = [os.path.basename(i) for i in movies[0].files]
    assert basenames[0] == 'movie.mp4'


# 文件夹以番号命名，文件夹内同时有带番号的影片和广告
@pytest.mark.parametrize('files', [{'ABC-123/ABC-123.mp4': DEFAULT_SIZE, 'ABC-123/广告1.mp4': 1024, 'ABC-123/广告2.mp4': 243269631}])
def test_scan_movies__1_video_with_ad(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 1
    assert movies[0].dvdid == 'ABC-123'
    assert len(movies[0].files) == 1


# 文件夹内同时有多部带番号的影片和广告
@pytest.mark.parametrize('files', [{'ABC-123.mp4': DEFAULT_SIZE, 'DEF-456.mp4': DEFAULT_SIZE, '广告1.mp4': 1024, '广告2.mp4': 243269631}])
def test_scan_movies__n_video_with_ad(prepare_files):
    movies = scan_movies(tmp_folder)
    assert len(movies) == 2
    assert movies[0].dvdid == 'ABC-123' and movies[1].dvdid == 'DEF-456'
    assert all(len(i.files) == 1 for i in movies)


def test_scan_empty_ignore_patterns(tmp_path, monkeypatch):
    import javsp.file as file_mod

    cfg = file_mod.Cfg()
    scanner = cfg.scanner.model_copy(update={'ignored_folder_name_pattern': [], 'minimum_size': 1})
    monkeypatch.setattr(file_mod, 'Cfg', lambda: cfg.model_copy(update={'scanner': scanner}))
    folder = tmp_path / 'nested'
    folder.mkdir()
    (folder / 'ABC-123.mp4').write_bytes(b'x')
    assert len(scan_movies(str(tmp_path))) == 1


def test_scan_failure_state_is_reset(tmp_path, monkeypatch):
    import javsp.file as file_mod

    cfg = file_mod.Cfg()
    scanner = cfg.scanner.model_copy(update={'minimum_size': 1})
    monkeypatch.setattr(file_mod, 'Cfg', lambda: cfg.model_copy(update={'scanner': scanner}))
    monkeypatch.setattr(file_mod, 'get_id', lambda path: None)
    monkeypatch.setattr(file_mod, 'get_cid', lambda path: None)
    path = tmp_path / 'unknown.mp4'
    path.write_bytes(b'x')
    assert scan_movies(str(tmp_path)) == []
    assert len(file_mod.get_failed_when_scan()) == 1
    path.unlink()
    assert scan_movies(str(tmp_path)) == []
    assert file_mod.get_failed_when_scan() == []


def test_scan_continues_after_missing_file(tmp_path, monkeypatch):
    import javsp.file as file_mod

    cfg = file_mod.Cfg()
    scanner = cfg.scanner.model_copy(update={'minimum_size': 1})
    monkeypatch.setattr(file_mod, 'Cfg', lambda: cfg.model_copy(update={'scanner': scanner}))
    (tmp_path / 'ABC-123.mp4').write_bytes(b'x')
    (tmp_path / 'DEF-456.mp4').write_bytes(b'x')
    original = os.path.getsize

    def getsize(path):
        if os.path.basename(path) == 'DEF-456.mp4':
            raise FileNotFoundError(path)
        return original(path)

    monkeypatch.setattr(file_mod.os.path, 'getsize', getsize)
    movies = scan_movies(str(tmp_path))
    assert [movie.dvdid for movie in movies] == ['ABC-123']


def test_scan_continues_after_unreadable_folder(tmp_path, monkeypatch):
    import javsp.file as file_mod

    cfg = file_mod.Cfg()
    scanner = cfg.scanner.model_copy(update={'minimum_size': 1, 'skip_nfo_dir': True})
    monkeypatch.setattr(file_mod, 'Cfg', lambda: cfg.model_copy(update={'scanner': scanner}))
    (tmp_path / 'ABC-123.mp4').write_bytes(b'x')
    blocked = tmp_path / 'blocked'
    blocked.mkdir()
    (blocked / 'DEF-456.mp4').write_bytes(b'x')
    original = os.listdir

    def listdir(path):
        if os.fspath(path) == str(blocked):
            raise PermissionError(path)
        return original(path)

    monkeypatch.setattr(file_mod.os, 'listdir', listdir)
    movies = scan_movies(str(tmp_path))
    assert [movie.dvdid for movie in movies] == ['ABC-123']


def test_macos_filename_cannot_contain_slash(monkeypatch):
    import javsp.file as file_mod

    monkeypatch.setattr(file_mod, 'platform', 'darwin')
    assert file_mod.replace_illegal_chars('A/B:C') == 'A／B：C'


def test_format_large_file_size():
    from javsp.file import get_fmt_size

    assert get_fmt_size(1024 ** 5) == '1.00 PiB'
    assert get_fmt_size(1024 ** 4) == '1.00 TiB'


def test_subtitle_extension_is_case_insensitive(tmp_path, monkeypatch):
    import javsp.file as file_mod

    monkeypatch.setattr(file_mod, '_sub_files', {})
    path = tmp_path / 'ABC-123.SRT'
    path.write_text('sample', encoding='utf-8')
    assert file_mod.find_subtitle_in_dir(str(tmp_path), 'ABC-123') == str(path)
