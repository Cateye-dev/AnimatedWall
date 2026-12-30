"""Окно программы. Это обычная страница из папки window, её показывает WebView2: он уже есть в Windows.

В интернет окно не ходит: адреса ведут в никуда, а на свои запросы отвечаем сами (pages.py). Обои внутри лежат в закрытой
рамке, их сообщения до программы не доходят: проверено вживую, tests/test_window.py.
"""
import argparse
import ctypes
import logging
import logging.handlers
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from . import desktop, gallery, hear, lang, single
from .lang import tr
from .library import HOME, Library, default_home
from .pages import FOLDER, UI, WALL_HOST, Pages
from .pair import SMALL
from .program import Program
from .winapi import user32

BACK = '#0B0908'                                       # цвет окна, пока страница рисуется: как шапка в colors.css
ARGS = ('--host-resolver-rules="MAP * ~NOTFOUND" --disable-background-networking --disable-component-update '
        '--disable-domain-reliability --disable-sync --autoplay-policy=no-user-gesture-required')

LEAST = (720, 600)                                     # меньше окно не сжать
TRIES, PAUSE = 10, 0.7                                 # сколько раз и как часто пробовать, если WebView2 не запускается
NO_WEBVIEW = ('Для окна нужен Microsoft Edge WebView2, а на этом компьютере его нет. Он бесплатный.\n\n'
              'Открыть страницу Microsoft, где его скачать?')
WEBVIEW = 'https://developer.microsoft.com/microsoft-edge/webview2/consumer/'
BROKEN = 'Animated Wall не смогла открыть своё окно. Перезагрузи компьютер и попробуй ещё раз.\n\n'
PORTABLE_READONLY = ('Портативная версия не может сохранять файлы в папке:\n{}\n\n'
                     'Перенеси папку Animated Wall туда, где разрешена запись (например, на рабочий стол или флешку), и запусти снова.')

log = logging.getLogger(__name__)


def say(text, ask=False):
    """Обычное окошко Windows: когда своё окно показать не вышло. ask: спросить «да или нет»."""
    return user32.MessageBoxW(None, text, 'Animated Wall', (0x4 if ask else 0) | 0x40 | 0x10000) == 6           # IDYES


def has_webview():
    """Есть ли на компьютере WebView2. В Windows 11 он встроен, в Windows 10 обычно уже стоит вместе с Edge."""
    import webview.platforms.edgechromium              # noqa: F401  с ним загружаются библиотеки WebView2
    from Microsoft.Web.WebView2.Core import CoreWebView2Environment
    try:
        return bool(CoreWebView2Environment.GetAvailableBrowserVersionString(None))
    except Exception:
        return False


def with_keys(control):
    """Такое же WebView2, но с нашими ключами. Через переменную среды их не передать: в программе, которую запустил администратор,
    WebView2 на неё не смотрит, и обои остались бы без запрета на сеть."""
    def make():
        view = control()

        def add(*_):                                   # pywebview свои уже вписала, а браузер ещё не запустила
            keys = view.CreationProperties
            if ARGS not in keys.AdditionalBrowserArguments:
                keys.AdditionalBrowserArguments += ' ' + ARGS
        view.ParentChanged += add
        return view
    return make


