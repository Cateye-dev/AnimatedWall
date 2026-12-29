"""Чаты, с которыми работает программа, и правила для каждого.

Правила сайтов (раздел 8 документации). ChatGPT и Gemini: программа вставляет просьбу и нажимает Enter. Claude: правила
запрещают управлять чатом через программу, поэтому Enter нажимает человек. Он может сам включить галочку «Отправлять в
Claude самой»: рядом написано, что за это аккаунт могут закрыть. «Копировать» и «Скачать» везде нажимает человек: сайты
запрещают программам забирать ответы.
"""
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from .lang import tr


@dataclass(frozen=True)
class Chat:
    id: str
    name: str
    url: str                  # адрес нового разговора
    word: str                 # слово, по которому узнаём окно в заголовке
    host: str                 # пока страница грузится, в заголовке стоит адрес
    send: bool                # программа сама нажимает Enter
    draws: bool               # умеет рисовать картинки: от этого зависит просьба «С нуля»
    model: bool = False       # это не сайт, а своя модель на этом компьютере: окна у неё нет, разговаривает с ней server.py

    def owns(self, host):
        """Это адрес самого чата. Незнакомый сайт может перевести на соседний свой адрес: www.site.ai на chat.site.ai."""
        return host == self.host or self.id == OTHER and f'.{host}'.endswith('.' + site(self.host))


OTHER = 'other'
CHATS = {c.id: c for c in (
    Chat('chatgpt', 'ChatGPT', 'https://chatgpt.com/', 'chatgpt', 'chatgpt.com', send=True, draws=True),
    Chat('gemini', 'Gemini', 'https://gemini.google.com/app', 'gemini', 'gemini.google.com', send=True, draws=True),
    Chat('claude', 'Claude', 'https://claude.ai/new', 'claude', 'claude.ai', send=False, draws=False),
)}
OLD = {'chat.openai.com': 'chatgpt', 'bard.google.com': 'gemini'}      # прежние адреса: сайт сам переводит на новый
LOCAL = ('localhost', '127.0.0.1')
SHARED = re.compile('com?|net|org?|edu|gov|ac|ne|go')  # перед страной это ещё не имя сайта: site.co.uk, site.com.br
MODEL = '/v1'                                          # так кончается адрес своей модели, а после решётки стоит её имя


def site(host):
    """Главный адрес сайта: chat.site.ai это site.ai, а chat.site.co.uk это site.co.uk."""
    parts = host.split('.')
    shared = len(parts) > 2 and len(parts[-1]) == 2 and SHARED.fullmatch(parts[-2])
    return '.'.join(parts[-3 if shared else -2:])


def address(text):
    """Адрес сайта, который вписал человек, в правильном виде. '': на адрес не похоже. Без шифрования пускаем только на
    этот же компьютер: там бывает свой чат."""
    text = text.strip()
    text = text if '://' in text else ('http://' if text.split(':')[0].split('/')[0].lower() in LOCAL else 'https://') + text
    try:
        parts = urlsplit(text)
        host, good = parts.hostname or '', parts.port is None or parts.port > 0
    except ValueError:
        return ''
    local = host in LOCAL
    if not good or len(text) > 500 or any(ord(c) < 32 or ord(c) == 127 or c.isspace() or c in '"<>' for c in text) or parts.username is not None:
        return ''
    if not (local and parts.scheme in ('http', 'https') or parts.scheme == 'https' and '.' in host.strip('.')):
        return ''
    return text


def other(url):
    """Чат по адресу, который вписал человек. Правил этого сайта мы не знаем, поэтому Enter нажимает он сам, а картинок
    от чата не ждём. Адрес знакомого чата: берём сам этот чат."""
    clean = address(str(url or ''))
    if not clean:
        return CHATS['chatgpt']
    parts = urlsplit(clean)
    host = parts.hostname
    if host in LOCAL and parts.path == MODEL and parts.fragment:         # такой адрес составляет server.recognize
        return Chat(OTHER, tr('Своя модель'), clean, '', host, send=True, draws=False, model=True)
    name = host.removeprefix('www.')
    known = CHATS.get(OLD.get(host)) or next((c for c in CHATS.values() if c.host == name), None)
    word = site(name).split('.')[0]                                      # chat.site.ai: в заголовке, скорее всего, будет site
    return known or Chat(OTHER, name, clean, word, host, send=False, draws=False)


def chosen(choices):
    """Чат, который человек выбрал. choices: library.Library.choices."""
    url = address(choices.get('other', '')) if choices.get('chat') == OTHER else ''
    if url:
        return other(url)
    return CHATS.get(choices.get('chat')) or CHATS['chatgpt']


def sends(chat, allowed=()):
    """Нажимать ли Enter самим. allowed: чаты, для которых человек включил галочку."""
    return chat.send or chat.id in allowed
