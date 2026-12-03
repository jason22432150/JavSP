"""定义数据类型和一些通用性的对数据类型的操作"""
import os
import csv
import json
import logging
from functools import cached_property

from javsp.config import Cfg
from javsp.lib import resource_path, detect_special_attr
from javsp.fileops import move_no_replace, path_key


logger = logging.getLogger(__name__)
filemove_logger = logging.getLogger('filemove')


def _unique_path_in_central_duplicate_folder(intended_dst: str, dup_root: str, reserved=()) -> str:
    """當 intended_dst 已被佔用時，在集中重複資料夾 dup_root 下產生尚未存在的目標路徑。

    檔名與 intended_dst 的檔名相同；若該檔已存在則依序嘗試 ``name (2).ext``、``name (3).ext`` …。
    """
    dup_root = os.path.abspath(dup_root)
    os.makedirs(dup_root, exist_ok=True)
    base_name = os.path.basename(intended_dst)
    stem, ext = os.path.splitext(base_name)
    candidate = os.path.join(dup_root, base_name)
    if not os.path.lexists(candidate) and path_key(candidate) not in reserved:
        return candidate
    n = 2
    while n < 100000:
        candidate = os.path.join(dup_root, f'{stem} ({n}){ext}')
        if not os.path.lexists(candidate) and path_key(candidate) not in reserved:
            return candidate
        n += 1
    raise OSError(f'無法在重複影片資料夾內產生不重複檔名: {dup_root}')

class MovieInfo:
    def __init__(self, dvdid: str = None, /, *, cid: str = None, from_file=None):
        """
        Args:
            dvdid ([str], optional): 番号，要通过其他方式创建实例时此参数应留空
            from_file: 从指定的文件(json格式)中加载数据来创建实例
        """
        arg_count = len([i for i in [dvdid, cid, from_file] if i])
        if arg_count != 1:
            raise TypeError(f'Require 1 parameter but {arg_count} given')
        if isinstance(dvdid, Movie):
            self.dvdid = dvdid.dvdid
            self.cid = dvdid.cid
        else:
            self.dvdid = dvdid      # DVD ID，即通常的番号
            self.cid = cid          # DMM Content ID
        # 创建类的默认属性
        self.url = None             # 影片页面的URL
        self.plot = None            # 故事情节
        self.cover = None           # 封面图片（URL）
        self.big_cover = None       # 高清封面图片（URL）
        self.genre = None           # 影片分类的标签
        self.genre_id = None        # 影片分类的标签的ID，用于解决部分站点多个genre同名的问题，也便于管理多语言的genre
        self.genre_norm = None      # 统一后的影片分类的标签
        self.score = None           # 评分（10分制，为方便提取写入和保持统一，应以字符串类型表示）
        self.title = None           # 影片标题（不含番号）
        self.ori_title = None       # 原始影片标题，仅在标题被处理过时才对此字段赋值
        self.magnet = None          # 磁力链接
        self.serial = None          # 系列
        self.actress = None         # 出演女优
        self.actress_pics = None    # 出演女优的头像。单列一个字段，便于满足不同的使用需要
        self.director = None        # 导演
        self.duration = None        # 影片时长
        self.producer = None        # 制作商
        self.publisher = None       # 发行商
        self.uncensored = None      # 是否为无码影片
        self.publish_date = None    # 发布日期
        self.preview_pics = None    # 预览图片（URL）
        self.preview_video = None   # 预览视频（URL）

        if from_file:
            if os.path.isfile(from_file):
                self.load(from_file)
            else:
                raise TypeError(f"Invalid file path: '{from_file}'")

    def __str__(self) -> str:
        d = vars(self)
        return json.dumps(d, indent=2, ensure_ascii=False)

    def __repr__(self) -> str:
        if self.dvdid:
            expression = f"('{self.dvdid}')"
        else:
            expression = f"('cid={self.cid}')"
        return __class__.__name__ + expression

    def __eq__(self, other) -> bool:
        if isinstance(other, self.__class__):
            return self.__dict__ == other.__dict__
        else:
            return False

    def dump(self, filepath=None, crawler=None) -> None:
        if not filepath:
            id = self.dvdid if self.dvdid else self.cid
            if crawler:
                filepath = f'../unittest/data/{id} ({crawler}).json'
                filepath = os.path.join(os.path.dirname(__file__), filepath)
            else:
                filepath = id + '.json'
        with open(filepath, 'wt', encoding='utf-8') as f:
            f.write(str(self))

    def load(self, filepath) -> None:
        with open(filepath, 'rt', encoding='utf-8') as f:
            d = json.load(f)
        # 更新对象属性
        attrs = vars(self).keys()
        for k, v in d.items():
            if k in attrs:
                self.__setattr__(k, v)

    def get_info_dic(self):
        """生成用来填充模板的字典"""
        info = self
        d = {}
        d['num'] = info.dvdid or info.cid
        d['title'] = info.title or Cfg().summarizer.default.title
        d['rawtitle'] = info.ori_title or d['title']
        d['actress'] = ','.join(info.actress) if info.actress else Cfg().summarizer.default.actress
        d['score'] = info.score or '0'
        d['censor'] = Cfg().summarizer.censor_options_representation[1 if info.uncensored else 0]
        d['serial'] = info.serial or Cfg().summarizer.default.series
        d['director'] = info.director or Cfg().summarizer.default.director
        d['producer'] = info.producer or Cfg().summarizer.default.producer
        d['publisher'] = info.publisher or Cfg().summarizer.default.publisher
        d['date'] = info.publish_date or '0000-00-00'
        d['year'] = d['date'].split('-')[0]
        # cid中不会出现'-'，可以直接从d['num']拆分出label
        num_items = d['num'].split('-')
        d['label'] = num_items[0] if len(num_items) > 1 else '---'
        d['genre'] = ','.join(info.genre_norm if info.genre_norm else info.genre if info.genre else [])

        return d


