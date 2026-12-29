"""Проверка обоев запуском в невидимом браузере без сети: ошибки, пустой экран, движение, нагрузка, пауза, размер окна
и каждая настройка.

Настройки проверяем с подменёнными часами и случайными числами: два запуска подряд рисуют одно и то же до точки, и
любая разница на снимке значит, что настройка правда что-то меняет.
"""
import json

from . import cdp
from .cage import NO_FILES, SANDBOX, locked
from .check import FILES, NET
from .lang import tr
from .wall import protected

SIZE = (1920, 1080)
OTHER_SIZES = ((1280, 800), (2560, 1080))       # обычный ноутбук и широкий экран
BLANK_SPREAD = 2.0                              # разброс яркости: меньше это пустой экран
CPU_LIMIT = 10.0                                # процентов одного ядра
MOST = 24                                       # столько настроек проверяем: на каждую уходит отдельный запуск, а просим мы от 3 до 8
STILL = 'ничего не движется'                    # так об этом говорим чату, по этим же словам узнаёт making.py

COUNT_FRAMES = '''(() => { const raf = window.requestAnimationFrame.bind(window); window.__awFrames = 0;
  window.requestAnimationFrame = f => raf(t => { window.__awFrames++; f(t); }); })();'''

# Свои часы: страница живёт ровно столько, сколько мы ей прокрутили
CLOCK = '''(() => {
  let now = 0, last = 0, seed = 20261225;
  const start = 1798200000000, frames = new Map(), timers = new Map(), RealDate = Date;
  const wait = ms => Math.max(0, Number(ms) || 0);
  performance.now = () => now;
  window.Date = class extends RealDate {
    constructor(...a) { if (a.length) super(...a); else super(start + now); }
    static now() { return start + now; }
  };
  Math.random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  window.requestAnimationFrame = f => { frames.set(++last, f); return last; };
  window.cancelAnimationFrame = id => { frames.delete(id); };
  window.setTimeout = (f, ms, ...a) => { timers.set(++last, { f, a, at: now + wait(ms) }); return last; };
  window.setInterval = (f, ms, ...a) => { const every = Math.max(4, wait(ms));
    timers.set(++last, { f, a, at: now + every, every }); return last; };
  window.clearTimeout = window.clearInterval = id => { timers.delete(id); };
  const run = (f, ...a) => { if (typeof f === 'function') f(...a); };
  window.__awClockReset = () => { now = 0; last = 0; seed = 20261225; frames.clear(); timers.clear(); };
  window.__awStep = (ms, music) => {
    const end = now + ms;
    while (now < end - 1e-6) {
      now = Math.min(end, now + 1000 / 30);
      for (const [id, t] of [...timers]) {
        if (!timers.has(id) || t.at > now) continue;
        if (t.every) t.at += t.every; else timers.delete(id);
        run(t.f, ...t.a);
      }
      if (music && typeof livelyAudioListener === 'function') livelyAudioListener(__awMusic(now / 1000));
      const list = [...frames.values()]; frames.clear();
      for (const f of list) run(f, now);
    }
    for (const a of document.getAnimations()) { try { a.pause(); a.currentTime = now; } catch (e) {} }
    return now;
  };
})();'''

# Пробная музыка: басы сильнее, раз в полсекунды удар
MUSIC = '''window.__awMusic = t => { const beat = Math.exp(-6 * (t * 2 % 1)), out = new Array(128);
  for (let i = 0; i < 128; i++) { const fall = Math.exp(-i / 40);
    out[i] = Math.max(0, Math.min(1, fall * (0.35 + 0.6 * beat) * (0.75 + 0.25 * Math.sin(i * 0.9 + t * 5)))); }
  return out; };'''


def spread(img):
    """Разброс яркости картинки: у пустого экрана почти ноль."""
    from PIL import ImageStat
    return ImageStat.Stat(img.convert('L')).stddev[0]


def difference(a, b, threshold=6):
    """Какая доля точек заметно отличается, от 0 до 1."""
    from PIL import ImageChops
    d = ImageChops.difference(a, b)
    r, g, bl = d.split()
    most = ImageChops.lighter(ImageChops.lighter(r, g), bl).histogram()
    return sum(most[threshold + 1:]) / (a.width * a.height)


def other_value(s):
    """Другое значение настройки, как можно дальше от начального."""
    if s.type == 'checkbox':
        return not s.value
    if s.type == 'color':
        rgb = [int(s.value[i:i + 2], 16) for i in (1, 3, 5)]
        far = max(('#FF0040', '#00FF80', '#2040FF'),
                  key=lambda c: sum(abs(int(c[i:i + 2], 16) - v) for i, v in zip((1, 3, 5), rgb)))
        return far
    return s.max if s.max - s.value >= s.value - s.min else s.min


def setting_call(name, value):
    return f'livelyPropertyListener({json.dumps(name)}, {json.dumps(value, ensure_ascii=False)}); undefined'


