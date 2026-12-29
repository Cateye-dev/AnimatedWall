"""Невидимый браузер для проверки обоев: запуск и управление по протоколу отладки Chromium (CDP).

Код обоев чужой, поэтому браузер отдельный: пустой временный профиль, без расширений, без сети (все адреса ведут в
никуда). Страницу и фон ему отдаём мы сами, любой другой запрос отклоняем и запоминаем.
"""
import base64
import json
import os
import shutil
import socket
import struct
import tempfile
import time
from collections import deque
from pathlib import Path

from .processes import Leash

HOST = 'https://wall.localhost'               # такой же вид адреса у обоев внутри Lively
PROFILE = 'animated-wall-check-'               # временный профиль невидимого браузера, в папке Temp
ARGS = (
    '--headless=new', '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check',
    '--disable-extensions', '--disable-sync', '--disable-background-networking', '--disable-component-update',
    '--disable-default-apps', '--disable-domain-reliability', '--disable-client-side-phishing-detection',
    '--disable-component-extensions-with-background-pages', '--disable-features=SpareRendererForSitePerProcess',      # голос, отзывы, запасная вкладка: минус 200 МБ
    '--do-not-de-elevate',                     # программу запустили от имени администратора: Edge перезапустил бы себя сам, и мы бы его потеряли
    '--edge-skip-compat-layer-relaunch',       # то же, если на программе пометка совместимости, как при самом первом запуске: app.py, unmark()
    '--mute-audio', '--hide-scrollbars', '--force-color-profile=srgb', '--force-device-scale-factor=1',
    '--autoplay-policy=no-user-gesture-required',
    '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:9', '--proxy-bypass-list=<-loopback>',
    '--force-webrtc-ip-handling-policy=disable_non_proxied_udp',
    'about:blank',
)


class CdpError(Exception):
    pass


class NoBrowser(CdpError):
    """Браузер так и не запустился. Обои тут ни при чём, и чинить их незачем: job.py, retry()."""


