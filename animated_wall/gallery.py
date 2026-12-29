"""«Взять готовую»: картинки из открытых собраний, из которых программа потом делает живые обои.

Каждая служба здесь это класс с одним делом: по словам отдать страницу картинок (Found). Правила у служб разные, и выполняет
их сама программа: спрашивает не чаще, чем разрешено (Pace), и не больше, чем просят, сразу (Host), не показывает взрослого и
всегда держит рядом с картинкой автора, лицензию и ссылку. Пока человек не открыл этот лист, в интернет программа не ходит.
"""
import functools
import hashlib
import html
import http.client
import io
import ipaddress
import json
import logging
import random
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
import zlib
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from itertools import chain
from urllib.parse import quote, urlencode, urljoin, urlsplit

from . import cdp, foreign, look
from .files import write_text
from .job import Trouble, checker
from .lang import both, tr

log = logging.getLogger(__name__)
WHO = 'AnimatedWall/1.2 (+https://github.com/Cateye-dev/AnimatedWall)'      # кто спрашивает: Википедия и музеи просят представляться
WIDE, TALL = 1920, 1000                                # меньше на экране видно мыло
SHAPE, CANVAS = (1.3, 2.7), 1.2                        # во сколько раз картинка шире, чем выше. Живопись почти квадратная, ей можно и меньше
SOFT = 0.65                                            # своё собрание человек подключил сам: оттуда берём и помельче, размер видно на карточке
SMALL, BIG = 6_000_000, 80_000_000                     # байт: больше такого не качаем
PREVIEW = (560, 420)
PLENTY = 400                                           # столько маленьких картинок держим в памяти
PATIENCE = 4                                           # секунд ждём своей очереди к службе
REST = 8                                               # секунд держим модель в памяти, когда смотреть больше не на что
DAY = 24 * 60 * 60
FIRST = 3                                              # секунд ждём, чтобы лучшие собрания оказались выше остальных
ENOUGH = 24                                            # столько карточек за раз хватает: запасное собрание бережём для следующего
UNSAFE = re.compile(r'\b(?:nud(?:e|es|ity|ist)|naked|topless|erotic\w*|porn\w*|sex\w*|nsfw|hentai|ecchi|bondage|fetish|genital\w*|penis|vagina|breasts?|corpse|gore|execution)\b', re.I)


NOBODYS = 'CC0', 'https://creativecommons.org/publicdomain/zero/1.0/'      # автор или музей отдал картинку всем


class Silence(Exception):
    """Служба не ответила. busy: просит спрашивать пореже."""

    def __init__(self, why='', busy=False):
        super().__init__(why)
        self.busy = busy


class Dropped(Silence):
    """Ответ больше не нужен: человек закрыл лист или ищет уже другое."""


class Later(Silence):
    """Сервер занят и просит прийти через столько секунд."""

    def __init__(self, why, seconds):
        super().__init__(why, busy=True)
        self.seconds = seconds


SECRET_PARAM = re.compile(r'([?&](?:key|api_key|token|access_token)=)[^&\s\'"]+', re.I)
LOCAL_SUFFIX = ('.local', '.localhost', '.internal', '.localdomain', '.lan', '.home.arpa')
# Программы VPN часто отвечают вместо адреса сайта выдуманным из этих и сами ведут соединение куда надо. Настоящих
# компьютеров в них не бывает: они отведены для замеров скорости сети
MADE_UP = ipaddress.ip_network('198.18.0.0/15')


def safe_url(url):
    """Адрес без параметров запроса и пароля: ключи вроде Pixabay не попадут ни в ошибку, ни в журнал."""
    text = str(url or '')
    parts = urlsplit(text)
    if parts.scheme and parts.hostname:
        host = f'{parts.hostname}:{parts.port}' if parts.port else parts.hostname
        return f'{parts.scheme}://{host}{parts.path}'[:80]
    return text.split('?', 1)[0].split('#', 1)[0][:80]


def redact(text):
    """Спрятать ключи в тексте ошибки перед записью в журнал."""
    return SECRET_PARAM.sub(r'\1***', str(text))


def public_ip(address):
    """True, только если это обычный внешний адрес в интернете, а не локальная сеть, этот компьютер или служебный диапазон."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return public_ip(str(ip.ipv4_mapped))
        if ip.sixtofour is not None and not public_ip(str(ip.sixtofour)):
            return False
        if ip.teredo is not None and not all(public_ip(str(part)) for part in ip.teredo):
            return False
    return ip.is_global and not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified)


def resolve_public(host, port):
    """Все адреса этого имени из DNS. Если среди них есть хоть один внутренний, отказываем целиком. Ответила программа
    VPN: берём только её выдуманные адреса, рядом у неё бывают такие же для IPv6, на вид внутренние."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not infos:
        raise Silence(f'адрес не найден: {host}')
    made_up = [info for info in infos if ipaddress.ip_address(info[4][0]) in MADE_UP]
    if not made_up and not all(public_ip(info[4][0]) for info in infos):
        raise Silence(f'запрещённый адрес: {host}')
    return [(family, socktype, proto, sockaddr) for family, socktype, proto, _, sockaddr in made_up or infos]


class SafeHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS-соединение, которое проверяет IP до подключения и соединяется именно с ним (защита от SSRF и DNS rebinding)."""

    def connect(self):
        if self._tunnel_host:
            # Выход через прокси, часто он на этом же компьютере. Имя сайта уже проверил proper(), адрес узнаёт сам прокси,
            # а что ответил тот самый сайт, докажет сертификат
            super().connect()
            return
        last = None
        for family, socktype, proto, sockaddr in resolve_public(self.host, self.port):
            sock = None
            try:
                sock = socket.socket(family, socktype, proto)
                if self.timeout is not socket._GLOBAL_DEFAULT_TIMEOUT:
                    sock.settimeout(self.timeout)
                if self.source_address:
                    sock.bind(self.source_address)
                sock.connect(sockaddr)
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                return
            except OSError as e:
                last = e
                if sock is not None:
                    sock.close()
        raise last or OSError(f'не удалось подключиться: {self.host}')


class SafeHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(SafeHTTPSConnection, req, context=self._context)


class Safe(urllib.request.HTTPRedirectHandler):
    """Уводить программу можно только на такой же обычный защищённый адрес, без утечки ключей на другой сайт."""
    max_redirections = 5
    max_repeats = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        proper(target)
        old_parts, new_parts = urlsplit(req.full_url), urlsplit(target)
        if SECRET_PARAM.search(req.full_url) and new_parts.hostname != old_parts.hostname:
            raise Silence(f'перенаправление с ключом запрещено: {safe_url(target)}')
        nxt = super().redirect_request(req, fp, code, msg, headers, target)
        if nxt is not None and new_parts.hostname != old_parts.hostname:
            for name in ('Authorization', 'Cookie', 'Aic-user-agent'):
                nxt.remove_header(name)
                nxt.unredirected_hdrs.pop(name, None)
        return nxt


@functools.cache
def opener():
    """Подлинность сайта проверяет сама Windows. Питону не хватает: на новом компьютере корневых сертификатов ещё нет, Windows скачивает
    их, только когда они нужны ей самой."""
    import truststore
    return urllib.request.build_opener(Safe, SafeHTTPSHandler(context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)))


def proper(url):
    """Адрес пришёл от чужой службы: берём только https на 443 порту и только внешние имена, без паролей и локальных адресов."""
    text = str(url or '')
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as e:
        raise Silence(f'странный адрес: {safe_url(text)}') from e
    host = (parts.hostname or '').rstrip('.').lower()
    if (parts.scheme != 'https' or parts.username is not None or parts.password is not None or port not in (None, 443)
            or any(c.isspace() or ord(c) < 32 or ord(c) == 127 or c in '"<>' for c in text)
            or '.' not in host or not re.search(r'[a-z]$', host) or host.endswith(LOCAL_SUFFIX)):
        raise Silence(f'странный адрес: {safe_url(text)}')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return
    raise Silence(f'странный адрес: {safe_url(text)}')


class Host:
    """Как просит обращаться к себе сервер: сколько обращений сразу. А сказал прийти позже, до того времени его не трогаем."""

    def __init__(self, many):
        self.free, self.after = threading.Semaphore(many), 0.0

    @contextmanager
    def turn(self, going, wait):
        """Дождаться своей очереди. wait: сколько секунд согласны ждать, если он просил прийти позже."""
        while not self.free.acquire(timeout=0.1):
            if not going():
                raise Dropped('уже не нужно')
        try:
            while (left := self.after - time.monotonic()) > 0:
                if not going():
                    raise Dropped('уже не нужно')
                if left > wait:
                    raise Silence('просит прийти позже', busy=True)
                time.sleep(min(left, 0.1))
            yield
        finally:
            self.free.release()


# https://wikitech.wikimedia.org/wiki/Robot_policy: картинок не больше двух сразу, вопросы ей и Википедии по одному
PICTURES, QUESTIONS, HOSTS = Host(2), Host(1), {}


def host(url):
    name = urlsplit(url).hostname
    if name == 'upload.wikimedia.org':
        return PICTURES
    return QUESTIONS if name.endswith(('.wikimedia.org', '.wikipedia.org')) else HOSTS.setdefault(name, Host(4))


def pause(headers):
    """Сколько секунд просят подождать. Не сказали: пять, так советует Викимедиа. Дольше часа не ждём никого."""
    text = str(headers.get('Retry-After') or headers.get('X-RateLimit-Reset') or '')
    try:
        seconds = int(text) if text.isdigit() else (parsedate_to_datetime(text) - datetime.now(UTC)).total_seconds()
    except (TypeError, ValueError):
        seconds = 5
    if seconds > 10 ** 9:                              # назвали не сколько ждать, а до какой секунды с 1970 года
        seconds -= time.time()
    return min(max(seconds, 1), 3600)


def fetch(url, most=SMALL, patience=15, going=lambda: True, wait=PATIENCE):
    """Байты по этому адресу, все до последнего. going(): нужны ли они ещё. wait: сколько секунд согласны ждать, если сервер
    занят: тогда пробуем ещё раз."""
    proper(url)
    server = host(url)
    for last in (False, True):
        with server.turn(going, wait):
            try:
                return load(url, most, patience, going)
            except Later as e:
                server.after = max(server.after, time.monotonic() + e.seconds)
                if last or e.seconds > wait:
                    raise


def load(url, most, patience, going):
    """Одно обращение к серверу."""
    headers = {'User-Agent': WHO, 'Accept-Encoding': 'gzip'}
    if urlsplit(url).hostname.endswith('artic.edu'):   # музей в Чикаго просит представиться ещё раз
        headers['AIC-User-Agent'] = WHO
    parts, size = [], 0
    try:
        with opener().open(urllib.request.Request(url, headers=headers), timeout=patience) as answer:
            while part := answer.read(256 * 1024):
                parts.append(part)
                size += len(part)
                if not going():
                    raise Dropped('уже не нужно')
                if size > most:
                    raise Silence('слишком большой файл')
            if answer.length:                          # обещали больше: Питон сам об этом молчит
                raise Silence('ответ оборвался на середине')
            data = b''.join(parts)
            return unpack(data, most) if answer.headers.get('Content-Encoding') == 'gzip' else data
    except urllib.error.HTTPError as e:
        why = f'{urlsplit(url).hostname}: {e.code}'
        raise (Later(why, pause(e.headers)) if e.code in (429, 503) else Silence(why)) from e
    except (OSError, ValueError, http.client.HTTPException, zlib.error) as e:      # нет сети, оборвалось, не тот сертификат
        raise Silence(f'{urlsplit(url).hostname}: {redact(e)}') from e


def unpack(data, most):
    """Распаковать gzip, но не больше разрешённого: маленький файл может оказаться огромным."""
    whole = zlib.decompressobj(31)
    data = whole.decompress(data, most + 1)
    if len(data) > most:
        raise Silence('слишком большой файл')
    if not whole.eof:
        raise Silence('ответ оборвался на середине')
    return data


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
    shape: float = SHAPE[0]                            # во сколько раз она должна быть шире, чем выше
    least: float = 1                                   # какую долю обычного размера ей прощаем
    fire: str = ''                                     # огонь на ней точно есть, снимок отобран глазами. С какой он нашей полки: fire, candles или lava

    def fits(self):
        """Годится на рабочий стол."""
        if UNSAFE.search(f'{self.title} {self.tags}') or not self.page or not self.terms:       # без ссылок автора не назвать как следует
            return False
        if not self.width or not self.height:
            return True
        least = 0.8 if self.canvas else self.least     # музеи отдают живопись чуть мельче, на экране это не заметно
        return self.width >= WIDE * least and self.height >= TALL * least and (CANVAS if self.canvas else self.shape) <= self.width / self.height <= SHAPE[1]

    def about(self):
        """То, что останется с обоями навсегда."""
        return {'source': self.source, 'title': self.title, 'author': self.author, 'licence': self.licence, 'terms': self.terms, 'page': self.page, 'free': self.free}


def plain(text, longest=120):
    """Чужая подпись одной строкой, без разметки."""
    text = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', str(text or ''))).split())
    return text if len(text) <= longest else text[:longest].rsplit(' ', 1)[0].rstrip(' ,.;:') + '…'


def person(text):
    """Имя автора без приписок: «User:Ggia» это Ggia, а «Ann This file was uploaded with Commonist .» это Ann."""
    return plain(re.sub(r'^User:|\s*\bThis (?:file|photo|image|picture|work)\b.*|\s*\(talk\).*', '', plain(text, 400)), 60)


# --- что ищем ---

# Тема или то, что должно ожить: словами собраний, по-английски. Следующая страница берёт следующие слова, и картинки не однообразны
TOPICS = {
    'nature': ('landscape', 'lake mountains', 'forest', 'waterfall'), 'sea': ('seascape', 'coast', 'lighthouse', 'beach sunset'),
    'mountains': ('mountains', 'mountain lake', 'alps'), 'city': ('cityscape', 'skyline night', 'street night', 'old town'),
    'space': ('nebula', 'galaxy', 'milky way', 'planet'), 'winter': ('winter', 'snow forest', 'winter night'),
    'art': ('landscape painting', 'seascape painting', 'river painting'), 'anime': ('anime landscape', 'anime', 'anime sky')}
ALIVE = {'water': ('lake', 'river', 'sea', 'waterfall'), 'sky': ('clouds', 'sunset', 'sky'), 'stars': ('starry sky', 'milky way', 'night sky'),
         'fire': ('fire burning', 'campfire', 'lit candle')}

# То же самое полками лучших снимков Викимедиа. START: с чего лист начинается
START = 'lakes', 'sunsets', 'waterfalls', 'fog', 'mountains', 'forests', 'coasts', 'sunrises', 'snow'
SHELVES = {
    'nature': ('lakes', 'forests', 'waterfalls', 'fog', 'watercourses', 'landscapes', 'crepuscular rays'),
    'sea': ('coasts', 'lighthouses', 'the Atlantic Ocean', 'islands', 'beaches', 'water waves'),
    'mountains': ('mountains', 'the Alps', 'the Alps in Switzerland', 'the Himalayas', 'volcanoes'),
    'city': ('cityscapes', 'skylines', 'light trails'),
    'space': ('nebulae in the Milky Way', 'galaxies', 'Carina Nebula', 'Tarantula Nebula', 'Horsehead Nebula', 'California Nebula', 'Lagoon Nebula', 'Saturn'),
    'winter': ('snow', 'ice', 'Greenland'),
    'water': ('lakes', 'waterfalls', 'coasts', 'bodies of water', 'watercourses'),
    'sky': ('sunsets', 'clouds', 'sunrises', 'crepuscular rays', 'Cirrus'),
    'stars': ('the Milky Way', 'nebulae in the Milky Way', 'galaxies', 'aurora borealis'),
    'fire': ('fire', 'candles', 'lava')}
# Полка огня у Викимедиа почти пустая, а поиск словами приносит палатки, пожарные машины и церкви. Эти снимки отобраны глазами. Названы
# полками, чтобы костры, свечи и лава шли на листе по очереди
OURS = {
    'fire': ('2012 08 25 Schwedenfeuer.jpg', '2013-06-12 23-01-22-braises.jpg', 'Campfire and sparks in Anttoora 1.jpg', 'Campfire and sparks in Anttoora 4.jpg', 'Easter Fire.JPG',
             'FIRE 01.JPG', 'Flaming wood.JPG', 'Hiillos Aitokiuas.jpg', 'Kaberneeme campfire site.jpg', 'Midsummer bonfire closeup.jpg', 'Streichholz -- 2021 -- 6007.jpg',
             'Streichholz -- 2021 -- 6257.jpg', 'Visitors at the 2024 Easter fire in Rottorf, 2024 03 30.jpg', 'Wraxall 2013 MMB 33 Bonfire.jpg', 'Wraxall 2013 MMB 44 Bonfire.jpg',
             'Wraxall 2013 MMB 67 Bonfire.jpg', 'Wraxall 2013 MMB 77 Bonfire.jpg', 'Wraxall 2013 MMB 86 Bonfire.jpg'),
    'candles': ('001 2011 12 03 Bild mit hohem Dynamikbereich.jpg', 'Brügge (B), St.-Salvator-Kathedrale -- 2018 -- 8562.jpg',
                'Candleroom in Serbian orthodox church in Ljubljana, Slovenia.jpg', 'Dülmen, Kirchspiel, St.-Jakobus-Kirche -- 2015 -- 5583.jpg',
                'Dülmen, St.-Viktor-Kirche, Innenansicht, Opferkerzen -- 2018 -- 0616.jpg', 'Dülmen, St.-Viktor-Kirche, Innenansicht, Opferkerzen -- 2018 -- 0619.jpg',
                'Dülmen, St.-Viktor-Kirche, Innenansicht, Opferkerzen -- 2018 -- 0626.jpg', 'Dülmen, St.-Viktor-Kirche, Innenansicht, Opferkerzen -- 2018 -- 0684.jpg',
                'Freiburg im Breisgau, Münster, Opferkerzen -- 2025 -- 7915.jpg', 'Kerze -- 2021 -- 5334-8.jpg', 'Kevelaer, Kerzenkapelle -- 2014 -- 00721.jpg',
                'Münster, St.-Paulus-Dom -- 2018 -- 0496.jpg', 'Wien, Stephansdom -- 2018 -- 3147.jpg', 'Würzburg, St.-Kilians-Dom -- 2018 -- 0250.jpg'),
    'lava': ('001 Volcano eruption of Litli-Hrútur in Iceland in 2023 Photo by Giles Laurent.jpg', 'ET Afar asv2018-01 img100 Ertale.jpg', 'Fimmvorduhals 2010 03 27 dawn.jpg',
             'Litli-Hrútur - Volcanic Eruption in Iceland July 2023 (53063284354).jpg', 'Pahoeoe fountain edit2.jpg')}
# Снимок стоит на одной полке, а о другой теме говорит его название: «Frozen lake» с полки озёр это тоже зима
SAYS = {'winter': 'winter snow snowy ice icy frozen glacier iceberg', 'water': 'lake river sea ocean waterfall waterfalls bay fjord pond creek coast beach', 'mountains': 'mountain mountains mount peak alps',
        'sea': 'sea ocean coast beach bay', 'city': 'city skyline downtown', 'space': 'nebula galaxy', 'sky': 'sky clouds sunset sunrise dusk dawn', 'stars': 'stars starry milky', 'fire': 'lava eruption campfire bonfire candle candles fireplace flames'}
# Слова, которые полки называют по-своему
ALSO = {word: names for words, names in (
    ('sea ocean seascape', SHELVES['sea']), ('coast shore', ('coasts', 'beaches')), ('city town cityscape skyscrapers', SHELVES['city']), ('street', ('cityscapes', 'light trails')),
    ('space astronomy', SHELVES['space']), ('planet', ('Earth from space', 'Mars', 'the Moon')), ('stars starry', SHELVES['stars']), ('sky', SHELVES['sky']),
    ('night', ('twilights', 'the Milky Way', 'light trails')), ('evening', ('sunsets', 'twilights')), ('morning', ('sunrises', 'fog')), ('foggy', ('fog',)),
    ('river stream', ('watercourses',)), ('water', SHELVES['water']), ('winter frozen', SHELVES['winter']), ('storm', ('Cumulonimbus', 'lightning', 'water waves')),
    ('nature', SHELVES['nature']), ('landscape valley hills', ('landscapes', 'lakes', 'mountains')), ('cliffs cliff', ('coasts',)), ('waves wave surf', ('water waves',)), ('meadow field', ('landscapes', 'flowers')), ('jungle woods', ('forests',)),
    ('nebula', ('nebulae in the Milky Way', 'Orion Nebula')), ('ship sailing', ('ships', 'sailing ships', 'sailboats')), ('car', ('automobiles',)), ('train', ('rail transport',)),
    ('fire campfire bonfire fireplace flame flames', ('fire',)), ('candle candles', ('candles',)), ('lava eruption', ('lava',)), ('roses', ('Rosa',)), ('fox', ('Vulpes vulpes',)), ('deer', ('Cervidae',)), ('bear', ('Ursus arctos',)), ('wolf', ('Canidae',)), ('tiger', ('Panthera tigris',)),
    ('lion', ('Panthera leo',)), ('whale dolphin', ('Cetacea',)), ('turtle', ('Testudines',)), ('butterfly', ('Lepidoptera', 'Papilio machaon'))) for word in words.split()}
# Среди отборных снимков есть и такое. Человек выбрал тему, а не попросил карту: на лист её не кладём
PAPER = re.compile(r'\b(?:maps?|diagram|chart|infographic|poster|collage|montage|comparison|sizes|timeline\w*|gamma-ray burst|gone wild)\b', re.I)
# Одно такое слово предмета не называет
VAGUE = set('a an and at big black blue bright by calm cozy dark empty from golden green in near new of old on orange pink purple red small the to under white with yellow'.split())


def forms(word):
    """Это слово в одном числе и во многом."""
    return {word, word + 's', word + 'es', re.sub('y$', 'ies', word), re.sub('s$', '', word)}


def guesses(words):
    """Как могла бы называться полка с этими словами: «lighthouse» это lighthouses, «iceland» это Iceland и landscapes in Iceland, «milky way» это the Milky Way."""
    text, name = ' '.join(words), ' '.join(words).title()
    many = [text[:-1] + 'ies' if re.search('[^aeiou]y$', text) else text + 'es' if re.search('(?:s|x|ch|sh)$', text) else text + 's']
    return [text, *many, name, f'the {name}', f'landscapes in {name}'][:5 if len(words) == 1 else 4]


@dataclass
class Ask:
    """Просьба человека: слова (уже по-английски), тема, что должно ожить и можно ли потом выложить для всех."""
    words: str = ''
    topic: str = ''
    alive: tuple = ()
    free: bool = True
    going: Callable = lambda: True                     # ждут ли ещё ответа. Нет: человек ищет уже другое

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
    spare = False                                      # показываем, только когда у остальных нашлось мало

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

    def json(self, url):
        self.pace.turn()
        try:
            return json.loads(fetch(url))
        except ValueError as e:
            raise Silence(f'{self.id}: ответ не читается') from e


class Wikimedia(Source):
    """Викимедиа. Отказывает она вежливо: ответ как ответ, а внутри ошибка. Поиск у неё занят то и дело, тогда спрашиваем ещё раз,
    чуть позже."""
    id, name = 'wikimedia', 'Wikimedia Commons'
    pace = Pace((4, 1), (100, 60))                     # поиск, подборки и Википедия вместе. Просят меньше пяти в секунду
    AGAIN = 1, 1, 2, 4                                 # через столько секунд
    API = 'https://commons.wikimedia.org/w/api.php?'
    SHOTS = (500, 3840)                                # ширина уменьшенных копий: Викимедиа отдаёт только круглые размеры

    def json(self, url):
        for pause in (*self.AGAIN, 0):
            answer = super().json(url)
            trouble = str((answer.get('error') or {}).get('code', ''))
            if not trouble:
                return answer
            log.info('%s: %s', urlsplit(url).hostname, trouble)
            if 'busy' not in trouble or not pause:
                raise Silence(f'{self.id}: {trouble}', 'busy' in trouble or trouble == 'ratelimited')
            time.sleep(pause)

    def ask(self, **what):
        return self.json(self.API + urlencode({'action': 'query', 'format': 'json', 'formatversion': 2, **what}))

    def pictures(self, **which):
        """Снимки со всем, что о них надо знать: ([Found], есть ли ещё)."""
        answer = self.ask(**which, prop='imageinfo', iiprop='url|size|mime|extmetadata', iiurlwidth=self.SHOTS[0], iiextmetadatafilter='LicenseShortName|LicenseUrl|Artist|Categories')
        return self.all(sorted(answer.get('query', {}).get('pages', []), key=lambda p: p.get('index', 0))), 'continue' in answer

    def read(self, page):
        info = (page.get('imageinfo') or [{}])[0]
        if info.get('mime') != 'image/jpeg':
            return None
        meta = {k: v.get('value', '') for k, v in info.get('extmetadata', {}).items()}
        name = page['title'].split(':', 1)[1].rsplit('.', 1)[0].replace('_', ' ')
        small, big = self.SHOTS
        full = info['thumburl'].replace(f'/{small}px-', f'/{big}px-') if info['width'] > big and f'/{small}px-' in info.get('thumburl', '') else info['url']
        licence = plain(meta.get('LicenseShortName')) or 'Wikimedia Commons'
        return Found(self.name, page['title'], plain(name), person(meta.get('Artist')), licence, meta.get('LicenseUrl', '') or info['descriptionurl'], info['descriptionurl'],
                     info.get('thumburl') or info['url'], full, info['width'], info['height'], True, plain(meta.get('Categories', '').replace('|', ' '), 400))


class Best(Wikimedia):
    """Лучшие снимки Викимедиа: за каждый голосовали. Они стоят по полкам, «Featured pictures of lakes», и полка открывается всегда, даже
    когда поиск занят."""
    id = 'best'
    each = 50                                          # про столько снимков можно спросить за раз
    NAME = 'Category:Featured pictures of '

    def suits(self, ask):
        return ask.topic not in ('art', 'anime')

    def page(self, ask, n):
        titles = self.titles(ask)[n * self.each:]
        if not titles:
            return [], False
        place = {title: i for i, title in enumerate(titles[:self.each])}
        found, _ = self.pictures(titles='|'.join(place))
        ours = {f'File:{title}': name for name, some in OURS.items() for title in some}
        for f in found:
            f.fire = ours.get(f.id, '')
        if ask.topic == 'space':                       # туманности снимают квадратом, а края у них обрезать не жалко: верха и низа в космосе нет
            for f in found:
                f.shape = 1
        return sorted(found, key=lambda f: place.get(f.id, 0)), len(titles) > self.each

    def titles(self, ask):
        """Подходящие снимки по порядку. Тема и то, что должно ожить, обязательны, а из слов пусть совпадёт как можно больше."""
        must = [(SHELVES[x], set(SAYS.get(x, '').split())) for x in (ask.topic, *ask.alive) if x in SHELVES]
        words = self.named(ask.words)
        if not must and not ask.words:
            must = [(START, set())]
        names = list(dict.fromkeys(name for some in (*(some for some, _ in must), *words.values()) for name in some))
        shelves = {}
        for name in names:
            if not ask.going():
                raise Dropped('ищут уже другое')
            shelves[name] = self.shelf(name)
        order = {}                                     # с каждой полки по очереди, чтобы полная не заслонила остальные
        for name, shelf in shelves.items():
            late = 1000 * (f"landscapes in {name.removeprefix('the ')}" in shelves)      # у страны сначала пейзажи, а потом всё, что там сняли: самолёты, рыбы, люди
            for title, i in shelf.items():
                order[title] = min(i + late, order.get(title, i + late))

        def about(title, some, said):
            return any(title in shelves[name] for name in some) or not said.isdisjoint(re.findall(r'\w+', title.lower()))
        fits = {t: sum(about(t, some, forms(w)) for w, some in words.items()) for t in order if all(about(t, *what) for what in must)}
        return sorted((t for t, n in fits.items() if n or not words and not PAPER.search(t)), key=lambda t: (-fits[t], order[t], t))

    def shelf(self, name):
        """Что стоит на этой полке, каждый день в новом порядке: {название: каким по счёту}."""
        if name in OURS:
            titles = [f'File:{title}' for title in OURS[name]]
        else:
            answer = self.ask(list='categorymembers', cmtitle=self.NAME + name, cmtype='file', cmlimit=500)
            titles = sorted(m['title'] for m in answer.get('query', {}).get('categorymembers', []))
        random.Random(f'{date.today()} {name}').shuffle(titles)
        return {title: i for i, title in enumerate(titles)}

    def named(self, text):
        """Полки для каждого слова: {слово: [названия]}. Свои знаем, об остальных спрашиваем разом: вдруг такая есть."""
        words = list(dict.fromkeys(w for w in re.findall(r'\w+', text.lower()) if w not in VAGUE))[:5]
        out = {w: list(ALSO.get(w, ())) for w in words}
        maybe = {self.NAME + name: some for some in [*zip(words), *zip(words, words[1:])] for name in guesses(some)}
        if maybe:
            for page in self.ask(titles='|'.join(list(maybe)[:self.each]), prop='categoryinfo').get('query', {}).get('pages', []):
                if page.get('categoryinfo', {}).get('files'):
                    for w in maybe.get(page['title'], ()):
                        out[w].append(page['title'][len(self.NAME):])
        return out


class Commons(Wikimedia):
    """Поиск словами по снимкам, которые отобрали сами авторы Википедии."""
    id = 'commons'
    CHOSEN = 'incategory:"Featured pictures on Wikimedia Commons|Quality images"'

    def suits(self, ask):
        return bool(ask.words)

    def page(self, ask, n):
        words, deep = ask.turn(n)
        found, more = self.pictures(generator='search', gsrsearch=f'{words} filemime:image/jpeg filew:>{WIDE - 1} {self.CHOSEN}', gsrnamespace=6, gsrlimit=self.each, gsroffset=deep * self.each)
        return found, more or bool(ask.topic or ask.alive) and deep < 3


def wikipedia(url):
    """Что ответила Википедия. Молчит: обойдёмся без неё."""
    try:
        return Wikimedia().json(url)
    except Silence as e:
        log.warning('Википедия молчит: %s', e)
        return {}


class WordPress(Source):
    """Фотографии, которые люди отдали всем через WordPress. Каждую смотрит модератор: лиц, надписей и взрослого там нет."""
    id, name = 'wordpress', 'WordPress'
    pace = Pace((30, 60))
    spare = True                                       # снимки приятные, но попроще отборных
    WIDE = 23                                          # так там записаны горизонтальные

    def suits(self, ask):
        return bool(ask.turn(0)[0]) and ask.topic not in ('art', 'anime')

    def page(self, ask, n):
        words, deep = ask.turn(n)
        answer = self.json('https://wordpress.org/photos/wp-json/wp/v2/photos?' + urlencode({
            'search': words, 'photo-orientations': self.WIDE, 'orderby': 'relevance', 'per_page': self.each, 'page': deep + 1, '_embed': 'wp:featuredmedia,author'}))
        return self.all(answer), len(answer) == self.each

    def read(self, x):
        photo = x['_embedded']['wp:featuredmedia'][0]
        size = photo['media_details']
        small = size['sizes'].get('medium_large') or size['sizes']['medium']
        name = plain(x['title']['rendered']).rstrip(' ,.;:…') or tr('Без названия')
        return Found(self.name, str(x['id']), name, person(x['_embedded']['author'][0]['name']), *NOBODYS, x['link'], small['source_url'], photo['source_url'], size['width'], size['height'],
                     tags=plain(x['content']['rendered'], 400))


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
            'q': words, 'query[term][is_public_domain]': 'true', 'page': deep + 1, 'limit': 40, 'fields': 'id,title,artist_title,image_id,thumbnail,is_public_domain,artwork_type_title'}))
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
    API = 'https://collectionapi.metmuseum.org/public/collection/'

    def page(self, ask, n):
        words, deep = self.words(ask, n)
        found = self.json(self.API + 'v1.1/search?' + urlencode({'departmentId': 11, 'hasImages': 'true', 'q': words, 'offset': deep * self.each, 'limit': self.each}))

        def one(number):
            try:
                return self.json(f'{self.API}v1/objects/{int(number)}')
            except Silence:                            # эту картину убрали
                return {'isPublicDomain': False}
        with ThreadPoolExecutor(4) as pool:
            return self.all(pool.map(one, found.get('objectIDs') or [])), found.get('total', 0) > (deep + 1) * self.each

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
            'q': words, 'categories': '010' if ask.topic == 'anime' or 'anime' in words.split() else '100', 'purity': '100', 'atleast': f'{WIDE}x1080', 'ratios': '16x9,16x10,21x9',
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

    def __init__(self, key, folder=None):
        """folder: где помнить ответы."""
        super().__init__()
        self.key, self.folder = key, folder

    def suits(self, ask):
        return bool(self.key) and not ask.free and ask.topic != 'anime'

    def json(self, url):
        """Помнить ответы сутки просят их правила, даже если программу за это время закрывали. Дольше незачем: ссылки на картинки
        в них живут столько же. Ключа в этих файлах нет, а от адреса остаётся только отпечаток."""
        if not self.folder:
            return super().json(url)
        place = self.folder / f'{hashlib.sha256(url.encode()).hexdigest()[:32]}.json'
        try:
            for old in self.folder.glob('*.json'):
                if time.time() - old.stat().st_mtime > DAY:
                    old.unlink()
            return json.loads(place.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            answer = super().json(url)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            write_text(place, json.dumps(answer, ensure_ascii=False))
        except OSError as e:
            log.warning('не запомнила ответ: %s', e)
        return answer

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

    def __init__(self, tell, key=lambda: '', folder=None):
        """key(): ключ Pixabay, если человек его вписал. folder: где помнить ответы Pixabay."""
        self.tell, self.key, self.folder = tell, key, folder
        self.sources = [Best(), Commons(), WordPress(), Cleveland(), Met(), Chicago(), Wallhaven()]
        self.found, self.shots, self.seen = {}, {}, set()      # по ключу карточки: Found и байты маленькой картинки. seen: что уже показали
        self.ask, self.turn, self.pages, self.busy = Ask(), 0, {}, False
        self.shut, self.late = False, []               # лист закрыт. late: какие картинки докачать, когда его откроют снова
        self.lock = threading.RLock()
        # у Викимедиа свои очереди: один вопрос и две картинки сразу. Остальные собрания из-за неё не ждут
        self.asks, self.loads, self.pool = (ThreadPoolExecutor(many, thread_name_prefix='gallery') for many in (1, 2, 6))
        self.eyes = Eyes(self, checker)

    def find(self, what='', topic='', alive=(), free=True, turn=0):
        """Начать новый поиск. Находки прежнего больше не нужны. turn: его номер, с ним придут находки."""
        with self.lock:
            turn = self.turn = turn or self.turn + 1
            self.seen, self.busy, self.shut, self.late = set(), False, False, []

        def run():
            try:
                words = foreign.english(what, wikipedia)
            except Exception as e:                     # Википедия ответила чем-то новым: ищем так, как написал человек
                log.warning('не перевела просьбу: %r', e)
                words = what
            with self.lock:
                if turn != self.turn:
                    return
                self.ask = Ask(' '.join(words.split())[:120], topic, tuple(alive), bool(free), lambda: turn == self.turn)
                sources = [*self.sources, Pixabay(self.key(), self.folder)]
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
        jobs = {(self.asks if isinstance(source, Wikimedia) else self.pool).submit(self.page, source, ask, n): source for source, n in asked.items()}
        wait(list(jobs)[:1], FIRST)                    # первое собрание самое отборное, пусть и стоит первым
        ready, troubles, got = [j for j in jobs if j.done()], [], 0
        for job in chain(ready, as_completed([j for j in jobs if j not in ready])):      # остальных не ждём: кто ответил, того и показываем
            source, (cards, more, trouble) = jobs[job], job.result()
            with self.lock:
                if turn != self.turn:
                    return
                if source.spare and got >= ENOUGH:     # та же страница пригодится потом, ответ мы помним
                    continue
                if more:
                    self.pages[source] = asked[source] + 1
                else:
                    self.pages.pop(source, None)
                fresh = self.fresh(cards)
            if trouble:
                troubles.append(trouble)
            got += len(fresh)
            if fresh:
                self.tell('finds', {'turn': turn, 'cards': [self.card(key) for key in fresh], 'more': True})
                for key in fresh:
                    self.bring(key, turn)
        with self.lock:
            if turn != self.turn:
                return
            self.busy = False
            more = bool(self.pages)
        silent = 'busy' if any(t.busy for t in troubles) else 'net' if jobs and len(troubles) == len(jobs) else ''
        self.tell('finds', {'turn': turn, 'cards': [], 'more': more, 'done': True, 'trouble': '' if got else silent})

    @staticmethod
    def page(source, ask, n):
        try:
            if not ask.going():
                raise Dropped('ищут уже другое')
            found, more = source.page(ask, n)
            return [f for f in found if f.fits() and (f.free or not ask.free) and (PAPER.search(ask.words) or not PAPER.search(f.title))], more, None
        except Dropped:
            return [], False, None
        except Silence as e:
            log.warning('%s молчит: %s', source.id, e)
            return [], False, e
        except Exception as e:                         # служба поменяла вид ответа, остальные работают. Ошибка дальше оставила бы лист ждать вечно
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

    def watch(self, keys):
        """На экране сейчас эти карточки. Пусто: лист закрыли, качать для него больше нечего. Вернулись: докачиваем остальное."""
        with self.lock:
            self.shut, late = not keys, self.late if keys else []
            if keys:
                self.late = []
        for key, turn in late:
            self.bring(key, turn)
        self.eyes.watch(keys)

    def bring(self, key, turn):
        """Поставить картинку карточки в очередь."""
        (self.loads if self.found[key].source == Wikimedia.name else self.pool).submit(self.shoot, key, turn)

    def shoot(self, key, turn):
        """Маленькая картинка для карточки. Пересохраняем её сами: чужие байты в окно не попадают."""
        with self.lock:
            if turn != self.turn or key in self.shots:
                return
            if self.shut:
                self.late.append((key, turn))
                return
        f = self.found[key]
        try:
            data = fetch(f.preview, going=lambda: turn == self.turn and not self.shut, wait=60)
            from PIL import Image
            with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
                wide = image.width / image.height
                image = image.convert('RGB')
            image.thumbnail(PREVIEW)
            out = io.BytesIO()
            image.save(out, 'JPEG', quality=84)
            good = f.width or (CANVAS if f.canvas else SHAPE[0]) <= wide <= SHAPE[1]      # размера не знали: теперь видно, что картинка узкая
        except Dropped:                                # закрыли лист: вернутся, начнём её заново
            self.shoot(key, turn)
            return
        except Exception as e:                         # байты чужие, и сломаться на них разбор может как угодно
            log.info('нет картинки для карточки: %r', e)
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
        data = fetch(f.full, BIG, 30, going, 30)
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
                image.draft('RGB', PREVIEW)            # JPEG так читается в несколько раз быстрее, но всё равно до конца: половина картинки не подойдёт
                image.load()
        except Exception as e:
            raise Silence(f'это не картинка: {e!r}') from e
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
                    shot = self.gallery.shots.get(key)
                    if not shot:                       # очередь пуста, или карточка уже ушла из памяти
                        time.sleep(0.2)
                        continue
                    seen = glance(shot)
                    self.known[key] = sorted({self.SEES[kind] for kind in seen if kind in self.SEES} | ({'fire'} if self.gallery.found[key].fire else set()))
                    self.gallery.tell('alive', {'key': key, 'kinds': self.known[key]})
                    last = time.monotonic()
        except (cdp.CdpError, OSError, Trouble) as e:  # значков не будет, а картинки всё равно можно выбирать
            log.warning('не посмотрела на находки: %s', e)
        finally:
            with self.lock:
                self.thread = None


# --- кто автор ---

def credit(source, text=''):
    """Кто автор, для описания обоев: так просят лицензии. Адреса в конце строк, чтобы точка к ним не прилипла. source: Found.about().
    text: что человек написал сам. Строку, в которой всё уже сказано там, пропускаем."""
    def said(*facts):
        return all(re.search(rf'(?<!\w){re.escape(fact)}(?!\w)', text) for fact in facts if fact)
    title, author, page, licence, terms = (source[name] for name in ('title', 'author', 'page', 'licence', 'terms'))
    same = 'Обои под той же лицензией.' if re.search('BY-SA|GFDL|FAL|Free Art', licence) else ''
    lines = ((said(title, author, page), tr('Картинка: {}', ', '.join(x for x in (tr('«{}»', title), author, page) if x))),
             (said(licence, terms), tr('Лицензия: {}', f'{licence}, {terms}')),
             (said('Animated Wall') and any(said(x) for x in both(same)), ' '.join(x for x in (tr('Движение добавлено в Animated Wall.'), same and tr(same)) if x)))
    return '\n'.join(line for known, line in lines if not known)