class LiveCheck:
    def __init__(self, exe, html, settings, report, background=None, own=False):
        self.settings, self.r, self.own = settings, report, own
        page = protected(html) if own else locked(html, NO_FILES)                       # с тем же замком, что и в готовых обоях
        self.ours = page.count('\n') - html.count('\n')                                 # столько строк дописали сверху: чат ищет ошибку в своём файле
        self.files = {'/index.html': ('text/html; charset=utf-8', page.encode('utf-8'), *([] if own else [SANDBOX]))}
        if background:
            with open(background, 'rb') as f:
                self.files['/background.jpg'] = ('image/jpeg', f.read())
        self.exe, self.browser, self.stopped = exe, None, False
        self.cover = None              # PIL.Image: обои в полном размере, из него делаем обложки

    def run(self):
        """Дополнить отчёт. После неисправимой ошибки дальше не проверяем."""
        try:
            with cdp.Browser(self.exe) as browser:
                self.browser = browser
                if self.stopped:
                    return self.r
                self.real_time(browser)
                if self.r.ok:
                    self.each_setting(browser)
        except cdp.NoBrowser:                          # до обоев дело не дошло: job.py попробует ещё раз
            raise
        except (cdp.CdpError, OSError) as e:           # OSError: браузер закрылся посреди разговора
            self.r.block.append(tr('обои зависли или закрылись при проверке: {}', e))
        return self.r

    def stop(self):
        """Человек передумал. Вызывают из другого потока: проверка сразу прервётся, её отчёт никому не нужен."""
        self.stopped = True
        if self.browser:
            self.browser.kill()

    # --- обычный запуск ---

    def real_time(self, browser):
        page = cdp.Page(browser, self.files, *SIZE)
        page.before_load(COUNT_FRAMES)
        page.before_load(MUSIC)
        if not page.open():
            self.r.block.append(tr('обои не загрузились за 40 секунд'))
            return
        has = {n: page.js(f'typeof {n} === "function"') for n in
               ('livelyPropertyListener', 'livelyAudioListener', 'livelyWallpaperPlaybackChanged')}
        if self.settings.items and not has['livelyPropertyListener']:
            self.r.block.append(tr('нет функции livelyPropertyListener, настройки не работают'))
        elif not self.apply_defaults(page):
            return
        page.pump(3)
        first = page.picture()
        self.take_errors(page)
        if self.r.block:
            return
        self.cover = first
        flat = spread(first)
        self.r.facts.update(spread=round(flat, 1), alive=flat >= BLANK_SPREAD)
        if flat < BLANK_SPREAD:
            self.r.block.append(tr('экран пустой: через 3 секунды на нём ничего нет'))
            return
        before, frames = page.metrics(), page.js('__awFrames')
        page.pump(3)
        after = page.metrics()
        seconds = after['Timestamp'] - before['Timestamp']
        cpu = 100 * (after['TaskDuration'] - before['TaskDuration']) / seconds
        self.r.facts.update(cpu=round(cpu, 1), fps=round((page.js('__awFrames') - frames) / seconds))
        if cpu > CPU_LIMIT:
            self.r.warn.append(f'тяжёлые: {cpu:.0f}% одного ядра')
        motion = difference(first, page.picture())
        self.r.facts.update(moves=motion > 0.0002, motion=round(100 * motion, 2))        # процент точек
        if not self.r.facts['moves']:
            self.r.warn.append(tr(STILL))
        elif motion < 0.002:
            self.r.warn.append('движение почти не видно')
        if has['livelyAudioListener']:
            music_opt = next((s for s in self.settings.items if s.type == 'checkbox' and s.name == 'music' and not s.value), None)
            if music_opt:
                page.js(setting_call('music', True))
            quiet = page.picture(0.5)
            for i in range(30):
                page.js(f'livelyAudioListener(__awMusic({i / 30})); undefined')
                page.pump(1 / 30)
            self.r.facts['music'] = difference(quiet, page.picture(0.5)) > 0.0002
            if music_opt:
                page.js(setting_call('music', False))
                page.js('livelyAudioListener(new Array(128).fill(0)); undefined')
        if has['livelyWallpaperPlaybackChanged']:
            page.js('livelyWallpaperPlaybackChanged(\'{"IsPaused":true}\'); undefined')
            page.pump(0.4)
            still = page.picture(0.5)
            page.pump(0.7)
            self.r.facts['pause'] = difference(still, page.picture(0.5)) < 0.0002
            page.js('livelyWallpaperPlaybackChanged(\'{"IsPaused":false}\'); undefined')
            page.pump(0.3)
        else:
            self.r.facts['pause'] = False
        if not self.r.facts['pause']:
            self.r.warn.append('не замирают на паузе')
        self.r.facts['fits'] = all(self.fits(page, *size) for size in OTHER_SIZES)
        if not self.r.facts['fits']:
            self.r.warn.append('не подстраиваются под размер окна')
        self.take_errors(page)
        page.close()

    def apply_defaults(self, page, **changed):
        """Сообщить обоям все настройки, как Lively при запуске."""
        for s in self.settings.items:
            try:
                page.js(setting_call(s.name, changed.get(s.name, s.value)))
            except cdp.CdpError as e:
                self.r.block.append(tr('ошибка при настройке {}: {}', s.name, e))
                return False
        return True

    def take_errors(self, page):
        for e in page.errors[:3]:
            text = tr('ошибка при запуске: {}, строка {}', e['text'], max(1, e['line'] - self.ours))
            if text not in self.r.block:
                self.r.block.append(text)
        for url in page.blocked[:3]:
            own = url.startswith(cdp.HOST)
            self.r.block.append(f'{tr(FILES if own else NET)}: {url.removeprefix(cdp.HOST + "/")[:80]}')
        for text in page.console:
            if 'Content Security Policy' in text:
                self.r.block.append(tr('{} или выполняет запрещённый код: {}', tr(NET), ' '.join(text.split())[:200]))
                break

    def fits(self, page, width, height):
        """После смены размера обои закрывают весь экран: canvas, картинка или блок во всё окно."""
        page.resize(width, height)
        page.pump(0.5)
        return page.js('''(() => { const w = innerWidth, h = innerHeight;
          return [...document.querySelectorAll('canvas, svg, img, video, div, main, section, body')].some(e => {
            const r = e.getBoundingClientRect(), c = e.tagName === 'CANVAS';
            if (e.tagName === 'BODY' && document.querySelector('canvas')) return false;
            return r.left <= 1 && r.top <= 1 && r.right >= w - 1 && r.bottom >= h - 1
              && (!c || Math.abs(e.width / e.height - w / h) < 0.05); }); })()''')

    # --- каждая настройка, на своих часах ---

    def each_setting(self, browser):
        if not self.settings.items:
            return
        page = cdp.Page(browser, self.files, 960, 540)
        page.before_load(CLOCK)
        page.before_load(MUSIC)
        self._fast = False
        self.base = self.shot(page, None, {})
        # Два одинаковых запуска рисуют одно и то же до точки. Если вдруг нет, мелкую разницу за дело не считаем
        noise = difference(self.base, self.shot(page, None, {}), 0)
        self.exact = noise == 0
        self.r.facts['exact'] = self.exact
        items = self.settings.items[:MOST]
        if len(items) < len(self.settings.items):
            self.r.warn.append(f'настроек {len(self.settings.items)}, проверили первые {MOST}')
        dead = [s for s in items if not self.changes(page, s, {})]
        off = {s.name: True for s in self.settings.items if s.type == 'checkbox' and not s.value}
        if dead and off:               # например, «чувствительность» работает только с включённой музыкой
            self.base = self.shot(page, None, off)
            dead = [s for s in dead if s.name in off or not self.changes(page, s, off)]
        self.r.facts['dead'] = [s.name for s in dead]
        self.r.warn += [f'настройка «{s.text}» ничего не меняет' for s in dead]
        page.close()

    def changes(self, page, s, base):
        picture = self.shot(page, s, base)
        return difference(self.base, picture, 0) > 0 if self.exact else difference(self.base, picture) > 0.0003

    def shot(self, page, changed, base):
        """Снимок через 3 секунды своих часов. На середине меняем одну настройку, как человек ползунком."""
        reused = False
        if self._fast and not page.errors:
            try:
                reused = bool(page.js('window.__awClockReset(); window.__awReset()'))
            except cdp.CdpError:
                self._fast = False
        if not reused:
            page.open()
            page.pump(0.15)            # картинка background.jpg успевает раскодироваться
            if self.own:
                page.pump(5, lambda: page.errors or page.js('!!window.__awReady'))
                self._fast = not page.errors and bool(page.js('typeof window.__awReset === "function" && !!window.__awReady'))
        self.apply_defaults(page, **base)
        self.step(page, 1500)
        if changed is not None:
            self.set(page, changed, other_value(changed))
        self.step(page, 1500, changed)
        page.pump(0.1)
        picture = page.picture(0.5)
        if changed is not None and changed.type == 'slider':       # второй край ползунка тоже не должен ломать
            value = changed.min if other_value(changed) == changed.max else changed.max
            self.set(page, changed, value)
            self.step(page, 500, changed, value)
        return picture

    def set(self, page, s, value):
        try:
            page.js(setting_call(s.name, value))
        except cdp.CdpError as e:
            self.broken(s, value, e)

    def step(self, page, ms, s=None, value=None):
        try:
            page.js(f'__awStep({ms}, true)')
        except cdp.CdpError as e:
            self.broken(s, other_value(s) if s and value is None else value, e)

    def broken(self, s, value, e):
        self._fast = False
        text = tr('ошибка, когда настройка «{}» ({}) равна {}: {}', s.text, s.name, value, e) if s else tr('ошибка на ходу: {}', e)
        if text not in self.r.block:
            self.r.block.append(text)


def check_live(exe, html, settings, report, background=None, own=False):
    """Запустить проверку. own: страница на нашем движке, без клетки. Возвращает снимок обоев в полном размере
    (PIL.Image) или None."""
    live = LiveCheck(exe, html, settings, report, background, own)
    live.run()
    return live.cover
