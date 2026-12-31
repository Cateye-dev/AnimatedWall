"""Обои человека на диске. Каждая правка ложится отдельной версией, к старой можно вернуться.

%LocalAppData%\\Animated Wall\\
  settings.json                чат, язык и другие выборы человека
  walls\\<имя>\\
    wall.json                  название, описание, версии и значения настроек
    wall.old.json              прошлая такая запись: пригодится, если новая испортится
    background.jpg             фон, если он есть
    versions\\1\\index.html     сами обои, рядом их снимок cover.jpg и размытый aura.jpg для окна. У живой картинки ещё
                               markup.json: где что находится, и spares.json: какие движения можно добавить
  draft\\                     картинки, из которых обои ещё не сделали
  trash\\                     только что удалённое: пока окно открыто, его можно вернуть. back.json: что вернуть просили, но не вышло
"""
import itertools
import json
import logging
import os
import re
import shutil
import sys
import threading
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

from . import check, desktop, gallery, scene, things, wall, wengine, workshop
from .files import folder_name, swap, write_json, write_text
from .lang import tr
from .walls import Wall

log = logging.getLogger(__name__)
HOME = Path(os.environ.get('LOCALAPPDATA', '.')) / 'Animated Wall'
PORTABLE_MARKER = 'portable'
PORTABLE_DATA = 'data'
NAME = re.compile(r'[\w-]+', re.ASCII)                 # имя папки обоев: такие даёт files.folder_name


def app_dir():
    """Папка с запущенным exe (для собранной программы) или None при запуске из исходников."""
    return Path(sys.executable).resolve().parent if getattr(sys, 'frozen', False) else None


def portable_home(base=None):
    """Папка данных рядом с программой, если рядом лежит файл-маркер portable (или portable.txt). None: обычный режим."""
    folder = Path(base) if base is not None else app_dir()
    if not folder:
        return None
    if any((folder / marker).is_file() for marker in (PORTABLE_MARKER, f'{PORTABLE_MARKER}.txt')):
        return folder / PORTABLE_DATA
    return None


def default_home():
    """Папка данных по умолчанию и признак портативного режима: (Path, bool)."""
    port = portable_home()
    return (port, True) if port else (HOME, False)
BROKEN = (ValueError, KeyError, TypeError, AttributeError)                     # запись об обоях есть, но в ней не то
COVER = (960, 540)
CHOICES = {
    'met': False,                  # знакомство (листы А, Б, В) уже было
    'language': '',                # пусто: тот же, что у Windows
    'chat': 'chatgpt', 'other': '',                    # какой чат и адрес своего, если выбран «Другой»
    'claude_sends': False,         # нажимать ли Enter в Claude самим
    'auto_close_chat': True,       # закрывать ли окно браузера чата после успешной проверки ответа
    'tab': 'chat',                 # с чего начали в прошлый раз: chat из слов, web из картинки через чат, own из неё же без интернета
    'to': [],                      # в какие программы человек кладёт обои: lively и engine. Пусто: он ещё не выбирал
    'show_in': '',                 # где включать обои, когда программы для них запущены обе: lively или engine
    'pixabay': '',                 # свой ключ Pixabay, если человек его вписал
    'window': []}                  # каким человек оставил окно: левый, верхний, правый и нижний край, 1 если развёрнуто


@dataclass
class Version:
    n: int
    asked: str = ''                # что человек попросил
    about: str = ''                # что на обоях вышло, словами чата: пойдёт в описание для всех
    own: bool = False              # живая картинка на нашем движке: чужого кода в ней нет
    looked: bool = False           # что на ней движется, нашла сама программа, а не чат
    raw: bool = False              # на снимке пока сама картинка, без движения: настоящий снимок пришлёт окно
    settings: list = field(default_factory=list)       # wall.Setting, value это начальное значение
    values: dict = field(default_factory=dict)         # что человек поменял
    glow: str = '#4A3F33'          # главный цвет снимка: им светится окно вокруг просмотра

    @classmethod
    def read(cls, data):
        data = known(cls, data)
        glow = wall.color(data.get('glow')) or '#4A3F33'
        return cls(**data | {'glow': glow, 'settings': [wall.Setting(**known(wall.Setting, s)) for s in data.get('settings', [])]})

    def value(self, s):
        return self.values.get(s.name, s.value)


def known(cls, data):
    """Только те поля, которые знает эта версия программы: файл мог записать более новый выпуск."""
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in data.items() if k in names}


