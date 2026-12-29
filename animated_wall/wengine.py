"""Экспорт в Wallpaper Engine: найти программу, собрать папку проекта, включить.

project.json пишем строго по справке Wallpaper Engine: за неверные вид, жанр и возраст при публикации блокируют аккаунт
Steam. Поля version, workshopid и workshopurl принадлежат самой программе, их не трогаем. Поле preview по справке пишет
тоже она, когда человек публикует обои. Но до этого в её библиотеке вместо обоев пустая картинка, поэтому кладём свою, в
том же виде и под тем же именем. Как только человек сделал в редакторе другую, больше к ней не прикасаемся.
"""
import json
import math
import os
import re
import shutil
import subprocess
import threading
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

from . import desktop, files
from .cage import for_engine, frames
from .processes import find_process
from .wall import protected, with_head
from .winapi import user32

GENRES = ('Abstract', 'Animal', 'Anime', 'Cartoon', 'CGI', 'Cyberpunk', 'Fantasy', 'Game', 'Girls', 'Guys',
          'Landscape', 'Medieval', 'Memes', 'MMD', 'Music', 'Nature', 'Pixel art', 'Relaxing', 'Retro', 'Sci-Fi',
          'Sports', 'Technology', 'Television', 'Vehicle', 'Unspecified')
RATINGS = ('Everyone', 'Questionable', 'Mature')
OWN_KEYS = {'volume', 'rate', 'alignment', 'alignmentposition', 'alignmentx', 'alignmenty', 'alignmentz',
            'cameraparallax', 'schemecolor', 'audioprocessing', 'alignmentfliph'}      # заняты самой программой
KINDS = {'slider': 'slider', 'color': 'color', 'checkbox': 'bool'}
ADAPTER = Path(__file__).with_name('adapter.js')
PREVIEW, OURS = 'preview.jpg', b'Animated Wall'          # картинка обоев для библиотеки и пометка внутри неё: она наша
STEAM_ID = '431960'
OPENING, AGAIN = 25, 4                                 # столько секунд ждём её окно, и через столько просим ещё раз
BUSY = 2                                               # столько ждём project.json, если его как раз записывает она сама
KEPT = re.compile(r'"(version|workshopid|workshopurl|visibility|preview)"\s*:\s*("(?:[^"\\\x00-\x1f]|\\/)*"|0|[1-9]\d*)')      # что спасаем из испорченного


class Broken(Exception):
    """project.json испорчен, и номера предмета в Мастерской в нём не видно. Записать новый можно только с согласия человека."""


@dataclass
class Engine:
    folder: Path                  # steamapps\common\wallpaper_engine
    exe: Path | None              # wallpaper64.exe; None: поставлена, но ни разу не запускалась


def steam_libraries():
    """Все папки библиотек Steam: основная и те, что перечислены в libraryfolders.vdf."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as key:
            main = Path(winreg.QueryValueEx(key, 'SteamPath')[0])
    except OSError:
        return []
    found = [main]
    try:
        text = (main / 'steamapps' / 'libraryfolders.vdf').read_text(encoding='utf-8', errors='replace')
        found += [Path(p.replace('\\\\', '\\')) for p in re.findall(r'"path"\s+"([^"]+)"', text)]
    except OSError:
        pass
    return list(dict.fromkeys(p.resolve() for p in found))


def find():
    """Wallpaper Engine на этом компьютере или None. Одна папка ещё ничего не значит: после удаления в ней остаются
    старые настройки, поэтому смотрим на файл программы."""
    for library in steam_libraries():
        folder = library / 'steamapps' / 'common' / 'wallpaper_engine'
        if (folder / 'wallpaper64.exe').is_file():
            return Engine(folder, folder / 'wallpaper64.exe')
        if (folder / 'distribution' / 'wallpaper64.exe').is_file():
            return Engine(folder, None)
    return None


def running():
    return bool(find_process('wallpaper64.exe') or find_process('wallpaper32.exe'))


# --- project.json ---

def keys_for(settings):
    """{настройка обоев: имя в Wallpaper Engine}. Там можно только маленькие буквы, цифры и подчёркивание."""
    out, used = {}, set(OWN_KEYS)
    for s in settings:
        key = re.sub(r'[^a-z0-9_]', '', s.name.lower()) or 'setting'
        if key in OWN_KEYS or key.startswith(('wec_', 'wcc_')):
            key = 'aw' + key
        base, n = key, 2
        while key in used:
            key, n = f'{base}{n}', n + 1
        used.add(key)
        out[s.name] = key
    return out


def decimals(*numbers):
    """Сколько знаков после запятой нужно этим числам, от 0 до 3: больше Wallpaper Engine не умеет."""
    most = 0
    for n in numbers:
        text = f'{n:.3f}'.rstrip('0')
        most = max(most, len(text) - text.index('.') - 1)
    return most


def engine_color(value):
    """#F4F1E0 в вид Wallpaper Engine: три числа от 0 до 1 через пробел."""
    return ' '.join(f'{int(value[i:i + 2], 16) / 255:.5f}'.rstrip('0').rstrip('.') for i in (1, 3, 5))


