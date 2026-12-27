"""Клетка для кода от ИИ: сеть ему запрещена, окна открыть и увести рабочий стол на другую страницу он не может, до нашей
страницы и файлов не дотягивается. Обои при этом написаны как обычно, под функции Lively.

В Lively и в просмотре чужая страница лежит в закрытой рамке внутри нашей, настройки, звук и паузу передаём ей сообщениями.
Wallpaper Engine запускает браузер без защиты страниц друг от друга, и рамка там не держит: из неё видно всё снаружи. Поэтому
для неё рамки нет, а замок стоит прямо на странице с обоями.

Одного запрета в заголовке (CSP) мало: он не останавливает переход на другую страницу, новое окно, WebRTC и preconnect. Их держит
замок, lock.js. Все известные способы выйти: tests/escape.py, а в самих программах tools/leak.py.
"""
import base64
import hashlib
import html as escaping
import json
import re
from pathlib import Path

from .wall import BACKGROUND, CSP, with_head

FRAMES = Path(__file__).with_name('frames.js')
LOCK = Path(__file__).with_name('lock.js')

# Чего в чужой странице не бывает. Рамки приносят с собой нетронутые функции браузера, link подключается к сайту заранее, а ссылка и
# форма открывают новое окно
BANNED = 'iframe|frame|object|embed|portal|fencedframe|link|a|area|form'
TAG = re.compile(rf'<(?:/?(?:[^\t\n\f\r />:<]*:)?(?:{BANNED})(?=[\t\n\f\r />]|$)|!(?=entity))', re.I)
SCRIPT, SCRIPT_END = re.compile(r'<script(?=[\s/>])(?:[^>"\']|"[^"]*"|\'[^\']*\'){0,500}+>', re.I), re.compile(r'</script(?=[\s/>])', re.I)
CHARSET = '<meta charset="utf-8">\n'
# Картинки с диска нужны только нашим обоям. Чужому коду адрес file:// открыл бы дорогу к другим компьютерам
NO_FILES, NO_PICTURES = CSP.replace(' file:', ''), CSP.replace(" 'self' file:", '')
# Любая вставка разметки на ходу идёт через замок, а имена сайтов из ссылок браузер заранее не узнаёт
TYPES_LINES = ('<meta http-equiv="Content-Security-Policy" content="require-trusted-types-for \'script\'; trusted-types default wall">\n'
               '<meta http-equiv="x-dns-prefetch-control" content="off">')

# наш скрипт рядом с чужим кодом: принимает сообщения
INSIDE = '''(function () {
  'use strict';
  var home = window.parent, later = window.setTimeout.bind(window), asleep = false, awake = false, timer = 0;
  function playback(text) { if (typeof livelyWallpaperPlaybackChanged === 'function') { livelyWallpaperPlaybackChanged(text); } }
  window.addEventListener('message', function (e) {
    if (e.source !== home || !Array.isArray(e.data)) { return; }
    var what = e.data[0], a = e.data[1], b = e.data[2];
    if (what === 'property' && typeof livelyPropertyListener === 'function') { livelyPropertyListener(a, b); }
    if (what === 'audio' && typeof livelyAudioListener === 'function') { livelyAudioListener(a); }
    if (what === 'playback') { asleep = !!JSON.parse(a).IsPaused; awake = false; clearTimeout(timer); playback(a); }
    if (what === 'show' && window.awShow) { window.awShow(a); }
    if (what === 'mouse') { var under = document.elementFromPoint(a, b) || document.documentElement; ['pointermove', 'mousemove'].forEach(function (name) { under.dispatchEvent(new MouseEvent(name, { clientX: a, clientY: b, bubbles: true })); }); }
    if (what === 'shot' && window.awShot) { window.awShot(function (url) { home.postMessage(['shot', url], '*'); }); }
  });
  window.addEventListener('load', function () { home.postMessage('ready', '*'); });
  // Новый размер стирает холст, а на паузе рисовать некому: обои просыпаются на миг и замирают снова
  window.addEventListener('resize', function () {
    if (!asleep) { return; }
    if (!awake) { awake = true; playback('{"IsPaused": false}'); }
    clearTimeout(timer);
    timer = later(function () { awake = false; if (asleep) { playback('{"IsPaused": true}'); } }, 300);
  });
})();'''

# наша страница снаружи: её функции вызывает Lively
OUTSIDE = '''(function () {
  'use strict';
  var box = null, waiting = [];
  function send(message) { if (box) { box.postMessage(message, '*'); } else if (message[0] !== 'audio') { waiting.push(message); } }
  window.addEventListener('message', function (e) {
    if (e.data !== 'ready' || e.source !== document.getElementById('wall').contentWindow) { return; }
    box = e.source;
    waiting.splice(0).forEach(send);
  });
  window.livelyPropertyListener = function (name, value) { send(['property', name, value]); };
  window.livelyAudioListener = function (bands) { send(['audio', Array.prototype.slice.call(bands)]); };
  window.livelyWallpaperPlaybackChanged = function (text) { send(['playback', text]); };
})();'''

PAGE = '''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="{csp}">
<!-- Animated Wall. Код обоев написал ИИ, он заперт в рамке ниже: без интернета, окон и доступа к файлам. -->
<style>html, body {{ margin: 0; height: 100%; overflow: hidden; background: #000; }} iframe {{ display: block; width: 100vw; height: 100vh; border: 0; }}</style>
<script>
{outside}
</script>
</head>
<body>
<iframe id="wall" sandbox="allow-scripts" srcdoc="{inside}"></iframe>
</body>
</html>
'''


