"""«Взять готовую»: картинки из открытых собраний, из которых программа потом делает живые обои.

Каждая служба здесь это класс с одним делом: по словам отдать страницу картинок (Found). Правила у служб разные, и выполняет
их сама программа: спрашивает не чаще, чем разрешено (Pace), не показывает взрослого и всегда держит рядом с картинкой
автора, лицензию и ссылку. Пока человек не открыл этот лист, в интернет программа не ходит.
"""
import functools
import html
import io
import json
import logging
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from dataclasses import dataclass
from urllib.parse import quote, urlencode, urlsplit

from . import cdp, foreign, look
from .job import Trouble, checker
from .lang import tr

log = logging.getLogger(__name__)
WHO = 'AnimatedWall/1.2 (+https://github.com/Cateye-dev/AnimatedWall)'      # кто спрашивает: Википедия и музеи просят представляться
WIDE, TALL = 1920, 1000                                # меньше на экране видно мыло
SHAPE, CANVAS = (1.4, 2.7), 1.2                        # во сколько раз картинка шире, чем выше. Живопись почти квадратная, ей можно и меньше
SOFT = 0.65                                            # своё собрание человек подключил сам: оттуда берём и помельче, размер видно на карточке
SMALL, BIG = 6_000_000, 80_000_000                     # байт: больше такого не качаем
PREVIEW = (560, 420)
PLENTY = 400                                           # столько маленьких картинок держим в памяти
PATIENCE = 4                                           # секунд ждём своей очереди к службе
REST = 8                                               # секунд держим модель в памяти, когда смотреть больше не на что
FIRST = 3                                              # секунд ждём, чтобы лучшие собрания оказались выше остальных
UNSAFE = re.compile(r'\b(?:nud(?:e|es|ity|ist)|naked|topless|erotic\w*|porn\w*|sex\w*|nsfw|hentai|ecchi|bondage|fetish|genital\w*|penis|vagina|breasts?|corpse|gore|execution)\b', re.I)


NOBODYS = 'CC0', 'https://creativecommons.org/publicdomain/zero/1.0/'      # автор или музей отдал картинку всем


class Silence(Exception):
    """Служба не ответила. busy: просит спрашивать пореже."""

    def __init__(self, why='', busy=False):
        super().__init__(why)
        self.busy = busy


