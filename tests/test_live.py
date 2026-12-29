"""Проверка обоев в невидимом браузере и переходник для Wallpaper Engine. Нужен Edge или Chrome, иначе пропускаем."""
import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from animated_wall import browser, cage, cdp, check, live, wall, wengine
from animated_wall.walls import Wall

from . import escape

HERE = Path(__file__).parent
EXE = next((browser.find(b) for b in browser.BROWSERS.values() if browser.find(b)), None)
PAGE = '''<!-- animated-wall 7K2M -->
<!doctype html><html><head><meta charset="utf-8">
<script type="application/json" id="aw-settings">{"title": "Проба", "properties": {
 "speed": {"type": "slider", "text": "Скорость", "value": 1, "min": 0.1, "max": 3, "step": 0.1},
 "dotColor": {"type": "color", "text": "Цвет", "value": "#FF8800"},
 "music": {"type": "checkbox", "text": "Музыка", "value": true}}}</script>
<style>html, body { margin: 0; height: 100%; } canvas { display: block; width: 100vw; height: 100vh; }</style></head>
<body><canvas id="c"></canvas><script>
var got = [], bands = null, paused = null, frames = 0, c = document.getElementById('c'), g = c.getContext('2d'), s = {speed: 1, dotColor: '#FF8800', music: true};
function livelyPropertyListener(n, v) { got.push([n, v]); s[n] = v; }
function livelyAudioListener(b) { bands = b; }
function livelyWallpaperPlaybackChanged(t) { paused = JSON.parse(t).IsPaused; if (!paused) { requestAnimationFrame(draw); requestAnimationFrame(draw); } }
function draw(t) { if (paused) return; frames++; requestAnimationFrame(draw); c.width = innerWidth; c.height = innerHeight;
  g.fillStyle = s.dotColor; g.fillRect((t * s.speed / 5) % (c.width + 200) - 200, 100, 200, c.height - 200); BODY }
requestAnimationFrame(draw);
</script></body></html>'''


def steady(case, rate, want, delta):
    """Сколько кадров в секунду. Компьютер бывает занят другим, тогда мерим ещё раз, а ошибка в обоях осталась бы и на третий."""
    for _ in range(3):
        got = rate()
        if abs(got - want) <= delta:
            return
    case.fail(f'кадров в секунду {got:.1f}, а должно быть {want}')


def run(html):
    a = wall.find_answer(html, '7K2M')
    r, s = check.check_text(a)
    live.check_live(EXE, a.html, s, r)
    return r


