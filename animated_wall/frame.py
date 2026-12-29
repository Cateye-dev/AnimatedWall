"""Рамка окна. Шапку рисует страница, а тень, края, за которые тянут, прилипание к сторонам экрана и «развернуть»
остаются родными: мы только говорим Windows, что полосы заголовка сверху нет.
"""
import ctypes
from ctypes import wintypes as W

from . import single
from .desktop import MONITORINFO
from .winapi import WNDPROC, dwmapi, user32

TOP = 5                       # полоска сверху, за которую окно тянут: остальное закрывает страница
CORNER = 14
CAPTION = 0x00C00000 | 0x00040000                      # WS_CAPTION | WS_THICKFRAME
FRONT, WIDE = 0x8001, 0x8002                            # наши сообщения самим себе: вышли вперёд, Windows нас развернула
CALM = 0xA117                                           # наш будильник: окна должны были улечься


class WINDOWPLACEMENT(ctypes.Structure):
    _fields_ = [('length', W.UINT), ('flags', W.UINT), ('showCmd', W.UINT), ('ptMin', W.POINT), ('ptMax', W.POINT),
                ('rcNormal', W.RECT)]


class Frame:
    def __init__(self, hwnd, changed=None, given=None):
        """hwnd: наше окно. changed(big, full): окно развернули, вернули или раскрыли на весь экран. given(путь): программу
        запустили ещё раз с этим файлом."""
        self.hwnd, self.changed, self.given = hwnd, changed or (lambda big, full: None), given or (lambda path: None)
        self.full, self.state = False, (False, False)
        self.pair, self.down = None, False             # окно чата рядом (pair.Pair); свёрнуты ли мы
        self._proc = WNDPROC(self._message)            # держим сами: Windows о нашей функции Python не напомнит
        self._before = user32.SetWindowLongPtrW(hwnd, -4, ctypes.cast(self._proc, ctypes.c_void_p))       # GWLP_WNDPROC
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), 4)          # тёмная рамка при любой теме Windows
        self._refresh()

    def _refresh(self):
        user32.SetWindowPos(self.hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020)     # SWP_FRAMECHANGED

    def _pass(self, hwnd, msg, wp, lp):
        return user32.CallWindowProcW(self._before, hwnd, msg, wp, lp)

    def _message(self, hwnd, msg, wp, lp):
        if msg == 0x0083 and wp:                       # WM_NCCALCSIZE: где внутри окна начинается страница
            if not self.full:
                r = ctypes.cast(lp, ctypes.POINTER(W.RECT))[0]
                top = r.top
                self._pass(hwnd, msg, wp, lp)          # слева, справа и снизу рамка обычная
                r.top = top + (self.edge() if user32.IsZoomed(hwnd) else 0)    # развёрнутое окно выходит за край экрана
            return 0
        if msg == 0x0084:                              # WM_NCHITTEST: за что взялась мышь
            hit = self._pass(hwnd, msg, wp, lp)
            return self._top(ctypes.c_short(lp & 0xFFFF).value, ctypes.c_short(lp >> 16 & 0xFFFF).value) or hit if hit == 1 else hit
        if msg == 0x0047:                              # WM_WINDOWPOSCHANGED: окно встало, куда решила Windows
            r = self._rect()
            out = self._pass(hwnd, msg, wp, lp)
            if self._rect() != r:                      # WinForms «поправил» размер на полоску заголовка, которой у нас нет
                user32.SetWindowPos(hwnd, None, r[0], r[1], r[2] - r[0], r[3] - r[1], 0x0004 | 0x0010)
            elif self.pair:
                self.pair.moved()
            return out
        if msg == 0x004A:                              # WM_COPYDATA
            path = single.given(lp, hwnd)
            if path:
                self.given(path)
                return 1
        if msg == 0x0112 and wp & 0xFFF0 in (0xF030, 0xF120) and self.pair and self.pair.side():         # «развернуть»: обоих сразу
            self.pair.toggle()
            return 0
        out = self._pass(hwnd, msg, wp, lp)
        if msg == 0x0005 and wp != 1:                  # WM_SIZE, но не «свернули»
            state = bool(user32.IsZoomed(hwnd)), self.full
            if state != self.state:
                self.state = state
                self.changed(*state)
        if self.pair:
            self._together(hwnd, msg, wp)
        return out

    def _together(self, hwnd, msg, wp):
        """Что из случившегося с нашим окном касается окна чата."""
        if msg in (0x0231, 0x0232):                    # WM_ENTERSIZEMOVE, WM_EXITSIZEMOVE
            self.pair.held(msg == 0x0231)
        elif msg == 0x0005:
            down, self.down = self.down, wp == 1
            if down != self.down:
                self.pair.folded(self.down)
            if wp == 2:
                self.pair.keep()
                user32.PostMessageW(hwnd, WIDE, 0, 0)
        elif msg == 0x0006 and wp & 0xFFFF:            # WM_ACTIVATE: порядок окон Windows сменит чуть позже
            user32.PostMessageW(hwnd, FRONT, 0, 0)
        elif msg == 0x0113 and wp == CALM:             # WM_TIMER
            user32.KillTimer(hwnd, CALM)
            self.pair.check()
        elif msg == FRONT:
            self.pair.front()
        elif msg == WIDE:
            self.pair.widen()

    def later(self, ms):
        """Через столько миллисекунд паре окон напомнить: пора взглянуть, где кто. Новая просьба отменяет прежнюю."""
        user32.SetTimer(self.hwnd, CALM, ms, None)

    def _rect(self):
        r = W.RECT()
        user32.GetWindowRect(self.hwnd, ctypes.byref(r))
        return r.left, r.top, r.right, r.bottom

    def _top(self, x, y):
        """HTTOP и его углы или 0."""
        if self.full or user32.IsZoomed(self.hwnd):
            return 0
        left, top, right, _ = self._rect()
        k = self.scale()
        if y - top >= round(TOP * k):
            return 0
        corner = round(CORNER * k)
        return 13 if x - left < corner else 14 if right - x < corner else 12

    def scale(self):
        try:
            return (user32.GetDpiForWindow(self.hwnd) or 96) / 96
        except AttributeError:
            return 1.0

    def edge(self):
        """Толщина рамки, на которую развёрнутое окно выходит за экран."""
        dpi = round(self.scale() * 96)
        return user32.GetSystemMetricsForDpi(33, dpi) + user32.GetSystemMetricsForDpi(92, dpi)

    def minimize(self):
        user32.PostMessageW(self.hwnd, 0x0112, 0xF020, 0)                      # WM_SYSCOMMAND, SC_MINIMIZE

    def maximize(self):
        user32.PostMessageW(self.hwnd, 0x0112, 0xF120 if user32.IsZoomed(self.hwnd) else 0xF030, 0)       # RESTORE или MAXIMIZE

    def _placement(self):
        p = WINDOWPLACEMENT(ctypes.sizeof(WINDOWPLACEMENT))
        user32.GetWindowPlacement(self.hwnd, ctypes.byref(p))
        return p

    def place(self):
        """Где окно стоит, если его не разворачивать, и развёрнуто ли оно: [левый, верхний, правый, нижний край, 0 или 1]."""
        p = self._was if self.full else self._placement()
        r = p.rcNormal
        return [r.left, r.top, r.right, r.bottom, int(p.showCmd == 3 or p.showCmd == 2 and bool(p.flags & 2))]        # свернули развёрнутым

    def put(self, place):
        """Показать окно таким, каким его назвала place(). Экран с тех пор сменился: Windows сама не даст окну остаться за краем."""
        away = W.POINT(-1, -1)
        user32.SetWindowPlacement(self.hwnd, ctypes.byref(WINDOWPLACEMENT(
            ctypes.sizeof(WINDOWPLACEMENT), 0, 3 if place[4] else 1, away, away, W.RECT(*place[:4]))))

    def grow(self, home=None):
        """Во весь экран. Свёрнутое окно станет таким, когда его вернут. home: каким оно было без чата (place), таким из
        развёрнутого и вернётся, а не в место рядом с чатом."""
        down = user32.IsIconic(self.hwnd)
        if not down and not self.full:
            user32.ShowWindow(self.hwnd, 3)            # SW_MAXIMIZE
        p = self._was if self.full else self._placement()
        p.flags, p.showCmd = (2, 2) if down and not self.full else (p.flags, 3)            # WPF_RESTORETOMAXIMIZED, SW_SHOWMINIMIZED
        if home:
            p.rcNormal = W.RECT(*home[:4])
        if not self.full:
            user32.SetWindowPlacement(self.hwnd, ctypes.byref(p))

    def fullscreen(self, on):
        """На весь монитор, поверх панели задач, и обратно точно туда, где окно было."""
        if on == self.full:
            return
        if on:
            self._was = self._placement()
            self._style = user32.GetWindowLongPtrW(self.hwnd, -16)             # GWL_STYLE
            info = MONITORINFO(ctypes.sizeof(MONITORINFO))
            user32.GetMonitorInfoW(user32.MonitorFromWindow(self.hwnd, 2), ctypes.byref(info))
            m = info.rcMonitor
            self.full = True
            user32.SetWindowLongPtrW(self.hwnd, -16, self._style & ~CAPTION)
            user32.SetWindowPos(self.hwnd, None, m.left, m.top, m.right - m.left, m.bottom - m.top, 0x0004 | 0x0020 | 0x0200)
        else:
            self.full = False
            user32.SetWindowLongPtrW(self.hwnd, -16, self._style)
            user32.SetWindowPlacement(self.hwnd, ctypes.byref(self._was))
            self._refresh()
