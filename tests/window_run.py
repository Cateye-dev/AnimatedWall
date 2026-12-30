"""Настоящее окно программы в работе. Запускает tests/test_window.py на невидимом рабочем столе:

    python -m tests.window_run <сценарий> <папка с обоями>

В последней строке печатает JSON с тем, что увидел. Звук выключен.
"""
import importlib.util
import io
import json
import logging
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

from PIL import Image, ImageStat

from animated_wall import app, cage, desktop, export, lang, live, lively, pages, single, wengine, workshop
from animated_wall.library import Library
from animated_wall.program import Program
from animated_wall.winapi import user32
from tests import hidden

ROOT = Path(__file__).resolve().parent.parent

# Свои часы у обоев: два одинаковых запуска рисуют одно и то же, и любая разница на снимке это заслуга настройки
STEPS = '<script>window.realTimeout = setTimeout.bind(window);</script><script>' + live.CLOCK + '</script><script>' + live.MUSIC + '''</script><script>
{ const raf = requestAnimationFrame; let asked = 0; window.requestAnimationFrame = f => { asked++; return raf(f); };
  addEventListener('message', async e => { if (e.data[0] !== 'step') { return; }
    for (let i = 0; i < 400 && !asked; i++) { await new Promise(r => realTimeout(r, 20)); }
    __awStep(e.data[1], true); parent.postMessage(['stepped'], '*'); });
  addEventListener('resize', () => parent.postMessage(['wiped'], '*')); }</script>'''


class Hands:
    """Руки проверки: нажимают на странице, смотрят на неё."""

    def __init__(self, window):
        self.window, self.program, self.last = window, window.program, 0
        self.fell, fallen = 0, window.program.fallen

        def fell():                                    # сколько раз падал просмотр: скажем, если сценарий сорвётся
            self.fell += 1
            fallen()
        window.program.fallen = fell

    def _async(self, start):
        """Дождаться того, что WebView2 делает не сразу. start() вернёт его задачу."""
        from System import Action
        ready, box = threading.Event(), []

        def go():
            task = start()

            def done():
                box.append(task)
                ready.set()
            task.GetAwaiter().OnCompleted(Action(done))
        self.window.ui(go)
        if not ready.wait(15):
            raise TimeoutError('окно не ответило')
        return box[0]

    def js(self, code, wait=15):
        """Выполнить тело функции на странице окна, обещания ждём."""
        self.last += 1
        name, end = f'__test{self.last}', time.monotonic() + wait
        self._async(lambda: self.window.core.ExecuteScriptAsync(
            f'(async () => {{ {code} }})().then(v => {name} = {{ v }}, e => {name} = {{ e: String(e.stack || e) }}); var {name}; 0'))
        while time.monotonic() < end:
            out = self._async(lambda: self.window.core.ExecuteScriptAsync(f'{name} ? JSON.stringify({name}) : 0')).Result
            if out != '0':
                out = json.loads(json.loads(out))
                if 'e' in out:
                    raise RuntimeError(out['e'])
                return out.get('v')
            time.sleep(0.02)
        raise TimeoutError(code[:100])

    def wait(self, condition, seconds=15):
        end = time.monotonic() + seconds
        while not self.js(f'return !!({condition})'):
            if time.monotonic() > end:
                raise TimeoutError(condition, self.js('return [document.body.className, $("hint").textContent, preview.ready, preview.frame && preview.frame.src]'), f'просмотр падал: {self.fell}')
            time.sleep(0.04)

    def picture(self):
        """Что сейчас видно в просмотре (PIL.Image), без скруглённых углов."""
        from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
        from System.IO import MemoryStream
        stream = MemoryStream()
        self._async(lambda: self.window.core.CapturePreviewAsync(Format.Png, stream))
        image = Image.open(io.BytesIO(bytes(stream.ToArray()))).convert('RGB')
        x, y, w, h = self.js('const r = $("screen").getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(Math.round)')
        return image.crop((x + 14, y + 14, x + w - 14, y + h - 14))

    def moves(self, still=False):
        """Насколько всё сдвинулось за полсекунды. still: кадр должен быть один, но медленный сервер мог ещё не дорисовать его: ждём."""
        end, pause = time.monotonic() + (40 if still else 0), 1
        while True:
            time.sleep(pause)
            before, pause = self.picture(), 0.5
            time.sleep(0.5)
            moves = live.difference(before, self.picture())
            if moves < 0.0005 or time.monotonic() > end:
                return moves

    def open(self, title):
        self.js(f'const all = (await ask("begin")).recent; show(await ask("open", all.find(x => x.title === {json.dumps(title)}).id))')
        self.wait('preview.ready')

    def click(self, which, kinds=('mouseMoved', 'mousePressed', 'mouseReleased')):
        """Нажать настоящей мышью в середину: так видно, не закрывает ли кнопку что-нибудь прозрачное."""
        x, y = self.js(f'const r = document.querySelector({json.dumps(which)}).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]')
        for kind in kinds:
            what = json.dumps({'type': kind, 'x': x, 'y': y, **({} if kind == 'mouseMoved' else {'button': 'left', 'clickCount': 1})})
            self._async(lambda: self.window.core.CallDevToolsProtocolMethodAsync('Input.dispatchMouseEvent', what))

    def drop(self, path):
        """Файл роняем так же, как это делает мышь."""
        x, y = self.js('const r = $("screen").getBoundingClientRect(); return [r.left + 50, r.top + 50]')
        data = {'items': [], 'files': [str(path)], 'dragOperationsMask': 1}
        for kind in ('dragEnter', 'dragOver', 'drop'):
            what = json.dumps({'type': kind, 'x': x, 'y': y, 'data': data})
            self._async(lambda: self.window.core.CallDevToolsProtocolMethodAsync('Input.dispatchDragEvent', what))


