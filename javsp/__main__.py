import os
import re
import sys
import json
import time
import logging
from dataclasses import dataclass
from PIL import Image
from pydantic import ValidationError
from pydantic_extra_types.pendulum_dt import Duration
import socket
import requests
import threading
from urllib3.exceptions import NameResolutionError
from typing import Dict, List, Tuple

sys.stdout.reconfigure(encoding='utf-8')

import colorama
import pretty_errors
from colorama import Fore, Style
from tqdm import tqdm


pretty_errors.configure(display_link=True)


from javsp.print import TqdmOut
from javsp.cropper import Cropper, get_cropper


# 将StreamHandler的stream修改为TqdmOut，以与Tqdm协同工作
root_logger = logging.getLogger()
for handler in root_logger.handlers:
    if type(handler) == logging.StreamHandler:
        handler.stream = TqdmOut

logger = logging.getLogger('main')

# selenium 的 DEBUG log 會原文印出 send_keys 內容（含帳號密碼），不可隨 root 一起降到 DEBUG
NOISY_THIRD_PARTY_LOGGERS = ('selenium', 'urllib3')


def setup_file_logging(log_name: str = 'JavSP.log') -> str:
    """將 root logger 的檔案輸出寫入 JavSP.log（執行時 cwd 的絕對路徑）。

    須在 ``os.chdir`` 到掃描目錄之前呼叫，使日誌落在啟動目錄（與 Issue 模板約定一致）。
    回傳寫入的絕對路徑。
    """
    log_path = os.path.abspath(log_name)
    root = logging.getLogger()
    # 避免重複加入相同路徑的 FileHandler（例如測試重複呼叫）
    for h in root.handlers:
        if isinstance(h, logging.FileHandler):
            try:
                if os.path.abspath(getattr(h, 'baseFilename', '')) == log_path:
                    return log_path
            except OSError:
                pass

    if not root.handlers:
        logging.basicConfig(level=logging.INFO)

    file_handler = logging.FileHandler(log_path, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(
        logging.Formatter('%(asctime)s [%(levelname)s] %(name)s: %(message)s')
    )
    root.addHandler(file_handler)
    if root.level > logging.DEBUG or root.level == logging.NOTSET:
        root.setLevel(logging.DEBUG)
    for name in NOISY_THIRD_PARTY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)
    return log_path


@dataclass
class CrawlerAttemptReport:
    """單一抓取器（站點模組）的嘗試結果，供終端摘要顯示。"""

    site: str
    success: bool
    detail: str = ''


from javsp.lib import resource_path
from javsp.nfo import write_nfo
from javsp.file import *
from javsp.func import *
from javsp.image import *
from javsp.datatype import Movie, MovieInfo
from javsp.web.base import download
from javsp.web.exceptions import *
from javsp.web.translate import translate_movie_info

from javsp.config import Cfg, CrawlerID
from javsp.chromedriver_manager import ensure_chromedriver
from javsp.excel_export import ScrapeExcelRecord, write_scrape_excel
from javsp.prompt import prompt

actressAliasMap = {}

def resolve_alias(name):
    """将别名解析为固定的名字"""
    for fixedName, aliases in actressAliasMap.items():
        if name in aliases:
            return fixedName
    return name  # 如果找不到别名对应的固定名字，则返回原名


def import_crawlers():
    """按配置文件的抓取器顺序将该字段转换为抓取器的函数列表"""
    unknown_mods = []
    for _, mods in Cfg().crawler.selection.items():
        valid_mods = []
        for name in mods:
            try:
                # 导入fc2fan抓取器的前提: 配置了fc2fan的本地路径
                # if name == 'fc2fan' and (not os.path.isdir(Cfg().Crawler.fc2fan_local_path)):
                #     logger.debug('由于未配置有效的fc2fan路径，已跳过该抓取器')
                #     continue
                import_name = 'javsp.web.' + name
                __import__(import_name)
                valid_mods.append(import_name)  # 抓取器有效: 使用完整模块路径，便于程序实际使用
            except ModuleNotFoundError:
                unknown_mods.append(name)       # 抓取器无效: 仅使用模块名，便于显示
    if unknown_mods:
        logger.warning('配置的抓取器无效: ' + ', '.join(unknown_mods))