def properties(settings):
    out = {}
    keys = keys_for(settings)
    for i, s in enumerate(settings):
        p = {'order': 100 + i, 'text': s.text, 'type': KINDS[s.type]}
        if s.type == 'slider':
            n = decimals(s.min, s.max, s.step, s.value)
            p.update(min=s.min, max=s.max, value=s.value, fraction=n > 0)
            if n:
                p.update(precision=n + 1, step=float(f'1e-{n}'))
        else:
            p['value'] = engine_color(s.value) if s.type == 'color' else bool(s.value)
        out[keys[s.name]] = p
    return out


def project(wall, old=None):
    """Содержимое project.json. old: прежний файл, если обои уже ставили: чужие для нас поля сохраняем."""
    if wall.genre not in GENRES or wall.rating not in RATINGS:
        raise ValueError('такого жанра или возраста в Wallpaper Engine нет')
    out = {'type': 'web', 'file': 'index.html', **(old or {})}
    general = dict(out.get('general') or {})
    props = properties(wall.settings)
    if 'schemecolor' in (general.get('properties') or {}):
        props['schemecolor'] = general['properties']['schemecolor']
    general['properties'] = props
    general['supportsaudioprocessing'] = listens(wall) or bool(general.get('supportsaudioprocessing'))       # включил человек: не трогаем
    out.update(title=wall.title[:128], description=wall.description, tags=[wall.genre], contentrating=wall.rating, general=general)
    if wall.rating == 'Everyone':
        out.update(ratingsex='none', ratingviolence='none')
    return out


def listens(wall):
    """Обои слушают музыку."""
    return 'livelyAudioListener' in wall.html


def page(wall):
    """index.html для Wallpaper Engine: запрет на сеть, переходник, потом сами обои. Код от ИИ заперт."""
    keys = keys_for(wall.settings)
    names = {keys[s.name]: [s.name, s.type] for s in wall.settings}
    code = ADAPTER.read_text(encoding='utf-8')
    code = code.replace('/*NAMES*/{}', json.dumps(names, ensure_ascii=True))
    code = code.replace('/*AUDIO*/false', 'true' if listens(wall) else 'false')
    if not wall.own:
        return for_engine(wall.html, code.replace('/*FOREIGN*/false', 'true'), wall.background)
    return protected(with_head(wall.html, f'{frames(30)}<script>\n{code}</script>\n'))


def folder(engine, name):
    """Где среди проектов человека лежат обои с таким именем папки."""
    text = str(name)
    if not text or Path(text).name != text or text in ('.', '..'):
        raise ValueError(f'недопустимое имя папки проекта: {name}')
    return engine.folder / 'projects' / 'myprojects' / text


def _safe_preview(place, raw):
    """Проверить, что путь к preview из project.json лежит строго внутри папки проекта place."""
    text = str(raw or PREVIEW)
    if text.startswith(('\\\\', '//')) or Path(text).is_absolute():
        return None
    try:
        target = (place / text).resolve()
        if not target.is_relative_to(place.resolve()):
            return None
        return target
    except OSError:
        return None


def ours(path):
    """Эту картинку можно менять: её положили мы, а не человек в редакторе. Или её ещё нет."""
    from PIL import Image
    try:
        with Image.open(path) as image:
            return image.info.get('comment') == OURS
    except OSError:
        return True


