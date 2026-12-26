"""Окно программы и окно чата как одно целое: стоят рядом, одной высоты, вместе двигаются, меняют размер, сворачиваются и
разворачиваются.

Внутрь чужого окна мы не лезем, только просим Windows поставить его на место. Когда человек сам его двигает, сворачивает
или закрывает, она сообщает об этом нам (SetWinEventHook). Всё идёт в потоке нашего окна.
"""
import logging
import time
from ctypes import byref
from ctypes import wintypes as W

from . import desktop
from .browser import side_by_side
from .winapi import WINEVENTPROC, user32

log = logging.getLogger(__name__)

NARROW = 380                                           # уже чат не делаем: у сайтов ломается вид
SMALL = 0.84                                           # доля экрана, если вернуться из развёрнутого вида некуда
DEAF = 0.5                                             # секунд не слушаем чат после того, как сами его подвинули
CALM = 600                                             # через столько миллисекунд смотрим, встал ли он куда просили
EVENTS = ((0x0003, 0x0003), (0x000A, 0x000B), (0x0016, 0x0017), (0x8001, 0x8001), (0x800B, 0x800B))
# вышло вперёд; человек взялся за окно и отпустил; свернули и вернули; закрыли; подвинулось


def size(r):
    return r[2] - r[0], r[3] - r[1]


def shifted(r, dx, dy):
    return r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy


class Pair:
    def __init__(self, frame, least, changed):
        """frame: рамка нашего окна (frame.Frame). least: меньше этого оно не бывает. changed(): пара встала на весь экран или
        ушла с него."""
        self.frame, self.ours, self.changed = frame, frame.hwnd, changed
        self.least = least
        self.chat, self.hooks = None, []
        self.mine = self.theirs = None                 # где окна стояли в последний раз
        self.who, self.start = '', None                # какое окно человек тащит и где оба были до этого
        self.deaf, self.big, self.before = 0, False, None
        self.tries = 0                                 # сколько раз уже просили чат встать на место
        self.wide = False                              # наше окно было развёрнуто, пока рядом не встал чат
        self._heard = WINEVENTPROC(self.heard)         # держим сами, как и функцию окна

    # --- вместе и врозь ---

    def join(self, chat):
        """С этого времени окно чата и наше заодно."""
        self.part()
        self.chat = chat
        pid = W.DWORD()
        thread = user32.GetWindowThreadProcessId(chat, byref(pid))
        self.hooks = [user32.SetWinEventHook(a, b, None, self._heard, pid.value, thread, 0) for a, b in EVENTS]
        self.mine, self.theirs = desktop.visible_rect(self.ours), desktop.visible_rect(chat)
        self.look()

    def part(self):
        for hook in self.hooks:
            user32.UnhookWinEvent(hook)
        self.chat, self.hooks, self.who, self.start = None, [], '', None
        self.look()

    def together(self):
        """Окно чата открыто."""
        return bool(self.chat) and desktop.window_alive(self.chat)

    def side(self):
        """Оба окна сейчас на экране бок о бок: ни одно не свёрнуто и не закрывает собой другое."""
        return self.together() and not self.frame.full and not any(
            f(h) for f in (user32.IsIconic, user32.IsZoomed) for h in (self.ours, self.chat))

    # --- места ---

    def narrow(self):
        return round(NARROW * self.frame.scale())

    def smallest(self):
        return tuple(round(v * self.frame.scale()) for v in self.least)

    def split(self, box, share=None):
        """Поделить прямоугольник между нами и чатом."""
        wide = box[2] - box[0]
        if share is None:
            share = (self.mine[2] - self.mine[0]) / (self.theirs[2] - self.mine[0]) if self.mine and self.theirs else 0.6
        cut = box[0] + round(max(self.smallest()[0], min(wide * share, wide - self.narrow())))
        return (box[0], box[1], cut, box[3]), (cut, box[1], max(box[2], cut + self.narrow()), box[3])

    def put(self, mine, theirs):
        self.mine, self.theirs = mine, theirs
        self.hush()
        if mine != desktop.visible_rect(self.ours):
            desktop.place(self.ours, mine)
        if self.together():
            desktop.place(self.chat, theirs, 0x4000)   # SWP_ASYNCWINDOWPOS: занятый браузер нас не задержит
        self.look()

    def hush(self):
        """Чат сейчас двигаем мы, а не человек. Когда уляжется, проверим."""
        self.deaf = time.monotonic() + DEAF
        self.frame.later(CALM)

    def check(self):
        """Встал ли чат, куда просили. Браузер, бывает, возвращается из свёрнутых выше на полоску заголовка."""
        if self.who or not self.side():
            return
        now = desktop.visible_rect(self.chat)
        if now != self.theirs and self.tries < 2:
            self.tries += 1
            self.put(self.mine, self.theirs)
        else:                                          # иначе он не умеет: пусть стоит как встал
            self.tries, self.theirs = 0, now

    def beside(self):
        """Место для нового окна чата: рядом с нами, если там хватает места, иначе делим весь экран. Возвращает (x, y, ширина,
        высота)."""
        area = desktop.work_area(self.ours)
        now = desktop.visible_rect(self.ours)
        away = user32.IsIconic(self.ours) or user32.IsZoomed(self.ours) or self.frame.full
        wide = self.theirs[2] - self.theirs[0] if self.theirs else 0
        if away or not wide or now[2] + wide > area[2] + 8:
            if away and not self.frame.full:
                self.wide = self.wide or bool(self.frame.place()[4])
                user32.ShowWindow(self.ours, 9)        # SW_RESTORE
            mine, theirs = self.split(area, None if wide else max(0.6, self.smallest()[0] / (area[2] - area[0])))
        else:
            mine, theirs = now, (now[2], now[1], now[2] + wide, now[3])
        if mine != now:
            desktop.set_window_bounds(self.ours, (mine[0], mine[1], *size(mine)))
        self.mine, self.theirs = mine, theirs
        return theirs[0], theirs[1], *size(theirs)

    def look(self):
        """Занимает ли пара весь экран: от этого зависит значок на кнопке «развернуть»."""
        big = False
        if self.together():
            area = desktop.work_area(self.ours)
            big = all(abs(a - b) <= 8 for a, b in zip((*self.mine, *self.theirs[2:]), (area[0], area[1], self.theirs[0], area[3], area[2], area[3])))
        if big != self.big:
            self.big = big
            self.changed()

    def toggle(self):
        """«Развернуть»: пара занимает весь экран, а потом возвращается, где была."""
        area, self.wide = desktop.work_area(self.ours), False
        if not self.big:
            self.before = self.start or (self.mine, self.theirs)
            self.put(*self.split(area))
        elif self.before:
            self.put(*self.before)
        else:
            w, h = area[2] - area[0], area[3] - area[1]
            wide = max(round(w * SMALL), min(w, self.smallest()[0] + self.narrow()))
            tall = max(round(h * SMALL), min(h, self.smallest()[1]))
            x, y = area[0] + (w - wide) // 2, area[1] + (h - tall) // 2
            self.put(*self.split((x, y, x + wide, y + tall)))

    def keep(self):
        """Windows разворачивает наше окно сама: запомнить, где пара была."""
        if self.together() and not self.big:
            self.before = self.start or (self.mine, self.theirs)

    def widen(self):
        """Развернули клавишами или бросили у верхнего края: вместо одного окна весь экран занимает пара."""
        if not self.together() or self.frame.full or not user32.IsZoomed(self.ours) or user32.IsIconic(self.chat):
            return
        self.who = 'chat'                              # пока возвращаемся в обычный вид, чат не двигаем
        user32.ShowWindow(self.ours, 9)
        if user32.IsZoomed(self.chat):
            user32.ShowWindowAsync(self.chat, 9)
        self.who, self.start = '', None
        self.put(*self.split(desktop.work_area(self.ours)))

    # --- наше окно ---

    def held(self, on):
        """Человек взялся за наше окно или отпустил его."""
        if on:
            self.who, self.start, self.wide = 'ours', (desktop.visible_rect(self.ours), self.theirs), False
        else:
            self.who, self.start = '', None
            self.settle()

    def moved(self):
        """Наше окно встало по-другому: чат идёт следом."""
        if self.who == 'chat' or not self.side():
            return
        now = desktop.visible_rect(self.ours)
        if now == self.mine:
            return
        was, chat = self.start or (self.mine, self.theirs)
        wide = chat[2] - chat[0] if size(now) == size(was) else max(chat[2] - now[2], self.narrow())      # тянут стык: правый край на месте
        self.put(now, (now[2], now[1], now[2] + wide, now[3]))
        if not self.who:
            self.settle()

    def settle(self):
        """Окна отпустили. Высота и стык общие, и чат не остался за краем экрана."""
        if not self.side():
            return
        mine = desktop.visible_rect(self.ours)
        wide = max(self.narrow(), self.theirs[2] - self.theirs[0] if self.theirs[0] == mine[2] else self.theirs[2] - mine[2])
        theirs = mine[2], mine[1], mine[2] + wide, mine[3]
        seen = sum(max(0, min(theirs[2], a[2]) - max(theirs[0], a[0])) for _, a in desktop.monitors() if a[1] < theirs[3] and a[3] > theirs[1])
        if seen < wide / 2:                            # например, наше окно прижали к правому краю: место для чата берём у него
            area, own = desktop.work_area(self.ours), size(mine)[0]
            left = mine[0]
            if area[2] - left < self.smallest()[0] + wide:
                left = max(area[0], area[2] - own - wide)
            mine, theirs = self.split((left, mine[1], area[2], mine[3]), 1 - wide / (area[2] - left))
        self.put(mine, theirs)

    def folded(self, down):
        """Наше окно свернули или вернули. Чат делает то же, но вперёд не лезет."""
        if self.together() and bool(user32.IsIconic(self.chat)) != down:
            user32.ShowWindowAsync(self.chat, 7 if down else 4)                # SW_SHOWMINNOACTIVE или SW_SHOWNOACTIVATE
            if not down:
                self.hush()
                self.above(self.chat, self.ours)

    def front(self):
        """Наше окно вышло вперёд: чат сразу за ним."""
        if self.side():
            self.above(self.chat, self.ours)

    def above(self, hwnd, other):
        """Положить hwnd прямо под окно other."""
        user32.SetWindowPos(hwnd, other, 0, 0, 0, 0, 0x1 | 0x2 | 0x10 | 0x4000)                  # NOSIZE | NOMOVE | NOACTIVATE | ASYNC

    # --- окно чата ---

    def heard(self, _hook, event, hwnd, thing, _child, _thread, _time):
        if hwnd != self.chat or thing != 0:            # 0: само окно, а не курсор или строчка в нём
            return
        try:
            self.answer(event)
        except Exception:
            log.warning('чат и окно разошлись', exc_info=True)

    def answer(self, event):
        if event == 0x0003:
            if not self.frame.full and not user32.IsIconic(self.ours):
                self.above(self.ours, self.chat)
        elif event == 0x0016:
            if not user32.IsIconic(self.ours):
                user32.ShowWindow(self.ours, 7)
        elif event == 0x0017:
            self.hush()
            if user32.IsIconic(self.ours):
                user32.ShowWindow(self.ours, 4)
        elif event == 0x000A:
            self.who, self.start, self.wide = 'chat', (self.mine, desktop.visible_rect(self.chat)), False
        elif event == 0x000B:
            self.who, self.start = '', None
            self.settle()
        elif event == 0x8001:
            self.part()
            if self.wide and not user32.IsIconic(self.ours):
                user32.ShowWindow(self.ours, 3)        # чат ушёл, и мы снова во весь экран, как были до него
            self.wide = False
        elif event == 0x800B and self.who != 'ours' and (self.who or time.monotonic() > self.deaf):
            self.led()

    def led(self):
        """Чат подвинули или изменили ему размер: идём следом мы."""
        if not self.side():
            return
        now = desktop.visible_rect(self.chat)
        if now == self.theirs:
            return
        mine, was = self.start or (self.mine, self.theirs)
        if size(now) == size(was):
            mine = shifted(mine, now[0] - was[0], now[1] - was[1])
        else:
            w, h = self.smallest()
            mine = min(mine[0], now[0] - w), now[1], now[0], max(now[3], now[1] + h)
        self.mine, self.theirs = mine, now
        desktop.place(self.ours, mine)
        self.look()
        if not self.who:
            self.settle()
