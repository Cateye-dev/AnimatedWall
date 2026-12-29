"""Своя модель на этом же компьютере вместо чата: LM Studio, Ollama, llama.cpp. Для тех, у кого она и так стоит.

Все они понимают один и тот же язык: GET /v1/models и POST /v1/chat/completions. Ключей у них нет, и дальше этого компьютера
просьба не уходит: адрес пускаем только свой (chats.address), перенаправлениям не следуем. Окна у такого разговора нет, а
отвечает модель прямо нам, поэтому нажимать «Копировать» не нужно. Просьбы и разбор ответа те же, что у чата.
"""
import base64
import http.client
import io
import json
import logging
import re
import socket
from contextlib import suppress
from urllib.parse import urlsplit

from . import wall
from .chats import MODEL
from .job import Trouble
from .lang import tr
from .talk import Got

log = logging.getLogger(__name__)

SEES = re.compile(r'vl\b|vision|llava|gemma-?[34]|pixtral|minicpm-?v|internvl|moondream', re.I)         # такая видит картинки: выбираем её, если их несколько
LOOK, WAIT = 2, 900                                    # секунд: есть ли там модель и сколько ждать её следующего слова. Большая сначала грузится с диска
SIDE = 1280                                            # точек: крупнее картинку модель всё равно уменьшит
LONGEST = 1024 * 1024                                  # знаков: столько не бывает, модель пошла по кругу
MAX_LINE = 256 * 1024                                  # байт в одной строке SSE: защита от исчерпания памяти
MAX_STREAM = 8 * LONGEST                               # байт сырого потока SSE за один ответ
# Модель ответила одними словами: для нас это всё равно что оборванный ответ, разметка или код
NOTHING = ('{{"animated-wall": "{}"', '<!doctype html>\n<!-- animated-wall {} -->\n<html>')


def link(url):
    """Соединиться. localhost у Windows это сначала ::1, а модели почти всегда ждут на 127.0.0.1, и отказ занял бы две секунды."""
    parts = urlsplit(url)
    hosts = ['127.0.0.1', '::1'] if parts.hostname == 'localhost' else [parts.hostname]
    for host in hosts:
        c = http.client.HTTPConnection(host, parts.port or 80, timeout=LOOK)
        try:
            c.connect()
            return c
        except OSError:
            if host == hosts[-1]:
                raise


def models(url):
    """Какие модели отвечают по этому адресу. []: там сайт. None: там никого."""
    try:
        c = link(url)
    except OSError:
        return None
    try:
        c.request('GET', f'{MODEL}/models', headers={'Accept': 'application/json'})
        found = json.loads(c.getresponse().read(1 << 20))
        return [m['id'] for m in found['data'] if 'embed' not in m['id'].lower()]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return []
    finally:
        c.close()


def recognize(url):
    """Человек вписал адрес на этом компьютере. Модель: вернём её адрес с именем, http://localhost:11434/v1#имя. Имя можно
    вписать и самому, после решётки. Сайт: адрес остаётся как есть. '': там никто не отвечает."""
    parts, names = urlsplit(url), models(url) if url.startswith('http:') else []
    if not names:
        return '' if names is None else url
    frag = ''.join(c for c in parts.fragment if ord(c) >= 32 and ord(c) != 127)[:200]
    name = frag or next((n for n in names if SEES.search(n)), names[0])
    return f'http://{parts.netloc}{MODEL}#{name}'


def ours(text, number):
    """Отвечает модель только нам, а номер часто путает или забывает: вписываем его сами."""
    text = re.sub(r'<think>.*?</think>', '', text, flags=re.S)
    text = re.sub(r'("animated-wall"\s*:\s*)"[^"]*"', rf'\g<1>"{number}"', text)
    text = re.sub(r'<!--\s*animated-wall\s+\w*\s*-->', f'<!-- animated-wall {number} -->', text)
    if '"animated-wall"' not in text:
        text = re.sub(r'\{(?=\s*"(?:title|effects)"\s*:)', f'{{"animated-wall": "{number}", ', text, count=1)
    if '<!-- animated-wall' not in text:
        text = re.sub(r'(?i)(?:<!doctype\s+html[^>]*>\s*)?(?=<html\b)', f'<!doctype html>\n<!-- animated-wall {number} -->\n', text, count=1)
    return text