# 爬虫是IO密集型任务，可以通过多线程提升效率
def parallel_crawler(movie: Movie, tqdm_bar=None):
    """使用多線程抓取不同網站的資料；回傳 (成功彙總用 dict, 各站嘗試結果列表)。"""
    outcomes: Dict[str, CrawlerAttemptReport] = {}
    outcomes_lock = threading.Lock()

    def wrapper(parser, info: MovieInfo, retry: int, site_key: str) -> None:
        """對抓取器函數包裝：提示、tqdm、重試，並寫入該站結果。"""
        crawler_name = threading.current_thread().name

        def record_fail(detail: str) -> None:
            with outcomes_lock:
                outcomes[site_key] = CrawlerAttemptReport(site_key, False, detail)

        def record_ok() -> None:
            movie_id = info.dvdid or info.cid
            logger.debug(f"{crawler_name}: 抓取成功: '{movie_id}': '{info.url}'")
            setattr(info, 'success', True)
            url_note = (info.url or '').strip()
            with outcomes_lock:
                outcomes[site_key] = CrawlerAttemptReport(site_key, True, url_note)
            if isinstance(tqdm_bar, tqdm):
                tqdm_bar.set_description(f'{crawler_name}: 抓取完成')

        for cnt in range(retry):
            try:
                parser(info)
                record_ok()
                return
            except MovieNotFoundError as e:
                logger.debug(e)
                record_fail('站上未找到此番號或頁面')
                return
            except MovieDuplicateError as e:
                logger.exception(e)
                record_fail(str(e))
                return
            except (SiteBlocked, SitePermissionError, CredentialError) as e:
                logger.error(e)
                record_fail(str(e))
                return
            except WebsiteError as e:
                logger.warning('%s: %s', crawler_name, e)
                record_fail(str(e))
                if isinstance(tqdm_bar, tqdm):
                    tqdm_bar.set_description(f'{crawler_name}: {e}')
                return
            except requests.exceptions.RequestException as e:
                logger.debug(
                    f'{crawler_name}: 网络错误，正在重试 ({cnt+1}/{retry}): \n{repr(e)}'
                )
                if isinstance(tqdm_bar, tqdm):
                    tqdm_bar.set_description(f'{crawler_name}: 网络错误，正在重试')
                if cnt + 1 >= retry:
                    record_fail(f'網路錯誤（已重試 {retry} 次）')
                    return
            except Exception as e:
                logger.exception(e)
                if cnt + 1 >= retry:
                    record_fail(f'未預期錯誤: {e!s}'[:200])
                    return
        if not hasattr(info, 'success'):
            record_fail('未取得資料（重試結束）')

    # 根据影片的数据源获取对应的抓取器
    crawler_mods: List[CrawlerID] = Cfg().crawler.selection[movie.data_src]

    all_info = {i.value: MovieInfo(movie) for i in crawler_mods}
    # 番号为cid但同时也有有效的dvdid时，也尝试使用普通模式进行抓取
    if movie.data_src == 'cid' and movie.dvdid:
        crawler_mods = crawler_mods + Cfg().crawler.selection.normal
        for i in all_info.values():
            i.dvdid = None
        for i in Cfg().crawler.selection.normal:
            all_info[i.value] = MovieInfo(movie.dvdid)
    planned_order = list(all_info.keys())
    thread_meta: List[Tuple[threading.Thread, str]] = []
    for mod_partial, info in all_info.items():
        mod = f"javsp.web.{mod_partial}"
        parser = getattr(sys.modules[mod], 'parse_data')
        # 将all_info中的info实例传递给parser，parser抓取完成后，info实例的值已经完成更新
        # TODO: 抓取器如果带有parse_data_raw，说明它已经自行进行了重试处理，此时将重试次数设置为1
        if hasattr(sys.modules[mod], 'parse_data_raw'):
            th = threading.Thread(
                target=wrapper, name=mod, args=(parser, info, 1, mod_partial)
            )
        else:
            th = threading.Thread(
                target=wrapper,
                name=mod,
                args=(parser, info, Cfg().network.retry, mod_partial),
            )
        th.start()
        thread_meta.append((th, mod_partial))
    # 等待所有线程结束
    timeout = Cfg().network.retry * Cfg().network.timeout.total_seconds()
    for th, _sk in thread_meta:
        th.join(timeout=timeout)
    for th, site_key in thread_meta:
        if th.is_alive():
            with outcomes_lock:
                outcomes.setdefault(
                    site_key,
                    CrawlerAttemptReport(
                        site_key, False, '執行逾時（執行緒未於時限內結束）'
                    ),
                )
    # 根据抓取结果更新影片类型判定
    if movie.data_src == 'cid' and movie.dvdid:
        titles = [all_info[i].title for i in Cfg().crawler.selection[movie.data_src]]
        if any(titles):
            movie.dvdid = None
            all_info = {k: v for k, v in all_info.items() if k in Cfg().crawler.selection['cid']}
        else:
            logger.debug(f'自动更正影片数据源类型: {movie.dvdid} ({movie.cid}): normal')
            movie.data_src = 'normal'
            movie.cid = None
            all_info = {k: v for k, v in all_info.items() if k not in Cfg().crawler.selection['cid']}
    # 删除抓取失败的站点对应的数据
    all_info = {k:v for k,v in all_info.items() if hasattr(v, 'success')}
    for info in all_info.values():
        del info.success
    # 删除all_info中键名中的'web.'
    all_info = {k[4:]:v for k,v in all_info.items()}
    ordered_reports = [
        outcomes[k]
        if k in outcomes
        else CrawlerAttemptReport(k, False, '無回報狀態')
        for k in planned_order
    ]
    return all_info, ordered_reports