def fit(s, value):
    """Значение, которое эта настройка примет. ValueError: такое ей не подходит."""
    if s.type == 'checkbox':
        if not isinstance(value, bool):
            raise ValueError(f'{s.name}: нужно да или нет')
        return value
    if s.type == 'color':
        value = wall.color(value)
        if value is None:
            raise ValueError(f'{s.name}: нужен цвет вида #RRGGBB')
        return value
    value = wall.number(value)
    if value is None:
        raise ValueError(f'{s.name}: нужно число')
    return min(max(value, s.min), s.max)


def places(settings, own):
    """По чему узнать ту же настройку в новой версии. У живой картинки ползунки мест пронумерованы, а номера могли
    сдвинуться, поэтому их узнаём по подписи."""
    keys, seen = [], {}
    for s in settings:
        if own and re.fullmatch(r'fx\d+', s.name):
            seen[s.text] = seen.get(s.text, 0) + 1
            keys.append((s.text, seen[s.text]))
        else:
            keys.append(s.name)
    return keys


class Saved:
    """Одни обои в папке человека."""

    def __init__(self, folder, **about):
        self.folder = Path(folder)
        self.number = about.get('number', '')
        self.title = about.get('title', '')
        self.description = about.get('description', '')
        self.story = about.get('story', '')            # описание для Steam Workshop, если человек его поправил
        self.genre, self.rating = about.get('genre', ''), about.get('rating', 'Everyone')      # жанр пуст: угадываем по описанию
        self.chat, self.talk = about.get('chat', ''), about.get('talk', '')        # в каком чате делали и адрес разговора
        self.source = about.get('source', {})          # картинка из чужого собрания: gallery.Found.about()
        self.current = about.get('current', 0)
        self.versions = [Version.read(v) for v in about.get('versions', [])]

    @classmethod
    def read(cls, folder):
        """Обои из этой папки. Запись о них испорчена: берём прошлую, в ней нет только последней правки."""
        try:
            return cls.parse(folder, 'wall.json')
        except BROKEN:
            if not (Path(folder) / 'wall.old.json').is_file():
                raise
        return cls.parse(folder, 'wall.old.json')

    @classmethod
    def parse(cls, folder, name):
        saved = cls(folder, **json.loads((Path(folder) / name).read_text(encoding='utf-8')))
        if name != 'wall.json':                        # версию из прошлой записи могли с тех пор удалить
            saved.versions = [v for v in saved.versions if saved.place(v.n).is_dir()]
            if saved.versions and not any(v.n == saved.current for v in saved.versions):
                saved.current = saved.versions[-1].n
        saved.version()
        return saved

    @property
    def id(self):
        return self.folder.name

    def save(self):
        try:
            self.parse(self.folder, 'wall.json')
            shutil.copyfile(self.folder / 'wall.json', self.folder / 'wall.old.json')
        except OSError:
            pass                                       # обои новые, прошлой записи ещё нет
        except BROKEN:                                 # испорченной записью хорошую прошлую не заменяем
            log.warning('запись была испорчена: %s', self.folder)
        write_json(self.folder / 'wall.json', {
            'number': self.number, 'title': self.title, 'description': self.description, 'story': self.story, 'genre': self.genre,
            'rating': self.rating, 'chat': self.chat, 'talk': self.talk, 'source': self.source, 'current': self.current,
            'versions': [asdict(v) for v in self.versions]})

    # --- файлы ---

    @property
    def background(self):
        path = self.folder / wall.BACKGROUND
        return path if path.exists() else None

    def place(self, n):
        return self.folder / 'versions' / str(int(n))

    def html(self, n=None):
        html = (self.place(n or self.current) / 'index.html').read_text(encoding='utf-8')
        return scene.fresh(html) if self.version(n).own else html

    def markup(self, name='markup'):
        """Разметка, из которой собрана нынешняя живая картинка: чату для правки. {}: её не сохранили."""
        try:
            return json.loads((self.place(self.current) / f'{name}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def spares(self):
        """Что можно добавить в нынешнюю живую картинку: {effects: движения, masks: их маски, marks: они же в разметке}."""
        found = self.markup('spares')
        return found if found.get('effects') and self.version().own else {}

    def effects(self):
        """Что движется на нынешней живой картинке, по порядку настроек fx1, fx2…"""
        return scene.read(self.html())[1] if self.version().own else []

    # --- версии ---

    def version(self, n=None):
        """Версия с этим номером, без номера нынешняя."""
        n = n or self.current
        found = next((v for v in self.versions if v.n == n), None)
        if not found:
            raise KeyError(f'нет версии {n}')
        return found

    def add(self, html, settings, cover, own=False, asked='', markup=None, spares=None, **about):
        """Новая версия. То, что человек уже настроил, остаётся: правка просит изменить одно, а остальное сохранить.
        about: about, looked и raw, как в Version."""
        n = max((v.n for v in self.versions), default=0) + 1
        values = {}
        if self.versions:
            old = self.version()
            about['about'] = about.get('about') or old.about
            before = dict(zip(places(old.settings, old.own), old.settings))
            for key, s in zip(places(settings, own), settings):
                was = before.get(key)
                if was and was.type == s.type and was.name in old.values:
                    values[s.name] = fit(s, old.values[was.name])
        place = self.place(n)
        shutil.rmtree(place, ignore_errors=True)       # остаток прошлого раза: программу закрыли, пока она писала
        place.mkdir(parents=True)
        write_text(place / 'index.html', html)
        if markup:
            write_json(place / 'markup.json', markup)
        if spares:
            write_json(place / 'spares.json', spares)
        v = Version(n, asked, own=own, settings=settings, values=values, **about)
        if cover:
            v.glow = save_cover(cover, place)
        self.versions.append(v)
        self.current = n
        self.save()
        return v

    def offers(self):
        """Что можно добавить кнопкой: сначала то, что бывает в таком месте, потом вещи, которых на картинке не было."""
        effects, spares = self.effects(), self.spares().get('effects', [])
        if not self.version().own or len(effects) >= scene.MAX_EFFECTS:
            return []
        return [e['name'] for e in spares if not e.get('still')] + [tr(things.NAMES[kind]) for kind in things.offers([*effects, *spares])]

    def grow(self, name):
        """Добавить движение с этой подписью прямо в нынешнюю версию: отдельная ради одного нажатия не нужна."""
        if name not in self.offers():
            raise KeyError(f'нечего добавить: {name}')
        spares = self.spares()
        names = [e['name'] for e in spares.get('effects', [])]
        if name not in names:
            self.plant(next(kind for kind, own in things.NAMES.items() if tr(own) == name))
            return
        title, effects, masks = scene.read(self.html())
        i, rest = names.index(name), [k for k in range(len(names)) if names[k] != name]
        self.redo(title, [*effects, spares['effects'][i]], [spares['marks'][i]],
                  scene.strip((masks, len(effects), range(len(effects))), (spares['masks'], len(names), [i])), scene.only(spares, rest))

    def plant(self, kind, text=''):
        """Добавить вещь, которой на картинке не было. text: что человек о ней сказал."""
        title, effects, masks = scene.read(self.html())
        spares = self.spares()
        more = spares.get('effects', [])
        if len(effects) >= scene.MAX_EFFECTS:
            raise KeyError(f'некуда добавить: {kind}')
        e = things.make(kind, text, {x['name'] for x in [*effects, *more]})
        from PIL import Image
        with Image.open(self.background) as picture:
            size = picture.size
        marks = self.markup().get('effects', [])
        marks = marks if len(marks) == len(effects) else [{}] * len(effects)
        now, marks, masks = scene.plant([(e, things.where(kind, text, [*effects, *more]))], effects, marks, masks, size,
                                        (more, spares.get('marks', []), spares.get('masks', '')))
        self.redo(title, now, marks[-1:], masks)

    def tune(self, i, changed):
        """Человек поправил вещь словами: другой цвет, крупнее, в другую сторону. i: которое это движение по счёту."""
        title, effects, masks = scene.read(self.html())
        effects[i] = effects[i] | changed
        markup = self.markup()
        if len(markup.get('effects', [])) == len(effects):
            markup['effects'][i] = markup['effects'][i] | changed
            write_json(self.place(self.current) / 'markup.json', markup)
        self.redo(title, effects, [], masks)

    def redo(self, title, effects, marks, masks, spares=None):
        """Собрать нынешнюю версию заново из этих движений. marks: разметка новых, spares: что ещё можно добавить, если это изменилось."""
        v = self.version()
        depth = scene.read_depth(self.html()) if (self.place(v.n) / 'index.html').is_file() else None
        html = scene.page(title, effects, masks, about=v.about, depth=depth)
        _, settings = check.check_text(wall.Answer(html, own=True))
        markup, place = self.markup(), self.place(v.n)
        if markup and marks:
            write_json(place / 'markup.json', {**markup, 'effects': [*markup['effects'], *marks]})
        write_text(place / 'index.html', html)
        if spares is not None:
            write_json(place / 'spares.json', spares)
        v.settings, v.raw = settings.items, True
        self.save()

    def twin(self, asked):
        """Копия нынешней версии: просьбу выполним в ней, а прежняя останется."""
        old, n = self.version(), max(v.n for v in self.versions) + 1
        shutil.rmtree(self.place(n), ignore_errors=True)
        shutil.copytree(self.place(old.n), self.place(n))
        self.versions.append(replace(old, n=n, asked=asked, raw=True, settings=[replace(s) for s in old.settings], values=dict(old.values)))
        self.current = n
        self.save()

    def drop(self, numbers, away):
        """Удалить версии с этими номерами. away: Library.away. Возвращает функцию, которая вернёт их назад."""
        versions, current = self.versions, self.current
        gone = [v for v in versions if v.n in numbers]
        back = away([self.place(v.n) for v in gone], [asdict(v) for v in gone])
        self.versions = [v for v in versions if v.n not in numbers]
        if current in numbers:                         # удалили ту, что на экране: покажем соседнюю
            self.current = max((v.n for v in self.versions if v.n < current), default=self.versions[0].n)
        self.save()

        def undo():
            done = back()
            self.versions = [v for v in versions if v in self.versions or self.place(v.n).is_dir()]
            self.current = current if done else self.current
            self.save()
            return done
        return undo

    def snap(self, image):
        """Снимок нынешней версии из окна: с движением и с тем, что человек настроил."""
        v = self.version()
        v.glow, v.raw = save_cover(image, self.place(v.n)), False
        self.save()

    def pick(self, n):
        self.current = self.version(n).n
        self.save()

    def put(self, name, value):
        """Человек сдвинул ползунок или вписал число. Возвращает значение, которое правда записано."""
        v = self.version()
        s = next((s for s in v.settings if s.name == name), None)
        if not s:
            raise KeyError(f'нет настройки {name}')
        value = fit(s, value)
        v.values.pop(name, None)
        if value != s.value:
            v.values[name] = value
        self.save()
        return value

    def cover(self):
        """Снимок нынешней версии (PIL.Image)."""
        from PIL import Image
        try:
            with Image.open(self.place(self.current) / 'cover.jpg') as image:
                return image.convert('RGB')
        except OSError:                                # снимок стёрли: обложкой будет ровный цвет обоев
            return Image.new('RGB', COVER, self.version().glow)

    def wall(self):
        """Нынешняя версия для экспорта: начальные значения такие, какие выбрал человек."""
        v = self.version()
        return Wall(self.number, self.title, self.html(), [replace(s, value=v.value(s)) for s in v.settings], self.told(), self.background,
                    self.genre or workshop.guess(f'{self.title}. {self.description}. {v.about}'), self.rating, v.own, self.source.get('author', ''), self.source.get('licence', ''))

    def told(self):
        """Описание для всех. Автора чужой картинки и лицензию называем всегда, даже если человек написал своё или стёр их строки."""
        about = self.version().about
        if not self.source:
            return self.story or workshop.story(about)
        text = self.story or about.strip()
        return '\n\n'.join(x for x in (text, gallery.credit(self.source, text)) if x)

    def tell(self, name, value):
        """Человек поправил то, что увидят в Steam Workshop. False: так нельзя, осталось прежнее."""
        value = str(value).strip()
        good = {'title': 0 < len(value) <= workshop.LONGEST['title'], 'story': len(value) <= workshop.LONGEST['story'],
                'genre': value in wengine.GENRES, 'rating': value in wengine.RATINGS}
        if not good.get(name):
            return False
        setattr(self, name, value)
        self.save()
        return True


def save_cover(image, folder):
    """Снимок обоев для списка версий и его размытая копия: из неё окно берёт мягкий свет вокруг просмотра. Возвращает
    главный цвет снимка."""
    from PIL import Image, ImageFilter
    cover = image.convert('RGB')
    cover.thumbnail(COVER, Image.LANCZOS)
    cover.save(Path(folder) / 'cover.jpg', 'JPEG', quality=88)
    small = cover.resize((96, 54), Image.BOX)
    small.filter(ImageFilter.GaussianBlur(7)).save(Path(folder) / 'aura.jpg', 'JPEG', quality=90)
    points = small.resize((32, 18), Image.BOX)
    points = [points.getpixel((x, y)) for y in range(points.height) for x in range(points.width)]
    points.sort(key=lambda p: (max(p) - min(p)) * 1.5 + max(p), reverse=True)      # самые яркие и цветные
    best = points[:len(points) // 6]
    return '#' + ''.join(f'{round(sum(p[i] for p in best) / len(best)):02X}' for i in range(3))


def move(place, to):
    """Перенести папку. False: не вышло, её так и держит другая программа."""
    try:
        swap(place, to)
        return True
    except OSError:
        log.warning('не переносится %s', place, exc_info=True)
        return False


class Library:
    def __init__(self, home=HOME, alone=True):
        """alone: эту папку держим только мы. Иначе в корзине лежит то, что ещё может вернуть другое наше окно: её не трогаем."""
        self.home, self.alone = Path(home), alone
        self.walls = self.home / 'walls'
        self.choices, self.writing = dict(CHOICES), threading.Lock()
        self._foreign_pixabay = ''                     # DPAPI-ключ с другого ПК (портативная папка на флешке): не затираем случайно
        migrate_key = False
        try:
            saved = json.loads((self.home / 'settings.json').read_text(encoding='utf-8'))
            self.choices.update({k: v for k, v in saved.items() if k in CHOICES and type(v) is type(CHOICES[k])})
            raw_key = self.choices['pixabay']
            if raw_key:
                migrate_key = not raw_key.startswith(desktop.DPAPI_PREFIX)
                decoded = desktop.unprotect_secret(raw_key)
                if not decoded and raw_key.startswith(desktop.DPAPI_PREFIX):
                    self._foreign_pixabay = raw_key
                self.choices['pixabay'] = decoded
        except (OSError, ValueError, AttributeError):
            pass                                       # первого запуска ещё не было или файл испорчен: берём обычное
        if migrate_key and self.choices['pixabay'] and self.alone:
            try:
                self.choose()
            except OSError:
                pass

    def choose(self, **changed):
        with self.writing:                             # место окна записывает поток окна, всё остальное поток просьб
            if 'pixabay' in changed:
                self._foreign_pixabay = ''             # человек сам задал или явно убрал ключ
            self.choices.update(changed)
            self.home.mkdir(parents=True, exist_ok=True)
            disk = dict(self.choices)
            if disk['pixabay']:
                disk['pixabay'] = desktop.protect_secret(disk['pixabay'])
            elif self._foreign_pixabay:
                disk['pixabay'] = self._foreign_pixabay
            write_json(self.home / 'settings.json', disk)

    def new(self, *what, **about):
        with self.fresh(*what, **about) as saved:
            return saved

    @contextmanager
    def fresh(self, title, number, background=None, **about):
        """Папка под новые обои, пока их складывают. background: уже сохранённая картинка, копируем её к обоям. Сорвалось: пустой
        папки не остаётся, стереть её потом было бы некому."""
        folder, number = self.free(title, number)
        folder.mkdir(parents=True)
        try:
            if background:
                shutil.copyfile(background, folder / wall.BACKGROUND)
            yield Saved(folder, number=number, title=title, **about)
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def free(self, title, number):
        """Папка, которой ещё нет, и её номер. Тот же файл открыли второй раз: это другие обои, прежние не трогаем."""
        while (self.walls / folder_name(title, number)).exists():
            number = wall.new_number()
        return self.walls / folder_name(title, number), number

    def open(self, name):
        """Обои по имени папки. Имя приходит со страницы окна, поэтому берём только то, что лежит прямо в walls."""
        folder = self.walls / str(name)
        if not NAME.fullmatch(str(name)) or not (folder / 'wall.json').is_file():
            raise KeyError(f'нет обоев {name}')
        return Saved.read(folder)

    # --- удаление ---

    def away(self, places, versions=()):
        """Убрать эти папки с глаз. Возвращает функцию, которая положит их обратно. True: вернулись все. Нет: её можно позвать ещё раз.
        versions: записи о версиях, если это их папки. Прошлое удалённое стираем насовсем."""
        self.empty()
        trash, moved = self.home / 'trash', []
        trash.mkdir(parents=True, exist_ok=True)
        spots = (trash / str(n) for n in itertools.count() if not (trash / str(n)).exists())
        for place, version in itertools.zip_longest(places, versions):
            kept = next(spots)
            if move(place, kept):
                moved.append((place, kept, version))

        def back():
            mine = {kept.name for _, kept, _ in moved}
            moved[:] = [(place, kept, version) for place, kept, version in moved if not move(kept, place)]
            self.owe([one for one in self.owed() if one['kept'] not in mine]
                     + [{'kept': kept.name, 'place': place.relative_to(self.home).as_posix(), 'version': version} for place, kept, version in moved])
            return not moved
        return back

    def owed(self):
        """Что человек просил вернуть, а другая программа не отдала."""
        try:
            data = json.loads((self.home / 'trash' / 'back.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return []
        if not isinstance(data, list):
            return []
        return [one for one in data if isinstance(one, dict) and isinstance(one.get('kept'), str) and isinstance(one.get('place'), str) and 'version' in one]

    def owe(self, those):
        """Запомнить долг на диске: программу могут закрыть раньше, чем он вернётся."""
        if those:
            write_json(self.home / 'trash' / 'back.json', those)
        else:
            (self.home / 'trash' / 'back.json').unlink(missing_ok=True)

    def empty(self):
        """Стереть удалённое насовсем, кроме того, что человек просил вернуть."""
        if not self.alone:
            return
        trash, owed = self.home / 'trash', {one['kept'] for one in self.owed() if NAME.fullmatch(one['kept'])}
        for place in trash.iterdir() if owed else ():
            if place.is_dir() and place.name not in owed:
                shutil.rmtree(place, ignore_errors=True)
        if not owed:
            shutil.rmtree(trash, ignore_errors=True)

    def _safe_debt(self, one):
        """Проверить, что запись в back.json не выходит за пределы trash/ и walls/. None: подозрительная запись."""
        kept_name, raw_place, version = one['kept'], one['place'], one['version']
        if not NAME.fullmatch(kept_name) or raw_place.startswith(('\\\\', '//', '/')) or Path(raw_place).is_absolute():
            return None
        trash_root, walls_root = (self.home / 'trash').resolve(), self.walls.resolve()
        kept, place = (self.home / 'trash' / kept_name).resolve(), (self.home / raw_place).resolve()
        if kept.parent != trash_root or not place.is_relative_to(walls_root) or place == walls_root:
            return None
        if version:
            if not (place.name.isdigit() and place.parent.name == 'versions' and NAME.fullmatch(place.parent.parent.name) and place.parent.parent.parent == walls_root):
                return None
        else:
            if not (place.parent == walls_root and NAME.fullmatch(place.name)):
                return None
        return kept, place, version

    def settle(self):
        """При запуске и при выходе: вернуть долги, остальное удалённое стереть."""
        if not self.alone:
            return
        left = []
        for one in self.owed():
            safe = self._safe_debt(one)
            if not safe:
                log.warning('пропущена небезопасная запись в back.json: %s', one)
                continue
            try:
                paid = self.repay(*safe)
            except (OSError, *BROKEN):
                log.warning('долг не вернулся: %s', one, exc_info=True)
                paid = False
            if not paid:
                left.append(one)
        self.owe(left)
        self.empty()

    def repay(self, kept, place, version):
        """Положить долг на место. Его успели занять: рядом, под новым номером. True: больше не должны."""
        if version:
            home = place.parent.parent
            if not home.is_dir():                      # обои этой версии с тех пор удалили
                return True
            saved, version = Saved.read(home), Version.read(version)
            if place.exists():
                version.n = max(v.n for v in saved.versions) + 1
            if not move(kept, saved.place(version.n)):
                return False
            saved.versions = sorted([*saved.versions, version], key=lambda v: v.n)
        else:
            number = Saved.read(kept).number
            if place.exists():
                place, number = self.free(Saved.read(kept).title, number)
            if not move(kept, place):
                return False
            saved = Saved.read(place)
            saved.number = number
        saved.save()
        return True

    def recent(self, limit=12):
        """Последние обои, новые первыми. Испорченные пропускаем. limit=None: все."""
        try:
            places = [p for p in self.walls.iterdir() if NAME.fullmatch(p.name) and (p / 'wall.json').is_file()]
        except OSError:
            return []
        places.sort(key=lambda p: (p / 'wall.json').stat().st_mtime, reverse=True)
        found = []
        for place in places:
            try:
                saved = Saved.read(place)
                saved.version()
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
            found.append(saved)
            if len(found) == limit:
                break
        return found
