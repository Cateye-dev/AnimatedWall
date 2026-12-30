"""Что умеет программа за окном. Страница просит словами из этого класса, других просьб она не знает.

Просьбы выполняются по очереди в одном потоке: ползунок, который двигают быстро, не обгонит сам себя. Без очереди отвечают
только кнопки самого окна: программа может думать над просьбой несколько секунд, а крестик ждать не должен.
"""
import base64
import io
import json
import logging
import queue
import re
import threading
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__, desktop, export, hear, lang, scene, server, single, updates, wengine, wishes, workshop
from .chats import CHATS, LOCAL, OTHER, address, other, sends
from .gallery import Gallery, Silence, proper
from .job import Job, Stopped, Trouble
from .lang import LANGUAGES, tr
from .library import Library
from .making import Draft, Maker
from .pages import UI, WALL
from .receive import IMAGES
from .talk import conversation

HTML = ('.html', '.htm')
SHOW_IN = ('lively', 'engine')
TABS = ('chat', 'web', 'own')
SHOT = 8 * 1024 * 1024                                 # знаков в снимке из окна: больше не бывает

log = logging.getLogger(__name__)


def for_page(fn):
    """Эту функцию может вызвать страница окна. Остальные ей недоступны."""
    fn.for_page = True
    return fn


def at_once(fn):
    """То же, но без очереди. Зовём прямо из потока окна, поэтому внутри только то, что не ждёт."""
    fn.at_once = True
    return for_page(fn)