def format_crawl_failure_for_excel(reports: List[CrawlerAttemptReport]) -> str:
    """彙整各站失敗說明，供 Excel「失敗原因」儲存格使用（過長則截斷）。"""
    max_total = 500
    max_each = 120
    bad = [r for r in reports if not r.success]
    if not bad:
        return '未取得資料（無站點失敗細節）'
    parts = []
    for r in bad:
        d = (r.detail or '').strip()
        if len(d) > max_each:
            d = d[: max_each - 3] + '...'
        if d:
            parts.append(f'{r.site}: {d}')
        else:
            parts.append(r.site)
    out = '; '.join(parts)
    if len(out) > max_total:
        out = out[: max_total - 3] + '...'
    return out


def print_crawl_session_summary(
    session: List[Tuple[str, str, List[CrawlerAttemptReport]]],
) -> None:
    """於程式結束整理流程時，在終端印出每部片、各抓取模組的成功／失敗摘要。"""
    if not session:
        return
    sep = '=' * 72
    print()
    print(sep)
    print('抓取結果摘要（各站並發；模組名對應 config 中 crawler.selection）')
    print(sep)
    for dvd_label, data_src, reports in session:
        print(f'\n• 番號 / 識別: {dvd_label}    （data_src={data_src}）')
        ok_sites = [r for r in reports if r.success]
        bad_sites = [r for r in reports if not r.success]
        if ok_sites:
            print('  【成功】有抓到資料：')
            for r in ok_sites:
                if r.detail:
                    disp = r.detail if len(r.detail) <= 100 else r.detail[:97] + '...'
                    print(f'    {Fore.GREEN}- {r.site}:{Style.RESET_ALL} {disp}')
                else:
                    print(f'    {Fore.GREEN}- {r.site}{Style.RESET_ALL}')
        if bad_sites:
            print('  【失敗】：')
            for r in bad_sites:
                print(f'    {Fore.RED}- {r.site}:{Style.RESET_ALL} {r.detail}')
        if not ok_sites and not bad_sites:
            print('  （無抓取站紀錄）')
    print()
    print(sep)
    print()


