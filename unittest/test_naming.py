"""Offline regression tests for local filename planning."""
import os
from types import SimpleNamespace

import pytest

from javsp.config import Cfg
from javsp.datatype import Movie, MovieInfo
from javsp.naming import generate_names


def _movie(tmp_path, count=1):
    movie = Movie('TEST-001')
    movie.info = MovieInfo('TEST-001')
    movie.info.title = 'Example title'
    movie.files = [str(tmp_path / f'input{i}.mp4') for i in range(count)]
    return movie


def _config(monkeypatch, tmp_path, limit, **updates):
    cfg = Cfg()
    path = cfg.summarizer.path.model_copy(update={
        'output_folder_pattern': str(tmp_path / '{title}'),
        'basename_pattern': '{num}',
        'length_maximum': limit,
        'length_by_byte': True,
    })
    summarizer = cfg.summarizer.model_copy(update={'path': path, **updates})
    monkeypatch.setattr('javsp.naming.Cfg', lambda: SimpleNamespace(summarizer=summarizer))
    return summarizer


def _limit(tmp_path, extra):
    return len(os.path.abspath(tmp_path).encode('utf-8')) + extra


def test_names_include_all_multipart_suffixes(tmp_path, monkeypatch):
    limit = _limit(tmp_path, 42)
    _config(monkeypatch, tmp_path, limit)
    movie = _movie(tmp_path, 12)
    movie.info.title = '長' * 40
    generate_names(movie)
    for i in range(1, 13):
        path = os.path.join(movie.save_dir, movie.basename + f'-CD{i}.mp4')
        assert len(os.path.abspath(path).encode('utf-8')) <= limit
    assert movie.info.nfo_title.endswith('長' * 40)


def test_sidecar_path_length_is_checked(tmp_path, monkeypatch):
    limit = _limit(tmp_path, 30)
    cfg = _config(monkeypatch, tmp_path, limit)
    nfo = cfg.nfo.model_copy(update={'basename_pattern': '{title}'})
    monkeypatch.setattr('javsp.naming.Cfg', lambda: SimpleNamespace(
        summarizer=cfg.model_copy(update={'nfo': nfo})))
    movie = _movie(tmp_path)
    movie.info.title = 'Example' * 20
    generate_names(movie)
    assert len(os.path.abspath(movie.nfo_file).encode('utf-8')) <= limit


def test_impossible_length_leaves_paths_unassigned(tmp_path, monkeypatch):
    _config(monkeypatch, tmp_path, 1)
    movie = _movie(tmp_path)
    with pytest.raises(ValueError, match='Output path exceeds'):
        generate_names(movie)
    assert movie.save_dir is None
    assert movie.nfo_file is None


def test_no_move_preserves_filename_stem(tmp_path, monkeypatch):
    _config(monkeypatch, tmp_path, _limit(tmp_path, 120), move_files=False)
    movie = _movie(tmp_path)
    movie.files = [str(tmp_path / 'sample.mp4.name.mp4')]
    generate_names(movie)
    assert movie.basename == 'sample.mp4.name'
    assert movie.save_dir == str(tmp_path)


def test_invalid_basename_template(tmp_path, monkeypatch):
    cfg = _config(monkeypatch, tmp_path, _limit(tmp_path, 120))
    path = cfg.path.model_copy(update={'basename_pattern': '../escape'})
    monkeypatch.setattr('javsp.naming.Cfg', lambda: SimpleNamespace(
        summarizer=cfg.model_copy(update={'path': path})))
    movie = _movie(tmp_path)
    with pytest.raises(ValueError, match='Invalid basename'):
        generate_names(movie)
    assert movie.save_dir is None