class Window:
    """Окно pywebview, у которого своя шапка, свои страницы и свой разговор с программой."""

    def __init__(self, program):
        desktop.make_dpi_aware()
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('AnimatedWall')      # своя кнопка на панели задач, не Python
        import webview
        from webview.platforms import edgechromium
        self.webview, self.program = webview, program
        self.pages = Pages(program.library, program.gallery.shots)
        self.place, self.opened = self.kept_place() or self.usual_place(), None                # каким открыть окно и каким оно открылось
        left, top, right, bottom = desktop.monitors()[0][1] if self.place[4] else self.place[:4]
        self.rect = left, top, right - left, bottom - top              # пока окно не показано: страница сразу складывается под этот размер
        self.frame = self.form = self.core = self.pair = None
        program.window, program.send = self, self.send
        webview.settings['ALLOW_FILE_URLS'] = False
        webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = False
        edgechromium.EdgeChrome.on_script_notify = lambda _, sender, args: self.received(args)       # вместо разговора pywebview
        edgechromium.WebView2 = with_keys(edgechromium.WebView2)
        self.tries, self.code, self.restart, usual = 1, 0, False, edgechromium.EdgeChrome.on_webview_ready

        def ready(chrome, sender, args):
            if args.IsSuccess:
                usual(chrome, sender, args)
            else:
                self.broken(sender, str(args.InitializationException.Message))
        edgechromium.EdgeChrome.on_webview_ready = ready
        k = desktop.system_scale()
        self.window = webview.create_window(
            'Animated Wall', html=f'<body style="background:{BACK}">', width=round(self.rect[2] / k), height=round(self.rect[3] / k),
            x=round(self.rect[0] / k), y=round(self.rect[1] / k), min_size=LEAST, background_color=BACK, hidden=True)

    def usual_place(self):
        """Во весь экран, как в Frame.place(). Обычный вид, если окно вернут из развёрнутого: посередине, чуть меньше экрана."""
        (left, top, *_), area = desktop.monitors()[0]                  # Windows считает место окна без панели задач сверху и слева
        k = desktop.system_scale()
        whole = area[2] - area[0], area[3] - area[1]
        w, h = (min(size, max(round(size * SMALL), round(least * k))) for size, least in zip(whole, LEAST))
        x, y = left + (whole[0] - w) // 2, top + (whole[1] - h) // 2
        return [x, y, x + w, y + h, 1]

    def kept_place(self):
        place = self.program.library.choices['window']
        good = len(place) == 5 and all(type(v) is int for v in place) and place[2] > place[0] and place[3] > place[1]
        return place if good else None

    def remember(self):
        """Окно закрывают: в следующий раз оно откроется таким же. Рядом с чатом оно меньше не по воле человека, тогда таким, каким
        было до чата."""
        if self.opened:
            aside = self.pair.chat or desktop.visible_rect(self.frame.hwnd) == self.pair.mine       # место дали, а чат ещё не открылся
            place = self.pair.alone if aside else self.frame.place()
            if place != self.opened:
                self.program.library.choose(window=place)

    def run(self, then=None):
        """Показать окно и ждать, пока его закроют. then(window): что сделать, когда страница загрузилась (для проверок).
        Возвращает код: 0, если окно работало."""
        self.then = then
        home = self.program.library.home / 'window'
        self.window.events.loaded += self.prepare
        self.window.events.closing += self.remember
        self.webview.start(gui='edgechromium', private_mode=False, storage_path=str(home))
        if self.frame:
            single.unmark(self.frame.hwnd, self.program.library.home)
        return self.code

    def ui(self, fn):
        """Выполнить в потоке окна и вернуть результат: WebView2 слушается только его."""
        from System import Func, Object
        out = []

        def go():
            out.append(fn())
        self.form.Invoke(Func[Object](go))
        return out[0]

    def later(self, fn):
        from System import Func, Object
        if self.form.IsDisposed:
            return
        try:
            self.form.BeginInvoke(Func[Object](lambda: fn() and None))
        except Exception:                              # окно как раз закрывается
            log.debug('окно закрыто', exc_info=True)

    # --- запуск ---

    def broken(self, view, why):
        """WebView2 не запустился. Обычно его папку ещё держит прошлый запуск, который как раз закрывается: пробуем снова."""
        from System.Windows.Forms import Timer
        log.warning('WebView2 не запустился, попытка %d: %s', self.tries, why)
        if self.tries >= TRIES:
            self.code = 1
            say(tr(BROKEN) + why)
            self.window.destroy()
            return
        self.tries += 1
        timer = self.timer = Timer()
        timer.Interval = round(PAUSE * 1000)

        def again(*_):
            timer.Stop()
            view.EnsureCoreWebView2Async(None)
        timer.Tick += again
        timer.Start()

    def prepare(self):
        """Пустая страница готова: отдаём окну свои страницы и открываем первую."""
        self.window.events.loaded -= self.prepare
        self.form = self.window.native
        self.ui(self._prepare)

    def _prepare(self):
        from Microsoft.Web.WebView2.Core import (CoreWebView2PermissionState, CoreWebView2WebResourceContext,
                                                 CoreWebView2WebResourceRequestSourceKinds)

        from System.Drawing import Icon

        from .frame import Frame
        from .pair import Pair
        core = self.core = self.form.webview.CoreWebView2
        s = core.Settings
        s.IsNonClientRegionSupportEnabled = True       # за шапку страницы можно таскать окно
        s.IsReputationCheckingRequired = False         # свои страницы проверять в интернете незачем
        s.IsBuiltInErrorPageEnabled = s.IsZoomControlEnabled = s.IsPinchZoomEnabled = s.IsStatusBarEnabled = False
        s.AreBrowserAcceleratorKeysEnabled = False     # F5, печать и поиск это про браузер, а у нас программа
        s.IsGeneralAutofillEnabled = s.IsPasswordAutosaveEnabled = False
        core.AddWebResourceRequestedFilter('*', CoreWebView2WebResourceContext.All, CoreWebView2WebResourceRequestSourceKinds.All)
        core.WebResourceRequested += self.requested

        def moving(_, args):
            args.Cancel = not str(args.Uri).startswith(UI + '/')
        core.NavigationStarting += moving

        def frame_moving(_, args):
            uri = str(args.Uri)
            args.Cancel = not (uri in ('about:blank', 'about:srcdoc') or bool(WALL_HOST.fullmatch(uri.partition('?')[0])))
        core.FrameNavigationStarting += frame_moving

        def asking(_, args):
            args.State = CoreWebView2PermissionState.Deny
        core.PermissionRequested += asking
        core.ProcessFailed += self.failed
        self.form.Icon = Icon(str(FOLDER / 'icon.ico'))
        self.frame = Frame(self.form.Handle.ToInt64(), self.changed, self.program.given)
        self.pair = self.frame.pair = Pair(self.frame, LEAST, self.changed)
        single.mark(self.frame.hwnd, self.program.library.home)
        self.changed()
        desktop.set_window_bounds(self.frame.hwnd, self.rect)
        core.Navigate(f'{UI}/index.html')

    def requested(self, sender, args):
        from System.IO import MemoryStream
        from System import Array, Byte
        found = self.pages.answer(str(args.Request.Uri))
        make = sender.Environment.CreateWebResourceResponse
        if not found:
            args.Response = make(None, 403, 'Forbidden', '')
            return
        kind, body, rules = found
        headers = f'Content-Type: {kind}\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff'
        args.Response = make(MemoryStream(Array[Byte](body)), 200, 'OK', headers + (f'\r\nContent-Security-Policy: {rules}' if rules else ''))

    def failed(self, _, args):
        """Процесс страницы упал, например из-за видеодрайвера. Обои открываем заново, без окна тоже не остаёмся."""
        kind = str(args.ProcessFailedKind)
        log.warning('упал процесс окна: %s', kind)
        if kind == 'FrameRenderProcessExited':         # только просмотр: показать те же обои ещё раз
            self.program.fallen()
        elif kind == 'RenderProcessExited':
            self.core.Reload()
        elif kind == 'BrowserProcessExited':           # весь WebView2: в этом процессе его уже не поднять
            self.restart = True
            self.window.destroy()

    def changed(self, *_):
        """Окно развернули или вернули, одно или вместе с чатом. Полоска сверху, за которую его тянут, нужна только обычному."""
        from System.Windows.Forms import Padding

        from .frame import TOP
        big, full = self.frame.state
        self.form.Padding = Padding(0, 0 if big or full else round(TOP * self.frame.scale()), 0, 0)
        self.program.tell('window', {'big': big or bool(self.pair and self.pair.big), 'full': full, 'chat': bool(self.pair and self.pair.together())})

    # --- разговор ---

    def received(self, args):
        """Сообщение страницы. Из рамки с обоями сюда ничего не приходит, а адрес всё равно проверяем."""
        if not str(args.Source).startswith(UI + '/'):
            return
        more = args.AdditionalObjects
        files = [str(f.Path) for f in more if hasattr(f, 'Path')] if more else []
        self.program.receive(str(args.WebMessageAsJson), files)

    def send(self, text):
        if self.core:
            self.later(lambda: self.core.PostWebMessageAsJson(text))

    # --- просьбы программы ---

    def beside(self):
        """Место для окна чата справа: (x, y, ширина, высота). Наше окно, если надо, подвинется."""
        return self.ui(self.pair.beside)

    def join(self, hwnd):
        """Окно чата открылось: дальше оно и наше двигаются и сворачиваются вместе."""
        self.ui(lambda: self.pair.join(hwnd))

    def show(self):
        self.later(self._show)

    def _show(self):
        self.frame.put(self.place)
        self.form.Show()
        self.form.Activate()
        self.opened = self.frame.place()
        if self.then:
            import threading
            threading.Thread(target=self.then, args=(self,), daemon=True).start()

    def call(self):
        """Позвать человека, если он сейчас в другом окне: обои готовы или без него дальше никак."""
        self.later(lambda: desktop.flash(self.frame.hwnd))

    def minimize(self):
        self.frame.minimize()

    def maximize(self):
        self.frame.maximize()

    def close(self):
        self.later(self.form.Close)

    def fullscreen(self, on):
        self.later(lambda: self.frame.fullscreen(on))