def info_summary(movie: Movie, all_info: Dict[str, MovieInfo]):
    """汇总多个来源的在线数据生成最终数据"""
    final_info = MovieInfo(movie)
    ########## 部分字段配置了专门的选取逻辑，先处理这些字段 ##########
    # genre
    if 'javdb' in all_info and all_info['javdb'].genre:
        final_info.genre = all_info['javdb'].genre

    ########## 移除所有抓取器数据中，标题尾部的女优名 ##########
    if Cfg().summarizer.title.remove_trailing_actor_name:
        for name, data in all_info.items():
            data.title = remove_trail_actor_in_title(data.title, data.actress)
    ########## 然后检查所有字段，如果某个字段还是默认值，则按照优先级选取数据 ##########
    # parser直接更新了all_info中的项目，而初始all_info是按照优先级生成的，已经符合配置的优先级顺序了
    # 按照优先级取出各个爬虫获取到的信息
    attrs = [i for i in dir(final_info) if not i.startswith('_')]
    covers, big_covers = [], []
    for name, data in all_info.items():
        absorbed = []
        # 遍历所有属性，如果某一属性当前值为空而爬取的数据中含有该属性，则采用爬虫的属性
        for attr in attrs:
            incoming = getattr(data, attr)
            current = getattr(final_info, attr)
            if attr == 'cover':
                if incoming and (incoming not in covers):
                    covers.append(incoming)
                    absorbed.append(attr)
            elif attr == 'big_cover':
                if incoming and (incoming not in big_covers):
                    big_covers.append(incoming)
                    absorbed.append(attr)
            elif attr == 'uncensored':
                if (current is None) and (incoming is not None):
                    setattr(final_info, attr, incoming)
                    absorbed.append(attr)
            else:
                if (not current) and (incoming):
                    setattr(final_info, attr, incoming)
                    absorbed.append(attr)
        if absorbed:
            logger.debug(f"从'{name}'中获取了字段: " + ' '.join(absorbed))
    # 使用网站的番号作为番号
    if Cfg().crawler.respect_site_avid:
        id_weight = {}
        for name, data in all_info.items():
            if data.title:
                if movie.dvdid:
                    id_weight.setdefault(data.dvdid, []).append(name)
                else:
                    id_weight.setdefault(data.cid, []).append(name)
        # 根据权重选择最终番号
        if id_weight:
            id_weight = {k:v for k, v in sorted(id_weight.items(), key=lambda x:len(x[1]), reverse=True)}
            final_id = list(id_weight.keys())[0]
            if movie.dvdid:
                final_info.dvdid = final_id
            else:
                final_info.cid = final_id
    # javdb封面有水印，优先采用其他站点的封面
    javdb_cover = getattr(all_info.get('javdb'), 'cover', None)
    if javdb_cover is not None:
        match Cfg().crawler.use_javdb_cover:
            case UseJavDBCover.fallback:
                covers.remove(javdb_cover)
                covers.append(javdb_cover)
            case UseJavDBCover.no:
                covers.remove(javdb_cover)

    setattr(final_info, 'covers', covers)
    setattr(final_info, 'big_covers', big_covers)
    # 对cover和big_cover赋值，避免后续检查必须字段时出错
    if covers:
        final_info.cover = covers[0]
    if big_covers:
        final_info.big_cover = big_covers[0]
    ########## 部分字段放在最后进行检查 ##########
    # 特殊的 genre
    if final_info.genre is None:
        final_info.genre = []
    if movie.hard_sub:
        final_info.genre.append('内嵌字幕')
    if movie.uncensored:
        final_info.genre.append('无码流出/破解')

    # 女优别名固定
    if Cfg().crawler.normalize_actress_name and bool(final_info.actress_pics):
        final_info.actress = [resolve_alias(i) for i in final_info.actress]
        if final_info.actress_pics:
            final_info.actress_pics = {
                resolve_alias(key): value for key, value in final_info.actress_pics.items()
            }

    # 检查是否所有必需的字段都已经获得了值
    for attr in Cfg().crawler.required_keys:
        if not getattr(final_info, attr, None):
            logger.error(f"所有抓取器均未获取到字段: '{attr}'，抓取失败")
            return False
    # 必需字段均已获得了值：将最终的数据附加到movie
    movie.info = final_info
    return True