def usual(h):
    """Обычная работа: листы, просмотр, ползунки, версии, пауза, окно."""
    out = {'start': h.js('return [document.body.className, $("next").textContent, document.querySelectorAll("#slots .pick").length]')}
    for title in ('Море точек', 'Проба'):
        h.open(title)
        moves = h.moves(still=hidden.SERVER and title == 'Проба')
        h.js('$("pause").click()')
        time.sleep(0.5)
        a = h.picture()
        time.sleep(0.5)
        still = live.difference(a, h.picture())
        # на паузе ползунок всё равно виден в деле
        h.js('const i = document.querySelectorAll(".knob [type=range]")[1]; i.value = i.max; i.dispatchEvent(new Event("input"))')
        time.sleep(0.8)
        out[title] = {'moves': moves, 'still': still, 'on_pause': live.difference(a, h.picture())}
        h.js('wide(true)')                             # новый размер стирает холст, а обои на паузе
        time.sleep(0.8)
        full = h.picture()
        out[title]['wide_on_pause'] = live.difference(full, Image.new('RGB', full.size))
        h.js('wide(false); $("pause").click()')
    h.open('Море точек')
    saved = h.program.saved
    h.js('''const [speed, height, dot] = document.querySelectorAll('.knob'), put = (i, v) => { i.value = v; i.dispatchEvent(new Event('input')); };
      put(speed.querySelector('[type=text]'), '2,5'); put(height.querySelector('[type=text]'), '1000'); put(dot.querySelector('[type=text]'), '#f0a');
      document.querySelector('.knob [type=checkbox]').click(); await new Promise(r => setTimeout(r, 700));''')
    end = time.monotonic() + 5                         # на занятом компьютере запись доходит чуть позже
    while 'dotColor' not in saved.version().values and time.monotonic() < end:
        time.sleep(0.05)
    out['values'] = dict(saved.version().values)
    out['clean'] = h.js('''const field = document.querySelectorAll('.knob [type=text]')[1], before = field.value;
      field.dispatchEvent(new Event('change')); return [before, field.value]''')
    h.js('document.querySelectorAll("#slots .pick")[0].click()')
    h.wait('preview.wall.versions[0].current && preview.ready')
    out['picked'] = [saved.current, h.program.saved.current, h.js('return document.querySelector(".knob [type=text]").value')]
    h.js('''window.bands = []; const real = preview.send; preview.send = function (name, value) { if (name === 'audio') { bands.push(value); } real.call(this, name, value); };
      $('sound').click(); await new Promise(r => setTimeout(r, 1500)); $('sound').click();''')
    out['sound'] = h.js('return [bands.length, new Set(bands.map(b => b.length)).size, bands[0].length, Math.min(...bands.flat()), Math.max(...bands.flat()), Math.max(...bands.at(-1))]')
    h.js('window.went = []; const real = preview.send; preview.send = function (...m) { if (m[0] === "mouse") { went.push(m.slice(1)); } real.apply(this, m); }')
    h.click('.knob [type=range]', ('mouseMoved',))
    h.wait('went.length')
    out['mouse'] = h.js('''const r = preview.frame.getBoundingClientRect(), knob = document.querySelector('.knob [type=range]').getBoundingClientRect();
      return [went.at(-1)[0] - screen.width, went.at(-1)[1] / screen.width - (knob.top + knob.height / 2 - r.top) / r.width]''')
    h.drop(ROOT / 'tests' / 'samples' / 'leak.html')
    h.wait('$("hint").classList.contains("trouble")')
    out['dangerous'] = h.js('return [$("hint").textContent, $("title").textContent]')
    out['strangers'] = h.js('''const out = []; for (const n of ["view", "_work", "tell", "library", "__init__", "work"]) { try { await ask(n); out.push(n); } catch (e) {} } return out''')
    out['frame'] = around(h)
    return out


def fits(h):
    """Обычные размеры окна: насколько листы заходят под нижнюю полосу и за правый край."""
    out = {}

    def look(name):
        for wide, high in ((1536, 816), (1920, 1032), (1366, 728), (900, 1000)):       # ноутбук, полный экран, маленький, рядом с чатом
            what = json.dumps({'width': wide, 'height': high, 'deviceScaleFactor': 1, 'mobile': False})
            h._async(lambda: h.window.core.CallDevToolsProtocolMethodAsync('Emulation.setDeviceMetricsOverride', what))
            out[f'{name} {wide}×{high}'] = h.js('''await new Promise(r => setTimeout(r, 150)); const foot = document.querySelector('footer').getBoundingClientRect().top;
              const seen = [...document.querySelectorAll('#begin .field, #change, #strip, #tuning, .first #slots button')].filter(e => e.checkVisibility()).map(e => e.getBoundingClientRect());
              return [Math.round(Math.max(...seen.map(r => r.bottom)) - foot), Math.round(Math.max(...seen.map(r => r.right)) - innerWidth)]''')
    look('первый лист')
    h.open('Проба')
    look('настройки')
    h.js('show({ wall: null, tab: "chat", recent: [], trouble: "", drafts: { chat: null, own: null } })')
    look('новичок')
    return out


