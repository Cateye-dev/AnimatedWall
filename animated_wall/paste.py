"""Вставка просьбы в чат: окно вперёд, курсор в поле ввода, картинка и текст через буфер обмена, Ctrl+V и Enter.

Главное правило: клавиши нажимаем, только если впереди именно наше окно чата и курсор стоит в его поле ввода. Буфер
обмена человека возвращаем всегда: и в конце, и после Esc, и после ошибки. Если человек во время вставки скопировал
что-то своё, останавливаемся и его буфер не трогаем. Если в поле уже есть его текст, тоже останавливаемся: Enter отправил бы
всё вместе.

Перенесено из другого проекта автора (Cateye-dev, MIT) и упрощено: одно окно, без Tk. Добавлена проверка, что просьба
правда ушла: после Enter поле должно опустеть.
"""
import logging
import queue
import threading
import time

from . import desktop
from .uia import FieldFocus

log = logging.getLogger(__name__)

STEP_MS = 100                 # как часто между шагами проверяем Esc
PROTECT_MS = 400              # после Ctrl+V браузер ещё читает буфер: свой возвращаем не раньше
FRONT_MS = 450                # окно вышло вперёд: сайт возвращает курсор в своё поле
CLIP_MS = 120                 # буфер записан, пауза перед Ctrl+V
FILES_READ_MS = 1500          # после Ctrl+V с картинкой сайт читает буфер не сразу
TEXT_READ_MS = 500            # то же для текста
UPLOAD_MS = 6000              # картинка загружается на сайт: раньше Enter не сработает
SENT_MS = 700                 # после Enter поле пустеет не мгновенно
FIELD_TRIES = 4               # поле ищем до 4 раз: браузер строит дерево страницы не сразу
FIELD_RETRY_MS = 300
FOCUS_MS = 200                # курсор поставлен в поле, пауза перед Ctrl+V
LETTER_MS = 3000              # пробная буква: через столько её уже точно видно
UIA_POLL_MS = 30
UIA_WAIT_MS = 8000            # не ответила за 8 с: браузер завис
BACK_MS = 5000                # буфер держит другая программа: столько пробуем вернуть человеку то, что он копировал
BACK_RETRY_MS = 200

# чем кончилось: код и слова для человека
SENT = 'sent'                 # просьба ушла
PASTED = 'pasted'             # вставлена, Enter за человеком
WHY = {
    'closed': 'Окно чата закрыто',
    'front': 'Не получилось вывести окно чата вперёд',
    'covered': 'Чат перекрыт, попробовать ещё раз?',
    'nofield': 'Войди в чат справа, я подожду',
    'draft': 'В чате уже есть твой текст. Отправь или сотри его',
    'slow': 'Окно чата долго не отвечает',
    'noauto': 'Windows не дала найти поле ввода',
    'clip_busy': 'Буфер обмена занят другой программой',
    'clip_changed': 'В буфере обмена появилось что-то другое, вставка остановлена',
    'clip_write': 'Не получилось записать буфер обмена',
    'keys': 'Windows не приняла нажатие клавиш',
    'no_enter': 'Просьба уже в чате. Нажми Enter',
    'esc': 'Остановлено по Esc',
    'error': 'Вставка сорвалась',
}


class UiaWorker(threading.Thread):
    """UI Automation в своей нити: поиск поля в большом окне идёт до секунд, а объект COM принадлежит своей нити.
    Задание это (метод, окно, коробка), ответ кладётся в коробку: ('ok', значение), ('error', исключение) или
    ('noauto', текст)."""

    def __init__(self, factory):
        super().__init__(daemon=True, name='uia')
        self.factory = factory
        self.jobs = queue.Queue()

    def ask(self, name, hwnd):
        box = []
        self.jobs.put((name, hwnd, box))
        return box

    def close(self):
        self.jobs.put(None)

    def run(self):
        try:
            field, error = self.factory(), ''
        except Exception as e:
            field, error = None, repr(e)
            log.warning('UI Automation не создался: %r', e)
        while True:
            job = self.jobs.get()
            if job is None:
                break
            name, hwnd, box = job
            if field is None:
                box.append(('noauto', error))
                continue
            try:
                box.append(('ok', getattr(field, name)(hwnd)))
            except Exception as e:
                box.append(('error', e))
        if field is not None:
            try:
                field.close()
            except Exception as e:
                log.warning('UI Automation: %r', e)