class Movie:
    """用于关联影片文件的类"""
    def __init__(self, dvdid=None, /, *, cid=None) -> None:
        arg_count = len([i for i in (dvdid, cid) if i])
        if arg_count != 1:
            raise TypeError(f'Require 1 parameter but {arg_count} given')
        # 创建类的默认属性
        self.dvdid = dvdid              # DVD ID，即通常的番号
        self.cid = cid                  # DMM Content ID
        self.files = []                 # 关联到此番号的所有影片文件的列表（用于管理带有多个分片的影片）
        self.data_src = 'normal'        # 数据源：不同的数据源将使用不同的爬虫
        self.info: MovieInfo = None     # 抓取到的影片信息
        self.save_dir = None            # 存放影片、封面、NFO的文件夹路径
        self.basename = None            # 按照命名模板生成的不包含路径和扩展名的basename
        self.nfo_file = None            # nfo文件的路径
        self.fanart_file = None         # fanart文件的路径
        self.poster_file = None         # poster文件的路径
        self.guid = None                # GUI使用的唯一标识，通过dvdid和files做md5生成

    @cached_property
    def hard_sub(self) -> bool:
        """影片文件带有内嵌字幕"""
        return 'C' in self.attr_str

    @cached_property
    def uncensored(self) -> bool:
        """影片文件是无码流出/无码破解版本（很多种子并不严格区分这两种，故这里也不进一步细分）"""
        return 'U' in self.attr_str

    @cached_property
    def attr_str(self) -> str:
        """用来标示影片文件的额外属性的字符串(空字符串/-U/-C/-UC)"""
        # 暂不支持多分片的影片
        if len(self.files) != 1:
            return ''
        r = detect_special_attr(self.files[0], self.dvdid)
        if r:
            r = '-' + r
        return r

    def __repr__(self) -> str:
        if self.cid and self.data_src == 'cid':
            expression = f"('cid={self.cid}')"
        else:
            expression = f"('{self.dvdid}')"
        return __class__.__name__ + expression

    def rename_files(self, use_hardlink: bool = False) -> None:
        """根據命名規則移動（重命名）影片檔案。目標已存在且設定了 duplicate_video_folder 時，改存至該集中資料夾。"""
        self.new_paths = []
        if not self.files:
            raise ValueError('No source files to organize')
        dup_pool = Cfg().summarizer.path.duplicate_video_folder
        plan = []
        reserved = set()
        source_keys = {path_key(src) for src in self.files}
        if len(source_keys) != len(self.files):
            raise ValueError('Duplicate source paths')

        # Validate all source and destination paths before moving any file.
        for i, src in enumerate(self.files, start=1):
            if os.path.islink(src) or not os.path.isfile(src):
                raise OSError(f'Not a regular source file: {src}')
            ext = os.path.splitext(src)[1]
            suffix = f'-CD{i}' if len(self.files) > 1 else ''
            dst = os.path.abspath(os.path.join(self.save_dir, self.basename + suffix + ext))
            key = path_key(dst)
            if key == path_key(src):
                plan.append((src, dst))
                reserved.add(key)
                continue
            if os.path.lexists(dst) or key in reserved or key in source_keys:
                if dup_pool is None:
                    raise FileExistsError(f'File exists: {dst}')
                dup_root = os.path.abspath(os.fspath(dup_pool))
                dst = _unique_path_in_central_duplicate_folder(dst, dup_root, reserved | source_keys)
                key = path_key(dst)
                logger.info('目標檔已存在，改存至集中重複資料夾: "%s"', dst)
            if not os.path.isdir(os.path.dirname(dst)):
                raise FileNotFoundError(os.path.dirname(dst))
            reserved.add(key)
            plan.append((src, dst))

        for src, dst in plan:
            if path_key(src) != path_key(dst):
                move_no_replace(src, dst, hardlink=use_hardlink)
            self.new_paths.append(dst)
            filemove_logger.debug('整理檔案: "%s" -> "%s"', src, dst)

        # Directory cleanup is best-effort, never remove the working/output directory.
        if not use_hardlink:
            protected = {path_key(os.getcwd()), path_key(self.save_dir)}
            for directory in {os.path.abspath(os.path.dirname(src)) for src, _ in plan}:
                if path_key(directory) not in protected:
                    try:
                        os.rmdir(directory)
                    except OSError:
                        logger.debug('保留來源資料夾: %s', directory)



class GenreMap(dict):
    """genre的映射表"""
    def __init__(self, file):
        genres = {}
        with open(resource_path(file), newline='', encoding='utf-8-sig') as csvfile:
            reader = csv.DictReader(csvfile)
            try:
                for row in reader:
                    genres[row['id']] = row['translate']
            except UnicodeDecodeError:
                logger.error('CSV file must be saved as UTF-8-BOM to edit is in Excel')
            except KeyError:
                logger.error("The columns 'id' and 'translate' must exist in the csv file")
        self.update(genres)

    def map(self, ls):
        """将列表ls按照内置的映射进行替换：保留映射表中不存在的键，删除值为空的键"""
        mapped = [self.get(i, i) for i in ls]
        cleaned = [i for i in mapped if i]  # 译文为空表示此genre应当被删除
        return cleaned
