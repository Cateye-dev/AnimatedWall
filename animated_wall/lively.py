"""Экспорт в Lively Wallpaper: найти программу, положить обои в её библиотеку, включить.

Как устроено, проверено по справке и исходному коду Lively 2.2.1 (GPL-3.0, код не копировали, только факты):
команда setwp молча пропускает папки не из библиотеки; закрытая Lively команду не выполняет, а просто запускается;
значения настроек лежат отдельной копией, поэтому после обновления обоев их надо сбросить.
"""
import ctypes
import json
import os
import subprocess
import time
import winreg
from ctypes import wintypes as W
from dataclasses import dataclass
from pathlib import Path

from . import desktop, files
from .cage import caged
from .wall import protected
from .winapi import GUID, com_method, com_release, ole32

FAMILY = '12030rocksdanister.LivelyWallpaper_97hta09mmv6hy'
PACKAGES = (r'Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages')
UNINSTALL = r'Software\Microsoft\Windows\CurrentVersion\Uninstall'
DATA = 'Lively Wallpaper'
RESET = 'lively_default_settings_reload=true'


@dataclass
class Lively:
    store: bool                   # из Microsoft Store
    exe: str                      # где лежит Lively.exe
    data: Path                    # настоящая папка данных
    library: Path                 # настоящая папка библиотеки, сюда кладём файлы
    library_name: str             # как эту папку зовёт сама Lively, это имя пишем в команде


