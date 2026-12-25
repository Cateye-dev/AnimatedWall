"""Шаг 0 без интерфейса: отправить просьбы в чаты, принять ответы, проверить обои.

    python tools/step0.py run --round 1          три чата рядом, по одному описанию в каждом
    python tools/step0.py run --ids ozero,kamin  только эти описания
    python tools/step0.py run --fix ozero        попросить тот же чат исправить ошибку, окно чата ещё открыто
    python tools/step0.py run --resume mayak     картинка уже есть, попросить тот же чат её разметить
    python tools/step0.py run --scene kamin:gemini,mayak:chatgpt     готовую картинку размечает другой чат
    python tools/step0.py recheck --ids kamin    проверить сохранённые ответы заново, по нынешним правилам
    python tools/step0.py export --ids ozero --on lively     положить в обе библиотеки и включить в Lively
    python tools/step0.py tour --program we      показать по очереди все обои в этой программе и проверить, что видны
    python tools/step0.py table                  таблица, что где сработало

Картинки чат только размечает, а двигает их наш движок. Код чат пишет для узоров и частиц.

Нажимать человеку: в чате «Скачать» под картинкой и «Копировать» над кодом, в Claude ещё и Enter. Короткий звук:
программа приняла. Остановить: Esc. Ответы и снимки лежат в %LocalAppData%\\Animated Wall\\step0, в репозиторий их не
кладём.
"""
import argparse
import json
import logging
import os
import sys
import threading
import time
import winsound
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from animated_wall import browser, check, desktop, files, live, lively, prompts, scene, wall, wengine, workshop      # noqa: E402
from animated_wall.chats import CHATS, sends                                           # noqa: E402
from animated_wall.loop import Loop                                                    # noqa: E402
from animated_wall.paste import PASTED, SENT, WHY, PasteRun                            # noqa: E402
from animated_wall.receive import DownloadsWatch                                       # noqa: E402
from animated_wall.uia import FieldFocus                                               # noqa: E402
from animated_wall.walls import Wall                                                   # noqa: E402

OUT = Path(os.environ['LOCALAPPDATA']) / 'Animated Wall' / 'step0'
LIST = Path(__file__).with_name('descriptions.json')
POLL_MS = 200
FIELD_WAIT = 40                    # секунд ждём поле ввода: сайт грузится, человек входит
AGAIN = ('covered', 'front', 'clip_changed', 'clip_busy', 'nofield')       # после этого пробуем ещё раз
PICTURES = Path(os.environ['SystemRoot']) / 'Web' / 'Wallpaper'       # «своя картинка»: берём из самой Windows


def say(text):
    print(time.strftime('%H:%M:%S'), text, flush=True)


def beep(ok=True):
    winsound.MessageBeep(winsound.MB_OK if ok else winsound.MB_ICONHAND)


def examine(exe, answer, background):
    """Обе проверки: сначала по тексту, потом запуском без сети. (отчёт, настройки, снимок)"""
    r, s = check.check_text(answer)
    cover = live.check_live(exe, answer.html, s, r, background, answer.own) if r.ok else None
    return r, s, cover


def result(r, s):
    return dict(title=s.title, ok=r.ok, block=r.block, warn=r.warn, facts=r.facts,
                settings=[x.lively() | {'name': x.name} for x in s.items], notes=s.notes)


