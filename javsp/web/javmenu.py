"""从JavMenu抓取数据"""
import logging

from javsp.web.base import Request, resp2html
from javsp.web.exceptions import *
from javsp.datatype import MovieInfo


request = Request()

logger = logging.getLogger(__name__)
base_url = 'https://mrzyx.xyz'


def _javmenu_resolve_container(html):
    """取得影片詳情外層容器（相容舊版 Bootstrap class 與較新版面）。"""
    nodes = html.xpath("//div[@class='col-md-9 px-0']")
    if not nodes:
        nodes = html.xpath(
            "//div[contains(@class,'col-md-9') and contains(@class,'px-0')]"
        )
    if nodes:
        return nodes[0]
    # 改以「日期:」列定位（新版可能不再使用 col-md-9）
    rows = html.xpath("//span[contains(text(),'日期:')]/ancestor::div[contains(@class,'row')][1]")
    if rows:
        return rows[0]
    return None


def _javmenu_resolve_title(container):
    """自容器內解析標題文字。"""
    title_nodes = container.xpath(
        ".//div[contains(@class,'col-12') and contains(@class,'mb-3')]//h1//strong/text()"
    )
    if title_nodes:
        title = title_nodes[0]
    else:
        parts = container.xpath(
            ".//div[contains(@class,'col-12') and contains(@class,'mb-3')]//h1//text()"
        )
        if parts:
            title = ''.join(t.strip() for t in parts if t.strip())
        else:
            parts = container.xpath(".//h1//text()")
            title = ''.join(t.strip() for t in parts if t.strip()) if parts else ''
    if not title:
        return None
    title = title.replace('  | JAV目錄大全 | 每日更新', '')
    title = title.replace(' 免費在線看', '').replace(' 免費AV在線看', '')
    return title


def parse_data(movie: MovieInfo):
    """从网页抓取并解析指定番号的数据
    Args:
        movie (MovieInfo): 要解析的影片信息，解析后的信息直接更新到此变量内
    """
    # JavMenu网页做得很不走心，将就了
    url = f'{base_url}/{movie.dvdid}'
    r = request.get(url)
    if r.history:
        # 被重定向到主页说明找不到影片资源
        raise MovieNotFoundError(__name__, movie.dvdid)

    html = resp2html(r)
    container = _javmenu_resolve_container(html)
    if container is None:
        raise MovieNotFoundError(__name__, movie.dvdid)
    title = _javmenu_resolve_title(container)
    if not title:
        raise MovieNotFoundError(__name__, movie.dvdid)
    # 竟然还在标题里插广告，真的疯了。要不是我已经写了抓取器，才懒得维护这个破站
    cover_tag = container.xpath("//div[@class='single-video']")
    if not cover_tag:
        cover_tag = container.xpath("//div[contains(@class,'single-video')]")
    if len(cover_tag) > 0:
        video_tag = cover_tag[0].find('video')
        # URL首尾竟然也有空格……
        movie.cover = video_tag.get('data-poster').strip()
        # 预览影片改为blob了，无法获取
        # movie.preview_video = video_tag.find('source').get('src').strip()
    else:
        cover_img_tag = container.xpath("//img[@class='lazy rounded']/@data-src")
        if not cover_img_tag:
            cover_img_tag = container.xpath("//img[contains(@class,'lazy') and contains(@class,'rounded')]/@data-src")
        if cover_img_tag:
            movie.cover = cover_img_tag[0].strip()
    info_nodes = container.xpath(".//div[contains(@class,'card-body')]")
    info = None
    for node in info_nodes:
        if node.xpath(".//span[contains(text(), '日期:')]"):
            info = node
            break
    if info is None and info_nodes:
        info = info_nodes[0]
    if info is None:
        raise MovieNotFoundError(__name__, movie.dvdid)
    date_row = info.xpath("div/span[contains(text(), '日期:')]")
    if not date_row:
        raise MovieNotFoundError(__name__, movie.dvdid)
    publish_date = date_row[0].getnext().text
    duration = info.xpath("div/span[contains(text(), '時長:')]")[0].getnext().text.replace('分鐘', '')
    producer = info.xpath("div/span[contains(text(), '製作:')]/following-sibling::a/span/text()")
    if producer:
        movie.producer = producer[0]
    genre_tags = info.xpath("//a[@class='genre']")
    genre, genre_id = [], []
    for tag in genre_tags:
        items = tag.get('href').split('/')
        pre_id = items[-3] + '/' + items[-1]
        genre.append(tag.text.strip())
        genre_id.append(pre_id)
        # genre的链接中含有censored字段，但是无法用来判断影片是否有码，因为完全不可靠……
    actress = info.xpath("div/span[contains(text(), '女優:')]/following-sibling::*/a/text()") or None
    magnet_table = container.xpath("//table[contains(@class, 'magnet-table')]/tbody")
    if magnet_table:
        magnet_links = magnet_table[0].xpath("tr/td/a/@href")
        # 它的FC2数据是从JavDB抓的，JavDB更换图片服务器后它也跟上了，似乎数据更新频率还可以
        movie.magnet = [i.replace('[javdb.com]','') for i in magnet_links]
    preview_pics = container.xpath("//a[@data-fancybox='gallery']/@href")

    if (not movie.cover) and preview_pics:
        movie.cover = preview_pics[0]
    movie.url = url
    movie.title = title.replace(movie.dvdid, '').strip()
    movie.preview_pics = preview_pics
    movie.publish_date = publish_date
    movie.duration = duration
    movie.genre = genre
    movie.genre_id = genre_id
    movie.actress = actress


if __name__ == "__main__":
    import pretty_errors
    pretty_errors.configure(display_link=True)
    logger.root.handlers[1].level = logging.DEBUG

    movie = MovieInfo('FC2-718323')
    try:
        parse_data(movie)
        print(movie)
    except CrawlerError as e:
        logger.error(e, exc_info=1)
