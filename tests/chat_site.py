"""Учебный чат и руки человека для проверок: чат открывается в настоящем окне Edge, но на невидимом рабочем столе.

Клавиши, буфер обмена и «какое окно впереди» здесь ненастоящие: буфер у Windows один на все столы, и проверка портила бы
его человеку. Как всё это работает по-настоящему, проверено на трёх чатах вживую (tools/step0.py).
"""
import base64
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from animated_wall import browser, cdp, chats, desktop, paste, talk, uia

PAGE = Path(__file__).with_name('chat.html')
CLEAN = ['--guest', '--no-first-run', '--no-default-browser-check', '--disable-sync', '--remote-debugging-port=0',
         '--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE localhost']


class Site:
    """Сайт чата на этом компьютере. brain(text, picture) возвращает список ответов: {'text': …} или {'picture': data:…}."""

    def __init__(self, brain):
        self.brain, self.talks, self.asked, self.login = brain, {}, [], False
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def give(self, body, kind='application/json'):
                body = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(200)
                self.send_header('Content-Type', kind + '; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                parts = urlsplit(self.path)
                if parts.path == '/state':
                    name = parse_qs(parts.query).get('id', [''])[0]
                    lines = site.talks.get(name)
                    self.give({'login': site.login, 'lines': lines, 'title': lines[0]['text'][:30] if lines else 'Учебный чат'})
                else:
                    self.give(PAGE.read_bytes(), 'text/html')

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get('Content-Length', 0)))
                if self.path == '/login':
                    site.login = False
                    return self.give({})
                said = json.loads(body)
                name = said['id'] or secrets.token_hex(12)
                site.asked.append(said)
                answers = site.brain(said['text'], said['picture'])
                site.talks.setdefault(name, []).extend(
                    [{'who': 'me', 'text': said['text'], 'picture': said['picture']}, *({'who': 'chat', **a} for a in answers)])
                self.give({'id': name, 'lines': answers, 'title': said['text'][:30]})
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}/'
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def chat(self, name, **about):
        """Чат из настоящего списка, только живёт он на нашем сайте."""
        real = chats.CHATS[name]
        values = {f: getattr(real, f) for f in real.__dataclass_fields__} | {'url': self.url, 'word': 'учебный чат', 'host': '127.0.0.1'}
        return chats.Chat(**values | about)


