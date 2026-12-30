"""Подсказка поверх чужого окна: «2 из 2. Чат ответил? Нажми «Копировать»» на заголовке окна чата и что нажать при публикации над
Wallpaper Engine.

Это маленькое полупрозрачное окошко. Мышь проходит сквозь него, фокус оно не берёт, лежит прямо над окном чата и уходит
вместе с ним под другие окна. Само окно чата мы не меняем. На странице чата подсказке не место: кнопки сайта бывают где угодно,
а окошко с картинкой и вовсе открывается поверх всего.
"""
import ctypes
import functools
import re
import threading
from ctypes import wintypes as W

from . import desktop, lang
from .winapi import gdi32, user32

BACK, EDGE, TEXT, ACCENT, INK = '#211b16', '#e3c89c', '#f1e8da', '#e3c89c', '#21180c'            # те же, что в window/colors.css
BOLD, USUAL = ('seguisb.ttf', 'segoeuib.ttf', 'arialbd.ttf'), ('segoeui.ttf', 'arial.ttf')
ASIA = {'ja': {BOLD: ('YuGothB.ttc', 'meiryob.ttc'), USUAL: ('YuGothM.ttc', 'meiryo.ttc')}, 'ko': {BOLD: ('malgunbd.ttf',), USUAL: ('malgun.ttf',)},      # в Segoe UI этих букв нет
        'zh-CN': {BOLD: ('msyhbd.ttc',), USUAL: ('msyh.ttc',)}, 'zh-TW': {BOLD: ('msjhbd.ttc',), USUAL: ('msjh.ttc',)}}
TITLE, BUTTONS = 31, 200                               # высота заголовка окна чата и сколько места в нём справа занимают кнопки браузера
LOW = 56                                               # отступ от низа окна для подсказки посередине
MENU, BAR = 424, 10                                    # справа от меню редактора Wallpaper Engine: отступы слева и сверху
EVERY = 0.05                                           # как часто смотрим, где окно чата


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [('BlendOp', W.BYTE), ('BlendFlags', W.BYTE), ('SourceConstantAlpha', W.BYTE), ('AlphaFormat', W.BYTE)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', W.DWORD), ('biWidth', W.LONG), ('biHeight', W.LONG), ('biPlanes', W.WORD), ('biBitCount', W.WORD),
                ('biCompression', W.DWORD), ('biSizeImage', W.DWORD), ('biXPelsPerMeter', W.LONG), ('biYPelsPerMeter', W.LONG),
                ('biClrUsed', W.DWORD), ('biClrImportant', W.DWORD)]


def font(names, size, words=''):
    """Шрифт для этих слов. Кнопки Wallpaper Engine подписаны на её языке, а он бывает не таким, как у нас."""
    from PIL import ImageFont
    asia = lang.now if lang.now in ASIA else 'ko' if re.search('[가-힣]', words) else 'ja' if re.search('[ぁ-ヿ]', words) else 'zh-CN' if re.search('[一-鿿]', words) else ''
    for name in (*(ASIA[asia][names] if asia else ()), *names):
        try:
            return ImageFont.truetype(name, round(size))
        except OSError:
            continue
    return ImageFont.load_default(round(size))


def rounded(wide, tall, radius, edge=0):
    """Прямоугольник со скруглёнными углами, отступив внутрь на edge. Рисуем крупнее и уменьшаем: края ровные."""
    from PIL import Image, ImageDraw
    big = 3
    mask = Image.new('L', (wide * big, tall * big))
    ImageDraw.Draw(mask).rounded_rectangle((edge * big, edge * big, (wide - edge) * big - 1, (tall - edge) * big - 1), (radius - edge) * big, fill=255)
    return mask.resize((wide, tall), Image.LANCZOS)


