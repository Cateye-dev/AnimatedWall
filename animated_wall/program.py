"""Что умеет программа за окном. Страница просит словами из этого класса, других просьб она не знает.

Просьбы выполняются по очереди в одном потоке: ползунок, который двигают быстро, не обгонит сам себя.
"""
import base64
import io
import json
import logging
import queue
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

from . import desktop, export, lang, scene, server, wengine, workshop
from .chats import CHATS, LOCAL, OTHER, address, other, sends
from .job import Job, Stopped, Trouble
from .lang import LANGUAGES, tr
from .library import Library
from .making import Draft, Maker
from .pages import UI, WALL
from .receive import IMAGES

HTML = ('.html', '.htm')
SHOW_IN = ('lively', 'engine')
SHOT = 8 * 1024 * 1024                                 # знаков в снимке из окна: больше не бывает

log = logging.getLogger(__name__)


def for_page(fn):
    """Эту функцию может вызвать страница окна. Остальные ей недоступны."""
    fn.for_page = True
    return fn


class Program:
    def __init__(self, library=None, first=None):
        """first: имя обоев из библиотеки, готовые обои HTML или картинка, которые открыть сразу."""
        self.library = library or Library()
        self.first = first if first and first.lower().endswith(HTML + IMAGES) else None
        self.saved = self.library.open(first) if first and not self.first else None
        self.job = self.thread = None                  # работа, которая идёт прямо сейчас, и её поток
        self.maker = Maker(self.library, lambda: self.window.beside())
        self.drafts, self.tab = {'chat': None, 'own': None}, 'chat'                # картинки без движения и какая из них видна
        self.shows = 0                                 # сколько раз показывали обои: у каждого показа свой адрес
        self.page = ''                                 # адрес нынешнего показа
        self.fell = -1                                 # какой по счёту показ упал в прошлый раз
        self.window = None                             # minimize(), maximize(), close(), fullscreen(on), show(), beside(), call()
        self.send = lambda text: None                  # отправить странице текст JSON
        self.jobs = queue.Queue()
        threading.Thread(target=self._work, daemon=True).start()

    # --- разговор со страницей ---

    def receive(self, text, files=()):
        """Просьба страницы: {"id": 5, "name": "put", "args": ["speed", 1.25]}. Ответ уйдёт с тем же номером."""
        self.jobs.put((text, tuple(files)))

    def _work(self):
        while True:
            text, files = self.jobs.get()
            number = None
            try:
                message = json.loads(text)
                number, name, args = message['id'], str(message['name']), list(message['args'])
                fn = getattr(self, name, None)
                if not getattr(fn, 'for_page', False):
                    raise KeyError(f'нет такой просьбы: {name}')
                answer = {'id': number, 'value': fn(files, *args) if files else fn(*args)}
            except Exception as e:                     # что бы ни случилось, окно должно жить дальше
                log.exception('просьба страницы не выполнена')
                answer = {'id': number, 'error': f'{type(e).__name__}: {e}'}
            if number:
                self.send(json.dumps(answer, ensure_ascii=False))

    def tell(self, news, value):
        """Новость для страницы, о которой она не спрашивала."""
        self.send(json.dumps({'news': news, 'value': value}, ensure_ascii=False))

    # --- обои ---

    def view(self, saved):
        """Обои такими, какими их показывает страница."""
        now = saved.version()
        self.shows += 1

        def picture(v, name='cover'):                  # после снимка из окна адрес тот же, а картинка новая: просим её заново
            return f'{UI}/{saved.id}/{v.n}/{name}.jpg' + (f'?{self.shows}' if v.looked else '')
        self.page = f'{WALL.format(self.shows)}/{saved.id}/{now.n}/index.html'
        fx = [s.name for s in now.settings if now.own and re.fullmatch(r'fx\d+', s.name)]
        full = len(fx) >= scene.MAX_EFFECTS

        return {'id': saved.id, 'title': saved.title, 'own': now.own, 'glow': now.glow, 'looked': now.looked, 'raw': now.raw,
                'spares': [] if full else [e['name'] for e in saved.spares().get('effects', [])],
                'page': self.page, 'cover': picture(now), 'aura': picture(now, 'aura'),
                'versions': [{'n': v.n, 'cover': picture(v), 'title': v.asked, 'current': v.n == now.n} for v in saved.versions],
                'settings': [{'name': s.name, 'type': s.type, 'text': s.text, 'min': s.min, 'max': s.max, 'step': s.step,
                              'now': now.value(s), 'percent': now.own and s.name != 'speed',
                              'place': fx.index(s.name) if s.name in fx else -1,      # какое это место на картинке: его можно выключить и показать
                              'sure': s.name not in fx or bool(s.value)} for s in now.settings]}

    def sketch(self, tab, draft):
        """Листы 2 и 3: картинка на месте, движения ещё нет."""
        self.shows += 1                                # новый адрес: под прежним браузер показал бы прошлую картинку
        pictures = [{'n': n, 'cover': f'{UI}/draft/{tab}/{n}.jpg?{self.shows}', 'current': n == draft.current}
                    for n in range(1, draft.count + 1)]
        return {'picture': pictures[draft.current - 1]['cover'], 'name': draft.name, 'what': draft.what, 'blind': draft.blind,
                'pictures': pictures}

    def recent(self):
        return [{'id': s.id, 'title': s.title, 'cover': f'{UI}/{s.id}/{s.current}/cover.jpg'} for s in self.library.recent()]

    def sheet(self, trouble=''):
        """Что показывать, когда никакой работы нет: открытые обои или начало. trouble: почему прошлая не удалась."""
        return {'wall': self.view(self.saved) if self.saved else None, 'tab': self.tab, 'recent': self.recent(), 'trouble': trouble,
                'drafts': {tab: draft and self.sketch(tab, draft) for tab, draft in self.drafts.items()}}

    @for_page
    def begin(self):
        """Страница загрузилась: что ей показать. met: человек здесь уже был, знакомиться не надо."""
        choices = self.library.choices
        return {'language': lang.now, 'languages': list(LANGUAGES.items()), 'met': choices['met'] or bool(self.first or self.saved),
                'claude_sends': choices['claude_sends'], **self.chats(), **self.sheet()}

    def chats(self):
        """Все чаты и выбранный. sends: Enter в нём нажимаем сами."""
        now, allowed = self.maker.chat, ('claude',) if self.library.choices['claude_sends'] else ()
        own = [other(self.library.choices['other'])] if self.library.choices['other'] else []
        return {'chat': now.id, 'site': own[0].url if own else '',
                'chats': [{'id': c.id, 'name': c.name, 'sends': sends(c, allowed), 'model': c.model} for c in [*CHATS.values(), *own]]}

    @for_page
    def shown(self):
        """Первый лист нарисован: теперь окно можно показывать, пустым его никто не увидит."""
        self.window.show()
        if self.first:
            self.drop([self.first])

    @for_page
    def open(self, name):
        self.saved = self.library.open(name)
        return self.sheet()

    @for_page
    def leave(self):
        """Новые обои. Прежние уже сохранены."""
        self.saved, self.drafts, self.tab = None, {'chat': None, 'own': None}, 'chat'
        return self.sheet()

    @for_page
    def pick(self, n):
        self.saved.pick(int(n))
        return self.sheet()

    @for_page
    def put(self, name, value):
        return self.saved.put(name, value) if self.saved else None

    @for_page
    def choose(self, name, value):
        """Человек выбрал чат, язык или что-то ещё из library.CHOICES. Возвращает чаты: от выбора зависит, кто жмёт Enter."""
        good = {'chat': value in CHATS or value == OTHER and self.library.choices['other'], 'claude_sends': isinstance(value, bool),
                'show_in': value in SHOW_IN, 'language': value in LANGUAGES}
        if good.get(name):
            self.library.choose(**{name: value})
            if name == 'language':
                lang.use(value)
        return self.chats()

    @for_page
    def site(self, text):
        """Человек вписал адрес своего чата или своей модели. None: на адрес это не похоже. False: там никто не отвечает."""
        url = address(str(text))
        if not url:
            return None
        url = server.recognize(url) if urlsplit(url).hostname in LOCAL else url
        if not url:
            return False
        chat = other(url)                              # мог вписать и адрес знакомого чата
        self.library.choose(chat=chat.id, **({'other': url} if chat.id == OTHER else {}))
        return self.chats()

    def fallen(self):
        """Просмотр упал. Один раз открываем обои заново, а если упали снова, оставляем их снимок и говорим об этом."""
        if not self.saved or self.job:
            return
        if self.fell == self.shows - 1:
            self.tell('fell', tr('обои упали два раза подряд. Попробуй другую версию'))
        else:
            self.fell = self.shows
            self.tell('sheet', self.sheet())

    # --- лист 7 ---

    @for_page
    def post(self):
        """Что уже заполнено для Steam Workshop. None: Wallpaper Engine на компьютере нет."""
        saved, engine = self.saved, wengine.find()
        if not saved or not engine:
            return None
        self.shows += 1
        w = saved.wall()
        workshop.cover(saved)
        return {'title': saved.title, 'story': w.description, 'genre': w.genre, 'rating': w.rating, 'genres': workshop.genres(engine),
                'labels': workshop.labels(engine), 'cover': f'{UI}/{saved.id}/{saved.current}/cover.jpg?{self.shows}'}

    @for_page
    def fill(self, name, value):
        """Человек поправил название, описание, жанр или возраст."""
        return bool(self.saved) and self.saved.tell(name, value)

    @for_page
    def copy_cover(self):
        """Путь к обложке в буфер: в окне выбора файла его проще вставить, чем искать папку."""
        return bool(self.saved) and bool(desktop.clipboard_set_text(workshop.cover(self.saved)))

    @for_page
    def to_engine(self):
        """Записать проект и открыть Wallpaper Engine. Возвращает '' или что не вышло."""
        engine = wengine.find()
        if not self.saved or not engine:
            return tr('Wallpaper Engine не нашлась')
        try:
            wengine.make_folder(engine, self.saved.id, self.saved.wall())
            wengine.show()
        except OSError as e:
            log.exception('проект не записался')
            return tr('не могу записать обои в папку {}: {}', 'Wallpaper Engine', e.strerror or e)
        return ''

    # --- знакомство ---

    @for_page
    def enter(self):
        """Лист Б: открыть выбранный чат и ждать, пока человек в него войдёт. Как идут дела, говорят новости chat."""
        self.give_up()                                 # передумал и нажал на другой чат

        def tell(news):
            self.tell('chat', {'is': 'trouble' if news['question'] else news['hint'], 'why': news['question']})
        job = self.job = Job(tell)

        def run():
            how, why = 'closed', ''
            try:
                how = 'ready' if self.maker.enter(job) else 'closed'
            except Stopped:
                return
            except Exception as e:                     # знакомство не должно на этом закончиться
                log.exception('чат не открылся')
                how, why = 'trouble', str(e)
            finally:
                self.job = None
            self.tell('chat', {'is': how, 'why': why})
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    @for_page
    def meet(self):
        """Знакомство закончено, дальше обычный первый лист."""
        self.give_up()
        self.library.choose(met=True)
        return self.sheet()

    def give_up(self):
        """Остановить нынешнюю работу и дождаться, пока она уберёт за собой."""
        job = self.job
        if job:
            job.stop()
            self.thread.join(10)

    # --- работа, которая идёт долго ---

    def work(self, fn, at=''):
        """Долгая работа в своём потоке, одна за раз. fn(job) возвращает готовые обои (можно вместе со словарём для листа),
        картинку для них или, если обои остались прежними, один словарь. at: на какой лист потом вернуться."""
        if self.job:
            return

        def tell(news):
            self.tell('work', news)
            if news['question']:
                self.window.call()
        job = self.job = Job(tell)

        def run():
            trouble, done, more = '', False, {'at': at}
            try:
                made = fn(job)
                if isinstance(made, tuple):            # обои и новости о них для листа
                    made, news = made
                    more |= news
                if isinstance(made, dict):
                    more |= made
                elif isinstance(made, Draft):
                    self.saved, self.tab = None, 'own' if made.own else 'chat'
                    self.drafts[self.tab] = made
                else:
                    self.saved, self.drafts = made, {'chat': None, 'own': None}
                done = not isinstance(made, dict)
            except Stopped:
                pass
            except Trouble as e:
                trouble = str(e)
            except Exception as e:                     # окно должно жить дальше и честно сказать, что вышло
                log.exception('работа не удалась')
                trouble = f'{type(e).__name__}: {e}'
            self.job = None
            self.tell('sheet', self.sheet(trouble) | more | {'done': done})
            if not job.stopped:
                self.window.call()
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def finish(self):
        """Окно закрыли. Работу останавливаем и ждём, пока она уберёт за собой невидимый браузер и его папку."""
        self.send = lambda text: None
        self.give_up()

    @for_page
    def stop(self):
        if self.job:
            self.job.stop()

    @for_page
    def again(self):
        """«Ещё раз» под вопросом, например когда чат перекрыт."""
        if self.job:
            self.job.again()

    @for_page
    def drop(self, files, what=''):
        """Человек перетащил файл. Пока ждём ответ, он и может быть ответом. Иначе готовые обои открываем, а картинку
        оживляем. what: что он написал о своей картинке."""
        path = next((Path(f) for f in files if f.lower().endswith(HTML + IMAGES)), None)
        if not path:
            return
        if self.job:
            self.job.give(path)
        elif path.suffix.lower() in HTML:
            self.work(lambda job: self.maker.file(job, path))
        else:
            self.tab = 'own'
            self.work(lambda job: self.maker.picture(job, path, str(what).strip(), self.placed))

    def placed(self, draft):
        """Картинку человека уже можно показать: она видна за шагами, пока программа её рассматривает."""
        self.tell('picture', self.sketch('own', draft)['picture'])

    # --- чат ---

    @for_page
    def create(self, what, ready=False):
        """ready: это наш готовый пример, картинка ему точно не нужна."""
        self.tab = 'chat'
        self.work(lambda job: self.maker.create(job, str(what), bool(ready)))

    @for_page
    def another(self, what):
        draft = self.drafts['chat']
        draft.what = str(what).strip() or draft.what
        self.work(lambda job: self.maker.another(job, draft))

    @for_page
    def variant(self, n):
        draft = self.drafts['chat']
        if 0 < int(n) <= draft.count:
            draft.current = int(n)
        return self.sheet()

    @for_page
    def animate(self, tab, what):
        draft, self.tab = self.drafts[tab], tab
        self.work(lambda job: self.maker.animate(job, draft, str(what).strip()))

    @for_page
    def add(self, name):
        """«Добавить» снег, дождь, туман: движение ложится прямо в нынешнюю версию."""
        if self.saved and not self.job:
            self.saved.grow(str(name))
        return self.sheet()

    @for_page
    def mark(self):
        """«Спросить у чата», что на этой картинке двигать."""
        saved = self.saved
        self.work(lambda job: self.maker.mark(job, saved))

    @for_page
    def snap(self, page, data):
        """Снимок живой картинки, которую сейчас показывает окно: с движением и с настройками человека. page: какой это был
        показ, снимок прошлого не нужен. Возвращает, что поменялось на листе."""
        saved = self.saved
        if not saved or not saved.version().own or page != self.page or len(data) > SHOT:
            return None
        from PIL import Image
        with Image.open(io.BytesIO(base64.b64decode(data.partition(',')[2])), formats=['JPEG']) as image:
            saved.snap(image)
        self.shows += 1
        place = f'{UI}/{saved.id}/{saved.current}'
        return {'cover': f'{place}/cover.jpg?{self.shows}', 'aura': f'{place}/aura.jpg?{self.shows}', 'glow': saved.version().glow, 'raw': False}

    @for_page
    def edit(self, what):
        saved = self.saved
        self.work(lambda job: self.maker.edit(job, saved, str(what).strip()))

    # --- экспорт ---

    @for_page
    def places(self, off=()):
        """Лист 6: какие программы для обоев стоят и где обои включатся. off: с каких человек снял галочку. choice: это
        решает он сам, и если on пустое, пора спросить."""
        found = export.places()
        on, choice = export.where([p for p in found if p.id not in off], self.library.choices['show_in'])
        return {'places': [{'id': p.id, 'name': p.name, 'running': p.running, 'ready': p.ready} for p in found],
                'on': on.id if on else '', 'choice': choice}

    @for_page
    def export(self, ids):
        """Положить открытые обои в эти программы и включить там, где уже решено."""
        chosen, saved = [p for p in export.places() if p.id in ids], self.saved
        on, _ = export.where(chosen, self.library.choices['show_in'])
        if chosen and saved:
            self.work(lambda job: {'exported': {'shown': export.put(job, saved, chosen, on), 'on': on.name if on else ''}}, 'export')

    @for_page
    def get(self, id):
        """«Установить» и «Открыть Steam», когда программы для обоев ещё нет."""
        export.get(id)

    @for_page
    def look(self):
        """Обои на месте: свернуть все окна и посмотреть."""
        desktop.show_desktop()

    def given(self, path):
        """Программу запустили ещё раз с файлом: открываем его здесь, как будто его перетащили."""
        self.receive(json.dumps({'id': 0, 'name': 'drop', 'args': [[path]]}))

    # --- окно ---

    @for_page
    def minimize(self):
        self.window.minimize()

    @for_page
    def maximize(self):
        self.window.maximize()

    @for_page
    def close(self):
        self.window.close()

    @for_page
    def fullscreen(self, on):
        self.window.fullscreen(bool(on))