class Person:
    """Человек перед экраном: видит окна чата, нажимает в них кнопки. Он же подменяет Windows там, где она одна на всех."""

    def __init__(self, folder, downloads):
        self.profile, self.downloads = Path(folder), Path(downloads)
        self.ws, self.last, self.sessions, self.lock = None, 0, {}, threading.RLock()
        self.front, self.clip, self.seq, self.esc, self.covered = 0, [('text', 'моё, не трогать')], 1, False, False
        self.tapped = False                            # Esc коротко нажали с тех пор, как о нём спрашивали
        self.stuck = False                             # вернуть буфер не выйдет: его держит другая программа
        self.keys = []
        browser.EXTRA[:] = [*CLEAN, f'--user-data-dir={self.profile}']
        me = self
        fake = {
            'foreground_window': lambda: me.front, 'bring_to_front': me.bring, 'key_pressed': me.held, 'send_keys': me.press,
            'clipboard_seq': lambda: me.seq, 'clipboard_save': lambda: list(me.clip), 'clipboard_text': me.text,
            'clipboard_restore': lambda saved, owner=None, expected=None: not me.stuck and me.write(saved, expected),
            'clipboard_set_text': lambda text, owner=None, expected=None: me.write([('text', str(text))], expected),
            'clipboard_set_files': lambda paths, owner=None, expected=None: me.write([('files', [str(p) for p in paths])], expected),
            'downloads_folder': lambda: me.downloads, 'idle': lambda: 99}
        for name, fn in fake.items():
            setattr(desktop, name, fn)
        uia.FieldFocus.field_focused = lambda self, hwnd: me.front == hwnd and me.js('return document.activeElement === box')
        paste.PasteRun.scale, paste.UIA_WAIT_MS = 0.15, 50000
        talk.PAUSE, talk.LOADING = 0.5, 2

    # --- вместо Windows ---

    def bring(self, hwnd):
        if self.covered:                               # чужое окно не пускает вперёд
            return ''
        self.front = hwnd
        return 'сразу'

    def held(self, name):
        tapped, self.tapped = self.tapped, False
        return self.esc or tapped

    def write(self, items, expected=None):
        if expected is not None and expected != self.seq:
            return None
        self.clip, self.seq = list(items), self.seq + 1
        return True if expected is None else self.seq

    def text(self):
        return next((v for kind, v in self.clip if kind == 'text'), '')

    def press(self, combo):
        self.keys.append(combo)
        if combo == 'ctrl+v':
            kind, value = self.clip[0]
            files = [base64.b64encode(Path(p).read_bytes()).decode() for p in value] if kind == 'files' else []
            self.js('''const [text, files] = ARGS, data = new DataTransfer();
              if (files.length) { for (const f of files) { data.items.add(new File([Uint8Array.from(atob(f), c => c.charCodeAt(0))], 'grid.png', { type: 'image/png' })); } }
              else { data.setData('text/plain', text); }
              document.activeElement.dispatchEvent(new ClipboardEvent('paste', { clipboardData: data, bubbles: true, cancelable: true }));''',
                    '' if files else value, files)
        elif combo in ('ctrl+end', 'v', 'backspace'):
            self.js({'ctrl+end': 'getSelection().selectAllChildren(box); getSelection().collapseToEnd()', 'v': 'document.execCommand("insertText", false, "v")',
                     'backspace': 'document.execCommand("delete")'}[combo])
        else:
            key = {'enter': 'Enter', 'esc': 'Escape'}[combo]
            self.js('(document.activeElement || document.body).dispatchEvent(new KeyboardEvent("keydown", { key: ARGS[0], bubbles: true, cancelable: true }))', key)
        return True

    # --- страница чата ---

    def call(self, method, params=None, session=None, wait=15):
        with self.lock:
            try:
                return self._call(method, params, session, wait)
            except (OSError, cdp.CdpError):            # закрыли последнее окно, и браузер закрылся целиком
                self.ws, self.sessions = None, {}
                raise

    def _call(self, method, params, session, wait):
        if not self.ws:
            port, path = (self.profile / 'DevToolsActivePort').read_text().split()
            self.ws = cdp.WebSocket(int(port), path)
        self.last += 1
        self.ws.send(json.dumps({'id': self.last, 'method': method, 'params': params or {}, **({'sessionId': session} if session else {})}))
        end = time.monotonic() + wait
        while time.monotonic() < end:
            got = self.ws.recv(end - time.monotonic())
            got = json.loads(got) if got else {}
            if got.get('id') == self.last:
                if 'error' in got:
                    raise RuntimeError(f"{method}: {got['error']}")
                return got['result']
        raise TimeoutError(method)

    def page(self):
        """Последнее открытое окно чата."""
        pages = [t for t in self.call('Target.getTargets')['targetInfos'] if t['type'] == 'page' and t['url'].startswith('http')]
        for t in pages:
            if t['targetId'] not in self.sessions:
                self.sessions[t['targetId']] = self.call('Target.attachToTarget', {'targetId': t['targetId'], 'flatten': True})['sessionId']
        alive = {t['targetId'] for t in pages}
        self.sessions = {k: v for k, v in self.sessions.items() if k in alive}
        return list(self.sessions.values())[-1] if self.sessions else None

    def new_window(self, seconds=20):
        """Дождаться, пока программа откроет ещё одно окно чата."""
        known, end = set(self.sessions), time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                self.page()
                if set(self.sessions) - known:
                    return
            except (OSError, ValueError, cdp.CdpError):
                pass
            time.sleep(0.05)
        raise TimeoutError('новое окно чата не открылось')

    def js(self, code, *args):
        out = self.call('Runtime.evaluate', {'expression': f'(async () => {{ const ARGS = {json.dumps(args)}; {code} }})()',
                                             'awaitPromise': True, 'returnByValue': True}, self.page())
        if 'exceptionDetails' in out:
            raise RuntimeError(out['exceptionDetails'])
        return out['result'].get('value')

    def until(self, code, seconds=20):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            try:
                if self.js(f'return {code}'):
                    return
            except (OSError, RuntimeError, IndexError):          # окна ещё нет или страница как раз меняется
                pass
            time.sleep(0.05)
        raise TimeoutError(code)

    # --- что делает человек ---

    def copy(self, n=1):
        """Дождаться ответа номер n и нажать под ним «Копировать»."""
        self.until(f'window.answers >= {n}')
        self.write([('text', self.js('return [...document.querySelectorAll("#log .chat")].at(-1).textContent'))])

    def download(self, n=1, name='ChatGPT Image.png'):
        self.until(f'window.answers >= {n}')
        data = self.js('return [...document.querySelectorAll("#log .chat img")].at(-1).src')
        (self.downloads / name).write_bytes(base64.b64decode(data.split(',', 1)[1]))

    def close_chat(self):
        """Нажать крестик на окне чата."""
        targets = {v: k for k, v in self.sessions.items()}
        self.call('Target.closeTarget', {'targetId': targets[self.page()]})