class Task:
    """Одно описание в одном чате."""

    def __init__(self, d, rect):
        self.id, self.what, self.chat, self.rect = d['id'], d['what'], CHATS[d['chat']], rect
        self.picture = str(PICTURES / d['picture']) if d.get('picture') else None
        self.dir = OUT / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.hwnd = None
        self.number = wall.new_number()
        self.stage = 'new'                # new, sent, checking, done, failed
        self.wants_picture = not self.picture and self.chat.draws
        self.background = None
        self.tries = 0
        self.sent_at = 0
        self.problem, self.top, self.suffix = '', None, ''
        self.opened = False               # окно чата уже есть, новое не открываем
        self.effects = []
        self.scene = False                # чат только размечает картинку, двигает её наш движок
        self.log = {'id': self.id, 'chat': self.chat.name, 'what': self.what, 'number': self.number,
                    'own_picture': bool(self.picture)}

    def markup(self):
        """Картинка уже есть у другого прогона: берём её и просим чат только разметить. Записи в папке <id>-<чат>."""
        source = self.dir / wall.BACKGROUND
        self.dir = OUT / f'{self.id}-{self.chat.id}'
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / wall.BACKGROUND).write_bytes(source.read_bytes())
        self.ask_markup()

    def ask_markup(self):
        """Картинка лежит в папке: дальше чат её только размечает, для этого шлём ему копию с сеткой."""
        self.background, self.scene, self.wants_picture = self.dir / wall.BACKGROUND, True, False
        self.picture = str(scene.grid(self.background, self.dir / 'grid.png'))
        self.log['scene'] = True

    def answer(self, text):
        """Ответ на нашу просьбу из буфера обмена или None. Разметку сразу превращаем в готовый файл обоев."""
        if not self.scene:
            return wall.find_answer(text, self.number)
        data = scene.find(text, self.number)
        if data is None:
            return None
        title, effects, notes = scene.clean(data)
        self.log.update(scene_notes=notes, effects=[e['type'] for e in effects])
        (self.dir / 'scene.json').write_text(json.dumps({'title': title, 'effects': effects, 'raw': data}, ensure_ascii=False,
                                                        indent=1), encoding='utf-8')
        self.effects = effects
        return wall.Answer(scene.page(title or self.what, effects, ''), cut=not effects, own=True)

    def resume(self):
        """Картинка уже скачана, осталось попросить тот же чат её разметить."""
        self.log = json.loads((self.dir / 'log.json').read_text(encoding='utf-8'))
        self.log['number'], self.hwnd = self.number, self.log['hwnd']
        self.ask_markup()
        self.opened = True

    def repair(self):
        """Не новая просьба, а починка: то же окно, прежние записи, ответ кладём рядом."""
        self.log = json.loads((self.dir / 'log.json').read_text(encoding='utf-8'))
        self.problem = '; '.join(self.log['block'])[:600]
        self.opened = True
        self.hwnd, self.wants_picture = self.log['hwnd'], False
        n = len(self.log.setdefault('fixes', [])) + 1
        self.top, self.suffix, self.scene = self.log, f'-fix{n}', bool(self.log.get('scene'))
        self.log = {'number': self.number, 'problem': self.problem}
        self.top['fixes'].append(self.log)
        background = self.dir / wall.BACKGROUND
        self.background = background if background.exists() else None

    def text(self):
        if self.problem:
            return (prompts.markup_again if self.scene else prompts.fix)(self.problem, self.number)
        if self.scene:
            return prompts.markup(self.what, self.number)
        return prompts.from_scratch(self.what, self.number, self.chat.draws)

    def save(self):
        (self.dir / 'log.json').write_text(json.dumps(self.top or self.log, ensure_ascii=False, indent=1),
                                             encoding='utf-8')

    def shot(self, name):
        try:
            desktop.window_image(self.hwnd).save(self.dir / f'{name}.png')
        except Exception as e:
            logging.warning('снимок окна не вышел: %r', e)