def generate_names(movie: Movie):
    """按照模板生成相关文件的文件名"""

    def legalize_path(path: str):
        """
            Windows下文件名中不能包含换行 #467
            所以这里对文件路径进行合法化
        """
        return ''.join(c for c in path if c not in {'\n'})

    info = movie.info
    # 准备用来填充命名模板的字典
    d = info.get_info_dic()

    if info.actress and len(info.actress) > Cfg().summarizer.path.max_actress_count:
        logging.debug('女优人数过多，按配置保留了其中的前n个: ' + ','.join(info.actress))
        actress = info.actress[:Cfg().summarizer.path.max_actress_count] + ['…']
    else:
        actress = info.actress
    d['actress'] = ','.join(actress) if actress else Cfg().summarizer.default.actress

    # 保存label供后面判断裁剪图片的方式使用
    setattr(info, 'label', d['label'].upper())
    # 处理字段：替换不能作为文件名的字符，移除首尾的空字符
    for k, v in d.items():
        d[k] = replace_illegal_chars(v.strip())

    # 生成nfo文件中的影片标题
    nfo_title = Cfg().summarizer.nfo.title_pattern.format(**d)
    setattr(info, 'nfo_title', nfo_title)
    
    # 使用字典填充模板，生成相关文件的路径（多分片影片要考虑CD-x部分）
    cdx = '' if len(movie.files) <= 1 else '-CD1'
    if hasattr(info, 'title_break'):
        title_break = info.title_break
    else:
        title_break = split_by_punc(d['title'])
    if hasattr(info, 'ori_title_break'):
        ori_title_break = info.ori_title_break
    else:
        ori_title_break = split_by_punc(d['rawtitle'])
    copyd = d.copy()

    def legalize_info():
        if movie.save_dir != None:
            movie.save_dir = legalize_path(movie.save_dir)
        if movie.nfo_file != None:
            movie.nfo_file = legalize_path(movie.nfo_file)
        if movie.fanart_file != None:
            movie.fanart_file = legalize_path(movie.fanart_file)
        if movie.poster_file != None:
            movie.poster_file = legalize_path(movie.poster_file)
        if d['title'] != copyd['title']:
            logger.info(f"自动截短标题为:\n{copyd['title']}")
        if d['rawtitle'] != copyd['rawtitle']:
            logger.info(f"自动截短原始标题为:\n{copyd['rawtitle']}")
        return

    copyd['num'] = copyd['num'] + movie.attr_str
    longest_ext = max((os.path.splitext(i)[1] for i in movie.files), key=len)
    for end in range(len(ori_title_break), 0, -1):
        copyd['rawtitle'] = replace_illegal_chars(''.join(ori_title_break[:end]).strip())
        for sub_end in range(len(title_break), 0, -1):
            copyd['title'] = replace_illegal_chars(''.join(title_break[:sub_end]).strip())
            if Cfg().summarizer.move_files:
                save_dir = os.path.normpath(Cfg().summarizer.path.output_folder_pattern.format(**copyd)).strip()
                basename = os.path.normpath(Cfg().summarizer.path.basename_pattern.format(**copyd)).strip()
            else:
                # 如果不整理文件，则保存抓取的数据到当前目录
                save_dir = os.path.dirname(movie.files[0])
                filebasename = os.path.basename(movie.files[0])
                ext = os.path.splitext(filebasename)[1]
                basename = filebasename.replace(ext, '')
            long_path = os.path.join(save_dir, basename+longest_ext)
            remaining = get_remaining_path_len(os.path.abspath(long_path))
            if remaining > 0:
                movie.save_dir = save_dir
                movie.basename = basename
                movie.nfo_file = os.path.join(save_dir, Cfg().summarizer.nfo.basename_pattern.format(**copyd) + '.nfo')
                movie.fanart_file = os.path.join(save_dir, Cfg().summarizer.fanart.basename_pattern.format(**copyd) + '.jpg')
                # FC2 僅使用 fanart，不產生 poster（與一般佈局區隔，避免多餘的直式裁切圖）
                movie.poster_file = (
                    None if movie.data_src == 'fc2' else
                    os.path.join(save_dir, Cfg().summarizer.cover.basename_pattern.format(**copyd) + '.jpg')
                )
                return legalize_info()
    else:
        # 以防万一，当整理路径非常深或者标题起始很长一段没有标点符号时，硬性截短生成的名称
        copyd['title'] = copyd['title'][:remaining]
        copyd['rawtitle'] = copyd['rawtitle'][:remaining]
        # 如果不整理文件，则保存抓取的数据到当前目录
        if not Cfg().summarizer.move_files:
            save_dir = os.path.dirname(movie.files[0])
            filebasename = os.path.basename(movie.files[0])
            ext = os.path.splitext(filebasename)[1]
            basename = filebasename.replace(ext, '')
        else:
            save_dir = os.path.normpath(Cfg().summarizer.path.output_folder_pattern.format(**copyd)).strip()
            basename = os.path.normpath(Cfg().summarizer.path.basename_pattern.format(**copyd)).strip()
        movie.save_dir = save_dir
        movie.basename = basename

        movie.nfo_file = os.path.join(save_dir, Cfg().summarizer.nfo.basename_pattern.format(**copyd) + '.nfo')
        movie.fanart_file = os.path.join(save_dir, Cfg().summarizer.fanart.basename_pattern.format(**copyd) + '.jpg')
        movie.poster_file = (
            None if movie.data_src == 'fc2' else
            os.path.join(save_dir, Cfg().summarizer.cover.basename_pattern.format(**copyd) + '.jpg')
        )

        return legalize_info()

