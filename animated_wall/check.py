"""Проверка кода обоев по тексту, без запуска. Что не пускаем и о чём только предупреждаем: раздел 6 документации.

Проверка по тексту ловит честные ошибки и явные попытки. Настоящая защита в другом: обои запускаются без сети, а перед
экспортом в файл дописан запрет на сеть.
"""
import re
from dataclasses import dataclass, field

from .lang import tr
from .wall import BACKGROUND, read_settings

MAX_BYTES = 1024 * 1024

NET = 'код обращается в интернет'
FILES = 'код обращается к файлам на диске'
RIGHTS = 'код просит камеру, микрофон, геолокацию или другие права'
WINDOWS = 'код открывает окна или уводит на другую страницу'
SAVES = 'код скачивает файлы'
FRAMES = 'в обои вставлена чужая страница'

# что своё: фон, картинка прямо в коде, ссылка внутри файла
OWN = rf'(?!["\'`]?(?:data:|blob:|#|(?:\./)?{re.escape(BACKGROUND)}))'

BLOCKED = [(re.compile(pattern, re.M | (re.I if flags else 0)), what) for pattern, flags, what in (
    (r'\bfetch\s*\(', 0, NET),
    (r'\bXMLHttpRequest\b', 0, NET),
    (r'\bWebSocket\b', 0, NET),
    (r'\bWebTransport\b', 0, NET),
    (r'\bEventSource\b', 0, NET),
    (r'\bsendBeacon\b', 0, NET),
    (r'\bRTCPeerConnection\b', 0, NET),
    (r'\bimportScripts\s*\(', 0, NET),
    (r'\bimport\s*\(', 0, NET),
    (r'^[ \t]*import\s+(?:[\w*{]|["\'])[^\n]*["\']', 0, NET),
    (r'@import\b', 1, NET),
    (r'\bpreconnect\b|\bdns-prefetch\b', 1, NET),           # единственное, что проходит мимо запрета в самом файле
    (r'\bsrcdoc\b', 1, FRAMES),
    (r'\b(?:https?|wss?|ftp):\\?/\\?/(?!www\.w3\.org/)', 1, NET),
    (r'<(?:script|link|img|video|audio|source|image|use|input)\b[^>]*?\s(?:src|href|data|poster|srcset)\s*=\s*["\']?//', 1, NET),
    (r'<script\b[^>]*\ssrc\s*=', 1, FILES),
    (r'<link\b[^>]*\shref\s*=\s*' + OWN, 1, FILES),
    (r'<(?:img|video|audio|source|image)\b[^>]*?\s(?:src|href|poster)\s*=\s*' + OWN + r'["\']?[^\s"\'>$]', 1, FILES),
    (r'\burl\(\s*' + OWN + r'["\']?[^)\s"\'+$]', 1, FILES),
    (r'\bfile:/', 1, FILES),
    (r'["\'`][a-z]:(?:/|\\\\)', 1, FILES),
    (r'\bshow(?:Open|Save)FilePicker\b|\bshowDirectoryPicker\b', 0, FILES),
    (r'\bgetUserMedia\b|\bgetDisplayMedia\b|\bmediaDevices\b', 0, RIGHTS),
    (r'\bgeolocation\b', 0, RIGHTS),
    (r'\bnavigator\s*\.\s*(?:clipboard|credentials|usb|bluetooth|serial|hid|serviceWorker|share)\b', 0, RIGHTS),
    (r'\brequestPermission\b', 0, RIGHTS),
    (r'\bwindow\s*\.\s*open\s*\(', 0, WINDOWS),
    # location часто называют переменную в WebGL (gl.getUniformLocation), поэтому ловим только адрес страницы
    (r'\b(?:window|document|self|top|parent|globalThis)\s*\.\s*location\s*(?:\.\s*\w+\s*)?=(?!=)', 0, WINDOWS),
    (r'(?<![\w.$])location\s*\.\s*(?:href|hash|search|pathname|host|protocol)\s*=(?!=)', 0, WINDOWS),
    (r'(?<![\w.$])(?<!const )(?<!let )(?<!var )location\s*=\s*["\'`]', 0, WINDOWS),
    (r'\blocation\s*\.\s*(?:assign|replace|reload)\s*\(', 0, WINDOWS),
    (r'<meta\b[^>]*http-equiv\s*=\s*["\']?refresh', 1, WINDOWS),
    (r'<(?:iframe|frame|object|embed|base|form)\b', 1, FRAMES),
    (r'createElement\(\s*["\'`](?:iframe|object|embed|form)["\'`]', 1, FRAMES),
    (r'<a\b[^>]*\sdownload\b|\.download\s*=(?!=)', 1, SAVES),
)]

SOUND = re.compile(r'<(?:audio|video)\b[^>]*\sautoplay\b|\bnew\s+Audio\s*\(|\bcreateOscillator\b|\bcreateBufferSource\b',
                   re.I)
MODULE = re.compile(r'<script\b[^>]*\btype\s*=\s*["\']?module', re.I)


@dataclass
class Report:
    block: list = field(default_factory=list)          # дальше не пускать: [что случилось словами]
    warn: list = field(default_factory=list)           # только предупредить
    facts: dict = field(default_factory=dict)          # что измерили, для таблицы

    @property
    def ok(self):
        return not self.block


def without_comments(html):
    """Код без комментариев: ссылка в комментарии никуда не ведёт. Строки не трогаем: в них бывает и //, и /*."""
    out, i, n = [], 0, len(html)
    token = re.compile(r'''<!--.*?-->|/\*.*?\*/|(?<![:\\])//[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`''',
                       re.S)
    for m in token.finditer(html):
        out.append(html[i:m.start()])
        if m[0][0] in '"\'`':
            out.append(m[0])
        else:
            out.append('\n' * m[0].count('\n'))        # номера строк остаются прежними
        i = m.end()
    out.append(html[i:n])
    return ''.join(out)


def check_text(answer):
    """Проверить ответ чата, не запуская. answer: wall.Answer. Возвращает (Report, Settings)."""
    r = Report()
    html = answer.html
    size = len(html.encode('utf-8'))
    r.facts.update(kb=round(size / 1024, 1), lines=html.count('\n'), marked=answer.marked, cut=answer.cut)
    settings = read_settings(html)
    if answer.cut:
        r.block.append(tr('файл пришёл не до конца'))
        return r, settings
    r.facts['settings'] = len(settings.items)
    if answer.own:
        return r, settings
    if size > MAX_BYTES:
        r.block.append(tr('файл больше 1 МБ'))
    code = without_comments(html)
    seen = set()
    for pattern, what in BLOCKED:
        m = pattern.search(code)
        if m and what not in seen:
            seen.add(what)
            line = code.count('\n', 0, m.start()) + 1
            r.block.append(tr('{}: строка {}, {}', tr(what), line, ' '.join(m[0].split())[:60]))
    r.block += settings.problems
    r.warn += settings.notes
    if not answer.marked:
        r.warn.append('в первой строке нет метки')
    if MODULE.search(code):
        r.warn.append('скрипт объявлен как module')
    if SOUND.search(code):
        r.warn.append('обои могут сами включить звук')
    return r, settings
