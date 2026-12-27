"""Одна долгая работа программы: она рассказывает, на каком шаге, умеет спросить человека и сразу остановиться."""
import logging
import threading
import time

from . import browser, cdp, check
from .lang import tr
from .live import LiveCheck

log = logging.getLogger(__name__)


class Stopped(Exception):
    """Человек нажал «Остановить»."""


class Trouble(Exception):
    """Ничего не вышло. Текст показываем человеку."""


class Job:
    """stop(), again() и give() вызывает другой поток: человек нажал кнопку или перетащил файл. Остальное вызывает сама
    работа в своём потоке, и любой её шаг может закончиться исключением Stopped."""

    def __init__(self, tell=None):
        """tell(news): что показать на листе 4. steps: все шаги, at: какой идёт, hint: подсказка внизу, more: подробность
        к ней, question: вопрос, на который ждём «Да»."""
        self.tell = tell or (lambda news: None)
        self.stopped, self.gift, self.cut = False, None, None
        self.pressed = threading.Event()
        self.over = threading.Event()                  # закончилась совсем и убрала за собой
        self.steps, self.now = (), {}

    # --- человек ---

    def stop(self):
        self.stopped = True
        self.pressed.set()
        if self.cut:
            self.cut()

    def again(self):
        """Нажали «Да» под вопросом."""
        self.pressed.set()

    def give(self, path):
        """Перетащили файл, пока ждём ответ: например, картинку, которую браузер сохранил не в «Загрузки»."""
        self.gift = path

    # --- работа ---

    def go_on(self):
        if self.stopped:
            raise Stopped

    def hold(self, cut):
        """Идёт то, что само не остановится. cut(): как прервать его из другого потока."""
        self.cut = cut
        if self.stopped:
            cut()

    def plan(self, *steps):
        self.steps = steps

    def show(self, **news):
        news = {'steps': list(self.steps), 'hint': '', 'more': '', 'question': '', **news}
        if news != self.now:
            self.now = news
            self.tell(news)

    def step(self, name, hint='', more=''):
        """Начался шаг name. hint: какую подсказку показать внизу, обычно она называется так же."""
        self.go_on()
        self.show(at=self.steps.index(name), hint=hint or name, more=more)

    def ask(self, question):
        """Без человека дальше нельзя: «Чат перекрыт, попробовать ещё раз?». Ждём «Да», сколько понадобится."""
        self.pressed.clear()
        self.go_on()
        self.show(at=self.now['at'], question=question)
        self.pressed.wait()
        self.go_on()

    def retry(self, fn):
        """fn(): то, для чего нужен невидимый браузер. Он не запустился: обои и чат тут ни при чём, поэтому ничего не чиним, а спрашиваем
        человека и пробуем ещё раз."""
        while True:
            try:
                return fn()
            except cdp.NoBrowser as e:
                was = self.now
                log.warning('%s', e)
                self.ask(tr('Браузер для проверки обоев не запустился. Попробовать ещё раз?'))
                self.show(**was)

    def sleep(self, seconds):
        end = time.monotonic() + seconds
        while True:
            self.go_on()
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.1))

    def check(self, answer, background=None):
        """Обе проверки, сначала по тексту, потом запуском без сети: (отчёт, настройки, снимок)."""
        self.go_on()
        report, settings = check.check_text(answer)
        if not report.ok:
            return report, settings, None
        live = LiveCheck(checker(), answer.html, settings, report, background, answer.own)
        self.hold(live.stop)
        self.retry(live.run)
        self.cut = None
        self.go_on()
        return report, settings, live.cover


def checker():
    """Браузер для невидимой проверки: Edge есть почти в каждой Windows."""
    exe = browser.find(browser.BROWSERS['edge']) or browser.find(browser.BROWSERS['chrome'])
    if not exe:
        raise Trouble(tr('для проверки нужен Edge или Chrome'))
    return exe