class Program:
    def __init__(self, library=None, first=None, portable=False):
        """first: имя обоев из библиотеки, готовые обои HTML или картинка, которые открыть сразу."""
        self.library = library or Library()
        self.portable = bool(portable)
        self._upd_lock = threading.Lock()
        self._upd_busy = False
        raw_first = first if first and first.lower().endswith(HTML + IMAGES) else None
        safe_first = single.local_file(raw_first, allow_relative=True) if raw_first else None
        self.first = str(safe_first) if safe_first else None
        self.saved = self.library.open(first) if first and not raw_first else None
        self.job = None                                # работа, которая идёт прямо сейчас
        self.closed = False                            # окно закрыли: новую работу не начинаем
        self.maker = Maker(self.library, lambda: self.window)
        self.gallery = Gallery(self.tell, lambda: self.library.choices['pixabay'], self.library.home / 'find')
        self.led = None                                # чьи подсказки висят над окнами Wallpaper Engine
        self.drafts = {'chat': None, 'own': None}      # картинки, из которых обои ещё не сделали: от чата и своя
        self.tab = self.library.choices['tab']         # из чего делаем: chat, web или own, как в library.CHOICES
        self.back = None                               # вернуть то, что человек только что удалил
        self.doubt = None                              # просьба, которую модель поняла неуверенно: на что она похожа, решит человек
        self.shows = 0                                 # сколько раз показывали обои: у каждого показа свой адрес
        self.page = ''                                 # адрес нынешнего показа
        self.fell = -1                                 # какой по счёту показ упал в прошлый раз
        self.window = None                             # minimize(), maximize(), close(), fullscreen(on), show(), beside(), join(hwnd), call()
        self.send = lambda text: None                  # отправить странице текст JSON
        self.jobs = queue.Queue()
        self.library.settle()
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()

    # --- разговор со страницей ---

    def receive(self, text, files=()):
        """Просьба страницы: {"id": 5, "name": "put", "args": ["speed", 1.25]}. Ответ уйдёт с тем же номером."""
        number = None
        try:
            message = json.loads(text)
            number, name, args = message['id'], str(message['name']), list(message['args'])
            fn = getattr(self, name, None)
            if not getattr(fn, 'for_page', False):
                raise KeyError(f'нет такой просьбы: {name}')
        except Exception as e:
            self.refuse(number, e)
            return
        job = number, fn, (tuple(files), *args) if files else args
        if getattr(fn, 'at_once', False):
            self.do(*job)
        else:
            self.jobs.put(job)

    def _work(self):
        while job := self.jobs.get():
            self.do(*job)

    def do(self, number, fn, args):
        try:
            self.answer(number, value=fn(*args))
        except Exception as e:                         # что бы ни случилось, окно должно жить дальше
            self.refuse(number, e)

    def answer(self, number, **what):
        if number:
            self.send(json.dumps({'id': number} | what, ensure_ascii=False))

    def refuse(self, number, e):
        log.error('просьба страницы не выполнена', exc_info=e)
        self.answer(number, error=f'{type(e).__name__}: {e}')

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
        phys_place = {'chest': 100, 'arms': 101, 'hips': 102, 'legs': 103}

        def role(s):
            if s.name in ('speed', 'juice', 'music', *phys_place):
                return s.name
            if s.text in (*lang.both('Взгляд за мышкой'), 'Follow cursor'):
                return 'gaze'
            if s.text in lang.both('Моргание'):
                return 'blink'
            if s.text in lang.both('Молния'):
                return 'lightning'
            return 'fx'
        return {'id': saved.id, 'title': saved.title, 'own': now.own, 'local': now.own and not saved.chat, 'glow': now.glow, 'looked': now.looked, 'raw': now.raw,
                'spares': saved.offers(), 'origin': ', '.join(x for x in (saved.source.get('author'), saved.source.get('licence')) if x), 'free': saved.source.get('free', True),
                'has_talk': bool(self._saved_talk(saved)),
                'page': self.page, 'cover': picture(now), 'aura': picture(now, 'aura'),
                'background': f'{UI}/{saved.id}/{now.n}/background.jpg' if saved.background and saved.background.is_file() else '',
                'versions': [{'n': v.n, 'cover': picture(v), 'title': v.asked, 'current': v.n == now.n} for v in saved.versions],
                'settings': [{'name': s.name, 'type': s.type, 'text': s.text, 'min': s.min, 'max': s.max, 'step': s.step,
                              'now': now.value(s), 'base': s.value, 'role': role(s), 'percent': now.own and s.name != 'speed',
                              'place': fx.index(s.name) if s.name in fx else (phys_place[s.name] if now.own and s.name in phys_place else -1),      # какое это место на картинке: его можно выключить и показать
                              'sure': s.name not in fx or bool(s.value)} for s in now.settings]}

    def sketch(self, tab, draft):
        """Листы 2 и 3: картинка на месте, движения ещё нет."""
        self.shows += 1                                # новый адрес: под прежним браузер показал бы прошлую картинку
        pictures = [{'n': n, 'cover': f'{UI}/draft/{tab}/{n}.jpg?{self.shows}', 'current': n == draft.current} for n in draft.numbers]
        return {'picture': next(p['cover'] for p in pictures if p['current']), 'name': draft.name, 'what': draft.what, 'blind': draft.blind,
                'pictures': pictures}

    def recent(self):
        return [{'id': s.id, 'title': s.title, 'cover': f'{UI}/{s.id}/{s.current}/cover.jpg'} for s in self.library.recent()]

    def chat_open(self):
        talk = self.maker.talk
        return bool(talk and not talk.chat.model and talk.alive())

    def sheet(self, trouble=''):
        """Что показывать, когда никакой работы нет: открытые обои или начало. trouble: почему прошлая не удалась."""
        return {'wall': self.view(self.saved) if self.saved else None, 'tab': self.tab, 'recent': self.recent(), 'trouble': trouble,
                'chat_open': self.chat_open(),
                'drafts': {tab: draft and self.sketch(tab, draft) for tab, draft in self.drafts.items()}}

    @for_page
    def begin(self):
        """Страница загрузилась: что ей показать. met: человек здесь уже был, знакомиться не надо."""
        choices, self.led = self.library.choices, None
        return {'language': lang.now, 'words': lang.window(), 'languages': list(LANGUAGES.items()), 'met': choices['met'] or bool(self.first or self.saved),
                'version': __version__, 'portable': self.portable,
                'claude_sends': choices['claude_sends'], 'auto_close_chat': choices['auto_close_chat'], 'pixabay': bool(choices['pixabay']), **self.chats(), **self.sheet()}

    def _saved_talk(self, saved):
        """Проверенный адрес сохранённого разговора (chat_id, url) или None."""
        if not saved or not saved.talk or not saved.chat:
            return None
        target = CHATS.get(saved.chat)
        if not target and saved.chat == OTHER:
            other_url = address(self.library.choices.get('other', ''))
            target = other(other_url) if other_url else None
        if not target or target.model:
            return None
        url = conversation(target, saved.talk)
        return (target.id, url) if url else None

    def chats(self):
        """Все чаты и выбранный. sends: Enter в нём нажимаем сами."""
        now, allowed = self.maker.chat, ('claude',) if self.library.choices['claude_sends'] else ()
        other_url = address(self.library.choices.get('other', ''))
        own = [other(other_url)] if other_url else []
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
        self.saved, self.led, self.drafts = None, None, {'chat': None, 'own': None}
        return self.sheet()

    @for_page
    def turn(self, tab):
        """Человек выбрал, из чего делать обои. В следующий раз начнём с этого же."""
        if tab in TABS:
            self.tab = tab
            self.library.choose(tab=tab)

    @for_page
    def erase(self, what, which=None):
        """Удалить обои (wall), все обои (walls), версию (version), все версии, кроме нынешней (versions), вариант картинки
        (variant) или саму картинку (picture). Последняя версия уходит вместе с обоями, последний вариант вместе с картинкой.
        Пока человек не занялся другим, это можно вернуть: undo(). gone: что и чьё удалили."""
        if self.job:
            return None
        saved, tab = self.saved, 'chat' if self.tab == 'chat' else 'own'
        draft, name = self.drafts[tab], ''
        if what == 'version' and len(saved.versions) == 1:
            what, which = 'wall', saved.id
        if what in ('wall', 'walls'):
            walls = [self.library.open(which)] if what == 'wall' else self.library.recent(None)
            back, self.saved = self.library.away([w.folder for w in walls]), None
            left = [w for w in walls if w.folder.exists()]
            what, name = 'stuck' if left else what, (left or walls)[0].title if walls else ''
        elif what in ('version', 'versions'):
            numbers = [v.n for v in saved.versions if (v.n == which if what == 'version' else v.n != saved.current)]
            back, name = saved.drop(numbers, self.library.away), which
        elif what == 'variant' and len(draft.numbers) > 1:
            numbers, current, name = draft.numbers, draft.current, which
            draft.numbers = [n for n in numbers if n != which]
            draft.current = current if current != which else draft.numbers[-1]

            def back():
                draft.numbers, draft.current = numbers, current
                return True
        else:
            self.drafts[tab], what = None, 'picture'

            def back():
                self.drafts[tab] = draft
                return True

        def undo():
            done = back()
            if done:
                self.saved = saved
            return done
        self.back = undo
        return self.sheet() | {'gone': [what, name]}

    @for_page
    def undo(self):
        """Вернуть удалённое. held: не вышло, его держит другая программа. Тогда можно нажать ещё раз."""
        if self.back and not self.job and not self.back():
            return self.sheet() | {'held': True}
        self.back = None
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
        """Человек выбрал чат, язык или что-то ещё из library.CHOICES. Возвращает чаты: от выбора зависит, кто жмёт Enter. words: слова
        окна на новом языке."""
        good = {'chat': lambda: value in list(CHATS) or value == OTHER and self.library.choices['other'], 'claude_sends': lambda: isinstance(value, bool),
                'auto_close_chat': lambda: isinstance(value, bool),
                'show_in': lambda: value in SHOW_IN, 'to': lambda: isinstance(value, list) and all(v in SHOW_IN for v in value),
                'language': lambda: value in list(LANGUAGES)}
        if name in good and good[name]():
            self.library.choose(**{name: value})
            if name == 'language':
                lang.use(value)
                return {'words': lang.window()}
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
        if not saved or not engine or not saved.source.get('free', True):      # чужое без разрешения автора публиковать нельзя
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
    def to_engine(self):
        """Записать проект, выбрать эти обои в Wallpaper Engine и открыть её окно. Возвращает, что не вышло. Пусто: пробуем, а
        чем кончилось, скажет новость engine."""
        engine = wengine.find()
        if not self.saved or not engine or not self.saved.source.get('free', True):
            return tr('Wallpaper Engine не нашлась')
        try:
            folder = wengine.make_folder(engine, self.saved.id, self.saved.wall(), workshop.cover(self.saved))
        except wengine.Broken:
            return tr('запись об этих обоях в Wallpaper Engine испорчена. Вернись назад и поставь обои ещё раз')
        except OSError as e:
            log.exception('проект не записался')
            return tr('не могу записать обои в папку {}: {}', 'Wallpaper Engine', e.strerror or e)

        def run():
            shown = wengine.show(engine, folder)
            self.tell('engine', '' if shown else tr('окно Wallpaper Engine не открылось. Щёлкни два раза по её значку у часов'))
            if shown:
                workshop.lead(engine, lambda: self.led is run)
        self.led = run                                 # нажали ещё раз или ушли с листа: прежние подсказки уже не нужны
        threading.Thread(target=run, daemon=True).start()
        return ''

    # --- знакомство ---

    @for_page
    def enter(self):
        """Лист Б: открыть выбранный чат и ждать, пока человек в него войдёт. Как идут дела, говорят новости chat."""
        self.give_up()                                 # передумал и нажал на другой чат
        if self.closed:
            return

        def tell(news):
            self.tell('chat', {'is': 'trouble' if news['question'] else news['hint'], 'why': news['question']})
        job = Job(tell)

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
        self.start(job, run)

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
            job.over.wait(10)

    # --- работа, которая идёт долго ---

    def work(self, fn, at=''):
        """Долгая работа в своём потоке, одна за раз. fn(job) возвращает готовые обои (можно вместе со словарём для листа),
        картинку для них или, если обои остались прежними, один словарь. at: на какой лист потом вернуться."""
        if self.job or self.closed:
            return

        def tell(news):
            self.tell('work', news)
            if news['question']:
                self.window.call()
        self.maker.keep_chat = False
        job, self.back = Job(tell), None

        def run():
            trouble, done, more = '', False, {'at': at}
            try:
                made = fn(job)
                if isinstance(made, tuple):            # обои и новости о них для листа
                    made, news = made
                    more |= news
                if isinstance(made, dict):
                    more |= made
                elif isinstance(made, Draft):          # своя картинка ждёт слов для чата
                    self.saved, self.tab = None, 'web' if made.own else 'chat'
                    self.drafts['own' if made.own else 'chat'] = made
                else:
                    self.saved, self.drafts = made, {'chat': None, 'own': None}
                    more |= self.unsure(more.pop('doubt', []))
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
        self.start(job, run)

    def start(self, job, run):
        """Работа пошла в своём потоке. Остановить её могут раньше, чем он проснётся, поэтому ждут не поток, а job.over."""
        def whole():
            try:
                run()
            finally:
                job.over.set()
        self.job = job
        threading.Thread(target=whole, daemon=True).start()

    def finish(self):
        """Окно закрыли. Работу останавливаем и ждём, пока она уберёт за собой невидимый браузер и его папку. Просьбы, которые уже
        пришли, например последний сдвиг ползунка, доделываем: их успели нажать раньше крестика."""
        self.send, self.closed = lambda text: None, True
        self.gallery.watch([])                         # иначе программа ещё жила бы, пока не докачает все картинки листа
        self.give_up()
        self.jobs.put(None)
        self.worker.join(20)
        self.give_up()                                 # и ту, что началась в этот самый миг
        self.library.settle()
        wengine.Calm.stop()
        if self.maker.talk:
            self.maker.talk.close()                    # окно чата открывали мы, поэтому и закрываем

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
    def keep_chat(self):
        """Оставить окно чата открытым после проверки этой работы."""
        if self.job:
            self.maker.keep_chat = True
        return bool(self.job)

    @for_page
    def close_chat(self):
        """Закрыть пристыкованное окно чата и вернуть широкий вид."""
        if not self.job:
            self.maker.close_chat()
        return self.chat_open()

    @for_page
    def reopen_chat(self):
        """Открыть сохранённый разговор текущих обоев рядом с окном. Возвращает чаты: выбран теперь тот, где шёл разговор."""
        saved = self.saved
        found = self._saved_talk(saved)
        if self.job or not found:
            return
        chat_id, url = found
        if chat_id in CHATS or chat_id == OTHER:
            self.library.choose(chat=chat_id)
        self.work(lambda job: self.maker.reopen(job, saved, url))
        return self.chats()

    @for_page
    def drop(self, files, what='', way='own'):
        """Человек перетащил или выбрал файл. Пока ждём ответ, он и может быть ответом. Иначе готовые обои открываем, а
        картинку оживляем. what: что он о ней написал. way: own сразу и без интернета, web через чат."""
        path = next((p for f in files if isinstance(f, str) and f.lower().endswith(HTML + IMAGES)
                     for p in [single.local_file(f)] if p), None)
        if not path:
            return
        if self.job:
            self.job.give(path)
        elif path.suffix.lower() in HTML:
            self.work(lambda job: self.maker.file(job, path))
        elif way == 'web':
            self.work(lambda job: self.maker.attach(path, str(what).strip()))
        else:
            self.tab = 'own'
            self.work(lambda job: self.maker.picture(job, path, str(what).strip(), self.placed))

    def placed(self, draft):
        """Картинку человека уже можно показать: она видна за шагами, пока программа её рассматривает."""
        self.tell('picture', self.sketch('own', draft)['picture'])

    # --- «Взять готовую» ---

    @for_page
    def find(self, turn, what='', topic='', alive=(), free=True):
        """Искать картинки в открытых собраниях. Находки придут новостями finds с этим номером turn, а за ними preview и alive."""
        self.gallery.find(str(what)[:200], str(topic), [str(x) for x in alive], bool(free), int(turn))

    @for_page
    def more(self):
        threading.Thread(target=self.gallery.more, daemon=True).start()

    @for_page
    def visible(self, keys):
        """Эти карточки сейчас на экране: смотрим, что на них оживёт. Лист закрыли: пустой список, и качать для него больше нечего."""
        self.gallery.watch([str(key) for key in keys])

    @for_page
    def take(self, key):
        """Взять эту картинку и оживить её."""
        if key in self.gallery.found:
            self.tab = 'own'
            self.work(lambda job: self.maker.take(job, self.gallery, key, self.placed), 'find')

    @for_page
    def origin(self, key=''):
        """Открыть в браузере страницу, откуда картинка: на карточке или у нынешних обоев."""
        found = self.gallery.found.get(key) if key else None
        page = found.page if found else ('' if key else self.saved.source.get('page', '') if self.saved else '')
        if not isinstance(page, str) or len(page) > 2000:
            return
        try:
            proper(page)
        except Silence:
            return
        webbrowser.open(page)

    @for_page
    def pixabay(self, key):
        """Человек вписал свой ключ Pixabay. Пусто: убрал. Возвращает, подошёл ли он."""
        key = str(key).strip()
        if key and not self.gallery.good(key):
            return False
        self.library.choose(pixabay=key)
        return True

    @for_page
    def pixabay_page(self):
        """Где Pixabay выдаёт ключ: на этой странице он виден, если войти."""
        webbrowser.open('https://pixabay.com/api/docs/#api_search_images')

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
        if int(n) in draft.numbers:
            draft.current = int(n)
        return self.sheet()

    @for_page
    def animate(self, tab, what):
        draft, self.tab = self.drafts['chat' if tab == 'chat' else 'own'], tab
        self.work(lambda job: self.maker.animate(job, draft, str(what).strip(), tab))

    @for_page
    def add(self, name):
        """«Добавить» снег, дождь, туман: движение ложится прямо в нынешнюю версию."""
        if self.saved and not self.job:
            self.saved.grow(str(name))
        return self.sheet()

    @for_page
    def tweak(self, what):
        """«Что изменить?» без интернета: понимаем только простые слова. Сделанное ложится новой версией. rest: в просьбе
        осталось то, что умеет только чат. nowhere: кусок просьбы, которому на этой картинке нет места."""
        saved, what = self.saved, str(what).strip()
        if not saved or self.job or not saved.version().own:
            return self.sheet()
        with hear.Ear() as ear:
            plan = wishes.change(what, saved, ear)
        self.make(what, plan)
        return self.sheet() | {'tweaked': bool(plan.steps), 'rest': plan.more, 'nowhere': plan.nowhere[:1]} | self.unsure(plan.doubt)

    def make(self, what, plan):
        if plan.steps:
            self.back = None
            self.saved.twin(what)
            for do, *about in plan.steps:
                getattr(self.saved, do)(*about)

    def unsure(self, doubt):
        """Модель не уверена, что значит эта просьба: предложим похожее. doubt: из wishes.Plan."""
        self.doubt = {'words': doubt[0][0], 'kinds': doubt[0][1], 'wall': self.saved.id, 'base': self.saved.current, 'tried': 0} if doubt else None
        return {'doubt': self.alike('')} if doubt else {}

    def alike(self, chosen):
        names = [(kind, wishes.MEANS.get(kind, (kind,))[0]) for kind in self.doubt['kinds']]
        return {'words': self.doubt['words'], 'kinds': [{'id': kind, 'name': tr(scene.KINDS[own][0]), 'on': kind == chosen} for kind, own in names]}

    @for_page
    def meant(self, kind):
        """Человек выбрал, на что похожа его просьба. Нажал на другое: первая проба уходит, на её месте будет новая."""
        saved, doubt = self.saved, self.doubt
        if not saved or self.job or not doubt or doubt['wall'] != saved.id or kind not in doubt['kinds']:
            return self.sheet()
        if doubt['tried'] and doubt['tried'] == saved.current:
            saved.drop([doubt['tried']], self.library.away)
        if any(v.n == doubt['base'] for v in saved.versions):
            saved.pick(doubt['base'])
        self.make(doubt['words'], wishes.change(doubt['words'], saved, lambda words: [(kind, 1)]))
        doubt['tried'] = saved.current if saved.current != doubt['base'] else 0
        return self.sheet() | {'doubt': self.alike(kind)}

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
    def places(self, to=None):
        """Лист 6: какие программы для обоев стоят и где обои включатся. to: какие человек отметил, None: лист только открылся.
        choice: где включать, решает он сам, и если on пустое, пора спросить."""
        found = export.places()
        to = export.marked(found, self.library.choices['to']) if to is None else [p.id for p in found if p.id in to]
        on, choice = export.where([p for p in found if p.id in to], self.library.choices['show_in'])
        return {'places': [{'id': p.id, 'name': p.name, 'running': p.running, 'ready': p.ready} for p in found], 'to': to,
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

    def _open_given(self, path):
        """Открыть локальный файл из второго запуска программы, не вмешиваясь в текущую работу с чатом."""
        if self.job or self.closed:
            return
        if path.suffix.lower() in HTML:
            self.work(lambda job: self.maker.file(job, path))
        else:
            self.tab = 'own'
            self.work(lambda job: self.maker.picture(job, path, '', self.placed))

    def given(self, path):
        """Программу запустили ещё раз с файлом: открываем его здесь, только если он локальный и сейчас нет активной работы."""
        safe = single.local_file(path)
        if not safe or not str(safe).lower().endswith(HTML + IMAGES):
            return
        self.jobs.put((0, self._open_given, [safe]))

    # --- обновления ---

    @at_once
    def check_updates(self):
        """Проверить последнюю версию на GitHub Releases вручную (в отдельном потоке, чтобы не тормозить окно)."""
        if self.closed:
            return False
        with self._upd_lock:
            if self._upd_busy:
                return False
            self._upd_busy = True

        def run():
            try:
                result = updates.check(__version__)
            except Exception:
                log.exception('проверка обновлений сорвалась')
                result = {'status': 'error', 'current': __version__, 'url': updates.RELEASES_URL}
            finally:
                with self._upd_lock:
                    self._upd_busy = False
            if not self.closed:
                self.tell('updates', result)
        threading.Thread(target=run, daemon=True).start()
        return True

    @for_page
    def open_updates(self, url=''):
        """Открыть страницу релизов AnimatedWall в браузере (строго проверенный адрес GitHub)."""
        target = updates.RELEASES_URL if not url else updates.safe_release_url(url)
        if target:
            webbrowser.open(target)

    # --- окно ---

    @at_once
    def minimize(self):
        self.window.minimize()

    @at_once
    def maximize(self):
        self.window.maximize()

    @at_once
    def close(self):
        self.window.close()

    @at_once
    def fullscreen(self, on):
        self.window.fullscreen(bool(on))