@functools.lru_cache(8)
def label(words, k, tall, size):
    """Подсказка на заголовке окна (PIL.Image, RGBA). Она маленькая, поэтому вся цвета главной кнопки: иначе её не заметить."""
    from PIL import Image, ImageDraw
    bold, pad = font(BOLD, size * k, words), round(12 * k)
    out = Image.new('RGBA', (round(bold.getlength(words)) + 2 * pad, tall), ACCENT)
    ImageDraw.Draw(out).text((pad, tall // 2 - round(k)), words, font=bold, fill=INK, anchor='lm')
    out.putalpha(rounded(*out.size, 8 * k))
    return out


def draw(count, text, k=1.0):
    """Подсказка с рамкой и тенью. count: «2 из 2.», text: что сделать, k: масштаб экрана."""
    from PIL import Image, ImageDraw, ImageFilter
    bold, usual = font(BOLD, 16 * k, count), font(USUAL, 16 * k, text)
    gap, pad, tall, room = round(7 * k), round(18 * k), round(46 * k), round(22 * k)
    first = bold.getlength(count)
    wide = round(first + gap + usual.getlength(text)) + 2 * pad
    shape, inner = rounded(wide, tall, 13 * k), rounded(wide, tall, 13 * k, max(1, round(1.5 * k)))
    out = Image.new('RGBA', (wide + 2 * room, tall + 2 * room), (0, 0, 0, 0))
    shade = Image.new('L', out.size)
    shade.paste(shape, (room, room + round(5 * k)))
    out.putalpha(shade.filter(ImageFilter.GaussianBlur(9 * k)).point(lambda a: a * 55 // 100))
    card = Image.new('RGBA', (wide, tall), EDGE)
    card.paste(Image.new('RGBA', card.size, BACK), (0, 0), inner)
    pen, middle = ImageDraw.Draw(card), tall // 2 - round(k)
    pen.text((pad, middle), count, font=bold, fill=ACCENT, anchor='lm')
    pen.text((pad + first + gap, middle), text, font=usual, fill=TEXT, anchor='lm')
    out.paste(card, (room, room), shape)
    # Там, где карточка легла на тень, прозрачность берём от карточки
    alpha = out.getchannel('A')
    solid = Image.new('L', out.size)
    solid.paste(shape, (room, room))
    from PIL import ImageChops
    out.putalpha(ImageChops.lighter(alpha, solid))
    return out


class Tip(threading.Thread):
    """Живёт, пока не позовут close() или пока не закроют окно чата."""

    def __init__(self, over, count, text, where='title'):
        """over: окно, над которым висеть. where: 'title' на заголовке окна чата, 'low' у самого низа посередине, 'menu' рядом с
        меню редактора."""
        super().__init__(daemon=True, name='tip')
        self.over, self.count, self.text, self.where = over, count, text, where
        self.done, self.hwnd, self.image, self.at = threading.Event(), None, None, None
        self.start()

    def close(self):
        self.done.set()
        self.join(2)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def run(self):
        k = (user32.GetDpiForWindow(self.over) or 96) / 96
        card = None if self.where == 'title' else draw(self.count, self.text, k)
        # Слоистое окно, прозрачное для мыши, без фокуса и без кнопки на панели задач
        self.hwnd = user32.CreateWindowExW(0x80000 | 0x20 | 0x8000000 | 0x80, 'Static', None, 0x80000000, 0, 0, 0, 0, None, None, None, None)
        if not self.hwnd:
            return
        try:
            message = W.MSG()
            while not self.done.is_set() and desktop.window_alive(self.over):
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    user32.DispatchMessageW(ctypes.byref(message))
                self.follow(*(self.above(card, k) if card else self.on_title(k)))
                self.done.wait(EVERY)
        finally:
            user32.DestroyWindow(self.hwnd)

    def paint(self, image):
        self.image, (w, h) = image, image.size
        r, g, b, a = image.split()
        from PIL import Image, ImageChops
        dots = Image.merge('RGBA', [*(ImageChops.multiply(c, a) for c in (b, g, r)), a]).tobytes()       # так Windows хранит прозрачные точки
        screen = user32.GetDC(None)
        dc = gdi32.CreateCompatibleDC(screen)
        place, head = ctypes.c_void_p(), BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32)
        bitmap = gdi32.CreateDIBSection(screen, ctypes.byref(head), 0, ctypes.byref(place), None, 0)
        try:
            ctypes.memmove(place, dots, len(dots))
            old = gdi32.SelectObject(dc, bitmap)
            user32.UpdateLayeredWindow(self.hwnd, screen, None, ctypes.byref(W.SIZE(w, h)), dc, ctypes.byref(W.POINT(0, 0)), 0,
                                       ctypes.byref(BLENDFUNCTION(0, 0, 255, 1)), 2)               # ULW_ALPHA
            gdi32.SelectObject(dc, old)
        finally:
            gdi32.DeleteObject(bitmap)
            gdi32.DeleteDC(dc)
            user32.ReleaseDC(None, screen)

    def on_title(self, k):
        """(картинка, x, y) на заголовке окна чата, слева от кнопок браузера. Места мало: подсказка короче, потом мельче."""
        left, top, right, _ = desktop.visible_rect(self.over)
        page = user32.FindWindowExW(self.over, None, 'Chrome_RenderWidgetHostHWND', None)
        high = desktop.window_rect(page)[1] - top if page else 0
        if not page or high > 1.5 * TITLE * k:         # между заголовком и страницей бывает ещё и строка самого браузера
            high = round(TITLE * k)
        tall = min(high, round(TITLE * k)) - 2 * round(2 * k)
        room, short = right - left - round((3 + BUTTONS) * k), self.text
        looks = (label(words, k, tall, size) for words, size in ((f'{self.count} {short}', 13), (short, 13), (short, 12), (short, 11))) if tall > 15 * k else ()
        return next((image for image in looks if image.width <= room), None), left + round(3 * k), top + (high - tall) // 2

    def above(self, image, k):
        """(картинка, x, y) прямо над окном Wallpaper Engine. Окно слишком маленькое: вместо картинки None."""
        left, top, right, bottom = desktop.visible_rect(self.over)
        w, h = image.size
        if self.where == 'low':
            x, y = (left + right - w) // 2, bottom - round(LOW * k) - h
        else:                                          # 'menu': ниже всё закрывает собой картинка обоев
            x, y = min(left + round(MENU * k), right - w), top + round(BAR * k)
        return None if x < left or y < top else image, x, y

    def follow(self, image, x, y):
        """Встать над окном, если оно не свёрнуто и место на нём нашлось."""
        if not image or user32.IsIconic(self.over):
            self.at = None
            user32.ShowWindow(self.hwnd, 0)
            return
        if image is not self.image:
            self.paint(image)
        above = user32.GetWindow(self.over, 3)                         # GW_HWNDPREV: кто лежит прямо над чатом
        if above != self.hwnd or self.at != (x, y):                    # без нужды порядок чужих окон не трогаем
            self.at = x, y
            order = 0x4 if above == self.hwnd else 0                   # SWP_NOZORDER: уже на месте
            user32.SetWindowPos(self.hwnd, above or None, x, y, 0, 0, 0x1 | 0x10 | 0x40 | order)      # NOSIZE | NOACTIVATE | SHOWWINDOW
