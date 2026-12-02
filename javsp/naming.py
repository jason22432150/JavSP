"""Generate and validate local file names before creating any files."""
import logging
import os
import re

from javsp.config import Cfg
from javsp.datatype import Movie
from javsp.file import replace_illegal_chars
from javsp.func import split_by_punc

logger = logging.getLogger(__name__)


def _clean(value):
    value = '' if value is None else str(value)
    return replace_illegal_chars(re.sub(r'[\x00-\x1f]', '', value).strip())


def _basename(value):
    value = value.strip()
    if not value or value in ('.', '..') or '/' in value or os.path.basename(value) != value:
        raise ValueError(f'Invalid basename template result: {value!r}')
    return value


def _length(path, by_byte):
    path = os.path.abspath(path)
    return len(path.encode('utf-8')) if by_byte else len(path)


def generate_names(movie: Movie):
    """Assign names only after all planned output paths fit the configured limit."""
    if not movie.files or movie.info is None:
        raise ValueError('Missing source files or metadata')
    cfg = Cfg().summarizer
    info = movie.info
    fields = info.get_info_dic()
    actors = info.actress
    if actors and len(actors) > cfg.path.max_actress_count:
        actors = actors[:cfg.path.max_actress_count] + ['…']
    fields['actress'] = ','.join(actors) if actors else cfg.default.actress
    fields = {key: _clean(value) for key, value in fields.items()}
    nfo_title = cfg.nfo.title_pattern.format(**fields)
    original = fields.copy()
    fields['num'] += movie.attr_str

    def render():
        if cfg.move_files:
            folder = os.path.normpath(cfg.path.output_folder_pattern.format(**fields).strip())
            basename = _basename(cfg.path.basename_pattern.format(**fields))
        else:
            folder = os.path.dirname(movie.files[0]) or '.'
            basename = os.path.splitext(os.path.basename(movie.files[0]))[0]
        nfo = os.path.join(folder, _basename(cfg.nfo.basename_pattern.format(**fields)) + '.nfo')
        fanart = os.path.join(folder, _basename(cfg.fanart.basename_pattern.format(**fields)) + '.jpg')
        poster = None if movie.data_src == 'fc2' else os.path.join(
            folder, _basename(cfg.cover.basename_pattern.format(**fields)) + '.jpg')
        paths = [nfo, fanart]
        if poster:
            paths.append(poster)
        if cfg.move_files:
            for i, source in enumerate(movie.files, start=1):
                suffix = f'-CD{i}' if len(movie.files) > 1 else ''
                paths.append(os.path.join(folder, basename + suffix + os.path.splitext(source)[1]))
        fits = all(_length(path, cfg.path.length_by_byte) <= cfg.path.length_maximum
                   for path in paths)
        return fits, (folder, basename, nfo, fanart, poster)

    fits, names = render()
    if not fits:
        # Limit fallback work even for exceptionally long input metadata.
        for key in ('title', 'rawtitle'):
            fields[key] = fields[key][:cfg.path.length_maximum]
        fits, names = render()
    while not fits:
        key = max(('title', 'rawtitle'), key=lambda k: len(fields[k]))
        if not fields[key]:
            raise ValueError('Output path exceeds configured length even without titles')
        value = fields[key]
        parts = [part for part in split_by_punc(value) if part]
        shortened = ''.join(parts[:-1]).rstrip() if len(parts) > 1 else value[:-1].rstrip()
        fields[key] = shortened if len(shortened) < len(value) else value[:-1]
        fits, names = render()

    movie.save_dir, movie.basename, movie.nfo_file, movie.fanart_file, movie.poster_file = names
    info.label = original['label'].upper()
    info.nfo_title = nfo_title
    for key in ('title', 'rawtitle'):
        if fields[key] != original[key]:
            logger.info('已自動截短 %s 以符合路徑限制', key)