class Runner:
    def __init__(self, tasks, exe, enter=()):
        self.tasks, self.exe, self.enter, self.loop = tasks, exe, enter, Loop()
        self.queue = []                   # что отправить: по одному, клавиатура общая
        self.busy = False
        self.stopped = False
        self.seq = None
        self.downloads = DownloadsWatch()

    def by_window(self, waiting):
        fg = desktop.foreground_window()
        return next((t for t in waiting if t.hwnd == fg), None)

    # --- отправка ---

    def open(self, t):
        b = browser.choose()
        t.log['browser'] = b.name
        t.hwnd = browser.open_chat(b, t.chat, t.rect)
        if not t.hwnd:
            self.fail(t, 'окно чата не появилось')
            return
        t.log['hwnd'] = t.hwnd
        field, end, seen = FieldFocus(), time.monotonic() + FIELD_WAIT, 0
        while time.monotonic() < end and seen < 2:
            seen = seen + 1 if field.has_input(t.hwnd) else 0
            time.sleep(0.7)
        field.close()
        if seen < 2:
            t.shot('no-field')
            self.fail(t, WHY['nofield'])
            return
        self.queue.append(t)

    def send_next(self):
        if self.busy or not self.queue or self.stopped:
            return
        t = self.queue.pop(0)
        self.busy = True
        text = t.text()
        (t.dir / f'request-{t.number}.txt').write_text(text, encoding='utf-8')
        send = sends(t.chat, self.enter)
        run = PasteRun(self.loop, t.hwnd, text, image=t.picture, send=send,
                       on_done=lambda result, why: self.sent(t, run, result, why))
        run.start()

    def sent(self, t, run, result, why):
        self.busy = False
        self.seq = None                   # пока вставляли, человек мог скопировать ответ в соседнем окне: посмотрим ещё раз
        t.log.setdefault('sends', []).append({'result': result, 'why': why, 'as_file': run.as_file,
                                              'steps': run.trace, 'chars': len(run.text)})
        if why == 'esc':
            self.stopped = True
            return
        if result is None and why in AGAIN and t.tries < 3:
            t.tries += 1
            say(f'{t.chat.name}: {WHY[why].lower()}, пробую ещё раз')
            self.loop.after(2500, lambda: self.queue.append(t))
            return
        if result is None:
            self.fail(t, WHY.get(why, why))
            return
        t.stage, t.sent_at = 'sent', time.monotonic()
        t.save()
        self.loop.after(2500, lambda: t.shot(f'sent-{t.number}'))
        if result == SENT:
            say(f'{t.chat.name}: просьба ушла. Жду ответ на «{t.what}»')
        else:
            say(f'{t.chat.name}: просьба вставлена. НАЖМИ ENTER в его окне')

    # --- приём ---

    def poll(self):
        if desktop.key_pressed('esc'):
            self.stopped = True
        waiting = [t for t in self.tasks if t.stage == 'sent']
        if not self.busy and waiting:
            self.poll_clipboard(waiting)
            self.poll_downloads(waiting)
        self.send_next()
        self.loop.after(POLL_MS, self.poll)

    def poll_clipboard(self, waiting):
        seq = desktop.clipboard_seq()
        if seq == self.seq:
            return
        text = desktop.clipboard_text()
        if text is None:
            return
        after_paste, self.seq = self.seq is None, seq
        front = self.by_window(waiting)
        for t in sorted(waiting, key=lambda t: t is not front):
            a = t.answer(text) if text else None
            if a and (a.marked or t is front or len(waiting) == 1):
                self.got_answer(t, a)
                return
        if front and not after_paste:
            say(f'{front.chat.name}: скопировано не то, кода обоев там нет')
            front.log['wrong_copies'] = front.log.get('wrong_copies', 0) + 1
            beep(False)

    def got_answer(self, t, a):
        beep()
        t.stage = 'checking'
        t.log.update(answer_seconds=round(time.monotonic() - t.sent_at), marked=a.marked, cut=a.cut)
        t.shot(f'answer{t.suffix}')
        (t.dir / f'answer{t.suffix}.html').write_text(a.html, encoding='utf-8', newline='\n')
        say(f'{t.chat.name}: ответ принят, {len(a.html) // 1024 + 1} КБ. Проверяю')
        threading.Thread(target=self.check, args=(t, a), daemon=True).start()

    def check(self, t, a):
        try:
            if t.background and wall.BACKGROUND not in a.html:
                a.html = wall.with_background(a.html)
                t.log['background_added'] = True
                (t.dir / f'answer{t.suffix}.html').write_text(a.html, encoding='utf-8', newline='\n')
            if t.scene and t.effects:                    # места подогнаны под картинку один раз и лежат в файле
                title = wall.read_settings(a.html).title
                a.html = scene.page(title, *scene.bake(self.exe, t.effects, t.background))
                (t.dir / f'answer{t.suffix}.html').write_text(a.html, encoding='utf-8', newline='\n')
            r, s, cover = examine(self.exe, a, t.background)
            if cover:
                cover.save(t.dir / f'cover{t.suffix}.png')
            t.log.update(result(r, s))
            say(f'{t.chat.name}: «{s.title}» ' + ('ОЖИЛИ' if r.ok else 'не заработали: ' + '; '.join(r.block))
                + (f'. Замечания: {"; ".join(r.warn)}' if r.warn else ''))
        except Exception as e:
            logging.exception('проверка сорвалась')
            t.log.update(ok=False, block=[f'проверка сорвалась: {e!r}'])
        t.stage = 'done'
        t.save()

    def poll_downloads(self, waiting):
        path = self.downloads.poll()
        if not path:
            return
        self.downloads.before.add(path.name)
        want = [t for t in waiting if t.wants_picture]
        name = path.name.lower()
        t = (next((t for t in want if t.chat.id in name), None) or self.by_window(want)
             or (want[0] if len(want) == 1 else None))
        if not t:
            return
        beep()
        size = wall.save_background(path, t.dir / wall.BACKGROUND)
        t.ask_markup()
        t.log.update(picture_name=path.name.split(' ')[0], picture_kind=path.suffix, picture_size=size,
                     picture_seconds=round(time.monotonic() - t.sent_at))
        t.shot('picture')
        say(f'{t.chat.name}: картинка принята, {size[0]}×{size[1]}. Прошу разметить, секунду не трогай окна')
        t.number, t.tries, t.stage = wall.new_number(), 0, 'new'
        t.log['number'] = t.number
        t.save()
        self.queue.append(t)

    # --- ход ---

    def fail(self, t, why):
        beep(False)
        t.stage = 'failed'
        t.log.update(ok=False, block=[why])
        t.save()
        say(f'{t.chat.name}: {why}')

    def run(self, minutes):
        for t in self.tasks:
            if t.picture and not t.opened and not t.scene:         # своя картинка тоже фон: сохраняем её так же, как скачанную
                t.log['picture_size'] = wall.save_background(t.picture, t.dir / wall.BACKGROUND)
                t.ask_markup()
            if t.opened:
                desktop.set_window_bounds(t.hwnd, t.rect)
                self.queue.append(t)
            else:
                self.open(t)
        self.seq = desktop.clipboard_seq()
        self.loop.after(0, self.poll)
        self.loop.run(lambda: self.stopped or all(t.stage in ('done', 'failed') for t in self.tasks), minutes * 60)
        for t in self.tasks:
            if t.stage not in ('done', 'failed'):
                t.log.update(ok=False, block=['остановлено' if self.stopped else 'ответа не дождались'])
                t.save()
        say('Готово: ' + ', '.join(f"{t.chat.name} {'да' if t.log.get('ok') else 'нет'}" for t in self.tasks))


