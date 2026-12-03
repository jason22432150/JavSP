import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from javsp.lib import * 


def test_detect_special_attr():
    run = detect_special_attr

    # 定义测试用例
    assert run('STARS-225_UNCENSORED_LEAKED.mp4') == 'U'
    assert run('STARS-225_UNCENSORED_LEAKED-C.mp4') == 'UC'
    assert run('STARS-225_无码.mp4') == ''
    assert run('STARS-225_无码流出.mp4') == 'U'
    assert run('STARS-225_无码破解.mp4') == 'U'
    assert run('STARS-225_UNCEN.mp4') == 'U'
    assert run('STARS-225_UNCEN-C.mp4') == 'UC'
    assert run('STARS-225u.mp4', 'STARS-225') == 'U'
    assert run('STARS-225C.mp4', 'STARS-225') == 'C'
    assert run('STARS-225uC.mp4', 'STARS-225') == 'UC'
    assert run('STARS225u.mp4', 'STARS-225') == 'U'
    assert run('STARS225C.mp4', 'STARS-225') == 'C'
    assert run('STARS225uC.mp4', 'STARS-225') == 'UC'
    assert run('STARS-225CD1.mp4', 'STARS-225') == ''
    assert run('stars225cd2.mp4', 'STARS-225') == ''


def test_resource_path_frozen_independent_of_cwd(tmp_path, monkeypatch):
    from pathlib import Path
    bundle = tmp_path / 'bundle'
    launch = tmp_path / 'launch'
    bundle.mkdir()
    launch.mkdir()
    (bundle / 'image').mkdir()
    (bundle / 'image' / 'resource.txt').write_text('bundled', encoding='utf-8')
    (launch / 'image').mkdir()
    (launch / 'image' / 'resource.txt').write_text('wrong', encoding='utf-8')
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(bundle / 'JavSP.exe'))
    monkeypatch.chdir(launch)
    path = Path(resource_path('image/resource.txt'))
    assert path == bundle / 'image' / 'resource.txt'
    assert path.read_text(encoding='utf-8') == 'bundled'
    monkeypatch.chdir(tmp_path)
    assert Path(resource_path('image/resource.txt')) == path


def test_resource_path_source_independent_of_cwd(tmp_path, monkeypatch):
    from pathlib import Path
    import javsp.lib as lib
    monkeypatch.setattr(sys, 'frozen', False, raising=False)
    monkeypatch.chdir(tmp_path)
    assert Path(resource_path('config.yml')) == Path(lib.__file__).resolve().parent.parent / 'config.yml'
