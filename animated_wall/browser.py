"""Окно чата: обычный браузер человека, но без адресной строки (режим --app).

Берём тот браузер, в котором человек уже вошёл в чат: Chrome или Edge. Если по умолчанию стоит другой, берём Edge: он
уже есть в Windows. Поиск окна перенесён из другого проекта автора (Cateye-dev, MIT), Chrome добавлен.
"""
import os
import subprocess
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

from . import desktop
from .chats import OTHER, address

EXTRA = []                                             # ещё ключи для окна чата: нужны только проверкам
HTTPS_CHOICE = r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice'


@dataclass(frozen=True)
class Browser:
    id: str
    name: str
    exe: str                  # имя программы, маленькими буквами
    path: str                 # где лежит внутри Program Files
    sign: str                 # чем подписаны обычные окна, маленькими буквами
    prog_id: str              # как называется в настройках Windows


BROWSERS = {b.id: b for b in (
    Browser('edge', 'Edge', 'msedge.exe', r'Microsoft\Edge\Application\msedge.exe', 'microsoft edge', 'MSEdgeHTM'),
    Browser('chrome', 'Chrome', 'chrome.exe', r'Google\Chrome\Application\chrome.exe', 'google chrome', 'ChromeHTML'),
)}


def find(browser):
    """Путь к браузеру или None. Сначала Program Files: туда без прав администратора ничего не подложить. Chrome
    бывает поставлен только для одного человека, тогда он в его AppData."""
    places = ['ProgramFiles(x86)', 'ProgramFiles'] + (['LOCALAPPDATA'] if browser.id == 'chrome' else [])
    for env in places:
        base = os.environ.get(env)
        if base and (Path(base) / browser.path).is_file():
            return str(Path(base) / browser.path)
    return None


def choose():
    """Браузер для чата: Chrome или Edge, если он стоит по умолчанию, иначе Edge, иначе Chrome. None: нет ни того, ни
    другого."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, HTTPS_CHOICE) as key:
            prog_id = winreg.QueryValueEx(key, 'ProgId')[0]
    except OSError:
        prog_id = ''
    order = sorted(BROWSERS.values(), key=lambda b: not prog_id.startswith(b.prog_id))
    return next((b for b in order if find(b)), None)


def app_title(hwnd, browser):
    """Заголовок окна без адресной строки, маленькими буквами. None: это другое окно. Обычные окна подписаны именем
    браузера, в подписи Edge стоит невидимый знак (Microsoft\\u200b Edge), его убираем."""
    if not desktop.is_top_window(hwnd):
        return None
    title = desktop.window_title(hwnd).replace('\u200b', '').strip().lower()
    if not title or browser.sign in title or desktop.window_exe(hwnd) != browser.exe:
        return None
    return title


def app_windows(browser):
    return {h: t for h in desktop.windows() for t in [app_title(h, browser)] if t}


def matches(title, chat):
    """Окно этого чата: в заголовке его слово или, пока страница грузится, его адрес. Приватные окна не берём."""
    if not title or title.endswith('[inprivate]') or title.endswith('(incognito)'):
        return False
    address = title.split(' ', 1)[0].removeprefix('https://').split('/', 1)[0]
    return chat.word in title or address == chat.host


def open_chat(browser, chat, rect, url=None, wait=15.0):
    """Открыть чат в новом окне в прямоугольнике rect (x, y, ширина, высота) и дождаться окна. None: не появилось."""
    exe = find(browser)
    target = address(url or chat.url)
    if not exe or not target:
        return None
    x, y, w, h = rect
    k = desktop.system_scale()                 # браузер ждёт размеры в точках Windows, а мы считаем в настоящих
    before = set(app_windows(browser))
    subprocess.Popen([exe, f'--app={target}', f'--window-size={round(w / k)},{round(h / k)}',
                      f'--window-position={round(x / k)},{round(y / k)}', *EXTRA],
                     creationflags=0x00000008, close_fds=True)                 # DETACHED_PROCESS
    start = time.monotonic()
    while time.monotonic() < start + wait:
        fresh = {h: t for h, t in app_windows(browser).items() if h not in before}
        # Прежний разговор подписан своим именем, а не именем чата, и сайт со своим адресом тоже бывает подписан как угодно:
        # через пару секунд верим такому новому окну (не приватному)
        hwnd = next((h for h, t in fresh.items() if matches(t, chat)), None)
        if not hwnd and (url or chat.id == OTHER) and time.monotonic() > start + 3:
            hwnd = next((h for h, t in fresh.items() if not t.endswith(('[inprivate]', '(incognito)'))), None)
        if hwnd:
            desktop.set_window_bounds(hwnd, rect)      # открытый раньше браузер мог вспомнить свой размер
            return hwnd
        time.sleep(0.1)
    return None


def side_by_side(area, share=0.6):
    """(место программы, место чата) в рабочей области экрана: программа слева, около 60%, чат справа."""
    left, top, right, bottom = area
    cut = left + round((right - left) * share)
    return (left, top, cut - left, bottom - top), (cut, top, right - cut, bottom - top)