@unittest.skipUnless(EXE, 'нет ни Edge, ни Chrome')
class Profile(unittest.TestCase):
    def test_forgotten_profile_is_removed(self):
        old, fresh = (Path(tempfile.mkdtemp(prefix=cdp.PROFILE)) for _ in range(2))
        os.utime(old, (time.time() - 7200,) * 2)
        with cdp.Browser(EXE) as b:
            own = b.dir
            self.assertTrue(own.exists())
        self.assertEqual((old.exists(), fresh.exists()), (False, True))
        fresh.rmdir()

    def test_does_not_outlive_us(self):
        """Программу оборвали: невидимый браузер не остаётся жить сам по себе. Пока он жив, его папку не стереть."""
        code = 'import sys, time\nfrom animated_wall import cdp\nb = cdp.Browser(sys.argv[1])\nprint(b.dir, flush=True)\ntime.sleep(60)'
        ours = subprocess.Popen([sys.executable, '-c', code, EXE], cwd=HERE.parent, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        folder, end = Path(ours.stdout.readline().strip()), time.monotonic() + 8
        self.assertTrue(folder.name.startswith(cdp.PROFILE), folder)
        ours.kill()
        ours.communicate()
        while folder.exists() and time.monotonic() < end:
            shutil.rmtree(folder, ignore_errors=True)
            time.sleep(0.1)
        self.assertFalse(folder.exists())

    def test_very_first_start(self):
        """Программу открыли в первый раз, например прямо из установщика. Windows помечает её (__COMPAT_LAYER), и Edge от этой пометки
        закрывается и открывает себя заново. С нашим ключом так не бывает, а без него новый браузер всё равно остаётся на поводке."""
        key = '--edge-skip-compat-layer-relaunch'
        for args in (cdp.ARGS, tuple(x for x in cdp.ARGS if x != key)):
            with self.subTest(key=key in args), mock.patch.dict(os.environ, __COMPAT_LAYER='DetectorsAppHealth'), mock.patch.object(cdp, 'ARGS', args):
                with cdp.Browser(EXE) as b:
                    page = cdp.Page(b, {'/index.html': ('text/html', b'<title>7K2M</title>')}, 320, 180)
                    self.assertTrue(page.open())
                    self.assertEqual(page.js('document.title'), '7K2M')
                    again = b.leash.proc.poll() is not None
                self.assertEqual((b.leash.alive(), b.dir.exists()), (False, False))
                self.assertFalse(again and key in args, 'ключ больше не помогает')
                if not again and key not in args:
                    self.skipTest('этот браузер себя заново не открывает')

    def test_busy_one_reads_later(self):
        """Браузер занят и дочитывает большую модель не сразу, как на слабом компьютере. Следующая команда его ждёт."""
        def busy():
            sock = server.accept()[0]
            with sock:
                sock.recv(4096)
                sock.sendall(b'HTTP/1.1 101 \r\n\r\n')
                time.sleep(0.6)
                while sock.recv(1 << 20):
                    pass
        server = socket.create_server(('127.0.0.1', 0))
        self.addCleanup(server.close)
        threading.Thread(target=busy, daemon=True).start()
        ws = cdp.WebSocket(server.getsockname()[1], '/')
        self.addCleanup(ws.close)
        for _ in range(60):                            # столько в дороге не поместится
            self.assertIsNone(ws.recv(0.001))
            ws.send('x' * 200_000)

    def test_quiet_one_gives_way(self):
        """Пока человек листает готовые картинки, модель смотрит на них, только когда процессор никому не нужен."""
        usual = ctypes.windll.kernel32.GetPriorityClass(ctypes.c_void_p(-1))           # как у самих проверок: на GitHub они идут ниже обычного
        for quiet, priority in ((False, usual), (True, 0x4000)):
            with cdp.Browser(EXE, quiet=quiet) as b:
                self.assertEqual(ctypes.windll.kernel32.GetPriorityClass(int(b.leash.proc._handle)), priority)


@unittest.skipUnless(EXE, 'нет ни Edge, ни Chrome')
class Adapter(unittest.TestCase):
    """Wallpaper Engine изображаем сами: зовём то, что зовёт она."""

    @classmethod
    def setUpClass(cls):
        html = PAGE.replace('BODY', '')
        cls.browser = cdp.Browser(EXE)
        cls.addClassCleanup(cls.browser.close)
        w = Wall('7K2M', 'Проба', html, wall.read_settings(html).items, own=True)       # без клетки: заглядываем внутрь
        cls.page = p = cdp.Page(cls.browser, {'/index.html': ('text/html; charset=utf-8', wengine.page(w).encode())}, 960, 540)
        p.before_load('window.wallpaperRegisterAudioListener = f => { window.__sound = f; };')
        assert p.open()
        cls.properties = wengine.project(w)['general']['properties']

    def test_1_all_settings_come_at_start(self):
        p = self.page
        p.js(f'wallpaperPropertyListener.applyUserProperties({json.dumps(self.properties)}); undefined')
        self.assertEqual(p.js('got'), [['speed', 1], ['dotColor', '#FF8800'], ['music', True]])

    def test_2_one_changed_setting(self):
        p = self.page
        p.js('got.length = 0; wallpaperPropertyListener.applyUserProperties({dotcolor: {value: "0 0.5 1"}, ui_x: {value: 1}}); undefined')
        self.assertEqual(p.js('got'), [['dotColor', '#0080FF']])

    def test_3_frames_follow_the_engine(self):
        p = self.page

        def rate():
            a, t = p.js('frames'), p.js('performance.now()')
            p.pump(1.5)
            return 1000 * (p.js('frames') - a) / (p.js('performance.now()') - t)
        for fps in (30, 15, 60):
            p.js(f'wallpaperPropertyListener.applyGeneralProperties({{fps: {fps}}}); undefined')
            p.pump(0.2)
            steady(self, rate, fps, fps * 0.15)

    def test_4_sound(self):
        p = self.page
        p.js('var raw = new Array(128).fill(0); raw[0] = 0.5; raw[64] = 0.3; raw[10] = 0.1; __sound(raw)')
        bands = p.js('bands')
        self.assertEqual(len(bands), 128)
        self.assertTrue(all(0 <= b <= 1 for b in bands))
        self.assertEqual(bands[0], 1)
        self.assertTrue(0.3 < bands[20] < 0.5)

    def test_5_pause_does_not_double_frames(self):
        p = self.page
        p.js('wallpaperPropertyListener.applyGeneralProperties({fps: 30}); wallpaperPropertyListener.setPaused(true); undefined')
        p.pump(0.3)
        a = p.js('frames')
        p.pump(0.4)
        self.assertEqual(p.js('frames'), a)
        p.js('wallpaperPropertyListener.setPaused(false); undefined')
        p.pump(0.2)
        a, t = p.js('frames'), p.js('performance.now()')
        p.pump(1)
        self.assertLess(1000 * (p.js('frames') - a) / (p.js('performance.now()') - t), 36)

    def test_6_no_errors(self):
        self.assertEqual((self.page.errors, self.page.console, self.page.blocked), ([], [], []))


@unittest.skipUnless(EXE, 'нет ни Edge, ни Chrome')
class Cage(unittest.TestCase):
    """Чужая страница заперта, но настройки, звук, пауза и частота кадров до неё доходят. Сама она отвечает сообщением."""
    ASK = '''window.addEventListener('mousemove', function (e) { got.push(['mouse', e.clientX, e.clientY]); });
    window.addEventListener('message', function (e) { if (e.data[0] === 'property' && e.data[1] === 'ask') {
      var can = {}; ['open', 'RTCPeerConnection', 'WebTransport'].forEach(function (n) { can[n] = typeof window[n]; });
      try { can.storage = !!localStorage; } catch (x) { can.storage = false; }
      try { can.parent = !!parent.document; } catch (x) { can.parent = false; }
      parent.postMessage({ got: got, bands: bands && bands.length, paused: paused, frames: frames, can: can }, '*'); } });'''

    def ask(self, page):
        page.js("window.__told = null; if (window.wall) { livelyPropertyListener('ask', 1); } else { postMessage(['property', 'ask', 1], '*'); } undefined")
        self.assertTrue(page.pump(5, lambda: page.js('window.__told')))
        return page.js('window.__told')

    def test_code_starts_when_the_size_is_known(self):
        """Рамка сначала не знает своего размера. Код, который увидел экран 0 на 0, ломается навсегда."""
        html = PAGE.replace('BODY', '').replace('<script>', '<script>parent.postMessage([innerWidth, innerHeight, "</script-->\u2028"], "*");', 1)
        # спрятанная рамка размера не знает: так то же самое получается каждый раз, а не через раз
        page = (cage.caged(html).replace('iframe { display: block;', 'iframe { display: none;')
                .replace('<body>', "<body><script>window.born = []; addEventListener('message', e => { if (Array.isArray(e.data)) born.push(e.data); });"
                                   "setTimeout(() => { document.getElementById('wall').style.display = 'block'; }, 500);</script>"))
        with cdp.Browser(EXE) as b:
            p = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', page.encode())}, 960, 540)
            self.assertTrue(p.open())
            self.assertTrue(p.pump(5, lambda: p.js('born.length')))
            self.assertEqual(p.js('born'), [[960, 540, '</script-->\u2028']])

    def listening(self):
        """Обои, которые записывают всё, что до них дошло, и отвечают на вопрос."""
        html = PAGE.replace('BODY', '').replace('requestAnimationFrame(draw);\n</script>', 'requestAnimationFrame(draw);' + self.ASK + '\n</script>')
        return Wall('7K2M', 'Проба', html, wall.read_settings(html).items)

    def shown(self, browser, html):
        p = cdp.Page(browser, {'/index.html': ('text/html; charset=utf-8', html.encode())}, 960, 540)
        p.before_load('window.wallpaperRegisterAudioListener = f => { window.__sound = f; };'
                      "window.addEventListener('message', e => { if (e.data && e.data.can) window.__told = e.data; });")
        self.assertTrue(p.open())
        return p

    def rate(self, page):
        a, t = self.ask(page)['frames'], page.js('performance.now()')
        page.pump(1.5)
        return 1000 * (self.ask(page)['frames'] - a) / (page.js('performance.now()') - t)

    def paused(self, page, more=-1):
        """Обои на паузе и больше не рисуют. more: до этого они нарисовали больше кадров, чем столько. Когда компьютер занят, пауза и
        новый размер доходят до них не сразу."""
        end = time.monotonic() + 8
        while True:
            told = self.ask(page)
            page.pump(0.4)
            after = self.ask(page)
            if told['paused'] and after['frames'] == told['frames'] > more:
                return told['frames']
            self.assertLess(time.monotonic(), end, (told, after, more))

    def test_lively(self):
        with cdp.Browser(EXE) as b:
            p = self.shown(b, cage.caged(self.listening().html))
            p.js("livelyPropertyListener('speed', 1); livelyPropertyListener('dotColor', '#FF8800'); undefined")
            self.ask(p)                # настройки дождались рамку, а звук идёт без остановки, старый ей не нужен
            p.js('livelyAudioListener(new Array(128).fill(0.4)); document.getElementById("wall").contentWindow.postMessage(["mouse", 30, 40], "*"); undefined')
            told = self.ask(p)
            self.assertEqual([x for x in told['got'] if x[0] != 'ask'], [['speed', 1], ['dotColor', '#FF8800'], ['mouse', 30, 40]])
            self.assertEqual((told['bands'], told['paused']), (128, None))
            self.assertEqual(told['can'], {'open': 'undefined', 'RTCPeerConnection': 'undefined', 'WebTransport': 'undefined',
                                           'storage': False, 'parent': False})
            p.js('livelyWallpaperPlaybackChanged(\'{"IsPaused": true}\'); undefined')
            self.paused(p)
            self.assertEqual((p.errors, p.blocked), ([], []))

    def test_wallpaper_engine(self):
        w = self.listening()
        with cdp.Browser(EXE) as b:
            p = self.shown(b, wengine.page(w))
            p.js(f"wallpaperPropertyListener.applyUserProperties({json.dumps(wengine.project(w)['general']['properties'])}); undefined")
            p.js('wallpaperPropertyListener.applyGeneralProperties({fps: 20}); __sound(new Array(128).fill(0.4)); undefined')
            told = self.ask(p)
            self.assertEqual([x for x in told['got'] if x[0] != 'ask'], [['speed', 1], ['dotColor', '#FF8800'], ['music', True]])
            self.assertEqual((told['bands'], told['paused']), (128, None))
            self.assertEqual([told['can'][n] for n in ('open', 'RTCPeerConnection', 'WebTransport')], ['undefined'] * 3)
            steady(self, lambda: self.rate(p), 20, 4)
            p.js('wallpaperPropertyListener.setPaused(true); undefined')
            before = self.paused(p)
            p.resize(800, 450)
            self.paused(p, more=before)                # новый размер стёр холст: проснулись, нарисовали и замерли
            self.assertEqual((p.errors, p.blocked), ([], []))

    def test_background_stays(self):
        """Картинка человека видна и в запертых обоях. В Wallpaper Engine она лежит внутри страницы: файлы с диска чужому коду закрыты."""
        html = '<!doctype html><html><head><style>body { margin: 0; background: url("./background.jpg") }</style></head><body></body></html>'
        with tempfile.TemporaryDirectory() as home:
            picture = Path(home, 'background.jpg')
            Image.new('RGB', (960, 540), '#4080C0').save(picture)
            pages = {'Lively': cage.caged(html), 'Wallpaper Engine': wengine.page(Wall('7K2M', 'Проба', html, [], background=picture))}
            self.assertNotIn('background.jpg', pages['Wallpaper Engine'])
            self.assertNotIn('file:', pages['Lively'] + pages['Wallpaper Engine'])
            for name, page in pages.items():
                with self.subTest(name):
                    for got, want in zip(escape.color(EXE, page, picture.read_bytes()), (64, 128, 192)):
                        self.assertAlmostEqual(got, want, delta=4)

    def test_no_way_out_of_lively(self):
        """Ни один известный способ не выводит код от чата в сеть."""
        out = escape.attack(EXE, cage.caged)
        # Увести рамку на другую страницу нельзя, но браузер успевает один раз подключиться туда, ничего не передав
        knocks = {name for name, seen in out.items() if name in escape.LEAVING and seen == {'подключение'}}
        self.assertEqual({name: seen for name, seen in out.items() if name not in knocks}, {})

    def test_no_way_out_of_wallpaper_engine(self):
        """В ней рамка не помогла бы: из любой рамки там видно всю страницу. Поэтому замок другой."""
        out = escape.attack(EXE, lambda html: wengine.page(Wall('7K2M', 'Проба', html, [])), escape.LIKE_ENGINE, as_file=True)
        self.assertEqual(out, {})

    def test_new_size_on_pause(self):
        """Новый размер стирает холст. На паузе обои просыпаются на миг, рисуют и замирают снова."""
        with cdp.Browser(EXE) as b:
            p = self.shown(b, cage.caged(self.listening().html))
            p.js('livelyWallpaperPlaybackChanged(\'{"IsPaused": true}\'); undefined')
            before = self.paused(p)
            p.resize(800, 450)
            self.paused(p, more=before)


@unittest.skipUnless(EXE, 'нет ни Edge, ни Chrome')
class WeakComputer(unittest.TestCase):
    """Код от чата бывает тяжёлым. Рисовать он должен реже, а не съедать процессор."""

    def rate(self, ms):
        """Сколько кадров в секунду выйдет, если код рисует кадр столько миллисекунд."""
        busy = f'for (var t0 = performance.now(); performance.now() - t0 < {ms};) {{}}' if ms else ''
        page = wall.protected(cage.inside(PAGE.replace('BODY', busy), 60))
        with cdp.Browser(EXE) as b:
            p = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', page.encode())}, 960, 540)
            self.assertTrue(p.open())
            p.pump(5.5)
            a, t = p.js('frames'), p.js('performance.now()')
            p.pump(2)
            return 1000 * (p.js('frames') - a) / (p.js('performance.now()') - t)

    def test_light_code_is_smooth(self):
        steady(self, lambda: self.rate(0), 60, 10)

    def test_heavy_code_draws_less_often(self):
        steady(self, lambda: self.rate(9), 30, 4)
        steady(self, lambda: self.rate(38), 15, 3)


@unittest.skipUnless(EXE, 'нет ни Edge, ни Chrome')
class LiveCheck(unittest.TestCase):
    def test_storage_is_not_available_in_the_cage(self):
        self.assertIn('localStorage', run(PAGE.replace('BODY', 'localStorage.setItem("a", 1);')).block[0])

    def test_good(self):
        r = run(PAGE.replace('BODY', ''))
        self.assertEqual(r.block, [])
        self.assertTrue(r.facts['moves'] and r.facts['pause'] and r.facts['fits'])
        self.assertEqual(r.facts['dead'], ['music'])          # эту настройку проба не использует, и её должны поймать

    def test_blank(self):
        self.assertIn('пустой', run(PAGE.replace('BODY', 'g.clearRect(0, 0, c.width, c.height);')).block[0])

    def test_error(self):
        """Номер строки чат ищет в своём файле, а не в том, куда мы дописали замок."""
        html = PAGE.replace('BODY', 'nope();')
        line = next(n for n, text in enumerate(html.split('\n'), 1) if 'nope' in text)
        self.assertIn(f'nope is not defined, строка {line}', run(html).block[0])

    def test_hundreds_of_settings(self):
        """Каждую настройку проверяем отдельным запуском. Сотни ползунков заняли бы минуты, поэтому смотрим первые."""
        items = [wall.Setting(f's{i}', 'slider', f's{i}', 1, 0, 2, 1) for i in range(300)]
        going, asked = live.LiveCheck(EXE, '', wall.Settings(items=items), check.Report()), []
        with mock.patch.object(live.cdp, 'Page'), mock.patch.object(going, 'shot', side_effect=lambda page, s, base: asked.append(s) or Image.new('RGB', (16, 9))):
            going.each_setting(None)
        self.assertEqual([s.name for s in asked if s], [f's{i}' for i in range(24)])
        self.assertTrue(any('300' in note for note in going.r.warn), going.r.warn)

    def test_hidden_network(self):
        r = run(PAGE.replace('BODY', "if (!s.i) { s.i = new Image(); s.i.src = ['ht', 'tps:', '//example.com/a.png'].join(''); }"))
        self.assertTrue(any('интернет' in b for b in r.block), r.block)


if __name__ == '__main__':
    unittest.main()
