"""Что видит окно программы. Своего сервера нет: каждый запрос страницы перехватываем и отвечаем сами, всему остальному
отказываем. Поэтому окно не может выйти в интернет, а другая программа не может заглянуть в него через порт.
"""
import re
from pathlib import Path

from .cage import SANDBOX, shown
from .wall import protected

UI = 'https://animated-wall.example'                   # адреса .example ничьи: так решено в интернете навсегда
# Обои живут на другом адресе и потому в другом процессе, чем само окно. Адрес каждый раз новый: если код зависнет, вместе с
# ним застрянет только его собственный процесс, а следующие обои откроются как ни в чём не бывало
WALL = 'https://wall-{}.example'
WALL_HOST = re.compile(r'https://wall-\d+\.example(/.*)')
FOLDER = Path(__file__).with_name('window')
KINDS = {'.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
         '.svg': 'image/svg+xml', '.jpg': 'image/jpeg'}
RULES = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
         "frame-src https://*.example; base-uri 'none'; form-action 'none'")
FOUND = re.compile(r'/find/(\d+)\.jpg')               # маленькие картинки листа «Взять готовую»: они только в памяти
DRAFT = re.compile(r'/draft/(own|chat)/(\d+\.jpg)')
WALL_FILE = re.compile(r'/([\w-]+)/(\d+)/(index\.html|background\.jpg|cover\.jpg|aura\.jpg)')


class Pages:
    def __init__(self, library, shots=None):
        """shots: маленькие картинки по номерам, gallery.Gallery.shots."""
        self.library, self.shots = library, {} if shots is None else shots
        self.files = {f'/{p.name}': p for p in FOLDER.iterdir() if p.suffix in KINDS}

    def answer(self, url):
        """(вид, байты, запреты) или None: такой страницы нет."""
        address, _, query = url.partition('?')
        inside = WALL_HOST.fullmatch(address)
        try:
            if address.startswith(UI + '/'):
                path = address[len(UI):]
                if path in self.files:
                    file = self.files[path]
                    return KINDS[file.suffix], file.read_bytes(), RULES if file.suffix == '.html' else ''
                m = FOUND.fullmatch(path)
                if m:
                    return KINDS['.jpg'], self.shots[m[1]], ''
                m = DRAFT.fullmatch(path)
                if m:
                    return KINDS['.jpg'], (self.library.home / 'draft' / m[1] / m[2]).read_bytes(), ''
                m = WALL_FILE.fullmatch(path)
                if m and m[3] in ('cover.jpg', 'aura.jpg'):            # снимки обоев показывает само окно
                    return KINDS['.jpg'], (self.library.open(m[1]).place(m[2]) / m[3]).read_bytes(), ''
                if m and m[3] == 'background.jpg':                     # исходная картинка для сравнения «Оригинал»
                    bg = self.library.open(m[1]).background
                    if bg and bg.is_file():
                        return KINDS['.jpg'], bg.read_bytes(), ''
            elif inside:
                m = WALL_FILE.fullmatch(inside[1])
                if m and m[3] == 'index.html':
                    saved = self.library.open(m[1])
                    own, wide = saved.version(int(m[2])).own, int(query) if query.isdigit() else 0
                    return KINDS['.html'], protected(shown(saved.html(int(m[2])), own, wide)).encode('utf-8'), '' if own else SANDBOX
                if m and m[3] == 'background.jpg':
                    return KINDS['.jpg'], self.library.open(m[1]).background.read_bytes(), ''
        except (OSError, KeyError, ValueError, AttributeError):
            pass                                       # обои стёрли с диска, пока окно открыто
        return None