# --- проверить сохранённое заново ---

def recheck(ids, exe):
    """Проверить принятые ответы по нынешним правилам. Разметку чата собираем в обои заново, нынешним движком."""
    for name in ids:
        folder = OUT / name
        log = json.loads((folder / 'log.json').read_text(encoding='utf-8'))
        background = folder / wall.BACKGROUND
        background = background if background.exists() else None
        for suffix, part in [('', log)] + [(f'-fix{i}', fix) for i, fix in enumerate(log.get('fixes', []), 1)]:
            path = folder / f'answer{suffix}.html'
            if not path.exists():
                continue
            own, html = bool(log.get('scene')), path.read_text(encoding='utf-8')
            if own:
                title, effects, _ = scene.clean(json.loads((folder / 'scene.json').read_text(encoding='utf-8'))['raw'])
                html = scene.page(title or log['what'], *scene.bake(exe, effects, background))
                path.write_text(html, encoding='utf-8', newline='\n')
            r, s, cover = examine(exe, wall.Answer(html, marked=part.get('marked', True), cut=part.get('cut', False), own=own),
                                  background)
            if cover:
                cover.save(folder / f'cover{suffix}.png')
            part.update(result(r, s))
            say(f'{name}{suffix}: ' + ('живые' if r.ok else 'НЕ ГОДЯТСЯ: ' + '; '.join(r.block))
                + (f'. Замечания: {"; ".join(r.warn)}' if r.warn else '')
                + f". Процессор {r.facts.get('cpu')}%, кадров {r.facts.get('fps')}")
        save_log(name, log)


