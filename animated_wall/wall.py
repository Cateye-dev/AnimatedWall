"""Ответ чата: найти в тексте свой файл, разобрать настройки, дописать запрет на сеть, сохранить фон."""
import json
import math
import re
import secrets
from dataclasses import dataclass, field

from .lang import tr

NUMBER_CHARS = '23456789ABCDEFGHJKMNPQRSTUVWXYZ'       # без похожих друг на друга знаков (0 и O, 1, I и L)
BACKGROUND = 'background.jpg'
ABOUT = 300                                            # знаков в описании обоев от чата, больше не бывает
BACKGROUND_MAX = (3840, 2160)                          # больше экрана фон не нужен: только греет компьютер

SAMPLES = ('Как начинается правильный ответ:', 'How a correct answer starts:', 'So beginnt eine richtige Antwort:')        # после этой строки в нашей просьбе стоит образец
START = r'(?:<!doctype\s+html[^>]*>|<html\b|<head\b|<meta\b|<title\b|<style\b|<body\b)'
SETTINGS = re.compile(r'<script\b(?=[^>]*\bid\s*=\s*["\']?aw-settings\b)[^>]*>(.*?)</script\s*>', re.I | re.S)
NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]*')
COLOR = re.compile(r'#(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})', re.I)

# Запрет на сеть. Скрипты и стили только из самого файла, картинки только из папки обоев. file: нужен Wallpaper
# Engine: она открывает страницу как файл с диска.
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "img-src 'self' file: data: blob:; media-src data: blob:; font-src data:; worker-src 'none'; "
       "connect-src 'none'; base-uri 'none'; form-action 'none'")
HEAD_LINES = f'<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="{CSP}">\n'


def new_number():
    """Номер просьбы, например 7K2M: по нему узнаём ответ именно на неё."""
    return ''.join(secrets.choice(NUMBER_CHARS) for _ in range(4))


def mark(number):
    return f'<!-- animated-wall {number} -->'


@dataclass
class Answer:
    html: str
    marked: bool = True           # метка с номером на месте
    cut: bool = False             # файл оборван: нет </html>
    own: bool = False             # страницу собрали мы сами из разметки, чужого кода в ней нет


def find_answer(text, number):
    """Ответ на просьбу с этим номером или None, если в тексте чужое. Саму просьбу ответом не считаем: метка и начало
    файла в ней тоже есть, но только как образец. Без метки берём только файл с нашим блоком настроек: он точно наш,
    просто чат забыл первую строку."""
    text = text.replace('\r\n', '\n').replace('\u200b', '').replace('\ufeff', '')
    tag = r'<!--\s*animated-wall\s+' + re.escape(number) + r'\s*-->'
    found = [m for m in re.finditer(rf'(?:<!doctype\s+html[^>]*>\s*)?{tag}\s*(?={START})', text, re.I)
             if not any(s in text[max(0, m.start() - 60):m.start()] for s in SAMPLES)]
    marked = bool(found)
    if not found:
        if not SETTINGS.search(text) or re.search(r'<!--\s*animated-wall\s+\w+\s*-->\s*' + START, text, re.I):
            return None                                # чужое или ответ на старую просьбу
        found = list(re.finditer(r'<!doctype\s+html[^>]*>|<html\b', text, re.I))
        if not found:
            return None
    start = found[-1].start()
    fence = text.rfind('\n```', 0, start) if not text.startswith('```') else max(0, text.rfind('\n```', 0, start))
    end = len(text)
    if fence >= 0:                                     # скопировали всё сообщение: код внутри ```html ... ```
        close = re.compile(r'\n[ \t]*```').search(text, start)
        end = close.start() if close else end
    html = text[start:end]
    last = [m.end() for m in re.finditer(r'</html\s*>', html, re.I)]
    if last:
        return Answer(html[:last[-1]] + '\n', marked)
    return Answer(html.rstrip() + '\n', marked, cut=True)


def ready_file(text):
    """(Answer, номер) для готового файла обоев с диска. Номер берём из метки, без неё придумываем новый."""
    text = text.replace('\r\n', '\n').replace('\ufeff', '')
    m = re.search(r'<!--\s*animated-wall\s+(\w{2,12})\s*-->', text[:4000], re.I)
    last = [e.end() for e in re.finditer(r'</html\s*>', text, re.I)]
    html = text[:last[-1]] if last else text.rstrip()
    return Answer(html + '\n', bool(m), cut=not last), m[1].upper() if m else new_number()


# --- настройки ---

@dataclass
class Setting:
    name: str
    type: str                     # slider, color или checkbox
    text: str
    value: object
    min: float = 0
    max: float = 1
    step: float = 0.01

    def lively(self):
        """Как эта настройка записана в LivelyProperties.json."""
        out = {'type': self.type, 'text': self.text, 'value': self.value}
        if self.type == 'slider':
            out.update(min=self.min, max=self.max, step=self.step)
        return out


@dataclass
class Settings:
    title: str = ''
    about: str = ''                                    # что на обоях, одним предложением: пойдёт в описание для всех
    items: list = field(default_factory=list)
    problems: list = field(default_factory=list)       # из-за этого обои не взять: пишем в чат
    notes: list = field(default_factory=list)          # мелочи, поправили сами


def line(value, most):
    """Подпись из ответа чата: одной строкой и не длиннее most."""
    return ' '.join(str(value or '').split())[:most]


