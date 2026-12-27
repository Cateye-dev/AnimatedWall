"""Общее для экспорта: имя папки, обложки, запись файлов."""
import json
import os
import re
import shutil
import time
from pathlib import Path

from .wall import BACKGROUND

LETTERS = dict(zip('абвгдеёжзийклмнопрстуфхцчшщъыьэюя',
                   ('a b v g d e e zh z i y k l m n o p r s t u f h ts ch sh sch - y - e yu ya').split()))


def folder_name(title, number):
    """Имя папки обоев: только латиница, цифры и дефис, чтобы путь пережил любую команду. Номер в конце не даёт двум
    обоям с одним названием попасть в одну папку."""
    text = ''.join(LETTERS.get(c, c).replace('-', '') if c in LETTERS else c for c in title.lower())
    text = re.sub(r'[^a-z0-9]+', '-', text).strip('-')[:40].strip('-')
    return '-'.join(p for p in ('animated-wall', text, number.lower()) if p)


def swap(place, to):
    """Поставить файл или папку на место. Антивирус, Проводник или Wallpaper Engine могут на миг их держать: пробуем не раз."""
    for wait in (0.1, 0.3, 0.6, 0):
        try:
            os.replace(place, to)
            return
        except OSError:
            if not wait or not Path(place).exists():
                raise
            time.sleep(wait)


def write_text(path, text):
    """Записать файл целиком или никак: сначала рядом, потом на место. На место он идёт, когда уже лежит на диске, а не в памяти
    Windows: иначе выключат свет, и вместо записанного останутся нули."""
    path = Path(path)
    tmp = path.with_name(path.name + '.new')
    with open(tmp, 'w', encoding='utf-8', newline='\n') as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    try:
        swap(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def write_json(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def copy_background(background, folder):
    """Фон рядом с index.html. Обои без фона: старый фон из папки убираем."""
    target = Path(folder) / BACKGROUND
    if background:
        shutil.copyfile(background, target)
    else:
        target.unlink(missing_ok=True)


def save_covers(image, folder):
    """Две обложки для Lively: thumbnail.jpg и preview.jpg."""
    for name, size in (('thumbnail.jpg', (480, 270)), ('preview.jpg', (960, 540))):
        cover = image.copy()
        cover.thumbnail(size)
        cover.save(Path(folder) / name, 'JPEG', quality=88)