def _store_exe():
    """Путь к Lively.exe из Microsoft Store или None."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PACKAGES) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                name = winreg.EnumKey(key, i)
                if name.startswith('12030rocksdanister.LivelyWallpaper_') and name.endswith('__97hta09mmv6hy'):
                    with winreg.OpenKey(key, name) as p:
                        exe = Path(winreg.QueryValueEx(p, 'PackageRootFolder')[0]) / 'Build' / 'Lively.exe'
                        if exe.is_file():
                            return str(exe)
    except OSError:
        pass
    return None


def _usual_exe():
    """Путь к Lively.exe, поставленной обычным установщиком, или None."""
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(root, UNINSTALL, 0, winreg.KEY_READ | view) as key:
                    for i in range(winreg.QueryInfoKey(key)[0]):
                        with winreg.OpenKey(key, winreg.EnumKey(key, i)) as p:
                            try:
                                if winreg.QueryValueEx(p, 'DisplayName')[0].startswith('Lively Wallpaper'):
                                    exe = Path(winreg.QueryValueEx(p, 'InstallLocation')[0]) / 'Lively.exe'
                                    if exe.is_file():
                                        return str(exe)
                            except OSError:
                                continue
            except OSError:
                continue
    exe = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Lively Wallpaper' / 'Lively.exe'
    return str(exe) if exe.is_file() else None


def find():
    """Lively на этом компьютере или None. Если стоят обе версии, берём ту, что запущена, иначе обычную."""
    local = Path(os.environ['LOCALAPPDATA'])
    found = []
    for store, exe in ((False, _usual_exe()), (True, _store_exe())):
        if not exe:
            continue
        # Windows прячет папку данных магазинной версии, а сама Lively об этом не знает и зовёт её коротким путём
        data = local / 'Packages' / FAMILY / 'LocalCache' / 'Local' / DATA if store else local / DATA
        short = local / DATA
        name = str(short / 'Library')
        try:                      # библиотеку могли перенести
            name = json.loads((data / 'Settings.json').read_text(encoding='utf-8-sig')).get('WallpaperDir') or name
        except (OSError, ValueError):
            pass
        library = Path(name)
        if store and library.is_relative_to(short):
            library = data / library.relative_to(short)
        found.append(Lively(store, exe, data, library, name))
    live = running_path()
    return next((x for x in found if live and os.path.normcase(x.exe) == os.path.normcase(live)),
                found[0] if found else None)


def running_path():
    """Путь запущенной Lively.exe или None. Ищем по её невидимому служебному окну среди всех процессов."""
    from .processes import find_process
    return find_process('lively.exe')


def folder(lively, name):
    """Где в библиотеке лежат обои с таким именем папки."""
    return lively.library / 'wallpapers' / name


def make_folder(lively, name, wall, cover):
    """Папка обоев в библиотеке. wall: Wall из walls.py. Повторный вызов обновляет ту же папку."""
    place = folder(lively, name)
    place.mkdir(parents=True, exist_ok=True)
    files.write_text(place / 'index.html', protected(wall.html) if wall.own else caged(wall.html))
    files.write_json(place / 'LivelyProperties.json', {s.name: s.lively() for s in wall.settings})
    files.copy_background(wall.background, place)
    files.save_covers(cover, place)
    args = ('--audio ' if 'livelyAudioListener' in wall.html else '') + '--pause-event true'
    files.write_json(place / 'LivelyInfo.json', {
        'AppVersion': '2.2.1.0', 'Title': wall.title, 'Desc': wall.description, 'Author': wall.author or 'Animated Wall',
        'License': wall.licence, 'Contact': '', 'Thumbnail': 'thumbnail.jpg', 'Preview': 'preview.jpg', 'Type': 1,
        'FileName': 'index.html', 'Arguments': args})
    return place


def activate_store(arguments):
    """Запустить магазинную программу с параметрами так, как это делает сама Windows."""
    ole32.CoInitializeEx(None, 2)
    try:
        manager = ctypes.c_void_p()
        ole32.CoCreateInstance(ctypes.byref(GUID('{45BA127D-10A8-46EA-8AB7-56EA9078943C}')), None, 4,
                               ctypes.byref(GUID('{2E941141-7F97-4756-BA1D-9DECDE894A3D}')), ctypes.byref(manager))
        try:
            pid = W.DWORD()
            com_method(manager, 3, W.LPCWSTR, W.LPCWSTR, ctypes.c_int, ctypes.POINTER(W.DWORD))(
                FAMILY + '!App', arguments, 2, ctypes.byref(pid))              # AO_NOERRORUI
            return pid.value
        finally:
            com_release(manager)
    finally:
        ole32.CoUninitialize()


def command(lively, *args):
    """Отправить команду запущенной Lively. Второй экземпляр передаёт её первому и сразу закрывается."""
    if lively.store:
        activate_store(subprocess.list2cmdline(args))
    else:
        subprocess.run([lively.exe, *args], timeout=20, creationflags=0x08000000)


def start(lively, sleep=time.sleep, wait=20):
    """Запустить Lively, если она закрыта, и дождаться, пока начнёт принимать команды. sleep: чем ждать, чтобы «Остановить»
    срабатывало сразу."""
    if running_path():
        return True
    if lively.store:
        activate_store('')
    else:
        subprocess.Popen([lively.exe], creationflags=0x00000008, close_fds=True)
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if running_path():
            sleep(4)               # программа уже есть, а команды она начинает слушать чуть позже
            return True
        sleep(0.3)
    return False


def turn_on(lively, folder, sleep=time.sleep):
    """Поставить обои на рабочий стол. False: программа не запустилась."""
    if not start(lively, sleep):
        return False
    command(lively, 'setwp', '--file', str(Path(lively.library_name) / 'wallpapers' / folder.name))
    return True


def reset(lively):
    """Обои обновили: пусть Lively возьмёт новые значения настроек, а не те, что запомнила. Только у включённых обоев."""
    command(lively, 'setprop', '--property', RESET)


def current(lively):
    """Имена папок обоев, которые сейчас стоят на экранах, по записям самой Lively."""
    try:
        layout = json.loads((lively.data / 'WallpaperLayout.json').read_text(encoding='utf-8-sig'))
        return [Path(x['LivelyInfoPath']).name for x in layout]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def player_windows():
    """Окна, в которых Lively рисует обои-страницы. Они лежат внутри рабочего стола, под значками."""
    return [h for h in desktop.desktop_windows() if desktop.window_exe(h) == 'lively.player.webview2.exe']
