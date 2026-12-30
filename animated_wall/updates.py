"""Ручная проверка обновлений без телеметрии.

В сеть программа выходит только по нажатию кнопки в меню: один запрос HEAD к странице последнего релиза на GitHub.
Никаких идентификаторов, версии ОС, cookies и даже текущей версии программы в заголовках не отправляется — сравнение
происходит локально.
"""
import functools
import http.client
import logging
import re
import ssl
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlsplit

from . import __version__, gallery

log = logging.getLogger(__name__)

RELEASES_URL = 'https://github.com/Cateye-dev/AnimatedWall/releases'
LATEST_URL = RELEASES_URL + '/latest'
TAG_PREFIX = RELEASES_URL + '/tag/'
USER_AGENT = 'AnimatedWall (+https://github.com/Cateye-dev/AnimatedWall)'
TAG_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
VERSION_RE = re.compile(r'^[vV]?(\d+(?:\.\d+){1,3})(?:[-+].*)?$')
REDIRECTS = (301, 302, 303, 307, 308)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Останавливаемся на первом 302/301: нужный тег уже лежит в заголовке Location."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@functools.cache
def opener():
    """Тот же защищённый HTTPS-стек на системных сертификатах Windows (truststore), но без следования редиректам."""
    import truststore
    return urllib.request.build_opener(_NoRedirect, gallery.SafeHTTPSHandler(context=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)))


def parse_version(text):
    """Строку версии вроде 'v1.2.3' или '1.2' переводим в кортеж чисел. None: на версию не похоже."""
    if not isinstance(text, str):
        return None
    m = VERSION_RE.fullmatch(text.strip())
    return tuple(int(part) for part in m[1].split('.')) if m else None


def is_newer(latest, current):
    """True, если latest строго новее current."""
    a, b = parse_version(latest), parse_version(current)
    if not a or not b:
        return False
    size = max(len(a), len(b))
    return a + (0,) * (size - len(a)) > b + (0,) * (size - len(b))


def safe_release_url(url):
    """Проверить, что ссылка ведёт строго на страницу релизов AnimatedWall на GitHub. Пустая строка: ссылка чужая."""
    if not isinstance(url, str) or not url or len(url) > 300:
        return ''
    try:
        gallery.proper(url)
    except gallery.Silence:
        return ''
    parts = urlsplit(url)
    if parts.query or parts.fragment:
        return ''
    clean = url.rstrip('/')
    if clean == RELEASES_URL:
        return RELEASES_URL
    if clean.startswith(TAG_PREFIX):
        tag = clean[len(TAG_PREFIX):]
        if TAG_RE.fullmatch(tag) and '..' not in tag:
            return TAG_PREFIX + tag
    return ''


def _probe(method, timeout):
    """Выполнить один запрос без редиректа. Возвращает (код, заголовок Location)."""
    req = urllib.request.Request(LATEST_URL, headers={'User-Agent': USER_AGENT}, method=method)
    try:
        with opener().open(req, timeout=timeout) as answer:
            return answer.status, answer.headers.get('Location', '')
    except urllib.error.HTTPError as e:
        location = e.headers.get('Location', '') if e.headers else ''
        code = e.code
        e.close()
        return code, location


def check(current=__version__, timeout=10):
    """Узнать последнюю версию на GitHub Releases через заголовок Location у /releases/latest.
    Возвращает словарь: status ('latest' | 'available' | 'error'), current, url и при успехе latest."""
    try:
        gallery.proper(LATEST_URL)
        code, location = _probe('HEAD', timeout)
        if code == 405:
            code, location = _probe('GET', timeout)
    except (gallery.Silence, OSError, ValueError, http.client.HTTPException) as e:
        log.info('проверка обновлений не удалась: %s', gallery.redact(e))
        return {'status': 'error', 'current': current, 'url': RELEASES_URL}

    if code not in REDIRECTS or not location:
        log.info('неожиданный ответ GitHub при проверке обновлений: %s', code)
        return {'status': 'error', 'current': current, 'url': RELEASES_URL}

    target = safe_release_url(urljoin(LATEST_URL, location))
    if not target:
        log.info('странный адрес редиректа обновлений')
        return {'status': 'error', 'current': current, 'url': RELEASES_URL}
    if target == RELEASES_URL:
        return {'status': 'latest', 'current': current, 'latest': current, 'url': RELEASES_URL}

    tag = target[len(TAG_PREFIX):]
    if not parse_version(tag):
        log.info('не удалось разобрать версию из тега: %s', tag)
        return {'status': 'error', 'current': current, 'url': RELEASES_URL}

    latest = tag.lstrip('vV')
    if is_newer(tag, current):
        return {'status': 'available', 'current': current, 'latest': latest, 'url': target}
    return {'status': 'latest', 'current': current, 'latest': latest, 'url': RELEASES_URL}
