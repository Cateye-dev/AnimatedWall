"""На что похожа просьба, если знакомых слов в ней нет: «романтика», «золотая осень», «как в сказке». Без чата и без сети.

Отвечает hear.js в том же невидимом браузере, где программа смотрит на картинку. Модель маленькая (35 МБ), считает её процессор:
секунды две уходит на загрузку, а сам ответ приходит сразу. Поэтому спрашиваем её, только когда слов не хватило.
"""
import json
import logging

from . import cdp
from .job import Trouble, checker
from .look import HERE, KINDS, MODEL

log = logging.getLogger(__name__)
WAIT = 60                                              # секунд: здесь две, на старом ноутбуке дольше
PAGE = '''<!doctype html><meta charset="utf-8"><script src="/ort.wasm.min.js"></script><script src="/hear.js"></script>
<script>awEar('/words/model.onnx', '/words/table.bin').then(function () { window.done = true; }, function (e) { window.failed = String(e && e.stack || e); });</script>'''


class Ear:
    """Ear()(слова): что думает модель, [(вещь, уверенность)], самое похожее первым. []: спросить не вышло, тогда решит чат.
    browser: уже открытый невидимый браузер. Без него откроем свой, и только когда понадобится."""

    def __init__(self, browser=None):
        self.browser, self.own, self.page, self.deaf = browser, None, None, False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def __call__(self, text):
        if self.deaf:
            return []
        try:
            page = self.page or self.open()
            page.js(f'window.said = null; awHear({json.dumps(text)}).then(function (r) {{ window.said = r; }}, function (e) {{ window.failed = String(e); }}); 0', WAIT)
            page.pump(WAIT, lambda: page.errors or page.js('!!(window.said || window.failed)', WAIT))
            said = page.js('window.said')
            if not said:
                raise cdp.CdpError(page.js('window.failed') or 'модель не ответила')
            return [tuple(x) for x in said]
        except (cdp.CdpError, OSError, Trouble) as e:  # мало памяти, браузер упал или его нет совсем: просьбу поймёт чат
            log.warning('не расслышала: %s', e)
            self.deaf = True
            return []

    def open(self):
        if not self.browser:
            self.own = cdp.Browser(checker())
            self.browser = self.own.__enter__()
        files = {f'/{path.name}': (KINDS[path.suffix], path.read_bytes()) for path in (HERE / 'hear.js', *MODEL.glob('ort*'))}
        files |= {f'/words/{path.name}': (KINDS['.onnx'], path.read_bytes()) for path in (MODEL / 'words').iterdir() if path.suffix in ('.onnx', '.bin')}
        files['/index.html'] = ('text/html; charset=utf-8', PAGE.encode('utf-8'))
        page = cdp.Page(self.browser, files, 320, 180)
        page.open(timeout=WAIT)
        page.pump(WAIT, lambda: page.errors or page.js('!!(window.done || window.failed)', WAIT))
        trouble = page.errors[0]['text'] if page.errors else page.js('window.failed')
        if trouble or not page.js('window.done'):
            page.close()
            raise cdp.CdpError(trouble or 'модель не загрузилась')
        self.page = page
        return page

    def close(self):
        """Вместе со страницей уходит и память, которую заняла модель."""
        if self.page:
            self.page.close()
        if self.own:
            self.own.__exit__(None, None, None)
        self.page = self.own = None