# --- таблица ---

def table():
    """Таблица в Markdown: что где сработало. По одной строке на описание, если прогонов было несколько, берём последний."""
    runs = {}
    for path in sorted(OUT.glob('*/log.json'), key=lambda p: (bool(json.loads(p.read_text(encoding='utf-8')).get('scene')),
                                                             p.stat().st_mtime)):
        log = json.loads(path.read_text(encoding='utf-8'))
        runs[log['id']] = log | {'picture': log.get('picture_seconds') or runs.get(log['id'], {}).get('picture'),
                                 'own': log['own_picture'] or runs.get(log['id'], {}).get('own')}
    order = [d['id'] for d in json.loads(LIST.read_text(encoding='utf-8'))]
    print('| Описание | Чат | Просьба | Картинка | Ответ | Ожили | Lively | Wallpaper Engine | Процессор |')
    print('|---|---|---|---|---|---|---|---|---|')
    first = 0
    for name in sorted(runs, key=lambda n: order.index(n) if n in order else 99):
        log = runs[name]
        sent = next((x['result'] for x in log.get('sends', []) if x['result']), None)
        fixes = log.get('fixes', [])
        good = log.get('ok') or any(f.get('ok') for f in fixes)
        first += bool(log.get('ok'))
        facts = next((f['facts'] for f in reversed(fixes) if f.get('ok')), log.get('facts', {}))

        def shown(where):
            x = log.get(where)
            return 'не проверяли' if not x else 'не видны' if not x['shown'] else 'двигаются' if x['moves'] else 'видны, но стоят'
        print('| ' + ' | '.join((
            log['what'], log['chat'],
            {'sent': 'ушла сама', 'pasted': 'вставлена, Enter нажал человек', None: 'не вставилась'}[sent],
            'своя' if log['own'] else f"нарисовал за {log['picture']} с" if log['picture'] else 'не нужна',
            f"{'разметка' if log.get('scene') else 'код'} за {log.get('answer_seconds')} с",
            'с первого ответа' if log.get('ok') else f'после {len(fixes)} правки' if good else 'нет',
            shown('lively'), shown('engine'), f"{facts.get('cpu', 0):.0f}%")) + ' |')
    print(f'\nОжили с первого ответа: {first} из {len(runs)}.')


# --- экспорт ---

def load(name):
    """(Wall, обложка, записи) по папке из OUT. Если чат обои чинил, берём последнюю починенную версию."""
    from PIL import Image
    folder = OUT / name
    log = json.loads((folder / 'log.json').read_text(encoding='utf-8'))
    good = [i + 1 for i, fix in enumerate(log.get('fixes', [])) if fix.get('ok')]
    suffix = f'-fix{good[-1]}' if good else ''
    html = (folder / f'answer{suffix}.html').read_text(encoding='utf-8')
    s = wall.read_settings(html)
    background = folder / wall.BACKGROUND
    w = Wall(log['number'], s.title or log['what'], html, s.items, workshop.story(log['what']),
             background if background.exists() else None, own=bool(log.get('scene')))
    return w, Image.open(folder / f'cover{suffix}.png'), log


def save_log(name, log):
    (OUT / name / 'log.json').write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding='utf-8')


def wait_for(done, seconds):
    """Подождать, пока done() не станет истиной. Вернуть, сколько секунд ждали, или None."""
    started = time.monotonic()
    while time.monotonic() - started < seconds:
        if done():
            return round(time.monotonic() - started, 1)
        time.sleep(0.2)
    return None