class Safe(urllib.request.HTTPRedirectHandler):
    """Уводить программу можно только на такой же обычный защищённый адрес."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        proper(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@functools.cache
def opener():
    """Подлинность сайта проверяет сама Windows. Питону не хватает: на новом компьютере корневых сертификатов ещё нет, Windows скачивает
    их, только когда они нужны ей самой."""
    import truststore
    return urllib.request.build_opener(Safe, urllib.request.HTTPSHandler(context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)))


def proper(url):
    """Адрес пришёл от чужой службы: берём только https и только имена, а не адреса внутри сети."""
    host = urlsplit(url).hostname or ''
    if not url.startswith('https://') or '.' not in host or not re.search(r'[a-z]$', host) or host.endswith(('.local', '.localhost', '.internal')):
        raise Silence(f'странный адрес: {url[:80]}')


def fetch(url, most=SMALL, patience=15, going=lambda: True, **headers):
    """Байты по этому адресу. going(): нужны ли они ещё."""
    proper(url)
    request = urllib.request.Request(url, headers={'User-Agent': WHO, **{k.replace('_', '-'): v for k, v in headers.items()}})
    parts, size = [], 0
    try:
        with opener().open(request, timeout=patience) as answer:
            while part := answer.read(256 * 1024):
                parts.append(part)
                size += len(part)
                if size > most or not going():
                    raise Silence('слишком большой файл' if size > most else 'уже не нужно')
    except urllib.error.HTTPError as e:
        raise Silence(f'{urlsplit(url).hostname}: {e.code}', e.code == 429) from e
    except (OSError, ValueError) as e:                 # нет сети, оборвалось, не тот сертификат
        raise Silence(f'{urlsplit(url).hostname}: {e}') from e
    return b''.join(parts)


class Pace:
    """Сколько раз за сколько секунд можно спросить: Pace((20, 60), (200, 86400))."""

    def __init__(self, *limits):
        self.limits, self.asked, self.lock = limits, deque(maxlen=max(n for n, _ in limits)), threading.Lock()

    def left(self, now):
        """Сколько секунд до нашей очереди."""
        waits = [0]
        for n, seconds in self.limits:
            recent = [t for t in self.asked if now - t < seconds]
            if len(recent) >= n:
                waits.append(recent[-n] + seconds - now)
        return max(waits)

    def turn(self):
        """Дождаться очереди. Ждать долго: пусть человек спросит позже."""
        while True:
            with self.lock:
                now = time.monotonic()
                left = self.left(now)
                if not left:
                    self.asked.append(now)
                    return
            if left > PATIENCE:
                raise Silence('спрашиваем слишком часто', busy=True)
            time.sleep(left)


@dataclass
class Found:
    """Картинка из чужого собрания."""
    source: str                                        # имя собрания, как его видит человек
    id: str
    title: str
    author: str
    licence: str                                       # как её называют: CC BY 4.0
    terms: str                                         # адрес с её условиями
    page: str                                          # страница картинки на сайте
    preview: str
    full: str
    width: int = 0                                     # 0: собрание размера не говорит
    height: int = 0
    free: bool = True                                  # такую картинку можно переделать и выложить для всех
    tags: str = ''
    canvas: bool = False                               # живопись
    least: float = 1                                   # какую долю обычного размера ей прощаем

    def fits(self):
        """Годится на рабочий стол."""
        if UNSAFE.search(f'{self.title} {self.tags}') or not self.page or not self.terms:       # без ссылок автора не назвать как следует
            return False
        if not self.width or not self.height:
            return True
        least = 0.8 if self.canvas else self.least     # музеи отдают живопись чуть мельче, на экране это не заметно
        return self.width >= WIDE * least and self.height >= TALL * least and (CANVAS if self.canvas else SHAPE[0]) <= self.width / self.height <= SHAPE[1]

    def about(self):
        """То, что останется с обоями навсегда."""
        return {'source': self.source, 'title': self.title, 'author': self.author, 'licence': self.licence, 'terms': self.terms, 'page': self.page, 'free': self.free}


def plain(text, longest=120):
    """Чужая подпись одной строкой, без разметки."""
    text = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', str(text or ''))).split())
    return text if len(text) <= longest else text[:longest].rsplit(' ', 1)[0].rstrip(' ,.;:') + '…'


# --- что ищем ---

# Тема или то, что должно ожить: словами собраний, по-английски. Следующая страница берёт следующие слова, и картинки не однообразны
TOPICS = {
    'nature': ('landscape', 'lake mountains', 'forest', 'waterfall'), 'sea': ('seascape', 'coast', 'lighthouse', 'beach sunset'),
    'mountains': ('mountains', 'mountain lake', 'alps'), 'city': ('cityscape', 'skyline night', 'street night', 'old town'),
    'space': ('nebula', 'galaxy', 'milky way', 'planet'), 'winter': ('winter landscape', 'snow forest', 'winter night'),
    'art': ('landscape painting', 'seascape painting', 'river painting'), 'anime': ('anime landscape', 'anime', 'anime sky')}
ALIVE = {'water': ('lake', 'river', 'sea', 'waterfall'), 'sky': ('clouds', 'sunset', 'sky'), 'stars': ('starry sky', 'milky way', 'night sky'),
         'fire': ('campfire', 'fireplace', 'candle')}


@dataclass
class Ask:
    """Просьба человека: слова (уже по-английски), тема, что должно ожить и можно ли потом выложить для всех."""
    words: str = ''
    topic: str = ''
    alive: tuple = ()
    free: bool = True

    def turn(self, n):
        """Для страницы n: (слова, какая это по счёту страница с такими словами)."""
        lists = [TOPICS[self.topic]] if self.topic in TOPICS else []
        lists += [ALIVE[name] for name in self.alive if name in ALIVE]
        round_ = max((len(x) for x in lists), default=1)
        words = [self.words, *(x[n % len(x)] for x in lists)]
        return ' '.join(dict.fromkeys(' '.join(w for w in words if w).split())), n // round_


# --- собрания ---

class Source:
    id = name = ''
    pace = Pace((60, 60))
    each = 24                                          # картинок на странице

    def __init__(self):
        self.json = functools.lru_cache(50)(self.json)      # о том же самом второй раз не спрашиваем

    def suits(self, ask):
        """Есть ли там что искать по этой просьбе."""
        return True

    def page(self, ask, n):
        """Страница n, с нуля: ([Found], есть ли ещё)."""
        raise NotImplementedError

    def read(self, x):
        """Одна запись из ответа службы: Found или None, если показывать её не стоит."""
        raise NotImplementedError

    def all(self, records):
        """Всё, что удалось прочитать. Запись без нужных полей остальным не мешает."""
        out = []
        for x in records or []:
            try:
                out.append(self.read(x))
            except (KeyError, IndexError, TypeError, ValueError, AttributeError) as e:
                log.info('%s: запись не читается: %r', self.id, e)
        return [f for f in out if f]

    def json(self, url, **headers):
        self.pace.turn()
        try:
            return json.loads(fetch(url, **headers))
        except ValueError as e:
            raise Silence(f'{self.id}: ответ не читается') from e


class Commons(Source):
    """Wikimedia Commons: снимки, которые отобрали сами авторы Википедии. Без слов это их собрание обоев."""
    id, name = 'commons', 'Wikimedia Commons'
    pace = Pace((30, 60))                              # вместе с Википедией
    API = 'https://commons.wikimedia.org/w/api.php?'
    BEST = 'incategory:"Featured pictures on Wikimedia Commons|Quality images|Commons featured widescreen desktop backgrounds"'
    SHOTS = (500, 3840)                                # ширина уменьшенных копий: Викимедиа отдаёт только круглые размеры

    def __init__(self):
        super().__init__()
        self.next = {}                                 # откуда продолжать собрание обоев

    def page(self, ask, n):
        words, deep = ask.turn(n)
        if words:
            want = {'generator': 'search', 'gsrsearch': f'{words} filemime:image/jpeg filew:>{WIDE - 1} {self.BEST}', 'gsrnamespace': 6, 'gsrlimit': self.each, 'gsroffset': deep * self.each}
        else:
            if n and n not in self.next:
                return [], False
            want = {'generator': 'categorymembers', 'gcmtitle': 'Category:Commons featured widescreen desktop backgrounds', 'gcmtype': 'file',
                    'gcmsort': 'timestamp', 'gcmdir': 'desc', 'gcmlimit': self.each, **({'gcmcontinue': self.next[n]} if n else {})}
        answer = self.json(self.API + urlencode({
            'action': 'query', 'format': 'json', 'formatversion': 2, **want, 'prop': 'imageinfo', 'iiprop': 'url|size|mime|extmetadata',
            'iiurlwidth': self.SHOTS[0], 'iiextmetadatafilter': 'LicenseShortName|LicenseUrl|Artist|ObjectName|Categories'}))
        going = answer.get('continue', {})
        if 'gcmcontinue' in going:
            self.next[n + 1] = going['gcmcontinue']
        pages = sorted(answer.get('query', {}).get('pages', []), key=lambda p: p.get('index', 0))
        return self.all(pages), bool(going) or bool(ask.topic or ask.alive) and deep < 3

    def read(self, page):
        info = (page.get('imageinfo') or [{}])[0]
        if info.get('mime') != 'image/jpeg':
            return None
        meta = {k: v.get('value', '') for k, v in info.get('extmetadata', {}).items()}
        name = page['title'].split(':', 1)[1].rsplit('.', 1)[0].replace('_', ' ')
        small, big = self.SHOTS
        full = info['thumburl'].replace(f'/{small}px-', f'/{big}px-') if info['width'] > big and f'/{small}px-' in info.get('thumburl', '') else info['url']
        licence = plain(meta.get('LicenseShortName')) or 'Wikimedia Commons'
        return Found(self.name, page['title'], plain(name), plain(meta.get('Artist'), 60), licence, meta.get('LicenseUrl', '') or info['descriptionurl'], info['descriptionurl'],
                     info.get('thumburl') or info['url'], full, info['width'], info['height'], True, plain(meta.get('Categories', '').replace('|', ' '), 400))


def wikipedia(url):
    """Что ответила Википедия. Молчит: обойдёмся без неё."""
    try:
        Commons.pace.turn()
        return json.loads(fetch(url))
    except (Silence, ValueError) as e:
        log.warning('Википедия молчит: %s', e)
        return {}


class Openverse(Source):
    """Openverse: поиск по картинкам с открытыми лицензиями сразу во многих собраниях."""
    id, name = 'openverse', 'Openverse'
    pace = Pace((20, 60), (200, 86400))                # столько можно без ключа
    each = 20

    def suits(self, ask):
        return bool(ask.turn(0)[0]) and ask.topic != 'anime'

    def page(self, ask, n):
        words, deep = ask.turn(n)
        answer = self.json('https://api.openverse.org/v1/images/?' + urlencode({
            'q': words[:200], 'page': deep + 1, 'page_size': self.each, 'aspect_ratio': 'wide', 'size': 'large', 'excluded_source': 'wikimedia',
            **({'license_type': 'commercial,modification'} if ask.free else {}), **({'category': 'digitized_artwork'} if ask.topic == 'art' else {})}))
        return self.all(answer.get('results')), answer.get('page_count', 0) > deep + 1

    def read(self, x):
        if x.get('mature') or x.get('unstable__sensitivity') or x.get('filetype') in ('svg', 'gif', 'tif', 'tiff'):
            return None
        kind = str(x.get('license', ''))
        licence = {'cc0': 'CC0', 'pdm': 'Public domain'}.get(kind) or f'CC {kind.upper()} {x.get("license_version") or ""}'.strip()
        return Found(self.name, str(x['id']), plain(x.get('title')) or tr('Без названия'), plain(x.get('creator'), 60), licence, x.get('license_url') or '', x.get('foreign_landing_url') or '',
                     x.get('thumbnail') or x['url'], re.sub(r'^http:', 'https:', x['url']), x.get('width') or 0, x.get('height') or 0, kind in ('by', 'by-sa', 'cc0', 'pdm'),
                     ' '.join(str(t.get('name')) for t in x.get('tags') or [])[:400], x.get('category') == 'digitized_artwork')


class Museum(Source):
    """Музеи, которые отдали свою живопись всем."""
    each = 20

    def suits(self, ask):
        return ask.topic == 'art'

    @staticmethod
    def words(ask, n):
        words, deep = ask.turn(n)
        return words.replace(' painting', '').replace('painting ', '') or 'landscape', deep


class Chicago(Museum):
    id, name = 'chicago', 'Art Institute of Chicago'
    SHOT = 'https://www.artic.edu/iiif/2/{}/full/{},/0/default.jpg'

    def page(self, ask, n):
        words, deep = self.words(ask, n)
        answer = self.json('https://api.artic.edu/api/v1/artworks/search?' + urlencode({
            'q': words, 'query[term][is_public_domain]': 'true', 'page': deep + 1, 'limit': 40, 'fields': 'id,title,artist_title,image_id,thumbnail,is_public_domain,artwork_type_title'}), AIC_User_Agent=WHO)
        return self.all(answer.get('data')), answer.get('pagination', {}).get('total_pages', 0) > deep + 1

    def read(self, x):
        if not x['image_id'] or not x['is_public_domain'] or x['artwork_type_title'] != 'Painting':
            return None
        size, name = x['thumbnail'], quote(x['image_id'])
        wide = min(1686, size['width'])                # крупнее музей не отдаёт
        return Found(self.name, str(x['id']), plain(x['title']), plain(x.get('artist_title'), 60), *NOBODYS, f'https://www.artic.edu/artworks/{x["id"]}',
                     self.SHOT.format(name, 600), self.SHOT.format(name, wide), wide, round(wide * size['height'] / size['width']), canvas=True)


class Cleveland(Museum):
    id, name = 'cleveland', 'Cleveland Museum of Art'

    def page(self, ask, n):
        words, deep = self.words(ask, n)
        answer = self.json('https://openaccess-api.clevelandart.org/api/artworks/?' + urlencode({
            'q': words, 'cc0': 1, 'has_image': 1, 'type': 'Painting', 'limit': self.each, 'skip': deep * self.each, 'fields': 'id,title,creators,images,url,share_license_status'}))
        return self.all(answer.get('data')), answer.get('info', {}).get('total', 0) > (deep + 1) * self.each

    def read(self, x):
        if x['share_license_status'] != 'CC0':
            return None
        small, big = x['images']['web'], x['images']['print']
        author = re.sub(r'\s*\(.*', '', (x.get('creators') or [{}])[0].get('description') or '')
        return Found(self.name, str(x['id']), plain(x['title']), plain(author, 60), *NOBODYS, x['url'], small['url'], big['url'], int(big['width']), int(big['height']), canvas=True)


class Met(Museum):
    """Метрополитен-музей, европейская живопись. Сначала отдаёт номера картин, а о каждой рассказывает отдельно."""
    id, name = 'met', 'The Met'
    pace = Pace((40, 1), (600, 60))
    each = 12
    API = 'https://collectionapi.metmuseum.org/public/collection/v1/'

    def page(self, ask, n):
        words, deep = self.words(ask, n)
        ids = self.json(self.API + 'search?' + urlencode({'departmentId': 11, 'hasImages': 'true', 'q': words})).get('objectIDs') or []
        left = len(ids) - (deep + 1) * self.each

        def one(number):
            try:
                return self.json(f'{self.API}objects/{int(number)}')
            except Silence:                            # эту картину убрали
                return {'isPublicDomain': False}
        with ThreadPoolExecutor(4) as pool:
            return self.all(pool.map(one, ids[deep * self.each:(deep + 1) * self.each])), left > 0

    def read(self, x):
        if not x['isPublicDomain'] or not x['primaryImage'] or not x['primaryImageSmall']:
            return None
        return Found(self.name, str(x['objectID']), plain(x['title']), plain(x.get('artistDisplayName'), 60), *NOBODYS, x['objectURL'], x['primaryImageSmall'], x['primaryImage'], canvas=True)


class Wallhaven(Source):
    """Wallhaven: обои, которые собрали люди. Права у их авторов, поэтому только для себя, и только когда человек сам снял фильтр."""
    id, name = 'wallhaven', 'Wallhaven'
    pace = Pace((45, 60))

    def suits(self, ask):
        return not ask.free

    def page(self, ask, n):
        words, deep = ask.turn(n)
        words = {'art': 'painting'}.get(ask.topic, words)
        answer = self.json('https://wallhaven.cc/api/v1/search?' + urlencode({
            'q': words, 'categories': '010' if ask.topic == 'anime' else '110', 'purity': '100', 'atleast': f'{WIDE}x1080', 'ratios': '16x9,16x10,21x9',
            'sorting': 'relevance' if words else 'toplist', 'topRange': '1M', 'page': deep + 1}))
        return self.all(answer.get('data')), answer.get('meta', {}).get('last_page', 0) > deep + 1

    def read(self, x):
        if x['purity'] != 'sfw':
            return None
        return Found(self.name, x['id'], f'Wallhaven {x["id"]}', '', tr('права у автора'), 'https://wallhaven.cc/terms', x['url'], x['thumbs']['large'], x['path'], x['dimension_x'], x['dimension_y'], False)


class Pixabay(Source):
    """Pixabay: только со своим ключом человека. Выкладывать их картинки почти без изменений нельзя, значит, для себя."""
    id, name = 'pixabay', 'Pixabay'
    pace = Pace((100, 60))

    def __init__(self, key):
        super().__init__()
        self.key = key

    def suits(self, ask):
        return bool(self.key) and not ask.free and ask.topic != 'anime'

    def page(self, ask, n):
        words, deep = ask.turn(n)
        answer = self.json('https://pixabay.com/api/?' + urlencode({
            'key': self.key, 'q': words[:100], 'image_type': 'photo', 'orientation': 'horizontal', 'min_width': WIDE, 'safesearch': 'true', 'editors_choice': 'false' if words else 'true',
            'per_page': self.each, 'page': deep + 1}))
        return self.all(answer.get('hits')), answer.get('totalHits', 0) > (deep + 1) * self.each

    def read(self, x):
        full = x.get('imageURL') or x.get('fullHDURL') or x['largeImageURL']      # без особого разрешения Pixabay даёт не больше 1280 точек
        wide = x['imageWidth'] if x.get('imageURL') else WIDE if x.get('fullHDURL') else 1280
        return Found(self.name, str(x['id']), ', '.join(plain(x['tags']).split(', ')[:3]).capitalize(), plain(x.get('user'), 60), 'Pixabay', 'https://pixabay.com/service/license-summary/',
                     x['pageURL'], x['webformatURL'], full, wide, round(wide * x['imageHeight'] / x['imageWidth']), False, plain(x['tags'], 400), least=SOFT)


# --- поиск целиком ---

class Gallery:
    """Лист «Взять готовую». tell(новость, значение) отправляет находки странице: сами карточки, а потом их маленькие картинки."""

    def __init__(self, tell, key=lambda: ''):
        """key(): ключ Pixabay, если человек его вписал."""
        self.tell, self.key = tell, key
        self.sources = [Commons(), Openverse(), Cleveland(), Met(), Chicago(), Wallhaven()]
        self.found, self.shots, self.seen = {}, {}, set()      # по ключу карточки: Found и байты маленькой картинки. seen: что уже показали
        self.ask, self.turn, self.pages, self.busy = Ask(), 0, {}, False
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(6, thread_name_prefix='gallery')
        self.eyes = Eyes(self, checker)

    def find(self, what='', topic='', alive=(), free=True, turn=0):
        """Начать новый поиск. Находки прежнего больше не нужны. turn: его номер, с ним придут находки."""
        with self.lock:
            turn = self.turn = turn or self.turn + 1
            self.seen, self.busy = set(), False

        def run():
            words = foreign.english(what, wikipedia)
            with self.lock:
                if turn != self.turn:
                    return
                self.ask = Ask(' '.join(words.split())[:120], topic, tuple(alive), bool(free))
                sources = [*self.sources, Pixabay(self.key())]
                self.pages = {s: 0 for s in sources if s.suits(self.ask)}
            self.more(turn)
        threading.Thread(target=run, daemon=True).start()

    def more(self, turn=None):
        """Следующая страница из каждого собрания, где ещё что-то есть."""
        with self.lock:
            turn = turn or self.turn
            if self.busy or turn != self.turn:
                return
            self.busy, ask, asked = True, self.ask, dict(self.pages)
        jobs = {self.pool.submit(self.page, source, ask, n): source for source, n in asked.items()}
        wait(list(jobs)[:1], FIRST)                    # первое собрание самое отборное, пусть и стоит первым
        order, troubles = [j for j in jobs if j.done()], []
        order += [j for j in jobs if j not in order]
        for job in [*(j for j in order if j.done()), *as_completed([j for j in order if not j.done()])]:
            source, (cards, more, trouble) = jobs[job], job.result()
            with self.lock:
                if turn != self.turn:
                    return
                if more:
                    self.pages[source] = asked[source] + 1
                else:
                    self.pages.pop(source, None)
                fresh = self.fresh(cards)
            if trouble:
                troubles.append(trouble)
            if fresh:
                self.tell('finds', {'turn': turn, 'cards': [self.card(key) for key in fresh], 'more': True})
                for key in fresh:
                    self.pool.submit(self.shoot, key, turn)
        with self.lock:
            if turn != self.turn:
                return
            self.busy = False
            more = bool(self.pages)
        self.tell('finds', {'turn': turn, 'cards': [], 'more': more, 'done': True,
                            'trouble': '' if len(troubles) < len(jobs) or not jobs else 'busy' if any(t.busy for t in troubles) else 'net'})

    @staticmethod
    def page(source, ask, n):
        try:
            found, more = source.page(ask, n)
            return [f for f in found if f.fits() and (f.free or not ask.free)], more, None
        except Silence as e:
            log.warning('%s молчит: %s', source.id, e)
            return [], False, e
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as e:      # служба поменяла вид ответа: остальные работают
            log.warning('%s ответила непонятно: %r', source.id, e)
            return [], False, Silence(str(e))

    def fresh(self, found):
        """Ключи карточек, которых ещё не было."""
        keys = []
        for f in found:
            same = f'{f.title.lower()}|{f.author.lower()}'
            if f.full in self.seen or f.author and same in self.seen:
                continue
            self.seen |= {f.full, same}
            key = f'{len(self.found) + 1}'
            self.found[key] = f
            keys.append(key)
        return keys

    def card(self, key):
        """Карточка для страницы."""
        f = self.found[key]
        return {'key': key, 'title': f.title, 'author': f.author, 'licence': f.licence, 'source': f.source, 'free': f.free, 'size': f'{f.width}×{f.height}' if f.width else '', 'small': 0 < f.width < WIDE and not f.canvas}

    def shoot(self, key, turn):
        """Маленькая картинка для карточки. Пересохраняем её сами: чужие байты в окно не попадают."""
        if turn != self.turn or key in self.shots:
            return
        f = self.found[key]
        try:
            data = fetch(f.preview, going=lambda: turn == self.turn)
            from PIL import Image
            with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
                wide = image.width / image.height
                image = image.convert('RGB')
            image.thumbnail(PREVIEW)
            out = io.BytesIO()
            image.save(out, 'JPEG', quality=84)
            good = f.width or (CANVAS if f.canvas else SHAPE[0]) <= wide <= SHAPE[1]      # размера не знали: теперь видно, что картинка узкая
        except (Silence, OSError, ValueError, SyntaxError) as e:
            log.info('нет картинки для карточки: %s', e)
            good = False
        if turn != self.turn:
            return
        if good:
            while len(self.shots) >= PLENTY:
                self.shots.pop(next(iter(self.shots)), None)
            self.shots[key] = out.getvalue()
        self.tell('preview', {'key': key, 'good': bool(good)})

    @staticmethod
    def good(key):
        """Подходит ли этот ключ Pixabay."""
        try:
            Pixabay(key).page(Ask('lake', free=False), 0)
        except Silence:
            return False
        return True

    def take(self, key, target, going=lambda: True):
        """Скачать саму картинку в файл target. Возвращает Found. Silence: не вышло."""
        f = self.found[key]
        data = fetch(f.full, BIG, 30, going)
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
                image.verify()
        except (OSError, ValueError, SyntaxError) as e:
            raise Silence(f'это не картинка: {e}') from e
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return f


class Eyes:
    """Что оживёт на находках: та же модель, что потом оживляет картинку, смотрит на маленькие копии. По одной и только на те, что
    сейчас на экране: на слабом компьютере на каждую уходит несколько секунд."""
    SEES = {'water': 'water', 'clouds': 'sky', 'stars': 'sky'}      # остальное по маленькой копии не разобрать

    def __init__(self, gallery, checker):
        """checker(): невидимый браузер, где работает модель."""
        self.gallery, self.checker, self.known = gallery, checker, {}
        self.queue, self.awake, self.thread, self.lock = [], False, None, threading.Lock()

    def watch(self, keys):
        """На экране сейчас эти карточки. Пусто: лист закрыли, модель в памяти больше не нужна."""
        with self.lock:
            self.awake = bool(keys)
            self.queue = [key for key in keys if key in self.gallery.shots and key not in self.known]
            if self.queue and not self.thread:
                self.thread = threading.Thread(target=self.run, daemon=True)
                self.thread.start()

    def next(self):
        with self.lock:
            return self.queue.pop(0) if self.queue else None

    def run(self):
        try:
            with cdp.Browser(self.checker(), quiet=True) as browser:
                glance, last = look.Glance(browser), time.monotonic()
                while self.awake and time.monotonic() - last < REST:       # человек листает, и скоро появятся другие
                    key = self.next()
                    if not key:
                        time.sleep(0.2)
                        continue
                    seen = glance(self.gallery.shots[key])
                    self.known[key] = sorted({self.SEES[kind] for kind in seen if kind in self.SEES})
                    self.gallery.tell('alive', {'key': key, 'kinds': self.known[key]})
                    last = time.monotonic()
        except (cdp.CdpError, OSError, Trouble) as e:  # значков не будет, а картинки всё равно можно выбирать
            log.warning('не посмотрела на находки: %s', e)
        finally:
            with self.lock:
                self.thread = None


# --- кто автор ---

def credit(source):
    """Кто автор, для описания обоев: так просят лицензии. Адреса в конце строк, чтобы точка к ним не прилипла. source: Found.about()."""
    who = ', '.join(x for x in (tr('«{}»', source['title']), source['author'], source['page']) if x)
    same = ' ' + tr('Обои под той же лицензией.') if 'BY-SA' in source['licence'] else ''
    return '\n'.join([tr('Картинка: {}', who), tr('Лицензия: {}', f"{source['licence']}, {source['terms']}"), tr('Движение добавлено в Animated Wall.') + same])
