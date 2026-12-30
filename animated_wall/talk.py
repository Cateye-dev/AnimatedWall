"""Разговор с чатом: открыть его окно рядом с программой, отправить просьбу и дождаться ответа.

Всё идёт в потоке работы (job.py). Клавиши нажимает paste.py и только в найденное поле ввода. Когда без человека не
обойтись, спрашиваем и ждём: войти в чат, открыть закрытое окно, убрать то, что его перекрыло.
"""
import re
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from . import browser, desktop, wall
from .chats import address
from .job import Trouble
from .lang import tr
from .loop import Loop
from .paste import SENT, WHY, PasteRun, UiaWorker
from .receive import IMAGES, ClipboardWatch, DownloadsWatch
from .tip import Tip
from .uia import FieldFocus

AGAIN = ('covered', 'front', 'clip_changed', 'clip_busy', 'nofield', 'slow')       # это часто проходит само
TRIES, PAUSE = 3, 2.5
LOADING = 9                                            # секунд страница ещё может грузиться, дольше: человек не вошёл
BUSY = 15                                              # сколько секунд ждём такой паузы
BLIND = 5                                              # секунд ждём адрес страницы: поле бывает видно раньше, а это может быть вход
HIDDEN = 1.5                                           # секунд ждём, не вернётся ли поле само
LATE = 150                                             # секунд ждём картинку молча, потом говорим, что её можно перетащить
SMALL = 40                                             # знаков в поле остаётся после отправки: подсказка сайта
SIGN_IN = re.compile(r'/(?:login|log-in|logout|auth|signin|sign-in|signup|onboarding|magic-link|verify)\b')
SIGN_IN_TITLE = re.compile(r'\b(?:log\s*in|sign\s*in|sign\s*up|auth|account|вход|войти|авториз\w*|регистр\w*|anmeld\w*|einloggen|registrier\w*|konto|iniciar sesi[oó]n|reg[ií]str(?:ate|arse)|se connecter|connexion|s.inscrire|fazer login|cadastr\w*|zaloguj\w*|logowanie|p[rř]ihl[aá][sš]\w*|oturum a[cç]\w*|giri[sş] yap\w*|daftar|đăng nhập|đăng ký)\b'
                           r'|ログイン|サインイン|로그인|登录|登錄|登入|注册|註冊', re.I)
CLOSED = 'Окно чата закрыто. Открыть снова?'
TIPS = {'copy': 'Чат ответил? Нажми «Копировать»', 'both': 'Чат ответил? Нажми «Копировать» или «Скачать»'}


@dataclass
class Got:
    """Что пришло из чата: ответ с нашим номером или картинка."""
    number: str
    answer: object = None
    picture: Path | None = None


def is_page_of(chat, url):
    """Страница самого чата, а не вход в него. Пустой адрес не считаем доверенным."""
    if not url:
        return False
    parts = urlsplit(url)
    return parts.scheme == urlsplit(chat.url).scheme and chat.owns(parts.hostname) and not SIGN_IN.search(parts.path)


def opening(job):
    """Какой это шаг, пока открываем чат и ждём входа. Обычно вставка просьбы, а у «Вернуть чат» просьбы нет."""
    return 'chat' if 'chat' in job.steps else 'paste'


def conversation(chat, url):
    """Адрес разговора или '': на странице нового разговора его ещё нет."""
    clean = address((url or '').split('?')[0].split('#')[0].rstrip('/'))
    if not clean:
        return ''
    parts, start = urlsplit(clean), urlsplit(chat.url).path.rstrip('/')
    ours = parts.scheme == urlsplit(chat.url).scheme and chat.owns(parts.hostname) and not SIGN_IN.search(parts.path)
    return clean if ours and len(parts.path) > len(start) + 8 else ''