def reviewMovieID(all_movies, root):
    """人工检查每一部影片的番号"""
    count = len(all_movies)
    logger.info('进入手动模式检查番号: ')
    for i, movie in enumerate(all_movies, start=1):
        id = repr(movie)[7:-2]
        print(f'[{i}/{count}]\t{Fore.LIGHTMAGENTA_EX}{id}{Style.RESET_ALL}, 对应文件:')
        relpaths = [os.path.relpath(i, root) for i in movie.files]
        print('\n'.join(['  '+i for i in relpaths]))
        s = prompt("回车确认当前番号，或直接输入更正后的番号（如'ABC-123'或'cid:sqte00300'）", "更正后的番号")
        if not s:
            logger.info(f"已确认影片番号: {','.join(relpaths)}: {id}")
        else:
            s = s.strip()
            s_lc = s.lower()
            if s_lc.startswith(('cid:', 'cid=')):
                new_movie = Movie(cid=s_lc[4:])
                new_movie.data_src = 'cid'
                new_movie.files = movie.files
            elif s_lc.startswith('fc2'):
                new_movie = Movie(s)
                new_movie.data_src = 'fc2'
                new_movie.files = movie.files
            else:
                new_movie = Movie(s)
                new_movie.data_src = 'normal'
                new_movie.files = movie.files
            all_movies[i-1] = new_movie
            new_id = repr(new_movie)[7:-2]
            logger.info(f"已更正影片番号: {','.join(relpaths)}: {id} -> {new_id}")
        print()


SUBTITLE_MARK_FILE = Image.open(os.path.abspath(resource_path('image/sub_mark.png')))
UNCENSORED_MARK_FILE = Image.open(os.path.abspath(resource_path('image/unc_mark.png')))

def process_poster(movie: Movie):
    def should_use_ai_crop_match(label):
        for r in Cfg().summarizer.cover.crop.on_id_pattern:
            if re.match(r, label):
                return True
        return False
    crop_engine = None
    if (movie.info.uncensored or
       movie.data_src == 'fc2' or
       should_use_ai_crop_match(movie.info.label.upper())):
        crop_engine = Cfg().summarizer.cover.crop.engine
    cropper = get_cropper(crop_engine)
    fanart_image = Image.open(movie.fanart_file)
    fanart_cropped = cropper.crop(fanart_image)

    if Cfg().summarizer.cover.add_label:
        if movie.hard_sub:
            fanart_cropped = add_label_to_poster(fanart_cropped, SUBTITLE_MARK_FILE, LabelPostion.BOTTOM_RIGHT)
        if movie.uncensored:
            fanart_cropped = add_label_to_poster(fanart_cropped, UNCENSORED_MARK_FILE, LabelPostion.BOTTOM_LEFT)
    fanart_cropped.save(movie.poster_file)