class WebSocket:
    """Клиент WebSocket ровно в том объёме, который нужен для CDP на этом же компьютере."""

    def __init__(self, port, path):
        self.sock = socket.create_connection(('127.0.0.1', port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f'GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\n'
                           f'Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'
                           ).encode())
        self.buf = b''
        while b'\r\n\r\n' not in self.buf:
            self._more()
        head, self.buf = self.buf.split(b'\r\n\r\n', 1)
        if b' 101 ' not in head.split(b'\r\n', 1)[0]:
            raise CdpError('браузер не принял подключение')

    def _more(self):
        data = self.sock.recv(1 << 20)
        if not data:
            raise CdpError('браузер закрылся')
        self.buf += data

    def _take(self, n):
        parts, have = [self.buf], len(self.buf)
        while have < n:
            data = self.sock.recv(min(1 << 20, n - have))
            if not data:
                raise CdpError('браузер закрылся')
            parts.append(data)
            have += len(data)
        data = b''.join(parts)
        self.buf = data[n:]
        return data[:n]

    def send(self, text, opcode=1):
        data = text.encode() if isinstance(text, str) else text
        n = len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + struct.pack('>H', n)
        else:
            head += bytes([0x80 | 127]) + struct.pack('>Q', n)
        self.sock.settimeout(30)                           # после recv тут доли секунды, а занятый браузер дочитывает модель не сразу
        self.sock.sendall(head + b'\0\0\0\0' + data)       # маска из нулей: связь только внутри компьютера

    def recv(self, timeout):
        """Одно сообщение текстом или None, если за timeout секунд ничего не пришло."""
        parts = []
        while True:
            self.sock.settimeout(max(timeout, 0.001) if not parts and not self.buf else 10)
            try:
                if len(self.buf) < 2:
                    self._more()
                    continue
            except (TimeoutError, socket.timeout):
                return None
            self.sock.settimeout(10)
            b0, b1 = self._take(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack('>H', self._take(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', self._take(8))[0]
            data = self._take(n)
            op = b0 & 0x0F
            if op == 8:
                raise CdpError('браузер закрылся')
            if op == 9:
                self.send(data, 10)
                continue
            if op == 10:
                continue
            parts.append(data)
            if b0 & 0x80:
                return b''.join(parts).decode('utf-8', 'replace')

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def forget_old_profiles():
    """Если прошлый раз программу или браузер оборвали, их временный профиль остался на диске. Старше часа стираем."""
    for path in Path(tempfile.gettempdir()).glob(PROFILE + '*'):
        try:
            if time.time() - path.stat().st_mtime > 3600:
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass


class Browser:
    """Невидимый браузер. Использовать через with: в конце закрывается и стирает свой временный профиль."""

    def __init__(self, exe, quiet=False):
        """quiet: работать, только когда процессор не нужен никому другому."""
        forget_old_profiles()
        self.leash, self.ws, self.last = None, None, 0
        self.dir = Path(tempfile.mkdtemp(prefix=PROFILE))
        try:
            self.leash = Leash([exe, f'--user-data-dir={self.dir}', *ARGS], quiet)
            self.kill = self.leash.kill                      # закрыть сразу и целиком, можно из другого потока
            port_file, end = self.dir / 'DevToolsActivePort', time.monotonic() + 60      # на слабом компьютере браузер стартует долго
            while True:
                try:
                    lines = port_file.read_text().split()
                except OSError:                              # файла ещё нет или браузер его как раз пишет
                    lines = []
                if len(lines) >= 2:
                    break
                if time.monotonic() > end or not self.leash.alive():
                    raise CdpError('порт для связи не открылся')
                time.sleep(0.05)
            self.ws = WebSocket(int(lines[0]), lines[1])
        except (CdpError, OSError) as e:
            self.close()
            raise NoBrowser(f'браузер для проверки не запустился: {e}') from e
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def send(self, method, params=None, session=None):
        self.last += 1
        msg = {'id': self.last, 'method': method, 'params': params or {}}
        if session:
            msg['sessionId'] = session
        self.ws.send(json.dumps(msg))
        return self.last

    def close(self):
        if self.ws:
            self.ws.close()
        if self.leash:
            self.leash.kill()                  # профиль всё равно временный, прощаться с браузером незачем
            end = time.monotonic() + 10        # видеодрайвер иногда держит процесс дольше: на итог проверки это не влияет
            while self.leash.alive() and time.monotonic() < end:
                time.sleep(0.02)
        for _ in range(50):                    # процессы браузера отпускают файлы профиля не сразу
            shutil.rmtree(self.dir, ignore_errors=True)
            if not self.dir.exists():
                break
            time.sleep(0.1)


class Page:
    """Одна страница. files: {'/index.html': (вид, байты) или (вид, байты, запреты)}, больше странице не достанется ничего.
    alone: отрезать её и от соседних страниц, только таким браузер даёт считать на нескольких ядрах сразу."""

    def __init__(self, browser, files, width=1920, height=1080, alone=False):
        self.browser, self.files, self.alone = browser, files, alone
        self.errors, self.console, self.requests, self.blocked = [], [], [], []
        self.loaded = False
        self.inbox, self.answers, self.ignore = deque(), {}, set()
        self.session = None
        target = self.call('Target.createTarget', url='about:blank')['targetId']
        self.target = target
        self.session = self.call('Target.attachToTarget', targetId=target, flatten=True)['sessionId']
        for domain in ('Page', 'Runtime', 'Log', 'Performance'):
            self.call(f'{domain}.enable')
        self.call('Fetch.enable', patterns=[{'urlPattern': '*'}])
        self.resize(width, height)

    # --- связь ---

    def call(self, method, _timeout=20, **params):
        want = self.browser.send(method, params, self.session)
        end = time.monotonic() + _timeout
        while want not in self.answers:
            left = end - time.monotonic()
            if left <= 0:
                raise CdpError(f'{method}: браузер не ответил')
            self._read(left)
        msg = self.answers.pop(want)
        if 'error' in msg:
            raise CdpError(f"{method}: {msg['error'].get('message')}")
        return msg.get('result', {})

    def pump(self, seconds, until=None):
        """Принимать события столько секунд или пока until() не станет истиной."""
        end = time.monotonic() + seconds
        while not (until and until()):
            left = end - time.monotonic()
            if left <= 0:
                return False
            self._read(min(left, 0.1))
        return True

    def _fire(self, method, **params):
        """Команда, ответ на которую не нужен."""
        self.ignore.add(self.browser.send(method, params, self.session))

    def _read(self, timeout):
        text = self.browser.ws.recv(timeout)
        if text is None:
            return
        msg = json.loads(text)
        if 'id' in msg:
            if msg['id'] in self.ignore:
                self.ignore.discard(msg['id'])
            else:
                self.answers[msg['id']] = msg
            return
        if msg.get('sessionId') == self.session:
            handler = getattr(self, 'on_' + msg['method'].replace('.', '_'), None)
            if handler:
                handler(msg['params'])

    # --- события ---

    def on_Fetch_requestPaused(self, p):
        url = p['request']['url']
        path = url.removeprefix(HOST).split('?')[0].split('#')[0]
        if url.startswith(HOST + '/') and path in self.files:
            kind, body, *policy = self.files[path]
            self.requests.append(path)
            headers = [('Content-Type', kind), ('Cache-Control', 'no-store'), *(('Content-Security-Policy', x) for x in policy)]
            if self.alone:
                headers += [('Cross-Origin-Opener-Policy', 'same-origin'), ('Cross-Origin-Embedder-Policy', 'require-corp')]
            self._fire('Fetch.fulfillRequest', requestId=p['requestId'], responseCode=200,
                       responseHeaders=[{'name': k, 'value': v} for k, v in headers],
                       body=base64.b64encode(body).decode())
            return
        if path != '/favicon.ico':
            self.blocked.append(url[:200])
        self._fire('Fetch.failRequest', requestId=p['requestId'], errorReason='BlockedByClient')

    def on_Page_loadEventFired(self, p):
        self.loaded = True

    def on_Runtime_exceptionThrown(self, p):
        d = p['exceptionDetails']
        text = (d.get('exception') or {}).get('description') or d.get('text', '')
        self.errors.append({'text': ' '.join(text.split('\n')[0].split())[:300], 'line': d.get('lineNumber', 0) + 1})

    def on_Log_entryAdded(self, p):
        e = p['entry']
        if e.get('level') == 'error' and '/favicon.ico' not in e.get('url', ''):
            self.console.append(e.get('text', '')[:300])

    # --- страница ---

    def resize(self, width, height):
        self.size = width, height
        self.call('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=False)

    def before_load(self, script):
        """Скрипт, который выполнится раньше любого скрипта страницы."""
        self.call('Page.addScriptToEvaluateOnNewDocument', source=script)

    def open(self, path='/index.html', timeout=40):
        """Открыть страницу. False: за timeout секунд так и не загрузилась."""
        self.loaded = False
        self.call('Page.navigate', _timeout=60, url=HOST + path)
        return self.pump(timeout, lambda: self.loaded)

    def js(self, expression, timeout=20):
        """Выполнить выражение на странице и вернуть его значение. Ошибка внутри: CdpError."""
        r = self.call('Runtime.evaluate', _timeout=timeout, expression=expression, returnByValue=True,
                      awaitPromise=True)
        if 'exceptionDetails' in r:
            d = r['exceptionDetails']
            text = (d.get('exception') or {}).get('description') or d.get('text', '')
            raise CdpError(' '.join(text.split('\n')[0].split())[:300])
        return r['result'].get('value')

    def picture(self, scale=1.0):
        """Снимок страницы (PIL.Image)."""
        import io

        from PIL import Image
        w, h = self.size
        data = self.call('Page.captureScreenshot', format='png',
                         clip={'x': 0, 'y': 0, 'width': w, 'height': h, 'scale': scale})['data']
        return Image.open(io.BytesIO(base64.b64decode(data))).convert('RGB')

    def metrics(self):
        return {m['name']: m['value'] for m in self.call('Performance.getMetrics')['metrics']}

    def close(self):
        session, self.session = self.session, None
        try:
            self.call('Target.closeTarget', targetId=self.target)
        except CdpError:
            pass