def record(place, anew=False):
    """Поля прежнего project.json. None: этих обоев здесь ещё не было. Файл пишет и сама Wallpaper Engine: занят или записан
    наполовину, немного ждём. Так и остался испорченным: спасаем из него хотя бы номер предмета в Мастерской."""
    path, end = place / 'project.json', time.monotonic() + (0 if anew else BUSY)
    while True:
        try:
            old = json.loads(path.read_text(encoding='utf-8-sig'))
            if isinstance(old, dict):
                return old
        except FileNotFoundError:
            return None
        except OSError:
            if time.monotonic() > end:
                raise
        except ValueError:
            pass
        if time.monotonic() > end:
            break
        time.sleep(0.2)
    kept = {name: json.loads(value) for name, value in KEPT.findall(path.read_text(encoding='utf-8', errors='replace'))}
    if 'workshopid' not in kept and not anew:
        raise Broken(path)
    return kept


def make_folder(engine, name, wall, cover=None, anew=False):
    """Папка обоев среди проектов человека. Повторный вызов обновляет ту же папку. cover: картинка для библиотеки, файл от
    workshop.cover(). anew: прежний project.json испорчен, и человек согласился на новый."""
    place = folder(engine, name)
    place.mkdir(parents=True, exist_ok=True)
    old = record(place, anew)
    files.write_text(place / 'index.html', page(wall))
    files.copy_background(wall.background if wall.own else None, place)                # у обоев от чата фон внутри страницы
    about = project(wall, old)
    preview_path = _safe_preview(place, about.get('preview'))
    if preview_path is None:
        about['preview'] = PREVIEW
        preview_path = place / PREVIEW
    if cover and ours(preview_path):
        shutil.copyfile(cover, place / PREVIEW)
        about['preview'] = PREVIEW
    files.write_json(place / 'project.json', about)
    return place


# --- команды ---

def send(engine, line):
    """Отправить команду и не ждать: закрытую Wallpaper Engine такая команда запускает, и тогда она не кончается. line:
    строкой, как в справке. Списком нельзя: Python дописал бы к кавычкам внутри JSON косые черты."""
    if any(c in line for c in ('\x00', '\r', '\n')):
        raise ValueError('недопустимые символы в команде Wallpaper Engine')
    subprocess.Popen(f'"{engine.exe}" -control {line}', executable=str(engine.exe), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x00000008, close_fds=True)