def unmark():
    """Самый первый запуск: Проводник ставит на программу пометку совместимости, а установщик передаёт ей свою. С ней запускались бы и все,
    кого открываем мы, а Edge от такой пометки сразу закрывается и открывает себя заново."""
    os.environ.pop('__COMPAT_LAYER', None)


def writable(folder):
    """Можно ли создавать файлы в папке данных (портативная версия могла оказаться в Program Files или внутри архива)."""
    try:
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / f'.write-test-{os.getpid()}'
        probe.write_bytes(b'')
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def keep_log(home):
    """Ошибки складываем в log.txt рядом с обоями: консоли у собранной программы нет. Сама она его никуда не отправляет."""
    Path(home).mkdir(parents=True, exist_ok=True)
    file = logging.handlers.RotatingFileHandler(Path(home) / 'log.txt', maxBytes=300_000, backupCount=1, encoding='utf-8', delay=True)
    logging.basicConfig(level=logging.WARNING, format='%(asctime)s %(name)s: %(message)s', handlers=[file, *([logging.StreamHandler()] if sys.stderr else [])])


def smoke(window):
    """Проверка сборки: файл из командной строки принят и стал обоями, просьбу модель слышит, а для похода в интернет всё на месте.
    Чего-то не хватает: это будет в log.txt. Потом окно закрываем."""
    end = time.monotonic() + 90
    while not window.program.saved and time.monotonic() < end:
        time.sleep(0.2)
    try:
        gallery.opener()
        with hear.Ear() as ear:
            ear('романтика')
    except Exception:
        log.exception('в сборке чего-то не хватает')
    window.close()


