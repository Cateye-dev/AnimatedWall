"""Что на картинке движется и где: программа смотрит сама, без чата и без сети.

Смотрит look.js в том же невидимом браузере, где потом подгоняются края. Модель крошечная (19 МБ, 150 видов вещей),
ещё две (22 МБ) находят лицо, глаза и волосы персонажа. Считает их процессор, видеокарта не нужна. Ответ в том же виде, что разметка от чата, поэтому дальше всё одинаково.
"""
import json
from pathlib import Path

from . import cdp
from .lang import tr

HERE = Path(__file__).parent
MODEL = HERE / 'model'                                 # откуда что взято: THIRD-PARTY.md
KINDS = {'.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm', '.onnx': 'application/octet-stream'}
WAIT = 300                                             # секунд: здесь две-три, на старом ноутбуке намного дольше
PAGE = '''<!doctype html><meta charset="utf-8"><script src="/ort.wasm.min.js"></script><script src="/grid.js"></script><script src="/people.js"></script><script src="/look.js"></script>
<script>var urls = { scene: '/model.onnx', depth: '/depth.onnx', parts: '/parts.onnx', points: '/points.onnx', face: '/face.onnx', iris: '/iris.onnx', pose: '/pose.onnx', animal: '/animal.onnx' }, i = new Image();
i.onload = function () { %s.then(function (r) { window.done = { found: r }; }, function (e) { window.failed = String(e && e.stack || e); }); }; i.src = '/background.jpg';</script>'''


PEOPLE = ('people.js', 'depth.onnx', 'parts.onnx', 'points.onnx', 'face.onnx', 'iris.onnx', 'pose.onnx', 'animal.onnx')


def files(*skip):
    return {f'/{path.name}': (KINDS[path.suffix], path.read_bytes()) for path in (HERE / 'grid.js', HERE / 'look.js', HERE / 'people.js', *MODEL.iterdir())
            if path.suffix in KINDS and path.name not in skip}


class Glance:
    """Взглянуть на много маленьких картинок подряд: что на них оживёт. Модель загружаем один раз, поэтому это вдвое быстрее, чем see().
    Людей здесь не ищем: на карточке глаз не разглядеть, а две их сети работают дольше всего остального."""
    PAGE = '''<!doctype html><meta charset="utf-8"><script src="/ort.wasm.min.js"></script><script src="/grid.js"></script><script src="/look.js"></script>
<script>function glance(src) { window.done = window.failed = null; var i = new Image(); i.onerror = function () { window.failed = 'картинка не открылась'; };
i.onload = function () { awLook(i, { scene: '/model.onnx' }, true).then(function (r) { window.done = r; }, function (e) { window.failed = String(e && e.stack || e); }); }; i.src = src; }</script>'''

    def __init__(self, browser):
        self.count = 0
        self.page = cdp.Page(browser, files(*PEOPLE) | {'/index.html': ('text/html; charset=utf-8', self.PAGE.encode('utf-8'))}, 640, 360)
        self.page.open(timeout=WAIT)

    def __call__(self, jpeg, going=lambda: True):
        """Виды движения, в которых модель уверена: {'water', 'clouds'}. None: смотреть уже не нужно."""
        page = self.page
        self.count += 1
        name = f'/{self.count}.jpg'
        page.files[name] = ('image/jpeg', jpeg)
        page.js(f"glance('{name}')", WAIT)
        page.pump(WAIT, lambda: not going() or page.errors or page.js('!!(window.done || window.failed)', WAIT))
        del page.files[name]
        if not going():
            return None
        trouble = page.errors[0]['text'] if page.errors else page.js('window.failed')
        if trouble:
            raise cdp.CdpError(trouble)
        return {e['type'] for e in page.js('window.done.effects') if not e.get('off')}


def see(browser, background, fire=0):
    """Что нашлось на картинке. effects: разметка, как от чата, у места, в котором модель не уверена, стоит off. spares:
    чего на картинке нет, но можно добавить. still среди них: чистое небо, само оно не движется, это место для птиц. who: люди на ней,
    для scene.fit(). seen и ms: доли, уверенность и время, для журнала. fire: 1, если об огне на картинке
    сказал человек, 2, если он там точно есть, 3, если там точно есть свечи."""
    found = ask(browser, background, f'awLook(i, urls, false, {int(fire)})')
    names = []
    for e in found['effects'] + found['spares']:
        name = e['name'] = tr(e['name'])
        names.append(name)
        if names.count(name) > 1:                      # две лампы: по подписи у ползунка должно быть видно, какая где
            e['name'] = f'{name} {names.count(name)}'
    return found


def people(browser, background, hints=()):
    """Только люди, когда всё остальное уже разметил чат. hints: где он их показал, [x0, y0, x1, y1] в долях. None: никого."""
    return ask(browser, background, f'awWho(i, urls, {json.dumps([list(box) for box in hints])})')


def depth(browser, background):
    """Карта глубины сцены (Depth Anything V2 Small), data URL PNG или ''."""
    return ask(browser, background, 'awDepth(i, urls)') or ''


def ask(browser, background, call):
    own = {'/background.jpg': ('image/jpeg', Path(background).read_bytes()), '/index.html': ('text/html; charset=utf-8', (PAGE % call).encode('utf-8'))}
    page = cdp.Page(browser, files() | own, 640, 360, alone=True)
    try:
        page.open(timeout=WAIT)
        page.pump(WAIT, lambda: page.errors or page.js('!!(window.done || window.failed)', WAIT))
        trouble = page.errors[0]['text'] if page.errors else page.js('window.failed')
        done = page.js('window.done')
        if trouble or not done:
            raise cdp.CdpError(trouble or 'распознавание не ответило')
        return done['found']
    finally:
        page.close()                                   # вместе со страницей уходит и память, которую заняла модель


if __name__ == '__main__':                             # python -m animated_wall.look картинка.jpg: посмотреть, что видит программа
    import sys

    from . import browser as browsers
    sys.stdout.reconfigure(encoding='utf-8')
    with cdp.Browser(browsers.find(browsers.BROWSERS['edge']) or browsers.find(browsers.BROWSERS['chrome'])) as b:
        for path in sys.argv[1:]:
            found = see(b, path)
            print(Path(path).name, json.dumps({k: found[k] for k in ('seen', 'ms')}, ensure_ascii=False))
            print('  ', ', '.join(e['name'] + (' (не уверена)' if e.get('off') else '') for e in found['effects']) or 'двигать нечего',
                  '| добавить:', ', '.join(e['name'] for e in found['spares'] if not e.get('still')) or 'нечего')