def export(ids, on):
    """Положить обои в обе библиотеки и включить на рабочем столе там, где сказано."""
    app, engine = lively.find(), wengine.find()
    for name in ids:
        w, cover, log = load(name)
        folder, out = files.folder_name(w.title, w.number), log.setdefault('export', {})
        if app:
            again = (app.library / 'wallpapers' / folder).exists()
            place = lively.make_folder(app, folder, w, cover)
            say(f'Lively: «{w.title}» в библиотеке' + (', обновлены' if again else ''))
            if on == 'lively':
                lively.turn_on(app, place)
                out['lively_on'] = wait_for(lambda: folder in lively.current(app), 15)
                if again:
                    time.sleep(3)
                    lively.reset(app)
                say('Lively: ' + (f"включены за {out['lively_on']} с" if out['lively_on'] is not None else 'НЕ включились'))
        if engine:
            place = wengine.make_folder(engine, folder, w)
            say(f'Wallpaper Engine: «{w.title}» среди проектов')
            if on == 'we' and engine.exe:
                wengine.turn_on(engine, place)
                out['engine_on'] = wait_for(lambda: folder in wengine.current(engine), 15)
                say('Wallpaper Engine: ' + (f"включены за {out['engine_on']} с" if out['engine_on'] is not None
                                            else 'НЕ включились'))
        save_log(name, log)


def look(hwnd, grab):
    """Два снимка окна с обоями через полторы секунды: (не пустое, движется, картинка)."""
    first = grab(hwnd)
    time.sleep(1.5)
    second = grab(hwnd)
    return live.spread(first) >= live.BLANK_SPREAD, live.difference(first, second) > 0.0002, second


def minimize_all(yes):
    """Свернуть все окна или вернуть как было. Lively ставит обои на паузу, пока рабочий стол закрыт окнами."""
    tray = desktop.user32.FindWindowW('Shell_TrayWnd', None)
    desktop.user32.SendMessageW(tray, 0x0111, 419 if yes else 416, 0)          # WM_COMMAND: свернуть все / вернуть
    time.sleep(1.5)


def tour_lively(ids):
    """Включить по очереди все обои в Lively и посмотреть на сам рабочий стол, что они рисуют."""
    from PIL import ImageGrab
    app = lively.find()
    before = lively.current(app)
    minimize_all(True)
    try:
        for name in ids:
            w, cover, log = load(name)
            folder = files.folder_name(w.title, w.number)
            again = (app.library / 'wallpapers' / folder).exists()
            old = set(lively.player_windows())
            lively.turn_on(app, lively.make_folder(app, folder, w, cover))
            seconds = wait_for(lambda: folder in lively.current(app) and set(lively.player_windows()) - old, 15)
            time.sleep(3)
            if again:
                lively.reset(app)
                time.sleep(1)
            shown, moves, picture = look(None, lambda _: ImageGrab.grab())
            shown = shown and seconds is not None
            picture.save(OUT / name / 'in-lively.png')
            log['lively'] = {'seconds': seconds, 'shown': shown, 'moves': moves}
            save_log(name, log)
            say(f"Lively: «{w.title}» {'видны' if shown else 'НЕ ВИДНЫ'}, {'движутся' if moves else 'НЕ ДВИЖУТСЯ'}")
        if before and (app.library / 'wallpapers' / before[0]).exists():
            lively.turn_on(app, app.library / 'wallpapers' / before[0])
    finally:
        minimize_all(False)


