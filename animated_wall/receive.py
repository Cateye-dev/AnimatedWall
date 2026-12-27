"""Приём ответа: буфер обмена и папка «Загрузки».

Смотрим туда только между отправкой и ответом и берём только своё: в буфере текст с нашей меткой, в «Загрузках» новую
картинку. Чужое сразу забываем, нигде не храним и не пишем в журнал.
"""
import os
import re
from pathlib import Path

from . import desktop

IMAGES = ('.png', '.jpg', '.jpeg', '.webp')


class ClipboardWatch:
    """Ждёт ответ с нужным номером. find(текст): наш ответ или None. seq: номер буфера, каким его оставила вставка. То, что
    лежало в нём раньше, не читаем."""

    def __init__(self, find, seq):
        self.find, self.seq = find, seq

    def poll(self):
        seq = desktop.clipboard_seq()
        if seq == self.seq:
            return None
        text = desktop.clipboard_text()
        if text is None:          # буфер занят другой программой, посмотрим в следующий раз
            return None
        self.seq = seq
        return self.find(text) if text else None


class DownloadsWatch:
    """Ждёт новую картинку, которая уже записана до конца. Создавать до отправки просьбы. host: сайт, с которого она."""

    def __init__(self, folder=None, host=''):
        self.folder, self.host = Path(folder or desktop.downloads_folder()), host
        self.before = set(self._names())
        self.sizes = {}

    def _names(self):
        try:
            with os.scandir(self.folder) as entries:
                return [e.name for e in entries if e.name.lower().endswith(IMAGES)]
        except OSError:
            return []

    def poll(self):
        for name in self._names():
            if name in self.before:
                continue
            path = self.folder / name
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size and self.sizes.get(name) == size and readable_image(path):
                if not self.host or not from_elsewhere(path, self.host):
                    return path
                self.before.add(name)
            self.sizes[name] = size
        return None


def from_elsewhere(path, host):
    """Браузер помечает всё скачанное: с какой оно страницы. Страница не наша: это чужая картинка. Метки или страницы в
    ней нет (так сохраняет Gemini): верим."""
    try:
        with open(f'{path}:Zone.Identifier', encoding='utf-8', errors='replace') as f:
            page = re.search(r'(?m)^ReferrerUrl=https?://([^/:\s]+)', f.read(4000))
    except OSError:
        return False
    return bool(page) and page[1] != host


def readable_image(path):
    """Картинка открывается целиком: значит, записана до конца."""
    from PIL import Image
    try:
        with Image.open(path) as img:
            img.load()
        return True
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        return False