class Stop(Exception):
    """Дальше вставлять нельзя: why это ключ WHY, note подробность для журнала."""

    def __init__(self, why, note=''):
        super().__init__(why)
        self.why, self.note = why, note


class PasteRun:
    """Одна отправка в одно окно. loop умеет after и after_cancel. on_done(итог, почему): итог это SENT, PASTED или
    None, почему это ключ WHY или ''."""

    scale = 1.0                   # проверки ускоряют паузы
    new_field = staticmethod(lambda: FieldFocus(mta=True))

    def __init__(self, loop, hwnd, text, image=None, send=True, on_done=None, owner=None, again=False):
        self.loop, self.hwnd, self.text, self.image, self.send = loop, hwnd, text, image, send
        self.again = again           # это новая попытка: Esc, нажатый после прошлой, ещё в силе
        self.on_done = on_done or (lambda result, why: None)
        self.owner = owner           # окно-владелец буфера, если оно у нас есть
        self.trace = []              # шаги одной строкой в журнал
        self.result, self.why = None, ''
        self.pasted = False          # текст просьбы уже в поле
        self.full = None             # сколько знаков в поле сразу после вставки
        self.redrawn = 0             # сколько раз поле приходилось искать заново
        self.as_file = None          # чат превратил длинную вставку во вложенный файл (поле осталось пустым)
        self.saved = self.seq = None
        self.left = None             # номер буфера, каким мы его оставили: всё новее скопировал уже человек
        self.wrote_clip = False
        self.lost = False            # вернуть буфер так и не вышло: в нём осталась просьба
        self.protect = self.wait = 0
        self.finished = self.closed = False
        self.uia = self.gen = self.job = None

    def start(self):
        if not self.again:
            desktop.key_pressed('esc')         # забыть старое нажатие Esc
        self.uia = UiaWorker(self.new_field)
        self.uia.start()
        self.gen = self.steps()
        self.job = self.loop.after(0, self.next)

    def note(self, text):
        self.trace.append(text)

    # --- шаги ---

    def uia_call(self, name):
        """(yield from) Метод FieldFocus в своей нити. Возвращает значение, None при ошибке COM."""
        box = self.uia.ask(name, self.hwnd)
        deadline = time.monotonic() + UIA_WAIT_MS * self.scale / 1000
        while not box:
            if time.monotonic() > deadline:
                raise Stop('slow', name)
            yield UIA_POLL_MS
        st, value = box[0]
        if st == 'noauto':
            raise Stop('noauto', value)
        if st == 'error':
            log.warning('UI Automation, %s: %r', name, value)
            return None
        return value

    def need_front(self, when):
        fg = desktop.foreground_window()
        if fg != self.hwnd:
            raise Stop('covered', f'{when}: впереди окно класса {desktop.window_class(fg) if fg else "нет"}')

    def find_field(self):
        """Поставить курсор в поле ввода. Поля не видно: его могло закрыть окошко сайта, например «Поделиться
        изображением» в ChatGPT после скачивания картинки, оно само не закрывается. Закрываем его клавишей Esc."""
        n = None
        for i in range(FIELD_TRIES):
            res = yield from self.uia_call('focus_input')
            if res and res[0] == 'ok':
                self.note(f'поле {res[1]}')
                yield FOCUS_MS
                return
            n = res[1] if res else 'ошибка'
            if i == 1:
                yield from self.close_popup()
            yield FIELD_RETRY_MS
        raise Stop('nofield', f'полей ввода: {n}')

    def close_popup(self):
        self.need_front('перед Esc')
        desktop.send_keys('esc')
        time.sleep(0.05)
        desktop.key_pressed('esc')                 # это нажали мы, а не человек
        self.note('закрыто окошко сайта')
        yield FIELD_RETRY_MS

    def keep_field(self):
        """Перед Ctrl+V: курсор всё ещё в поле? Нет: поставить заново. Окошко сайта может не прятать поле, а
        забирать курсор себе, тогда сначала закрыть его."""
        for popup in (False, False, True):
            if popup:
                yield from self.close_popup()
            if (yield from self.uia_call('field_focused')):
                return
            self.note('курсор ушёл из поля')
            yield from self.uia_call('focus_input')
            yield FOCUS_MS
        if not (yield from self.uia_call('field_focused')):
            raise Stop('nofield', 'курсор не удержался')

    def length(self):
        """Сколько знаков в поле. Сайт его как раз перерисовал: находим новое, в нём то же самое."""
        for _ in range(FIELD_TRIES):
            n = yield from self.uia_call('field_length')
            if n is not None:
                break
            self.redrawn += 1
            yield from self.uia_call('focus_input')
            yield FOCUS_MS
        return n

    def someones_text(self, before):
        """Есть ли в поле текст человека. Длина этого не скажет: бывает, сайт сам пишет в пустом поле подсказку, и Windows считает её
        текстом. Но от первой же буквы она исчезает, а текст остаётся. Поэтому ставим в конец одну букву, смотрим и сразу её убираем."""
        yield from self.keep_field()
        self.need_front('перед пробной буквой')
        if not (desktop.send_keys('ctrl+end') and desktop.send_keys('v')):
            raise Stop('keys', 'пробная буква')
        now, end, redrawn = before, time.monotonic() + LETTER_MS * self.scale / 1000, self.redrawn
        try:
            while now == before and time.monotonic() < end:
                yield FOCUS_MS
                now = yield from self.length()
        finally:                               # и после Esc тоже
            new = self.redrawn > redrawn       # поле уже другое. Буквы в нём нет: стирать нечего. Есть: курсор мог встать в начало
            if desktop.foreground_window() == self.hwnd and (now != before or not new):
                if new:
                    desktop.send_keys('ctrl+end')
                desktop.send_keys('backspace')
        self.note(f'пробная буква: {before} → {now}')
        if now in (None, before):
            raise Stop('slow', 'пробная буква не появилась')
        return now > 1

    def write_clip(self, setter, value):
        if self.seq is None:
            self.seq = desktop.clipboard_seq()
            self.saved = desktop.clipboard_save()
            if self.saved is None:
                self.seq = None
                raise Stop('clip_busy')
        self.need_same_clip()
        seq = setter(value, self.owner, expected=self.seq)
        if seq is None:
            raise Stop('clip_changed')
        if seq is False:
            # Не записалось. Если буфер при этом очистился, сразу вернуть то, что копировал человек.
            now = desktop.clipboard_seq()
            if self.saved and now != self.seq and desktop.clipboard_save() == []:
                back = desktop.clipboard_restore(self.saved, self.owner, expected=now)
                if back:
                    self.seq, self.wrote_clip = back, False
            raise Stop('clip_write')
        self.seq, self.wrote_clip = seq, True

    def need_same_clip(self):
        if desktop.clipboard_seq() != self.seq:
            raise Stop('clip_changed')

    def paste(self, setter, value, what, read_ms):
        self.write_clip(setter, value)
        yield CLIP_MS
        self.need_front(f'перед вставкой, {what}')
        yield from self.keep_field()
        self.need_front(f'перед вставкой, {what}')
        self.need_same_clip()
        if not desktop.send_keys('ctrl+v'):
            raise Stop('keys', 'ctrl+v')
        self.note(f'{what} вставлено')
        self.protect = PROTECT_MS
        yield read_ms

    def steps(self):
        if not desktop.window_alive(self.hwnd):
            raise Stop('closed')
        how = desktop.bring_to_front(self.hwnd)
        self.note(f'вперёд: {how}')
        if not how:
            raise Stop('front')
        yield FRONT_MS
        self.need_front('после паузы')
        yield from self.find_field()
        self.need_front('после поиска поля')
        before = yield from self.length()
        if before and (yield from self.someones_text(before)):
            raise Stop('draft')
        if self.image:
            yield from self.paste(desktop.clipboard_set_files, [self.image], 'картинка', FILES_READ_MS)
        yield from self.paste(desktop.clipboard_set_text, self.text, 'текст', TEXT_READ_MS)
        self.pasted = True
        after = self.full = yield from self.length()
        self.note(f'знаков в поле: {before} → {after}')
        if after is not None:
            self.as_file = after - (before or 0) < len(self.text) // 2
        if not self.send:
            self.result = PASTED
            return
        if self.image:
            yield UPLOAD_MS
        self.need_front('перед Enter')
        if not (yield from self.uia_call('field_focused')):      # Enter нажал бы то, что сейчас выбрано на странице
            self.result, self.why = PASTED, 'no_enter'
            return
        self.need_same_clip()
        if not desktop.send_keys('enter'):
            raise Stop('keys', 'enter')
        yield SENT_MS
        left = yield from self.uia_call('field_length')
        self.note(f'после Enter в поле: {left}')
        if left is not None and after and left >= after:         # просьба осталась в поле: сайт не принял Enter
            self.result, self.why = PASTED, 'no_enter'
            return
        self.result = SENT

    # --- такт ---

    def next(self):
        self.job = None
        if self.finished:
            return
        if desktop.key_pressed('esc'):
            self.finish('esc')
            return
        if self.wait > 0:                      # длинные паузы режем, чтобы Esc срабатывал сразу
            d = min(STEP_MS, self.wait)
            self.wait -= d
            self.protect = max(0, self.protect - d)
            self.job = self.loop.after(d, self.next)
            return
        try:
            self.wait = int(next(self.gen) * self.scale)
        except StopIteration:
            self.finish(self.why)
            return
        except Stop as e:
            self.note(f'стоп: {e.why} {e.note}'.strip())
            self.finish(e.why)
            return
        except Exception as e:
            log.exception('вставка сорвалась: %r', e)
            self.finish('error')
            return
        self.job = self.loop.after(0, self.next)

    def finish(self, why):
        """Конец. Сразу после Ctrl+V буфер возвращаем не мгновенно: иначе браузер вставил бы в чат то, что человек
        копировал раньше сам, например пароль."""
        self.finished = True
        if self.pasted and self.result is None and why != 'esc':
            self.result, why = PASTED, 'no_enter'      # просьба уже в поле, осталось нажать Enter
        self.why = why
        if self.protect > 0:
            self.job = self.loop.after(self.protect, self.close)
        else:
            self.close()

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.gen:
            self.gen.close()
        if self.uia:
            self.uia.close()
        self.give_back(time.monotonic() + BACK_MS * self.scale / 1000)

    def give_back(self, end):
        """Вернуть человеку то, что он копировал. Буфер может держать другая программа: пробуем снова, но не без конца. Номер 0:
        компьютер заблокировали, и Windows не даёт буфер никому. Тогда ждём, пока человек вернётся."""
        self.left, back, now = self.seq, None, desktop.clipboard_seq()
        if self.wrote_clip and now in (self.seq, 0):   # иначе там уже новое, его скопировал человек
            try:
                back = desktop.clipboard_restore(self.saved, self.owner, expected=self.seq)
            except Exception as e:
                log.warning('буфер не вернулся: %r', e)
            if back is False and (time.monotonic() < end or not now):
                self.job = self.loop.after(BACK_RETRY_MS, lambda: self.give_back(end))
                return
            self.left = back or self.seq
            self.lost = bool(self.saved) and not back and desktop.clipboard_seq() == self.seq
            if self.lost:
                log.warning('буфер не вернулся: его держит другая программа')
        self.saved = None
        log.info('вставка: %s %s; %s', self.result, self.why, ', '.join(self.trace))
        self.on_done(self.result, self.why)