def RunNormalMode(all_movies):
    """普通整理模式；回傳每部片的 Excel 紀錄列表（含刮削失敗列）。"""
    def check_step(result, msg='步骤错误'):
        """检查一个整理步骤的结果，并负责更新tqdm的进度"""
        if result:
            inner_bar.update()
        else:
            raise Exception(msg + '\n')

    outer_bar = tqdm(all_movies, desc='整理影片', ascii=True, leave=False)
    total_step = 6
    if Cfg().translator.engine:
        total_step += 1
    if Cfg().summarizer.extra_fanarts.enabled:
        total_step += 1

    export_records: List[ScrapeExcelRecord] = []
    crawl_session: List[Tuple[str, str, List[CrawlerAttemptReport]]] = []
    try:
        for movie in outer_bar:
            inner_bar = None
            try:
                # 初始化本次循环要整理影片任务
                filenames = [os.path.split(i)[1] for i in movie.files]
                logger.info('正在整理: ' + ', '.join(filenames))
                inner_bar = tqdm(total=total_step, desc='步骤', ascii=True, leave=False)
                # 依次执行各个步骤
                inner_bar.set_description(f'启动并发任务')
                all_info, crawl_reports = parallel_crawler(movie, inner_bar)
                label = movie.dvdid or (movie.cid if movie.cid else '?')
                crawl_session.append((label, movie.data_src, crawl_reports))
                msg = f'为其配置的{len(Cfg().crawler.selection[movie.data_src])}个抓取器均未获取到影片信息'
                # 單片抓取全失敗時略過該片，繼續處理批次內其他影片（不再中斷整個程序）
                if not all_info:
                    logger.error(msg.strip())
                    export_records.append(
                        ScrapeExcelRecord(
                            movie,
                            False,
                            format_crawl_failure_for_excel(crawl_reports),
                        )
                    )
                    continue
                inner_bar.update()

                inner_bar.set_description('汇总数据')
                has_required_keys = info_summary(movie, all_info)
                check_step(has_required_keys)

                if Cfg().translator.engine:
                    inner_bar.set_description('翻译影片信息')
                    success = translate_movie_info(movie.info)
                    check_step(success)

                generate_names(movie)
                check_step(movie.save_dir, '无法按命名规则生成目标文件夹')
                if not os.path.exists(movie.save_dir):
                    os.makedirs(movie.save_dir)

                inner_bar.set_description('下载封面图片')
                if Cfg().summarizer.cover.highres:
                    cover_dl = download_cover(movie.info.covers, movie.fanart_file, movie.info.big_covers)
                else:
                    cover_dl = download_cover(movie.info.covers, movie.fanart_file)
                check_step(cover_dl, '下载封面图片失败')
                cover, pic_path = cover_dl
                # 确保实际下载的封面的url与即将写入到movie.info中的一致
                if cover != movie.info.cover:
                    movie.info.cover = cover
                # 根据实际下载的封面的格式更新fanart/poster等图片的文件名
                if pic_path != movie.fanart_file:
                    movie.fanart_file = pic_path
                    actual_ext = os.path.splitext(pic_path)[1]
                    if movie.poster_file:
                        movie.poster_file = os.path.splitext(movie.poster_file)[0] + actual_ext

                if movie.poster_file:
                    process_poster(movie)

                check_step(True)

                if Cfg().summarizer.extra_fanarts.enabled:
                    scrape_interval = Cfg().summarizer.extra_fanarts.scrap_interval.total_seconds()
                    inner_bar.set_description('下载剧照')
                    if movie.info.preview_pics:
                        extrafanartdir = movie.save_dir + '/extrafanart'
                        # 重跑整理時目錄可能已存在
                        os.makedirs(extrafanartdir, exist_ok=True)
                        for (id, pic_url) in enumerate(movie.info.preview_pics):
                            inner_bar.set_description(f"Downloading extrafanart {id} from url: {pic_url}")
                            fanart_destination = f"{extrafanartdir}/{id}.png"
                            try:
                                info = download(pic_url, fanart_destination)
                                if valid_pic(fanart_destination):
                                    # 使用實際下載路徑；rate 在 tqdm 極短下載時可能為 None
                                    filesize = get_fmt_size(fanart_destination)
                                    width, height = get_pic_size(fanart_destination)
                                    elapsed = time.strftime("%M:%S", time.gmtime(info['elapsed']))
                                    rate = info.get('rate')
                                    speed = (get_fmt_size(rate) + '/s') if rate is not None else 'N/A'
                                    logger.info(f"已下载剧照{pic_url} {id}.png: {width}x{height}, {filesize} [{elapsed}, {speed}]")
                                else:
                                    logger.warning(f"剧照文件无效，已跳过: {id} {pic_url}")
                                    if os.path.isfile(fanart_destination):
                                        os.remove(fanart_destination)
                            except Exception as e:
                                # 單張失敗不中斷整批（例如 Prestige 地區限制 403、連線逾時）
                                logger.warning(f"下载剧照失败，已跳过: {id} {pic_url}: {e}")
                                if os.path.isfile(fanart_destination):
                                    try:
                                        os.remove(fanart_destination)
                                    except OSError:
                                        pass
                            time.sleep(scrape_interval)
                    check_step(True)

                inner_bar.set_description('写入NFO')
                write_nfo(movie.info, movie.nfo_file)
                check_step(True)
                if Cfg().summarizer.move_files:
                    inner_bar.set_description('移动影片文件')
                    movie.rename_files(Cfg().summarizer.path.hard_link)
                    check_step(True)
                    logger.info(f'整理完成，相关文件已保存到: {movie.save_dir}\n')
                else:
                    logger.info(f'刮削完成，相关文件已保存到: {movie.nfo_file}\n')

                if movie != all_movies[-1] and Cfg().crawler.sleep_after_scraping > Duration(0):
                    time.sleep(Cfg().crawler.sleep_after_scraping.total_seconds())
                export_records.append(ScrapeExcelRecord(movie, True, ''))
            except Exception as e:
                # 單片任一步驟失敗（如封面下載失敗）時記錄並略過，避免中斷整批
                reason = str(e).strip() or type(e).__name__
                logger.error(f'整理失败，已跳过: {reason}')
                logger.debug(reason, exc_info=True)
                export_records.append(ScrapeExcelRecord(movie, False, reason))
            finally:
                if inner_bar is not None:
                    inner_bar.close()
    finally:
        print_crawl_session_summary(crawl_session)
    return export_records