def picture(path):
    from PIL import Image
    out = io.BytesIO()
    with Image.open(path) as image:
        image = image.convert('RGB')
        image.thumbnail((SIDE, SIDE))
        image.save(out, 'JPEG', quality=90)
    return 'data:image/jpeg;base64,' + base64.b64encode(out.getvalue()).decode()


class Server:
    """Разговор с моделью. Снаружи такой же, как talk.Talk."""
    url = ''                                           # возвращаться некуда: прошлый разговор модель не помнит

    def __init__(self, chat):
        self.chat, self.story = chat, []
        self.sends, self.guide, self.about = True, False, None

    new = property(lambda self: not self.story)

    def alive(self):
        return True

    def open(self, job, url=''):
        pass

    def close(self):
        self.story = []

    def ready(self, job):
        if not models(self.chat.url):
            raise Trouble(tr('модель по этому адресу не отвечает'))
        return True

    def get(self, job, request, find, wait='copy', problem=''):
        """Попросить и дождаться ответа. Каждая просьба полная, с картинкой и прежним кодом: длинную переписку небольшая модель
        не удержит. Помним только то, что она сейчас чинит."""
        if not problem:
            self.story = []
        number = wall.new_number()
        text, image = request(number, self.new)
        self.story.append({'role': 'user', 'content': [{'type': 'text', 'text': text}, {'type': 'image_url', 'image_url': {'url': picture(image)}}] if image else text})
        job.step('ask', 'asked' if problem else 'ask', problem)
        while (answer := self.answer(job)) is None:
            job.ask(tr('Модель не отвечает. Попробовать ещё раз?'))
            job.step('ask')
        self.story.append({'role': 'assistant', 'content': answer})
        texts = [ours(answer, number), *(t.format(number) for t in NOTHING)]
        return Got(number, next(found for t in texts for found in [find(t, number)] if found is not None))

    def answer(self, job):
        """Ответ модели целиком. Он идёт по словам, поэтому «Остановить» срабатывает сразу. None: по этому адресу никого."""
        c, out = None, []
        try:
            c = link(self.chat.url)
            wire = c.sock
            wire.settimeout(WAIT)

            def cut():
                with suppress(OSError):
                    wire.shutdown(socket.SHUT_RDWR)
            job.hold(cut)
            c.request('POST', f'{MODEL}/chat/completions', json.dumps({'model': urlsplit(self.chat.url).fragment, 'messages': self.story, 'stream': True, 'temperature': 0.2}),
                      {'Content-Type': 'application/json'})
            r = c.getresponse()
            if r.status != 200:
                self.refuse(r.read(2000).decode('utf-8', 'replace'))
            chars = raw = 0
            while True:
                line = r.readline(MAX_LINE + 1)
                if not line:
                    break
                raw += len(line)
                if len(line) > MAX_LINE or raw > MAX_STREAM:
                    break
                if not line.startswith(b'data:') or line[5:].strip() == b'[DONE]':
                    continue
                part = json.loads(line[5:])
                if part.get('error'):
                    self.refuse(json.dumps(part['error'], ensure_ascii=False))
                for choice in part.get('choices') or []:
                    piece = (choice.get('delta') or {}).get('content') or ''
                    if piece:
                        left = LONGEST - chars
                        if left <= 0:
                            break
                        out.append(piece[:left])
                        chars += min(len(piece), left)
                if chars >= LONGEST:
                    break
            job.go_on()                                # остановил человек: связь оборвали мы сами
            return ''.join(out)
        except (OSError, http.client.HTTPException, ValueError) as e:
            job.go_on()
            log.warning('модель не ответила: %s', e)
            return None
        finally:
            job.cut = None
            if c:
                c.close()

    @staticmethod
    def refuse(why):
        """Почему модель отказала: своими словами, если дело в картинке, иначе её словами."""
        log.warning('модель отказала: %s', why)
        if re.search(r'image|vision|multimodal|mmproj', why, re.I):
            raise Trouble(tr('эта модель не видит картинок. Возьми ту, что их понимает'))
        with suppress(ValueError, AttributeError):
            said = json.loads(why)
            said = said.get('error', said)
            why = said if isinstance(said, str) else said.get('message') or why
        raise Trouble(tr('модель ответила ошибкой: {}', ' '.join(why.split())[:200]))