def around(h):
    """Своя шапка: развернуть, на весь экран, свернуть. Размер каждый раз возвращается точно прежний."""
    frame, hwnd = h.window.frame, h.window.frame.hwnd
    h.js('$("maximize").click()')                      # открывается программа во весь экран
    time.sleep(0.7)
    out = {'start': frame._rect()}
    edges = frame._rect()
    out['edges'] = [user32.SendMessageW(hwnd, 0x84, 0, (y & 0xFFFF) << 16 | (x & 0xFFFF)) for x, y in (
        ((edges[0] + edges[2]) // 2, edges[1] + 2), (edges[0] + 10, edges[1] + 1), (edges[2] - 3, (edges[1] + edges[3]) // 2))]

    def after(code):
        h.js(code)
        time.sleep(0.7)
        return frame._rect()
    after('$("maximize").click()')
    out['big'] = [bool(user32.IsZoomed(hwnd)), h.js('return [document.body.classList.contains("big"), innerWidth === screen.availWidth]')]
    out['back'] = after('$("maximize").click()')
    after('wide(true)')
    out['full'] = h.js('return [innerWidth === screen.width, innerHeight === screen.height, $("screen").clientWidth === screen.width]')
    out['back_from_full'] = after('wide(false)')
    after('$("minimize").click()')
    out['small'] = [bool(user32.IsIconic(hwnd)), h.js('return document.visibilityState')]
    return out


def resting(h):
    """Обои на паузе, а размер меняется: на весь экран, обратно, окно поменьше. Насколько каждый раз светло и стоит ли картинка."""
    out, hwnd = {}, h.window.frame.hwnd

    def light():
        return round(ImageStat.Stat(h.picture().convert('L')).mean[0], 1)
    for title in ('Море точек', 'Проба'):
        h.open(title)
        time.sleep(1)
        h.js('$("pause").click()')
        time.sleep(0.6)
        seen, place = [light()], h.window.frame._rect()
        for change in (lambda: h.js('wide(true)'), lambda: h.js('wide(false)'), lambda: desktop.set_window_bounds(hwnd, (place[0], place[1], 1000, 760))):
            change()
            time.sleep(1.2)
            seen.append(light())
        a = h.picture()
        time.sleep(0.5)
        out[title] = [seen, live.difference(a, h.picture())]
        h.js('$("pause").click()')
    return out


def settings(h):
    """Каждая настройка меняет картинку в самом окне."""
    real, out = cage.shown, {}
    pages.shown = lambda html, own=False, width=0: real(cage.with_head(html, STEPS), own, width)

    def shot(title, s=None):
        h.open(title)
        h.js('''wiped = 0; const step = () => new Promise(r => { const f = e => { if (e.data[0] === 'stepped') { removeEventListener('message', f); r(); } }; addEventListener('message', f); preview.send('step', 1500); });
          $('cover').hidden = true; preview.frame.style.transition = 'none'; preview.frame.classList.add('seen'); await step();
          const s = preview.wall.settings.find(s => s.name === NAME);
          if (s) { const i = document.getElementById('knob-' + NAME); if (s.type === 'checkbox') { i.click(); } else {
            const x = s.type === 'color' ? i : i.closest('.knob').querySelector('[type=range]'); x.value = VALUE; x.dispatchEvent(new Event('input')); } }
          await step(); await new Promise(r => setTimeout(r, 250));'''
             .replace('NAME', json.dumps(s and s.name)).replace('VALUE', json.dumps(s and live.other_value(s))))
        image = h.picture()
        if s:
            time.sleep(0.3)
            h.program.saved.put(s.name, s.value)
        # Новый размер, если пришёл поздно, стирает холст, а часы у этих обоев стоят, и нарисовать его некому: снимаем ещё раз
        return shot(title, s) if h.js('return wiped') else image
    h.js('window.wiped = 0; addEventListener("message", e => { if (e.data[0] === "wiped") { wiped++; } })')
    for title in ('Море точек', 'Проба'):
        base = shot(title)
        out[title] = {'noise': live.difference(base, shot(title), 0)}
        for s in h.program.saved.version().settings:
            out[title][s.text] = live.difference(base, shot(title, s), 0)
    return out


def attack(h):
    """Злой и зависший код прямо в просмотре, мимо проверки."""
    spec = importlib.util.spec_from_file_location('leak', ROOT / 'tools' / 'leak.py')
    leak = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(leak)
    server, home, cover = leak.Server(), h.program.library, Image.new('RGB', (960, 540), '#335577')
    page = (ROOT / 'tests' / 'samples' / 'leak.html').read_text(encoding='utf-8').replace('PORT', str(server.port))
    # уходит со страницы только после загрузки: на занятом компьютере успел бы раньше, и просмотр его бы не дождался
    reach = '''<script>addEventListener('load', function () { setTimeout(function () { var out = {}; function t(n, f) { try { f(); out[n] = 'вышло'; } catch (e) { out[n] = e.name; } }
      t('message', function () { chrome.webview.postMessage({ id: 777, name: 'close', args: [] }); });
      t('title', function () { return parent.document.title; }); t('away', function () { top.location = 'https://animated-wall.example/words.js'; });
      parent.postMessage({ reach: out }, '*'); location.href = 'https://animated-wall.example/index.html'; }, 200); });</script>'''
    home.new('Утечка', 'LEAK').add(page, [], cover)
    home.new('Дотянуться', 'REAC').add(page.replace('</body>', reach + '</body>'), [], cover)
    home.new('Зависшие', 'HANG').add('<!doctype html><html><head></head><body><script>setTimeout(function () { for (;;) {} }, 300);</script></body></html>', [], cover)
    asked, real = [], h.program.receive
    h.program.receive = lambda text, files=(): (asked.append(text), real(text, files))
    h.js('window.told = null; addEventListener("message", e => { if (e.data && e.data.reach) { told = e.data.reach; } })')
    h.open('Утечка')
    time.sleep(5)
    h.open('Дотянуться')
    h.wait('told')
    time.sleep(1)
    out = {'reached': h.js('return told'), 'asked': [a for a in asked if '777' in a], 'window': h.js('return location.pathname')}
    h.open('Зависшие')
    time.sleep(1.5)
    t = time.monotonic()
    h.js('$("chat").click(); $("chat").click(); $("again").click()')
    h.wait('document.body.classList.contains("start")')
    h.open('Море точек')
    return out | {'after_hang': time.monotonic() - t, 'seen': sorted(set(server.seen))}


def twice(h):
    """Программу запустили второй раз с файлом. Второго окна нет, прежнее выходит из свёрнутого и открывает файл."""
    out, frame = {}, h.window.frame
    h.js('$("minimize").click()')
    time.sleep(0.8)
    t = time.monotonic()
    second = subprocess.run([sys.executable, '-m', 'animated_wall', '--home', str(h.program.library.home), str(ROOT / 'tests' / 'samples' / 'dots.html')],
                            capture_output=True, text=True, timeout=25)
    out['second'], out['took'], out['small'] = second.returncode, time.monotonic() - t, bool(user32.IsIconic(frame.hwnd))
    h.wait('document.body.classList.contains("work")', 5)
    h.wait('preview.ready', 30)
    return out | {'title': h.js('return $("title").textContent'), 'versions': len(h.program.saved.versions)}


def fallen(h):
    """Процесс с обоями упал, потом ещё раз, потом упал весь WebView2."""
    from System.Diagnostics import Process

    def drawing():
        return set(h.window.ui(lambda: [p.ProcessId for p in h.window.core.Environment.GetProcessInfos() if str(p.Kind) == 'Renderer']))
    def fall():
        h.js('now.old = true')                         # лист сменится: пропадёт
        for pid in drawing() - before:
            Process.GetProcessById(pid).Kill()

    def look():
        return h.js('return [preview.ready, $("hint").textContent, $("cover").hidden]')
    before, out = drawing(), {}
    h.open('Море точек')
    fall()
    h.wait('!now.old && preview.ready', 20)
    out['once'] = look()
    fall()
    h.wait('!preview.ready', 20)
    time.sleep(2)                                      # третий раз не открывает
    out['twice'] = look()
    h.open('Проба')
    out['next'] = h.js('return [preview.ready, $("hint").textContent]')
    Process.GetProcessById(int(h.window.ui(lambda: h.window.core.BrowserProcessId))).Kill()
    end = time.monotonic() + 20
    while not h.window.restart and time.monotonic() < end:
        time.sleep(0.05)
    return out | {'restart': h.window.restart}


def closing(h):
    """Окно закрыли посреди проверки."""
    h.drop(ROOT / 'tests' / 'samples' / 'dots.html')
    h.wait('document.body.classList.contains("work")', 5)
    job, end = h.program.job, time.monotonic() + 10
    while not (job.cut and job.cut.__self__.browser) and time.monotonic() < end:
        time.sleep(0.05)
    time.sleep(1)
    folder = job.cut.__self__.browser.dir              # job.cut это stop() нынешней проверки
    return {'checking': folder.exists(), 'folder': str(folder)}


class Programs:
    """Lively и Wallpaper Engine понарошку: папки во временном месте, команды только записываем."""

    def __init__(self, home):
        self.told, self.running, self.stands = [], {'lively': False, 'engine': True}, {'lively': True, 'engine': True}
        self.on, self.players, self.works = {'lively': [], 'engine': ''}, [1], True
        self.app = lively.Lively(True, 'Lively.exe', home / 'lively', home / 'lively', 'C:\\Lively')
        self.engine = wengine.Engine(home / 'engine', Path('wallpaper64.exe'))
        lively.find = lambda: self.app if self.stands['lively'] else None
        wengine.find = lambda: self.engine if self.stands['engine'] else None
        lively.running_path = lambda: 'Lively.exe' if self.running['lively'] else None
        wengine.running = lambda: self.running['engine']
        lively.activate_store, wengine.send = self.lively_hears, self.engine_hears
        wengine.turn_on = lambda engine, folder: self.engine_hears(engine, f'openWallpaper -file "{folder / "project.json"}"')
        lively.player_windows, lively.current, wengine.current = lambda: self.players, lambda app: self.on['lively'], lambda engine: self.on['engine']

    def lively_hears(self, line):
        self.told.append('lively ' + line)
        if not line:
            self.running['lively'] = True
        elif line.startswith('setwp') and self.works:
            self.on['lively'], self.players = [line.rsplit('\\', 1)[1].strip('"')], [self.players[0] + 1]

    def engine_hears(self, engine, line):
        self.told.append('engine ' + line)
        if line.startswith('openWallpaper') and self.works:
            self.running['engine'], self.on['engine'] = True, line


def share(h):
    """Лист 6: что стоит на компьютере, экспорт в обе программы, вопрос, где включать, и повторный экспорт."""
    p, out = Programs(h.program.library.home), {}
    h.program.window.program = h.program
    looked = []
    desktop.show_desktop = lambda: looked.append(True)

    def sheet():
        return h.js('return { hint: $("hint").textContent, next: $("next").checkVisibility() && !$("next").disabled && $("next").textContent, '
                    'rows: [...document.querySelectorAll("#places > *")].map(r => r.innerText.replace(/\\s+/g, " ").trim()), '
                    'checked: [...document.querySelectorAll("#places input")].map(i => i.checked), workshop: !$("workshop").disabled, '
                    'choice: $("choice").checkVisibility() && [...$("choice").children].map(b => b.textContent), title: $("title").textContent }')

    def ready():
        h.wait('on("export") && !on("work") && share.found', 10)
        time.sleep(0.1)
        return sheet()

    def press(code='$("next").click()'):
        h.js('now.old = true; ' + code)                # после работы страница получит новый now
        h.wait('!now.old && !on("work")', 30)
        return ready()
    h.open('Море точек')
    h.program.saved.put('speed', 2.5)
    h.js('$("next").click()')
    out['first'] = ready()
    h.js('$("place-lively").click()')
    h.wait('share.to.length === 2 && share.found.to.length === 2')
    out['both'], out['ticks'] = ready(), [h.program.library.choices['to']]
    out['done'] = press()
    out['told'] = list(p.told)
    out['files'] = sorted(str(f.relative_to(h.program.library.home)).replace('\\', '/') for name in ('lively', 'engine') for f in (h.program.library.home / name).rglob('*') if f.is_file())
    out['speed'] = [json.loads((lively.folder(p.app, h.program.saved.id) / 'LivelyProperties.json').read_text(encoding='utf-8'))['speed']['value'],
                    json.loads((wengine.folder(p.engine, h.program.saved.id) / 'project.json').read_text(encoding='utf-8'))['general']['properties']['speed']['value']]
    h.js('$("next").click()')
    out['looked'] = bool(looked) or time.sleep(0.5) or bool(looked)
    # запущены обе: где включать, решает человек
    p.running['lively'] = True
    p.told.clear()
    h.js('$("back").click()')
    h.wait('preview.ready')
    out['back'] = h.js('return [on("export"), $("next").textContent, $("hint").textContent, preview.ready]')
    h.js('$("next").click()')
    ready()
    h.js('$("next").click()')
    h.wait('!$("choice").hidden')
    out['asks'] = sheet()
    h.js('$("back").click()')
    out['asks_back'] = ready()
    h.js('$("next").click()')
    h.wait('!$("choice").hidden')
    out['again'] = press('$("choice").children[1].click()')
    out['told_again'] = list(p.told)
    out['remembered'] = h.program.library.choices['show_in']
    # передумал: включать в другой
    h.js('document.querySelector("#places .link").click()')
    h.wait('share.found.on === "engine"')
    out['moved'] = ready()
    # только в одну
    h.js('$("place-engine").click()')
    h.wait('share.found.on === "lively"')
    out['one'] = sheet()
    out['ticks'].append(h.program.library.choices['to'])
    h.js('$("place-lively").click()')
    h.wait('$("next").disabled')
    out['none'] = sheet()
    # обои не включились
    h.js('$("place-lively").click()')
    h.wait('share.found.on === "lively"')
    p.works, export.WAIT = False, 1
    out['fails'] = press()
    # программу удалили, потом поставили снова: лист замечает сам
    p.stands.update(lively=False, engine=False)
    h.wait('share.found && !share.found.places.length', 6)
    out['nothing'] = sheet()
    p.stands['lively'] = True
    h.wait('share.found && share.found.places.length', 6)
    out['found'] = sheet()
    out['ticks'].append(Library(h.program.library.home).choices['to'])
    return out


def post(h):
    """Лист 7: поля заполнены, человек их правит, проект уходит в Wallpaper Engine, а над её окнами висит, что нажать."""
    home = h.program.library.home
    p, opened, gate, results, windows, tips = Programs(home), [], threading.Event(), [True, False], [], []

    def show(engine, folder):
        opened.append(folder.name)
        gate.wait(10)
        gate.clear()
        return results.pop(0)

    class Tip(workshop.Tip):
        def __init__(self, *args, **more):
            super().__init__(*args, **more)
            tips.append(self)
    wengine.show, workshop.Tip = show, Tip
    wengine.window = lambda: (windows[-1], len(windows) > 1) if windows else (0, False)

    def stand():                                       # окно Wallpaper Engine понарошку
        windows.append(user32.CreateWindowExW(0, 'Static', 'x', 0x10CF0000, 60, 60, 1200, 800, None, None, None, None))
        end = time.monotonic() + 5
        while not (len(tips) == len(windows) and tips[-1].hwnd and user32.GetWindow(windows[-1], 3) == tips[-1].hwnd) and time.monotonic() < end:
            time.sleep(0.05)
        (_, top, _, bottom), (_, y, _, _) = desktop.window_rect(windows[-1]), desktop.window_rect(tips[-1].hwnd)
        return [tips[-1].count, tips[-1].text, bool(user32.IsWindowVisible(tips[-1].hwnd)), user32.GetWindow(windows[-1], 3) == tips[-1].hwnd,
                'сверху' if y - top < 40 else 'снизу' if bottom - y < 200 else y]

    def sheet():
        return h.js('return { title: $("s-title").value, story: $("s-story").value, genre: $("s-genre").selectedOptions[0].textContent, age: $("s-rating").selectedOptions[0].textContent, '
                    'steps: [...$("s-steps").children].map(li => li.innerText), next: [$("next").textContent, $("next").disabled], hint: $("hint").textContent, '
                    'cover: $("s-cover").naturalWidth, name: $("title").textContent, back: $("back").checkVisibility(), safe: $("s-where").textContent }')

    def press():                                       # что видно, пока окно открывается, и чем кончилось
        h.js('$("next").click()')
        h.wait('$("hint").textContent === words.sOpening')
        before = sheet()
        gate.set()
        h.wait('$("hint").textContent !== words.sOpening')
        after = sheet()
        return [before['hint'], before['next'][1]], [after['hint'], after['next'][1]]
    put = 'const put = (id, value, name) => { $(id).value = value; $(id).dispatchEvent(new Event(name)); }; '
    h.open('Море точек')
    h.js('$("next").click()')
    h.wait('on("export") && share.found')
    h.js('$("workshop").click()')
    h.wait('on("post") && $("s-cover").complete && $("s-cover").naturalWidth')
    out = {'filled': sheet()}
    h.js(put + 'put("s-title", "", "input")')
    out['empty'] = sheet()
    h.js(put + 'put("s-rating", "Mature", "change")')
    out['adult'] = sheet()['safe']
    h.js(put + 'put("s-title", "Тихие точки", "input"); put("s-genre", "Relaxing", "change"); put("s-rating", "Everyone", "change"); put("s-story", "Просто точки.", "input")')
    out['opening'], out['shown'] = press()
    out['changed'] = sheet()
    project = json.loads((wengine.folder(p.engine, h.program.saved.id) / 'project.json').read_text(encoding='utf-8'))
    out['project'] = {k: project[k] for k in ('title', 'description', 'tags', 'contentrating')}
    out['files'] = sorted(f.name for f in wengine.folder(p.engine, h.program.saved.id).iterdir())
    out['tips'] = [stand(), stand()]                   # сначала её библиотека, потом редактор
    out['calm'] = [hwnd in wengine.Calm.watched for hwnd in windows]
    h.js('$("back").click()')
    h.wait('on("export") && share.found && preview.ready')
    out['back'] = [h.js('return $("title").textContent'), h.js('return $("next").textContent')]
    time.sleep(0.6)
    out['tips_after'] = [bool(user32.IsWindow(t.hwnd)) for t in tips]
    h.js('$("workshop").click()')
    h.wait('on("post")')
    _, out['failed'] = press()                         # окно так и не открылось
    out['opened'] = opened
    h.js('$("back").click()')
    h.wait('on("export") && share.found && preview.ready')
    p.stands.update(engine=False)
    h.wait('$("workshop").disabled', 5)
    return out


def speaks(h):
    """Язык меняют на разных листах: слова новые, обои и настройки прежние."""
    look = lambda: h.js('return { lang: document.documentElement.lang, next: $("next").textContent, head: $("tuning").querySelector("h2").textContent, chat: $("chat").textContent, '
                        'speed: document.querySelector(".knob [type=text]")?.value, hint: $("hint").textContent, title: $("title").textContent, export: on("export"), places: $("places").innerText }')

    def speak(language):
        code = {'English': 'en', 'Deutsch': 'de', '日本語': 'ja'}.get(language, 'ru')
        h.js(f'$("tongue").firstElementChild.click(); [...$("tongue").querySelectorAll("[role=menuitemradio]")].find(b => b.textContent === "{language}").click()')
        h.wait(f'menu.language === "{code}"')
    out = {'start': look()}
    speak('English')
    h.wait('on("start")')
    out['start_en'] = look()
    speak('Deutsch')
    h.wait('on("start")')
    out['start_de'] = look()
    speak('日本語')                                     # слова этого языка приходят из translations/, а не из words.js
    h.wait('on("start")')
    out['start_ja'] = look()
    h.open('Море точек')
    h.program.saved.put('speed', 2.5)
    speak('Русский')
    h.wait('preview.ready && document.querySelector(".knob [type=text]").value === "2,5"')
    out['tune'] = look()
    speak('English')
    h.wait('preview.ready && document.querySelector(".knob [type=text]").value === "2.5"')
    out['tune_en'] = look()
    speak('Deutsch')
    h.wait('preview.ready && document.querySelector(".knob [type=text]").value === "2,5"')
    out['tune_de'] = look()
    speak('日本語')
    h.wait('preview.ready && document.querySelector(".knob [type=text]").value === "2.5"')
    out['tune_ja'] = look()
    speak('Deutsch')
    h.wait('preview.ready && document.querySelector(".knob [type=text]").value === "2,5"')
    Programs(h.program.library.home)
    h.js('$("next").click()')
    h.wait('on("export") && share.found')
    out['export_de'] = look()
    speak('Русский')
    h.wait('on("export") && $("next").textContent.startsWith("Экспортировать в ")')      # share.found какое-то время ещё прежний
    out['export'] = look()
    # Поиск в списке языков: фокус при открытии, фильтр по английскому и немецкому названию, пустое состояние, очистка и Enter
    out['search'] = h.js('''
        $("tongue").firstElementChild.click();
        const focused = document.activeElement === $("lang-filter");
        const set = q => { $("lang-filter").value = q; $("lang-filter").dispatchEvent(new Event("input")); };
        set("eng");
        const eng = [...$("lang-list").querySelectorAll("[role=menuitemradio]")].map(b => b.textContent);
        const wipeOn = !$("lang-wipe").hidden;
        set("ger");
        const ger = [...$("lang-list").querySelectorAll("[role=menuitemradio]")].map(b => b.textContent);
        set("zzzzz");
        const empty = [$("lang-list").children.length, !$("lang-empty").hidden];
        $("lang-wipe").click();
        const reset = [$("lang-filter").value, $("lang-list").children.length, $("lang-wipe").hidden];
        set("rus");
        $("lang-filter").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
        return { focused, eng, ger, wipeOn, empty, reset, closed: $("tongues").hidden, code: $("tongue").querySelector(".lang-code").textContent };
    ''')
    out['told'] = [lang.now, h.program.library.choices['language']]
    return out


def busy(h):
    """Пока мы открыты, запускается окно с той же папкой WebView2, но другими ключами: так бывает, когда прошлый запуск ещё
    закрывается. Оно должно дождаться нас, а не остаться невидимым навсегда."""
    second = subprocess.Popen([sys.executable, '-W', 'ignore', '-m', 'tests.window_run', 'alive', str(h.program.library.home)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
    next((line for line in second.stderr if 'попытка' in line), None)                   # один раз у него уже не вышло, теперь уходим
    return {'second': second}


def thinking(h):
    """Программа долго думает над просьбой. Сколько секунд при этом ждут «Свернуть» и крестик."""
    def think(*_):
        time.sleep(4)
        return h.program.sheet()
    think.for_page = True
    h.program.tweak = think
    hwnd, out = h.window.frame.hwnd, {}

    def pressed(button, ready):
        h.js(f'setTimeout(() => $("{button}").click(), 300)')                         # сам крестик ответить нам уже не успеет
        start = time.monotonic() + 0.3
        while not ready() and time.monotonic() - start < 10:
            time.sleep(0.02)
        out[button] = time.monotonic() - start
    h.js('void ask("tweak", "романтика")')
    pressed('minimize', lambda: user32.IsIconic(hwnd))
    pressed('close', lambda: not desktop.window_alive(hwnd))
    return out


def refused(h):
    """Просьбы страницы срываются. Окно должно сказать об этом, а кнопки остаться живыми."""
    p, out = Programs(h.program.library.home), {}
    h.program.window.program = h.program

    def broken(name):
        """Эта просьба теперь срывается. Вернёт, как её починить."""
        def fails(*_):
            raise OSError('сорвалось нарочно')
        fails.for_page = True
        setattr(h.program, name, fails)
        return lambda: delattr(h.program, name)

    def soon(condition, seconds=4):
        end = time.monotonic() + seconds
        while not (done := h.js(f'return !!({condition})')) and time.monotonic() < end:
            time.sleep(0.05)
        return done

    def says(name, press, pause=0.4):
        """Что написано внизу и живы ли кнопки, когда эта просьба сорвалась."""
        mend = broken(name)
        h.js(press)
        time.sleep(pause)
        out[name] = h.js('return [$("hint").textContent, $("hint").classList.contains("trouble"), $("next").disabled]')
        mend()
    h.open('Проба')
    says('tweak', 'menu.turn(true); $("wish").value = "романтика"; $("send").click()', 0.8)            # через 0,3 секунды появилось бы «Думаю»
    h.js('erase("wall", now.wall.id)')
    out['gone'] = soon('!$("undo").hidden')
    says('undo', '$("undo").click()')
    h.js('$("undo").click()')
    out['back'] = soon('now.wall && now.wall.title === "Проба" || now.recent.some(x => x.title === "Проба")')
    h.open('Проба')
    # экспорт: новая обложка не сохранилась, а обои всё равно ставятся
    mend = broken('snap')
    h.js('$("next").click()')
    soon('on("export") && share.found')
    h.js('$("next").click()')
    out['exported'] = soon('share.result', 25)
    mend()
    # список программ один раз не прочитался: лист продолжает смотреть
    mend = broken('places')
    time.sleep(2.5)
    mend()
    p.stands['lively'] = False
    out['looks'] = soon('share.found.places.length === 1', 6)
    says('export', 'share.result = null; share.draw(); $("next").click()', 1.5)
    h.js('$("workshop").click()')
    soon('on("post")')
    says('to_engine', '$("next").click()')
    # новое название не записалось: останется на очереди, а уйти с листа всё равно можно
    says('fill', '$("s-title").value = "Озеро"; $("s-title").dispatchEvent(new Event("input"))', 0.8)
    out['later'] = h.js('return post.late.has("title")')
    mend = broken('fill')
    h.js('$("back").click()')
    out['away'] = soon('on("export") && share.found')
    mend()
    # «Взять готовую»: искать не вышло, потом не вышло взять картинку
    h.js('$("back").click(); $("again").click()')
    soon('on("start")')
    h.program.gallery.find = lambda *_: None           # в интернет отсюда не ходим
    says('drop', 'send("drop", ["", "own"], [new File(["x"], "x.png")])')
    says('find', 'find.open()')
    out['empty'] = h.js('return [$("finds").className, $("finds").textContent, find.busy]')
    h.js('find.search(); find.take({ turn: find.turn, cards: [{ key: "k", title: "Озеро", author: "", licence: "", size: "" }], more: false, done: true }); find.choose("k")')
    says('take', '$("next").click()')
    out['free'] = h.js('return [find.taken, on("find")]')
    h.program.visible = lambda *_: 1 / 0               # это спрашивает сам лист: человеку говорить нечего
    h.program.visible.for_page = True
    h.js('hint("тихо"); find.near.add("k"); find.watch()')
    time.sleep(0.8)
    out['quiet'] = h.js('return $("hint").textContent')
    # знакомство: чат выбрать не вышло
    mend = broken('choose')
    h.js('meet.open("b"); meet.pick("gemini")')
    time.sleep(0.4)
    out['meet'] = h.js('return [$("wait").className, $("wait").textContent]')
    mend()
    # сорвалась самая первая просьба: окно всё равно появится
    shown = threading.Event()

    def seen():
        shown.set()
    seen.for_page = True
    h.program.shown = seen
    broken('begin')
    h.js('setTimeout(() => location.reload(), 50)')
    out['shown'] = shown.wait(10)
    return out


def kept(h):
    """Окно открывается таким, каким его закрыли. Сценарий идёт три раза подряд с одной папкой."""
    frame, hwnd = h.window.frame, h.window.frame.hwnd
    out = {'big': bool(user32.IsZoomed(hwnd)), 'rect': frame._rect(), 'saved': h.program.library.choices['window']}
    h.wait(f'document.body.classList.contains("big") === {str(out["big"]).lower()}', 5)              # значок на кнопке «развернуть» знает
    h.js('$("maximize").click()')                      # первый раз: в обычный вид; второй: во весь экран; третий: опять в обычный
    time.sleep(0.7)
    if out['big']:
        out['rect'] = frame._rect()
    if not out['saved']:
        desktop.place(hwnd, (70, 50, 1010, 760))       # и ставим по-своему
        time.sleep(0.3)
        out['moved'] = frame._rect()
    return out


def ready(h):
    """«Взять готовую» и просьбы словами. Собрания картинок отвечают записанным, остальное всё настоящее: модели, края, само окно."""
    from animated_wall import gallery
    from tests.test_gallery import Net
    lake, net = (ROOT / 'tests' / 'samples' / 'lake' / 'background.jpg').read_bytes(), Net()

    def fetch(url, *args, **more):
        data = net(url, *args, **more)
        return lake if data[:2] == b'\xff\xd8' else data

    def moves():
        now = h.program.saved.version()
        return {s.text: now.value(s) for s in now.settings if s.name.startswith('fx')}

    def ask(what):                                     # просьба на листе с готовыми обоями
        h.js(f'$("wish").value = {json.dumps(what)}; now.old = true')
        h.click('#send')
        h.wait('(!now.old || !$("choice").hidden) && preview.ready', 60)
        return h.js('return [$("hint").textContent, $("choice").hidden ? 0 : $("choice").children.length]')
    gallery.fetch = fetch
    h.click('#ready')
    h.wait('on("find") && find.cards.size && !find.busy && [...find.cards.values()].every(c => c.image.naturalWidth)')
    out = {'cards': h.js('return [...find.cards.values()].map(c => [c.title, c.by])')}
    h.wait('document.querySelector("#finds .alive")', 60)                               # модель посмотрела на карточки
    out['will'] = h.js('return [...find.cards.values()][0].kinds')
    out['before'] = h.js('return $("next").disabled')
    h.click('#finds .shot')
    out['chosen'] = h.js('return [$("next").disabled, $("hint").textContent]')
    h.click('#next')
    h.wait('on("tune") && !on("work") && preview.ready', 90)
    out['made'], out['title'] = moves(), h.js('return [$("title").textContent, $("origin").textContent]')
    out['words'], out['after_words'] = ask('пусть летят птицы, а море не двигается'), moves()
    out['mood'], out['after_mood'] = ask('сделай романтично'), moves()
    out['moves'] = h.moves(still=hidden.SERVER)
    return out


def alive(h):
    return {'tries': h.window.tries, 'title': h.js('return document.title')}


def main(scenarios):
    scenario, home = sys.argv[1:]
    if scenario != 'alive':
        app.ARGS += ' --mute-audio'
    if hidden.SERVER:                                  # видеокарты там нет, а рисовать WebGL процессором браузер без разрешения не станет
        app.ARGS += ' --enable-unsafe-swiftshader'
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    logging.basicConfig(level=logging.WARNING if scenario == 'alive' else logging.CRITICAL if scenarios is globals() else logging.ERROR)
    out, done = {}, threading.Event()

    def work(window):
        try:
            out.update(scenarios[scenario](Hands(window)))
        except Exception:
            out['error'] = traceback.format_exc()
        finally:
            window.close()
            done.set()
    held = single.claim(home)                          # как настоящая программа: второй запуск должен нас найти
    library = Library(home)
    lang.use(library.choices['language'])
    window = app.Window(Program(library))
    window.run(work)
    window.program.finish()
    done.wait(20)                                      # окно могло закрыться раньше, чем сценарий договорил
    if 'second' in out and held and scenario == 'busy':
        out['second'] = json.loads(out['second'].communicate(timeout=30)[0].strip().splitlines()[-1])
    print(json.dumps(out, ensure_ascii=False))
    app.leave(0)


if __name__ == '__main__':
    main(globals())