def number(value):
    """Число из настройки: int, float или строка с числом. None: не число."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        value = float(value.replace(',', '.') if isinstance(value, str) else value)
    except (ValueError, OverflowError):
        return None
    if not math.isfinite(value):
        return None
    return int(value) if value.is_integer() else round(value, 6)


def finite(text):
    """Число из JSON как есть. NaN, бесконечность и число в тысячу знаков: None, и дальше они не идут."""
    value = float(text)
    return None if not math.isfinite(value) else int(text) if len(text) < 16 and text.lstrip('-').isdigit() else value


JSON = json.JSONDecoder(parse_float=finite, parse_int=finite, parse_constant=finite)      # для всего, что написал чат


def color(value):
    """Цвет в виде #RRGGBB. None: не цвет."""
    value = str(value).strip()
    if not COLOR.fullmatch(value):
        return None
    body = value[1:]
    if len(body) in (3, 4):
        body = ''.join(c * 2 for c in body)
    return '#' + body[:6].upper()


def read_settings(html):
    """Разобрать блок aw-settings. Неисправимое в problems, поправленное в notes."""
    out = Settings()
    m = SETTINGS.search(html)
    if not m:
        out.problems.append(tr('в файле нет блока настроек aw-settings'))
        return out
    try:
        data = JSON.decode(m[1])
        props = data['properties']
        if not isinstance(props, dict):
            raise TypeError
    except json.JSONDecodeError as e:
        out.problems.append(tr('блок настроек aw-settings не читается как JSON: {}, строка {}', e.msg, e.lineno))
        return out
    except (KeyError, TypeError, RecursionError):      # последнее: скобка в скобке тысячи раз подряд
        out.problems.append(tr('в блоке настроек aw-settings нет раздела properties'))
        return out
    out.title, out.about = line(data.get('title'), 128), line(data.get('about'), ABOUT)
    if not out.title:
        out.notes.append('у обоев нет названия')
    for name, p in props.items():
        kind = p.get('type') if isinstance(p, dict) else None
        if kind not in ('slider', 'color', 'checkbox'):
            out.problems.append(tr('настройка {} неизвестного вида {}, нужны slider, color или checkbox', name, kind))
            continue
        if not NAME.fullmatch(name):
            out.problems.append(tr('имя настройки «{}» должно быть латиницей без пробелов', name))
            continue
        s = Setting(name, kind, ' '.join(str(p.get('text') or name).split())[:80], p.get('value'))
        if kind == 'slider':
            lo, hi, step, value = (number(p.get(k)) for k in ('min', 'max', 'step', 'value'))
            if lo is None or hi is None or value is None or lo >= hi:
                out.problems.append(tr('у ползунка {} неверные числа value, min и max', name))
                continue
            if step is None or step <= 0 or step > hi - lo:
                out.notes.append(f'у ползунка {name} поправлен шаг')
                step = number((hi - lo) / 100)
            if not lo <= value <= hi:
                out.notes.append(f'у ползунка {name} значение вышло за края')
                value = min(max(value, lo), hi)
            s.min, s.max, s.step, s.value = lo, hi, step, value
        elif kind == 'color':
            s.value = color(p.get('value'))
            if s.value is None:
                out.problems.append(tr('у цвета {} значение должно быть вида #RRGGBB', name))
                continue
        else:
            if not isinstance(s.value, bool):
                s.value = str(s.value).strip().lower() in ('true', '1')
        out.items.append(s)
    if not out.problems and not 3 <= len(out.items) <= 8:
        out.notes.append(f'настроек {len(out.items)}, а просили от 3 до 8')
    return out


# --- файл обоев ---

def start(html):
    """Где в странице начинается содержимое: сразу за <!doctype html>, без него с первого знака. Тег <head> не ищем: чужой код мог бы
    подставить его в комментарий или начать работать раньше него."""
    m = re.match(r'(?:[ \t\n\f\r]|<!--[^>]*-->)*<!doctype[^>]*>\n?', html, re.I)          # другой пробел для браузера уже текст, с него началось бы <body>
    return m.end() if m else 0


def with_head(html, lines):
    """Вписать строки раньше всего, что есть в странице. Браузер сам кладёт их в начало <head>."""
    at = start(html)
    return html[:at] + lines + html[at:]


def protected(html):
    """Файл с запретом на сеть. Второй раз не дописываем."""
    return html if html.startswith(HEAD_LINES, start(html)) else with_head(html, HEAD_LINES)


def with_background(html):
    """Чат иногда рисует только движение и забывает показать саму картинку. Тогда ставим её фоном страницы сами."""
    if BACKGROUND in html:
        return html
    return with_head(html, f'<style>html {{ background: #000 url("{BACKGROUND}") center / cover no-repeat !important; }}'
                           '</style>\n')


def save_background(source, target):
    """Сохранить картинку как JPG: без прозрачности, без данных о съёмке (там бывает место), не больше 4K. Вернуть
    размер, какой картинка была до этого."""
    from PIL import Image, ImageOps
    with Image.open(source) as img:
        size = img.size
        img = ImageOps.exif_transpose(img)
        if img.mode in ('RGBA', 'LA', 'PA') or 'transparency' in img.info:
            img = img.convert('RGBA')
            img = Image.alpha_composite(Image.new('RGBA', img.size, (0, 0, 0, 255)), img)
        img = img.convert('RGB')
        img.thumbnail(BACKGROUND_MAX, Image.LANCZOS)
        img.save(target, 'JPEG', quality=92)
    return size
