"""Подсказка поверх чужого окна: «2 из 2. Чат ответил? Нажми «Копировать»» над чатом и что нажать при публикации над
Wallpaper Engine.

Это маленькое полупрозрачное окошко. Мышь проходит сквозь него, фокус оно не берёт, лежит прямо над окном чата и уходит
вместе с ним под другие окна. Само окно чата мы не меняем.
"""
import ctypes
import threading
from ctypes import wintypes as W

from . import desktop
from .winapi import gdi32, user32

BACK, EDGE, TEXT, ACCENT = '#211b16', '#e3c89c', '#f1e8da', '#e3c89c'            # те же, что в window/colors.css
ABOVE, ASIDE = 168, 30                                 # отступы от низа и правого края окна чата: там поле для текста
LOW = 56                                               # то же для подсказки посередине
MENU, BAR = 424, 10                                    # справа от меню редактора Wallpaper Engine: отступы слева и сверху
EVERY = 0.05                                           # как часто смотрим, где окно чата


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [('BlendOp', W.BYTE), ('BlendFlags', W.BYTE), ('SourceConstantAlpha', W.BYTE), ('AlphaFormat', W.BYTE)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', W.DWORD), ('biWidth', W.LONG), ('biHeight', W.LONG), ('biPlanes', W.WORD), ('biBitCount', W.WORD),
                ('biCompression', W.DWORD), ('biSizeImage', W.DWORD), ('biXPelsPerMeter', W.LONG), ('biYPelsPerMeter', W.LONG),
                ('biClrUsed', W.DWORD), ('biClrImportant', W.DWORD)]


def draw(count, text, k=1.0):
    """Картинка подсказки (PIL.Image, RGBA). count: «2 из 2.», text: что сделать, k: масштаб экрана."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    def font(names, size):
        for name in names:
            try:
                return ImageFont.truetype(name, round(size * k))
            except OSError:
                continue
        return ImageFont.load_default(round(size * k))
    bold, usual = font(('seguisb.ttf', 'segoeuib.ttf', 'arialbd.ttf'), 16), font(('segoeui.ttf', 'arial.ttf'), 16)
    gap, pad, tall, room = round(7 * k), round(18 * k), round(46 * k), round(22 * k)
    first = bold.getlength(count)
    wide = round(first + gap + usual.getlength(text)) + 2 * pad
    big = 3                                            # рисуем крупнее и уменьшаем: края ровные
    shape = Image.new('L', (wide * big, tall * big))
    ImageDraw.Draw(shape).rounded_rectangle((0, 0, wide * big - 1, tall * big - 1), 13 * k * big, fill=255)
    inner = Image.new('L', shape.size)
    t = max(1, round(1.5 * k)) * big
    ImageDraw.Draw(inner).rounded_rectangle((t, t, wide * big - 1 - t, tall * big - 1 - t), 13 * k * big - t, fill=255)
    shape, inner = (m.resize((wide, tall), Image.LANCZOS) for m in (shape, inner))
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

    def __init__(self, over, count, text, where='field'):
        """over: окно, над которым висеть. where: 'field' над полем для просьбы, 'low' у самого низа посередине, 'menu' рядом с
        меню редактора."""
        super().__init__(daemon=True, name='tip')
        self.over, self.count, self.text, self.where = over, count, text, where
        self.done, self.hwnd, self.size, self.at = threading.Event(), None, (0, 0), None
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
        image = draw(self.count, self.text, k)
        # Слоистое окно, прозрачное для мыши, без фокуса и без кнопки на панели задач
        self.hwnd = user32.CreateWindowExW(0x80000 | 0x20 | 0x8000000 | 0x80, 'Static', None, 0x80000000, 0, 0, *image.size, None, None, None, None)
        if not self.hwnd:
            return
        try:
            self.paint(image)
            message = W.MSG()
            while not self.done.is_set() and desktop.window_alive(self.over):
                while user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                    user32.DispatchMessageW(ctypes.byref(message))
                self.follow(k)
                self.done.wait(EVERY)
        finally:
            user32.DestroyWindow(self.hwnd)

    def paint(self, image):
        self.size = w, h = image.size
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

    def follow(self, k):
        """Встать над окном чата. Оно свёрнуто или слишком маленькое: спрятаться."""
        left, top, right, bottom = desktop.visible_rect(self.over)
        w, h = self.size
        x, y = right - round(ASIDE * k) - w, bottom - round(ABOVE * k) - h
        if self.where == 'low':
            x, y = (left + right - w) // 2, bottom - round(LOW * k) - h
        elif self.where == 'menu':                                     # ниже всё закрывает собой картинка обоев
            x, y = min(left + round(MENU * k), right - w), top + round(BAR * k)
        if user32.IsIconic(self.over) or x < left or y < top:
            self.at = None
            user32.ShowWindow(self.hwnd, 0)
            return
        above = user32.GetWindow(self.over, 3)                         # GW_HWNDPREV: кто лежит прямо над чатом
        if above != self.hwnd or self.at != (x, y):                    # без нужды порядок чужих окон не трогаем
            self.at = x, y
            order = 0x4 if above == self.hwnd else 0                   # SWP_NOZORDER: уже на месте
            user32.SetWindowPos(self.hwnd, above or None, x, y, 0, 0, 0x1 | 0x10 | 0x40 | order)      # NOSIZE | NOACTIVATE | SHOWWINDOW