def _is_name_resolution_error(exc: BaseException) -> bool:
    """判斷例外鏈中是否含 DNS 解析失敗；此類錯誤重試不會成功。"""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, (NameResolutionError, socket.gaierror)):
            return True
        reason = getattr(exc, 'reason', None)
        if isinstance(reason, BaseException) and _is_name_resolution_error(reason):
            return True
        args_exc = next((a for a in getattr(exc, 'args', ()) if isinstance(a, BaseException)), None)
        exc = exc.__cause__ or exc.__context__ or args_exc
    return False


def download_cover(covers, fanart_path, big_covers=[]):
    """下载封面图片"""
    # 优先下载高清封面
    for url in big_covers:
        pic_path = get_pic_path(fanart_path, url)
        for _ in range(Cfg().network.retry):
            try:
                info = download(url, pic_path)
                if valid_pic(pic_path):
                    filesize = get_fmt_size(pic_path)
                    width, height = get_pic_size(pic_path)
                    elapsed = time.strftime("%M:%S", time.gmtime(info['elapsed']))
                    rate = info.get('rate')
                    speed = (get_fmt_size(rate) + '/s') if rate is not None else 'N/A'
                    logger.info(f"已下载高清封面: {width}x{height}, {filesize} [{elapsed}, {speed}]")
                    return (url, pic_path)
            except requests.exceptions.HTTPError:
                # HTTPError通常说明猜测的高清封面地址实际不可用，因此不再重试
                break
            except Exception as e:
                logger.debug(e, exc_info=True)
                if _is_name_resolution_error(e):
                    break
    # 如果没有高清封面或高清封面下载失败
    for url in covers:
        pic_path = get_pic_path(fanart_path, url)
        for _ in range(Cfg().network.retry):
            try:
                download(url, pic_path)
                if valid_pic(pic_path):
                    logger.debug(f"已下载封面: '{url}'")
                    return (url, pic_path)
                else:
                    logger.debug(f"图片无效或已损坏: '{url}'，尝试更换下载地址")
                    break
            except Exception as e:
                logger.debug(e, exc_info=True)
                if _is_name_resolution_error(e):
                    logger.warning(f"封面网域无法解析，改试其他地址: '{url}'")
                    break
    logger.error(f"下载封面图片失败")
    logger.debug('big_covers:'+str(big_covers) + ', covers'+str(covers))
    return None

def get_pic_path(fanart_path, url):
    fanart_base = os.path.splitext(fanart_path)[0]
    pic_extend = url.split('.')[-1]
    # 判断 url 是否带？后面的参数
    if '?' in pic_extend:
        pic_extend = pic_extend.split('?')[0]
        
    pic_path = fanart_base + "." + pic_extend
    return pic_path

def error_exit(success, err_info):
    """检查业务逻辑是否成功完成，如果失败则报错退出程序"""
    if not success:
        logger.error(err_info)
        sys.exit(1)


def entry():
    try:
        Cfg()
    except ValidationError as e:
        print(e.errors())
        exit(1)

    # 在 chdir 到掃描目錄前建立日誌檔，落在啟動時的 cwd
    log_path = setup_file_logging()

    global actressAliasMap
    if Cfg().crawler.normalize_actress_name:
        actressAliasFilePath = resource_path("data/actress_alias.json")
        with open(actressAliasFilePath, "r", encoding="utf-8") as file:
            actressAliasMap = json.load(file)

    colorama.init(autoreset=True)

    # 检查更新
    version_info = 'JavSP ' + getattr(sys, 'javsp_version', '未知版本/从代码运行')
    logger.debug(version_info.center(60, '='))
    logger.debug('日誌檔案: %s', log_path)
    # Windows：檢查 ./chromedriver/chromedriver-win64，空或非最新則自動下載
    ensure_chromedriver()
    check_update(Cfg().other.check_update, Cfg().other.auto_update)
    root = get_scan_dir(Cfg().scanner.input_directory)
    error_exit(root, '未选择要扫描的文件夹')
    # 导入抓取器，必须在chdir之前
    import_crawlers()
    os.chdir(root)

    print(f'扫描影片文件...')
    recognized = scan_movies(root)
    movie_count = len(recognized)
    recognize_fail = []
    error_exit(movie_count, '未找到影片文件')
    logger.info(f'扫描影片文件：共找到 {movie_count} 部影片')
    if Cfg().scanner.manual:
        reviewMovieID(recognized, root)
    scrape_records = RunNormalMode(recognized + recognize_fail)
    excel_path = write_scrape_excel(scrape_records)
    if excel_path:
        print()
        print('=' * 72)
        print(f'Excel 報表輸出路徑: {excel_path}')
        print('=' * 72)
        print()

    sys.exit(0)

if __name__ == "__main__":
    entry()