class Talk:
    """Одно окно чата."""

    def __init__(self, chat, window):
        """window: окно программы. beside() даёт место для чата рядом, join(hwnd) связывает с ним его окно."""
        self.chat, self.window = chat, window
        self.sends = False                             # Enter нажимаем сами
        self.hwnd, self.url = None, ''
        self.inside = False                            # человек вошёл в чат: поле ввода в этом окне уже видели
        self.new = True                                # чат ещё ничего не знает: просьба должна быть полной
        self.about = None                              # о каких обоях здесь говорили
        self.guide = False                             # первые обои человека: подсказать про «Копировать» прямо над чатом
        self.clip = None                               # номер буфера обмена после вставки
        self.lost = False                              # вернуть человеку его буфер не вышло: скажем об этом
        self.empty = 0                                 # сколько знаков в пустом поле: сайт пишет в нём подсказку
        self.eyes = UiaWorker(lambda: FieldFocus(mta=True))
        self.eyes.start()

    def alive(self):
        return bool(self.hwnd) and desktop.window_alive(self.hwnd)

    def look(self, name, seconds=8):
        """Спросить UI Automation о нашем окне: её ответ или None. Содержимое переписки не читаем."""
        box, end = self.eyes.ask(name, self.hwnd), time.monotonic() + seconds
        while not box:
            if time.monotonic() > end:
                return None
            time.sleep(0.02)
        return box[0][1] if box[0][0] == 'ok' else None

    def close(self, force=False):
        """Окно больше не нужно: открываем следующее или работа завершена. Если человек в нём что-то пишет или входит,
        не трогаем (кроме явного нажатия кнопки «Закрыть чат»)."""
        if force:
            if self.alive():
                desktop.close_window(self.hwnd)
        else:
            found = self.look('has_input', 2) if self.alive() else None
            if found and found[0] == 'ok' and self.look('field_length', 2) == self.empty:
                desktop.close_window(self.hwnd)
        self.eyes.close()
        self.hwnd = None

    # --- окно ---

    def open(self, job, url=''):
        """Новое окно чата. url: прежний разговор, если он есть."""
        url = conversation(self.chat, url) if url else ''
        b = browser.choose()
        if not b:
            raise Trouble(tr('нужен Edge или Chrome: чат открывается в нём'))
        while True:
            job.step(opening(job), 'open')
            self.hwnd = browser.open_chat(b, self.chat, self.window.beside(), url or None)
            if self.hwnd:
                self.window.join(self.hwnd)
                break
            job.ask(tr('Окно чата не появилось. Попробовать ещё раз?'))
        self.new, self.url = True, ''
        if url and self.ready(job):
            self.new = conversation(self.chat, self.page(job)) != url              # разговор могли удалить: тогда начинаем новый
            self.url = '' if self.new else url

    def page(self, job):
        """Адрес страницы в окне. На слабом компьютере он читается не с первого раза: ждём, но не дольше пяти секунд."""
        for _ in range(12):
            if url := self.look('page_url'):
                return url
            job.sleep(0.4)
        return ''

    def title_matches(self):
        """Когда адрес страницы не прочитался: верим только окну, чей заголовок называет этот чат и не похож на вход."""
        title = desktop.window_title(self.hwnd).replace('\u200b', '').strip().lower()
        return browser.matches(title, self.chat) and not SIGN_IN_TITLE.search(title)

    def ready(self, job):
        """Дождаться страницы чата с полем ввода: она грузится или человек входит. False: окно закрыли."""
        since, seen = time.monotonic(), 0
        while seen < 2:                                # два раза подряд: сайт при загрузке перерисовывает поле
            if not self.alive():
                return False
            found, url = self.look('has_input'), self.look('page_url')
            waited = time.monotonic() - since
            ours = is_page_of(self.chat, url) if url else (waited > BLIND and self.title_matches())
            good = bool(found) and found[0] == 'ok' and ours
            seen = seen + 1 if good else 0
            if not good and self.inside and (is_page_of(self.chat, url) if url else self.title_matches()) and waited > HIDDEN:
                return True                            # поле было и пропало: его закрыло окошко сайта, вставка уберёт его сама
            if not good and waited > LOADING:
                job.step(opening(job), 'login')
            job.sleep(0.4)
        self.inside = True
        return True

    # --- просьба ---

    def send(self, job, text, image=None, problem=''):
        """Отправить. True: просьба ушла, False: окно закрыли. problem: что чинит чат, если это починка."""
        tries, self.lost = 0, False
        while True:
            if not self.ready(job):
                return False
            job.step('paste', 'fix' if problem else '', problem)
            end = time.monotonic() + BUSY
            while problem and desktop.idle() < 0.8 and time.monotonic() < end:
                job.sleep(0.1)                         # починка уходит сама: ждём паузы, чтобы буквы человека не попали в чат
            run, result, why = self.paste(job, text, image, tries > 0)
            if result:
                break
            if why == 'closed':
                return False
            if why == 'nofield' and self.inside:
                self.inside, tries = False, 0          # не помогло: теперь ждём человека, пока поле не появится
                continue
            tries += 1
            if why in AGAIN and tries < TRIES:
                self.rest(job, PAUSE)
            else:
                job.ask(tr(WHY[why]) if WHY[why].endswith('?') else tr('{}. Попробовать ещё раз?', tr(WHY[why])))
                tries = 0
        self.new, self.clip = False, run.left
        return result == SENT or self.entered(job, run)

    def rest(self, job, seconds):
        """Пауза перед новой попыткой. Esc останавливает и здесь."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            job.sleep(0.1)
            if desktop.key_pressed('esc'):
                raise Trouble(tr('остановлено клавишей Esc'))

    def paste(self, job, text, image, again=False):
        loop, done = Loop(), []
        run = PasteRun(loop, self.hwnd, text, image=str(image) if image else None, send=self.sends, again=again,
                       on_done=lambda *how: done.append(how))
        run.start()
        loop.run(lambda: done or job.stopped)
        if not done:
            run.finish('esc')                          # вернуть человеку его буфер обмена
            loop.run(lambda: done, 7)
        self.lost = self.lost or run.lost
        job.go_on()
        if done[0][1] == 'esc':
            raise Trouble(tr('остановлено клавишей Esc'))
        return run, *done[0]

    def entered(self, job, run):
        """Просьба в поле, Enter нажимает человек. Когда поле опустеет, она ушла."""
        job.plan(*('press' if step == 'enter' else step for step in job.steps))
        job.step('press')
        full = run.full or self.look('has_input') and self.look('field_length')
        if run.as_file or not full or full < SMALL:    # длина поля ничего не скажет: просто ждём ответ
            return True
        gone = 0
        while self.alive() and gone < 3:
            left = self.look('field_length')
            if left is None:                           # сайт перерисовал поле или убрал его, пока отвечает: ищем новое
                found = self.look('has_input')
                gone = 0 if found and found[0] == 'ok' else gone + 1
            elif left < full / 2:
                return True
            job.sleep(0.6)
        return self.alive()

    # --- ответ ---

    def get(self, job, request, find, wait='copy', problem=''):
        """Отправить просьбу и дождаться ответа. request(номер, new): текст и картинка, new: разговор новый. find(текст,
        номер): наш ответ или None. wait: чего ждём, 'copy', 'picture' или 'both'. problem: это починка, и вот что сломано."""
        numbers = []                                   # окно закрыли, и просьба ушла ещё раз: подойдёт ответ на любую

        def mine(text):
            return next((Got(n, answer) for n in numbers for answer in [find(text, n)] if answer is not None), None)
        while True:
            if not self.alive():
                self.open(job, self.url)
            numbers.append(wall.new_number())
            text, image = request(numbers[-1], self.new)
            downloads = DownloadsWatch(host=self.chat.host) if wait != 'copy' else None
            sent = self.send(job, text, image, problem)
            if sent and self.alive():                  # после отправки поле бывает уже другое
                self.empty = self.look('has_input') and self.look('field_length') or 0
            got = self.wait(job, mine, wait, downloads, 'fixed' if problem else wait) if sent else None
            if got:
                if self.alive():
                    self.url = conversation(self.chat, self.look('page_url')) or self.url
                return got
            job.ask(tr(CLOSED))

    def wait(self, job, mine, wait, downloads, hint):
        if not (self.guide and wait in TIPS):
            return self.watch(job, mine, wait, downloads, hint)
        with Tip(self.hwnd, tr('2 из 2.'), tr(TIPS[wait])):
            return self.watch(job, mine, wait, downloads, hint)

    def watch(self, job, mine, wait, downloads, hint):
        """Смотреть в буфер обмена и в «Загрузки», пока не придёт своё. None: окно чата закрыли."""
        job.gift = None
        clip = ClipboardWatch(mine, self.clip) if wait != 'picture' else None
        job.step(wait, hint, 'lost' if self.lost else '')
        since = asked = time.monotonic()
        while True:
            open_now = self.alive()                    # окно могли закрыть сразу после «Копировать»: сначала посмотрим в буфер
            got = clip.poll() if clip else None
            path = downloads.poll() if downloads and not got else None
            got = got or path and Got('', picture=path) or job.gift and self.given(job, mine, wait)
            if got:
                return got
            if not open_now:
                return None
            now = time.monotonic()
            if not self.url and now - asked > 2:       # адрес у разговора появляется не сразу
                self.url, asked = conversation(self.chat, self.look('page_url')), now
            if downloads and now - since > LATE:
                job.step(wait, 'late_' + wait)
            job.sleep(0.2)

    def given(self, job, mine, wait):
        """Ответ принесли в окно мышью."""
        path, job.gift = Path(job.gift), None
        if path.suffix.lower() in IMAGES:
            return Got('', picture=path) if wait != 'copy' else None
        return mine(path.read_bytes()[:8 * 1024 * 1024].decode('utf-8', 'replace'))