# Рамка живёт в отдельном процессе и первые мгновения не знает своего размера. Код от чата увидел бы экран 0 на 0,
# посчитал отрицательный радиус и остановился навсегда: так ломались обои примерно в каждом втором запуске. Поэтому сначала
# ждём размер и только потом пишем в рамку саму страницу
PATIENT = '''<!doctype html>
<html>
<head>
<meta charset="utf-8">
TYPES
<script>
(function () {
  var put = LOCK
  var page = PAGE, want = WANT, since = Date.now(), timer = setInterval(go, 20);
  function go() {
    if (innerWidth < 1 || innerHeight < 1 || want && Math.abs(innerWidth - want) > 2 && Date.now() - since < 2000) { return; }
    clearInterval(timer);
    put(page);
  }
})();
</script>
</head>
</html>
'''


def patient(page, width=0):
    """Страница, которая начнётся, только когда рамка узнает свой размер. width: какую ширину ждать, без неё любую."""
    text = json.dumps(page, ensure_ascii=False).replace('</', '<\\/').replace('<!--', '<\\u0021--')
    return (PATIENT.replace('TYPES', TYPES_LINES).replace('LOCK', lock()).replace('WANT', str(int(width)))
            .replace('PAGE', text.replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')))


# такой заголовок ставит проверка: страница живёт в ней по тем же правилам, что и в рамке
SANDBOX = 'sandbox allow-scripts'


def frames(fps, saving=False):
    """Скрипт, который держит частоту кадров. saving: код от чата тяжёлый, пусть на слабом компьютере рисует реже."""
    code = FRAMES.read_text(encoding='utf-8').replace('/*FPS*/30', str(fps))
    return '<script>\n' + (code.replace('/*SAVING*/false', 'true') if saving else code) + '</script>\n'


def tame(html):
    """Тот же текст, но запрещённые теги браузеру незнакомы: сразу за именем стоит знак \\v. В скриптах это обычный пробел, поэтому
    код вида «i<a» не портится. То же самое lock.js делает с разметкой, которую код вставляет на ходу."""
    html = re.sub(r'<link(?=[ \t]+[\w-]+\s*=)', '<meta', html, flags=re.I)               # значок страницы: незнакомый тег закончил бы <head> раньше времени
    return TAG.sub(lambda m: m[0] + '\v', html)


def lock():
    """Сам замок. Работать должен раньше чужого кода."""
    return LOCK.read_text(encoding='utf-8').replace('/*BANNED*/', BANNED).replace("/*TAG*/''", json.dumps(TAG.pattern))


def scripts(html):
    """Тексты всех скриптов страницы, какими их увидит браузер."""
    out, m = [], SCRIPT.search(html)
    while m and (end := SCRIPT_END.search(html, m.end())):
        out.append(re.sub('\r\n?', '\n', html[m.end():end.start()]))
        m = SCRIPT.search(html, end.end())
    return out


def data(text):
    """Это данные, а не скрипт."""
    try:
        return isinstance(json.loads(text, strict=False), dict)
    except ValueError:
        return False
    except RecursionError:
        return True


def known_scripts(html):
    """Строка с отпечатками всех скриптов страницы: новых на ходу не появится. Без неё код мог бы вставить скрипт с правилами
    предзагрузки (speculationrules), а по ним браузер сам открывает чужие адреса, мимо запрета на сеть. Такие правила пишут на JSON,
    поэтому JSON без отпечатка."""
    marks = [base64.b64encode(hashlib.sha256(text.encode('utf-8')).digest()).decode() for text in scripts(html) if not data(text)]
    return ('<meta http-equiv="Content-Security-Policy" content="script-src-elem ' + ' '.join(f"'sha256-{mark}'" for mark in dict.fromkeys(marks))
            + '; script-src-attr \'unsafe-inline\'">\n')


def inside(html, fps=None, adapter=''):
    """Чужая страница вместе с нашими скриптами рядом с ней. fps: сколько кадров в секунду разрешить, без него сколько захочет.
    adapter: скрипт переходника для Wallpaper Engine."""
    page = with_head(tame(html), (f'<script>\n{adapter}</script>\n' if adapter else '') + f'<script>\n{INSIDE}\n</script>\n' + (frames(fps, saving=True) if fps else ''))
    return with_head(page, CHARSET + known_scripts(page))


def locked(html, csp, fps=None, adapter=''):
    """Страница без рамки, замок стоит прямо на ней."""
    return with_head(inside(html, fps, adapter), f'{CHARSET}<meta http-equiv="Content-Security-Policy" content="{csp}">\n{TYPES_LINES}\n<script>\n{lock()}</script>\n')


def shown(html, own=False, width=0):
    """Страница для просмотра в окне программы: слушает те же сообщения, что и внутри рамки. own: живая картинка на нашем
    движке, частоту кадров он держит сам. width: какую ширину экрана увидят обои, когда рамка будет готова."""
    if own:
        return with_head(html, f'{CHARSET}<script>\n{INSIDE}\n</script>\n')
    return patient(inside(html, 60), width)


def caged(html):
    """Файл обоев для Lively, в котором чужая страница заперта в рамке."""
    return PAGE.format(csp=NO_FILES, outside=OUTSIDE, inside=escaping.escape(patient(inside(html, 60)), quote=True))


def for_engine(html, adapter, background=None):
    """Файл обоев для Wallpaper Engine, замок стоит прямо на чужой странице. background: файл с фоном. Он переезжает внутрь страницы,
    потому что картинки с диска ей запрещены."""
    if background:
        picture = 'data:image/jpeg;base64,' + base64.b64encode(Path(background).read_bytes()).decode()
        html = re.sub(r'(?:\./)?' + re.escape(BACKGROUND), picture, html)
    return locked(html, NO_PICTURES, 30, adapter)