def command(engine, *args, wait=15):
    """Команда, которая что-то отвечает. Дольше wait секунд не ждём. Возвращает ответ."""
    proc = subprocess.Popen([str(engine.exe), '-control', *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=0x00000008, close_fds=True)
    try:
        out = proc.communicate(timeout=wait)[0]
        return out.decode('utf-8', 'replace').strip()
    except subprocess.TimeoutExpired:
        return None


def turn_on(engine, folder):
    """Поставить обои на главный монитор."""
    subprocess.Popen([str(engine.exe), '-control', 'openWallpaper', '-file', str(folder / 'project.json')],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x00000008, close_fds=True)


SAFE_KEY = re.compile(r'^[a-z0-9_]+$')
SAFE_COLOR = re.compile(r'^\d+(?:\.\d+)? \d+(?:\.\d+)? \d+(?:\.\d+)?$')


def apply(engine, wall):
    """Передать включённым обоям нынешние значения настроек."""
    values = {}
    for name, p in properties(wall.settings).items():
        val = p['value']
        if not SAFE_KEY.fullmatch(name):
            raise ValueError(f'недопустимое имя свойства: {name}')
        if isinstance(val, bool):
            values[name] = val
        elif isinstance(val, (int, float)) and math.isfinite(val):
            values[name] = val
        elif isinstance(val, str) and SAFE_COLOR.fullmatch(val):
            values[name] = val
        else:
            raise ValueError(f'недопустимое значение свойства {name}')
    payload = json.dumps(values, ensure_ascii=True)
    if ')~END' in payload or any(c in payload for c in ('\x00', '\r', '\n')):
        raise ValueError('небезопасные данные свойств Wallpaper Engine')
    send(engine, f'applyProperties -properties RAW~({payload})~END -monitor 0')


def show(engine, folder):
    """Выбрать обои из папки folder и открыть окно Wallpaper Engine. True: оно перед человеком.

    Через Steam она запускается сразу в значок у часов, без окна. В справке команды для окна нет, -showbrowse взята из её
    собственного запускатора."""
    user32.AllowSetForegroundWindow(0xFFFFFFFF)        # окно откроет другая программа: разрешаем ей выйти вперёд
    if engine.exe:
        turn_on(engine, folder)
        wait_running()
    else:                                              # её ещё ни разу не открывали: пусть сначала поставится
        os.startfile(f'steam://rungameid/{STEAM_ID}')
    now = time.monotonic()
    end, ask = now + OPENING, now
    while now < end:
        if engine.exe and now >= ask:                  # если она только запускается, первую просьбу может не услышать
            browse(engine)
            ask = now + AGAIN
        found, editor = window()
        if found and not editor:                       # редактор мог остаться открытым с прошлого раза, а нужна библиотека
            return True
        time.sleep(0.25)
        now = time.monotonic()
    return False


def browse(engine):
    subprocess.Popen([str(engine.exe), '-showbrowse'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x00000008, close_fds=True)


def window():
    """Верхнее окно Wallpaper Engine из открытых и не свёрнутых и редактор ли это. С виду библиотека и редактор для Windows
    одинаковы, но это два процесса, и второй она запускает с ключом -window editor."""
    found = next((h for h in desktop.windows() if desktop.window_class(h) == 'WPEUI' and not user32.IsIconic(h)), 0)
    return found, bool(found) and '-window editor' in desktop.command_line(desktop.window_pid(found))


def picture(editor):
    """Окно редактора, где он показывает веб-обои. 0: такого нет."""
    found = None
    while found := user32.FindWindowExW(None, found, 'WPEUIPreview', None):
        if user32.GetWindow(found, 4) == editor and user32.FindWindowExW(found, None, 'WPEDesktopCEFWindow', None):       # GW_OWNER
            return found
    return 0


class Calm(threading.Thread):
    """Редактор остаётся живым, пока он открыт.

    Ошибка самой Wallpaper Engine, версия 2.9.74: щёлкнули мышкой по веб-обоям в просмотре редактора или закрыли там форму
    публикации, и его окно больше не нажимается. Если просмотр мышку не берёт, этого не бывает: проверено вживую. У сцен в
    просмотре работают мышкой, поэтому их не трогаем."""
    watched = {}                                       # окно редактора: кто за ним смотрит

    def __init__(self, editor):
        super().__init__(daemon=True, name='calm')
        self.editor, self.off, self.done = editor, 0, threading.Event()
        self.watched[editor] = self
        self.start()

    @classmethod
    def over(cls, editor):
        return cls.watched.get(editor) or cls(editor)

    @classmethod
    def stop(cls):
        """Наша программа закрывается: вернуть, как было."""
        for calm in [*cls.watched.values()]:
            calm.done.set()
            calm.join(1)

    def run(self):
        while user32.IsWindow(self.editor) and not self.done.is_set():
            found = picture(self.editor)
            if found != self.off:
                self.free()
                self.off = found
            if found and user32.IsWindowEnabled(found):
                user32.EnableWindow(found, False)
            self.done.wait(0.1)
        self.free()
        self.watched.pop(self.editor, None)

    def free(self):
        if self.off:
            user32.EnableWindow(self.off, True)
        self.off = 0


def current(engine):
    """Файлы обоев, которые сейчас стоят на экранах, по настройкам самой Wallpaper Engine."""
    try:
        config = json.loads((engine.folder / 'config.json').read_text(encoding='utf-8-sig'))
        screens = [user['general']['wallpaperconfig']['selectedwallpapers'] for user in config.values()
                   if isinstance(user, dict) and 'wallpaperconfig' in user.get('general', {})]
        return ' '.join(str(screen.get('file', '')) for user in screens for screen in user.values())
    except (OSError, ValueError, KeyError, AttributeError):
        return ''


def in_window(engine, folder, name, x=40, y=40, width=1280, height=720):
    """Открыть обои в отдельном окне, рабочий стол не трогая. Окно закрывает close_window()."""
    return command(engine, 'openWallpaper', '-file', str(folder / 'project.json'), '-playInWindow', name,
                   '-width', str(width), '-height', str(height), '-x', str(x), '-y', str(y))


def close_window(engine, name):
    return command(engine, 'closeWallpaper', '-location', name)


def wait_running(seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if running():
            return True
        time.sleep(0.5)
    return False