def tour_engine(ids):
    """Открыть по очереди все обои в отдельном окне Wallpaper Engine. Обои на рабочем столе не трогаем."""
    from PIL import ImageGrab
    engine = wengine.find()

    def grab(hwnd):
        desktop.bring_to_front(hwnd)
        time.sleep(0.2)
        return ImageGrab.grab(desktop.window_rect(hwnd))

    for name in ids:
        w, _, log = load(name)
        folder, title = files.folder_name(w.title, w.number), f'aw-{name}'
        place = wengine.make_folder(engine, folder, w)
        wengine.in_window(engine, place, title)
        find = lambda: next((h for h in desktop.windows() if desktop.window_title(h) == title), None)
        seconds = wait_for(find, 15)
        time.sleep(4)
        shown, moves, picture = look(find(), grab) if find() else (False, False, None)
        if picture:
            picture.save(OUT / name / 'in-engine.png')
        wengine.close_window(engine, title)
        log['engine'] = {'seconds': seconds, 'shown': shown, 'moves': moves}
        save_log(name, log)
        say(f"Wallpaper Engine: «{w.title}» {'видны' if shown else 'НЕ ВИДНЫ'}, {'движутся' if moves else 'НЕ ДВИЖУТСЯ'}")


def close_finished(keep):
    """Закрыть окна чатов прошлых заходов: только те, что открыли сами."""
    for path in OUT.glob('*/log.json'):
        log = json.loads(path.read_text(encoding='utf-8'))
        hwnd = log.get('hwnd')
        if hwnd and path.parent.name not in keep and any(browser.app_title(hwnd, b) for b in browser.BROWSERS.values()):
            desktop.close_window(hwnd)


def columns(n):
    left, top, right, bottom = desktop.monitors()[0][1]
    if n == 1:
        return [browser.side_by_side((left, top, right, bottom))[1]]
    w = (right - left) // n
    return [(left + i * w, top, w, bottom - top) for i in range(n)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest='do', required=True)
    run = sub.add_parser('run')
    run.add_argument('--round', type=int)
    run.add_argument('--ids', default='')
    run.add_argument('--fix', default='')
    run.add_argument('--resume', default='')
    run.add_argument('--scene', default='')
    run.add_argument('--claude-enter', action='store_true', help='нажимать Enter и в Claude: правила сайта это запрещают')
    run.add_argument('--minutes', type=float, default=20)
    ex = sub.add_parser('export')
    ex.add_argument('--ids', required=True)
    ex.add_argument('--on', choices=('lively', 'we', 'none'), default='none')
    sub.add_parser('recheck').add_argument('--ids', default='')
    sub.add_parser('table')
    tour = sub.add_parser('tour')
    tour.add_argument('--ids', default='')
    tour.add_argument('--program', choices=('lively', 'we'), required=True)
    args = p.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    logging.basicConfig(filename=None, level=logging.WARNING)
    desktop.make_dpi_aware()
    ids = [x for x in getattr(args, 'ids', '').split(',') if x]
    if args.do == 'table':
        table()
        return
    if args.do == 'recheck':
        recheck(ids or sorted(p.parent.name for p in OUT.glob('*/log.json')), browser.find(browser.BROWSERS['edge']))
        return
    if args.do == 'export':
        export(ids, args.on)
        return
    if args.do == 'tour':
        ready = [d.parent.name for d in sorted(OUT.glob('*/cover.png'), key=lambda p: p.stat().st_mtime)]
        (tour_lively if args.program == 'lively' else tour_engine)([x for x in ready if not ids or x in ids])
        return
    fix, resume = ([x for x in text.split(',') if x] for text in (args.fix, args.resume))
    everything = {d['id']: d for d in json.loads(LIST.read_text(encoding='utf-8'))}
    chosen = [d for d in everything.values() if d['id'] in ids + fix + resume or d['round'] == args.round]
    marked = [x.split(':') for x in args.scene.split(',') if x]
    chosen += [everything[name] | {'chat': chat, 'scene': True} for name, chat in marked]
    if not chosen:
        sys.exit('Таких описаний нет')
    OUT.mkdir(parents=True, exist_ok=True)
    close_finished(fix + resume)
    tasks = [Task(d, r) for d, r in zip(chosen, columns(len(chosen)))]
    for t, d in zip(tasks, chosen):
        if d.get('scene'):
            t.markup()
        if t.id in fix:
            t.repair()
        if t.id in resume:
            t.resume()
    Runner(tasks, browser.find(browser.BROWSERS['edge']), ('claude',) if args.claude_enter else ()).run(args.minutes)


if __name__ == '__main__':
    main()
