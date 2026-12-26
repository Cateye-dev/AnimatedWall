"""Клетка для кода от ИИ. Чужая страница лежит в закрытой рамке внутри нашей: сеть ей запрещена, окна открыть и увести
рабочий стол на другую страницу она не может, до нашей страницы и файлов не дотягивается. Настройки, звук и паузу
передаём ей сообщениями, поэтому обои написаны как обычно, под функции Lively.

Одного запрета в заголовке (CSP) мало: он не останавливает переход на другую страницу, новое окно и WebRTC. Проверено
в самих программах, tools/leak.py.
"""
import html as escaping
import json
from pathlib import Path

from .wall import CSP, with_head

FRAMES = Path(__file__).with_name('frames.js')

# первый скрипт внутри рамки, раньше чужого кода
INSIDE = '''(function () {
  'use strict';
  ['RTCPeerConnection', 'webkitRTCPeerConnection', 'WebTransport', 'open'].forEach(function (name) {
    try { delete window[name]; Object.defineProperty(window, name, { value: undefined, configurable: false, writable: false }); } catch (e) {}
  });
  var home = window.parent, later = window.setTimeout.bind(window), asleep = false, awake = false, timer = 0;
  function playback(text) { if (typeof livelyWallpaperPlaybackChanged === 'function') { livelyWallpaperPlaybackChanged(text); } }
  window.addEventListener('message', function (e) {
    if (e.source !== home || !Array.isArray(e.data)) { return; }
    var what = e.data[0], a = e.data[1], b = e.data[2];
    if (what === 'property' && typeof livelyPropertyListener === 'function') { livelyPropertyListener(a, b); }
    if (what === 'audio' && typeof livelyAudioListener === 'function') { livelyAudioListener(a); }
    if (what === 'playback') { asleep = !!JSON.parse(a).IsPaused; awake = false; clearTimeout(timer); playback(a); }
    if (what === 'fps' && window.awFrameRate) { window.awFrameRate(a); }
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

# наша страница снаружи: её функции вызывают Lively и переходник Wallpaper Engine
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
  window.awFrameRate = function (fps) { send(['fps', fps]); };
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
{adapter}</head>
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
<script>
(function () {
  var page = PAGE, want = WANT, since = Date.now(), timer = setInterval(go, 20);
  function go() {
    if (innerWidth < 1 || innerHeight < 1 || want && Math.abs(innerWidth - want) > 2 && Date.now() - since < 2000) { return; }
    clearInterval(timer);
    document.open();
    document.write(page);
    document.close();
  }
})();
</script>
</head>
</html>
'''


def patient(page, width=0):
    """Страница, которая начнётся, только когда рамка узнает свой размер. width: какую ширину ждать, без неё любую."""
    text = json.dumps(page, ensure_ascii=False).replace('</', '<\\/').replace('<!--', '<\\u0021--')
    return PATIENT.replace('WANT', str(int(width))).replace('PAGE', text.replace('\u2028', '\\u2028').replace('\u2029', '\\u2029'))


# такой заголовок ставит проверка: страница живёт в ней по тем же правилам, что и в рамке
SANDBOX = 'sandbox allow-scripts'


def frames(fps, saving=False):
    """Скрипт, который держит частоту кадров. saving: код от чата тяжёлый, пусть на слабом компьютере рисует реже."""
    code = FRAMES.read_text(encoding='utf-8').replace('/*FPS*/30', str(fps))
    return '<script>\n' + (code.replace('/*SAVING*/false', 'true') if saving else code) + '</script>\n'


def inside(html, fps=None):
    """Страница такой, какой она лежит внутри рамки. fps: сколько кадров в секунду разрешить, без него сколько захочет."""
    head = '<meta charset="utf-8">\n<script>\n' + INSIDE + '\n</script>\n'
    if fps:
        head += frames(fps, saving=True)
    return with_head(html, head)


def shown(html, own=False, width=0):
    """Страница для просмотра в окне программы: слушает те же сообщения, что и внутри рамки. own: живая картинка на нашем
    движке, частоту кадров он держит сам. width: какую ширину экрана увидят обои, когда рамка будет готова."""
    if own:
        return with_head(html, '<meta charset="utf-8">\n<script>\n' + INSIDE + '\n</script>\n')
    return patient(inside(html, 60), width)


def caged(html, adapter=''):
    """Файл обоев, в котором чужая страница заперта. adapter: скрипт переходника для Wallpaper Engine."""
    return PAGE.format(csp=CSP, outside=OUTSIDE, adapter=f'<script>\n{adapter}</script>\n' if adapter else '',
                       inside=escaping.escape(patient(inside(html, 30 if adapter else 60)), quote=True))