def main():
    p = argparse.ArgumentParser(prog='animated_wall', description='Animated Wall: живые обои через обычный чат с ИИ')
    p.add_argument('--home', default=None, help='папка с обоями, если не обычная')
    p.add_argument('--smoke', action='store_true', help='для проверки сборки: сделать обои из файла и закрыться')
    p.add_argument('open', nargs='?', help='картинка, готовый файл HTML или имя обоев, которые открыть сразу')
    a = p.parse_args()
    unmark()
    home, is_portable = (Path(a.home), False) if a.home else default_home()
    if is_portable and not writable(home):
        lang.use('')
        if not a.smoke:
            say(tr(PORTABLE_READONLY, home.parent))
        return 1
    keep_log(home)
    held, shown = single.enter(home, a.open)
    if shown:
        return 0
    library = Library(home, alone=bool(held))
    lang.use(library.choices['language'])
    if not has_webview():
        if say(tr(NO_WEBVIEW), ask=True):
            webbrowser.open(WEBVIEW)
        return 1
    window, since = Window(Program(library, a.open, portable=is_portable)), time.monotonic()
    code = window.run(smoke if a.smoke else None)
    window.program.finish()
    if a.smoke:
        return code or int(not window.program.saved)
    if window.restart:
        if time.monotonic() - since < 20:              # падает сразу: снова и снова открывать бесполезно
            say(tr(BROKEN))
            return 1
        single.release(held)
        saved = window.program.saved
        me = [sys.executable] if getattr(sys, 'frozen', False) else [sys.executable, '-m', 'animated_wall']
        subprocess.Popen([*me, *(['--home', str(home)] if a.home else []), *([saved.id] if saved else [])])
    return code


def leave(code):
    """Закончить сразу: фоновые потоки ещё могут дремать, а разбирать их вместе с .NET на ходу опасно."""
    logging.shutdown()
    for out in (sys.stdout, sys.stderr):
        if out:                                        # у собранной программы без консоли их нет
            out.flush()
    os._exit(code or 0)


def start():
    """Отсюда программа начинается. Если она сломалась, об этом узнают и человек, и log.txt."""
    try:
        leave(main())
    except Exception:
        log.exception('программа остановилась')
        if '--smoke' not in sys.argv:                  # проверку сборки окошко остановило бы
            say(tr(BROKEN))
        leave(1)


if __name__ == '__main__':
    start()
