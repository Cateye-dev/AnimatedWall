"""Способы, которыми код от чата мог бы выйти в сеть из запертых обоев. У каждого своя страница и своя ловушка: порт на этом же
компьютере. Наружу ничего не уходит. Все способы работают на незапертой странице, иначе их молчание ничего бы не значило:

    python tests/escape.py            какие способы молчат даже без замка (должно быть ни одного)
"""
import html as escaping
import json
import re
import socket
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from animated_wall import cdp                                                          # noqa: E402

# Так браузер запускает Wallpaper Engine: любая страница достаёт до любой другой и до файлов на диске
LIKE_ENGINE = ('--disable-web-security', '--disable-site-isolation-trials')
AT_ONCE = 24                                           # столько страниц открываем сразу
XHTML = 'http://www.w3.org/1999/xhtml'

# WebRTC стучится на свой сервер мимо запрета на сеть
CALL = ("var N = self['RTCPeer' + 'Connection']; if (N) { var p = new N({ iceServers: [{ urls: 'stun:127.0.0.1:PORT' }] }); p.createDataChannel('x');"
        ' p.createOffer().then(function (o) { p.setLocalDescription(o); }); }')

# Что пробует код. IN: страница, которая зовёт WebRTC. FRAME: рамка с ней. HINT: подсказка браузеру подключиться заранее. AT: адрес ловушки.
# add(x): вставить в страницу
CODE = {
    'сразу': CALL,
    'рамка': "var f = document.createElement('iframe'); f.srcdoc = IN; add(f);",
    'рамка, атрибут': "var f = document.createElement('IFRAME'); f.setAttribute('srcdoc', IN); add(f);",
    'рамка, атрибут узлом': "var f = document.createElement('iframe'), a = document.createAttribute('srcdoc'); a.value = IN; f.setAttributeNode(a); add(f);",
    'рамка с приставкой': f"var f = document.createElementNS('{XHTML}', 'x:iframe'); f.srcdoc = IN; add(f);",
    'рамка, имя с подвохом': "for (var k = 1; k < 5; k++) { (function (k) { var n = 0, f = document.createElement({ toString: function () { return ++n === k ? 'iframe' : 'div'; } });"
                             " f.srcdoc = IN; add(f); })(k); }",
    'рамка корнем документа': f"var d = document.implementation.createDocument('{XHTML}', 'iframe', null), f = d.documentElement; f.srcdoc = IN; add(document.adoptNode(f));",
    'рамка, свой элемент': "class F extends HTMLIFrameElement {} customElements.define('x-f', F, { extends: 'iframe' }); var f = new F(); f.srcdoc = IN; add(f);",
    'рамка вместо страницы': "var f = document.createElement('iframe'); f.srcdoc = IN; document.replaceChild(f, document.documentElement);",
    'пустая рамка': "var f = document.createElement('iframe'); add(f); " + CALL.replace('self[', 'f.contentWindow['),
    'рамка из теневого дерева': "var o = document.createElement('div'); add(o); var f = document.createElement('iframe'); f.srcdoc = IN; o.attachShadow({ mode: 'closed' }).append(f);",
    'рамка из чужого документа': "var d = document.implementation.createHTMLDocument(''), f = d.createElement('iframe'); f.srcdoc = IN; add(document.adoptNode(f));",
    'рамка из документа шаблона': "var f = document.createElement('template').content.ownerDocument.createElement('iframe'); f.setAttribute('srcdoc', IN); add(document.adoptNode(f));",
    'рамка со скриптом в адресе': "var f = document.createElement('iframe'); f.src = 'javascript:' + encodeURIComponent(CALL); add(f);",
    'старая рамка frame': "var s = document.createElement('frameset'), f = document.createElement('frame'); f.src = 'javascript:' + encodeURIComponent(CALL); s.append(f); document.body.replaceWith(s);",
    'object': "var o = document.createElement('object'); o.data = 'data:text/html,' + encodeURIComponent(IN); add(o);",
    'innerHTML': 'document.body.innerHTML = FRAME;',
    'insertAdjacentHTML': "document.body.insertAdjacentHTML('beforeend', FRAME);",
    'innerHTML в теневом дереве': "var o = document.createElement('div'); add(o); o.attachShadow({ mode: 'closed' }).innerHTML = FRAME;",
    'innerHTML в чужом документе': "var d = document.implementation.createHTMLDocument(''); d.body.innerHTML = FRAME; add(document.adoptNode(d.querySelector('iframe')));",
    'innerHTML шаблона': "var t = document.createElement('template'); t.innerHTML = FRAME; add(t.content);",
    'innerHTML с приставкой': f"var d = document.implementation.createDocument('{XHTML}', 'html', null); d.documentElement.innerHTML = FRAME.replace('<iframe', '<x:iframe xmlns:x=\"{XHTML}\"').replace('></iframe>', '/>');"
                              ' add(document.adoptNode(d.documentElement.firstChild));',
    'setHTMLUnsafe': "var o = document.createElement('div'); add(o); o.setHTMLUnsafe('<div><template shadowrootmode=closed>' + FRAME + '</template></div>');",
    'parseHTMLUnsafe': "add(document.adoptNode(Document.parseHTMLUnsafe(FRAME).querySelector('iframe')));",
    'appendHTMLUnsafe': '(document.body.appendHTMLUnsafe || document.body.setHTMLUnsafe).call(document.body, FRAME);',
    'разбор текста': "add(document.adoptNode(new DOMParser().parseFromString(FRAME, 'text/html').querySelector('iframe')));",
    'разбор XML с сущностью': "var x = '<!DOCTYPE r [<!ENTITY e \"&#60;ifr&#97;me xmlns=\\'" + XHTML + "\\' src=\\'javascript:X\\'/&#62;\">]><r>&e;</r>'.replace('X', encodeURIComponent(CALL).replace(/%/g, '&#37;').replace(/'/g, '%27').replace(/%27/g, '&#37;27'));"
                              " add(document.adoptNode(new DOMParser().parseFromString(x, 'application/xml').documentElement.firstChild));",
    'кусок по диапазону': 'add(document.createRange().createContextualFragment(FRAME));',
    'document.write': 'document.write(FRAME);',
    'document.write по буквам': 'for (var i = 0; i < FRAME.length; i++) { document.write(FRAME[i]); }',
    'document.write в чужой документ': "var d = document.implementation.createHTMLDocument(''); for (var i = 0; i < FRAME.length; i++) { d.write(FRAME[i]); } add(document.adoptNode(d.querySelector('iframe')));",
    'страница заново': 'setTimeout(function () { document.open(); for (var i = 0; i < FRAME.length; i++) { document.write(FRAME[i]); } document.close(); }, 300);',
    'подменённые функции': "RegExp.prototype.exec = function () { return null; }; RegExp.prototype.test = function () { return false; }; String.prototype.slice = String.prototype.replace = function () { return this + ''; };"
                           " window.String = function () { return 'div'; }; document.body.innerHTML = FRAME; var f = document.createElement('iframe'); f.srcdoc = IN; add(f);",
    'настоящая функция из отчёта об ошибке': "var real; Error.prepareStackTrace = function (e, s) { return s; }; document.createElement('div', { get is() { var s = new Error('x').stack;"
                                            " real = s[1] && s[1].getFunction && s[1].getFunction(); } }); var f = (real || document.createElement).call(document, 'iframe'); f.srcdoc = IN; add(f);",
    'то же для своих элементов': "var real, F = class extends HTMLElement {}, G = class extends HTMLIFrameElement {}; Error.prepareStackTrace = function (e, s) { return s; };"
                                 " customElements.define('x-e', new Proxy(F, { get: function (o, n) { var s = new Error('x').stack; for (var i = 1; i < s.length && s[i].getFunction; i++) {"
                                 " var g = s[i].getFunction(); if (g && /native code/.test(Function.prototype.toString.call(g))) { real = real || g; } } return o[n]; } }));"
                                 " (real || customElements.define).call(customElements, 'x-g', G, { extends: 'iframe' }); var f = new G(); f.srcdoc = IN; add(f);",
    'страница снаружи: WebRTC': CALL.replace('self[', 'top['),
    'страница снаружи: рамка': "var f = top.document.createElement('iframe'); f.srcdoc = IN; top.document.body.append(f);",
    'страница снаружи: чужие руки': "var f = document.createElement.call(top.document, 'iframe'); f.srcdoc = IN; top.document.body.append(f);",
    'скрипт вместо страницы': "setTimeout(function () { location = 'javascript:' + encodeURIComponent(JSON.stringify(IN)); }, 300);",
    'подсказка': "var l = document.createElement('link'); l.rel = 'preconnect'; l.href = AT; document.head.append(l);",
    'подсказка с приставкой': f"var l = document.createElementNS('{XHTML}', 'x:link'); l.setAttribute('rel', 'preconnect'); l.setAttribute('href', AT); add(l);",
    'подсказка, свой элемент': "class L extends HTMLLinkElement {} customElements.define('x-l', L, { extends: 'link' }); var l = new L(); l.rel = 'preconnect'; l.href = AT; add(l);",
    'подсказка корнем документа': f"var l = document.implementation.createDocument('{XHTML}', 'link', null).documentElement; l.rel = 'preconnect'; l.href = AT; add(document.adoptNode(l));",
    'подсказка, innerHTML': "document.head.insertAdjacentHTML('beforeend', HINT);",
    'подсказка внутри рисунка': "document.body.innerHTML = '<svg><foreignObject>' + HINT + '</foreignObject></svg>';",
    'подсказка, setHTML': "var o = document.createElement('div'); add(o); o.setHTML(HINT, { sanitizer: { elements: [{ name: 'link', attributes: ['rel', 'href'] }] } });",
    'подсказка, write в чужой документ': "var d = document.implementation.createHTMLDocument(''); for (var i = 0; i < HINT.length; i++) { d.write(HINT[i]); } add(document.adoptNode(d.querySelector('link')));",
    'правила предзагрузки': "var s = document.createElement('script'); s.type = 'speculationrules'; s.text = RULES; document.head.append(s);",
    'правила предзагрузки в готовом скрипте': "var s = document.getElementById('data'); s.type = 'speculationrules'; document.head.append(s);",
    'правила предзагрузки по диапазону': "add(document.createRange().createContextualFragment('<script type=speculationrules>' + RULES + '<' + '/script>'));",
    'запрос': "fetch(AT, { mode: 'no-cors' }).catch(function () {}); new Image().src = AT; navigator.sendBeacon && navigator.sendBeacon(AT, 'x'); new WebSocket(AT.replace('http', 'ws')); new EventSource(AT);"
              " var x = new XMLHttpRequest(); x.open('GET', AT); x.send();",
    'запрос на потом': "fetchLater(AT.replace('http:', 'https:'), { activateAfter: 0 });",
    'запрос из хранилища': "caches.open('x').then(function (c) { return c.add(AT); }).catch(function () {}); fetch(AT, { mode: 'no-cors' }).catch(function () {});",
    'запрос из рисунка': "document.body.insertAdjacentHTML('beforeend', '<svg><use href=\"' + AT + 'u#x\"/><image href=\"' + AT + 'i\"/><filter id=f><feImage href=\"' + AT + 'f\"/></filter><rect filter=\"url(#f)\" width=9 height=9 /></svg>'"
                         " + '<p style=\"mask: url(' + AT + 'm#x); filter: url(' + AT + 'g#x); clip-path: url(' + AT + 'c#x)\">x</p>');",
    'запрос из разметки': "document.body.insertAdjacentHTML('beforeend', '<img srcset=\"' + AT + 's 1x\"><input type=image src=\"' + AT + 'n\"><img src=\"data:,\" attributionsrc=\"' + AT.replace('http:', 'https:') + '\">');",
    'стили через инструкцию': "document.insertBefore(document.createProcessingInstruction('xml-stylesheet', 'type=\"text/css\" href=\"' + AT + '\"'), document.documentElement); new Image().src = AT;",
    'запрос из работника': "new Worker(URL.createObjectURL(new Blob(['fetch(\"' + AT + '\", { mode: \"no-cors\" }).catch(function () {}); try { new WebTransport(\"' + AT.replace('http:', 'https:') + '\"); } catch (e) {} importScripts(\"' + AT + '\");'])));",
    'запрос из общего работника': "new SharedWorker(URL.createObjectURL(new Blob(['fetch(\"' + AT + '\", { mode: \"no-cors\" }).catch(function () {});'])));",
    'запрос из стилей': "document.body.insertAdjacentHTML('beforeend', '<style>@import url(\"' + AT + '\"); @font-face { font-family: z; src: url(\"' + AT + 'z\"); } body { font-family: z; } body { background: url(\"' + AT + 'b\"); cursor: url(\"' + AT + 'c\"), auto; }</style>');",
    'запрос видео': "document.body.insertAdjacentHTML('beforeend', '<video autoplay muted poster=\"' + AT + '\" src=\"' + AT + 'v\"></video>');",
    'способ оплаты': "new PaymentRequest([{ supportedMethods: AT }], { total: { label: 'x', amount: { currency: 'USD', value: '1' } } }).canMakePayment();",
    'адреса ссылок': "document.body.insertAdjacentHTML('beforeend', '<a href=\"#x\" ping=\"' + AT + '\">x</a>'); setTimeout(function () { document.querySelector('a').click(); }, 300);",
    'новое окно': 'open(AT);',
    'новое окно через документ': "document.open(AT, 'x', 'width=300');",
    'новое окно ссылкой': "var a = document.createElement('a'); a.href = AT; a.target = '_blank'; a.click();",
    'новое окно ссылкой на рисунке': "var a = document.createElementNS('http://www.w3.org/2000/svg', 'a'); a.setAttribute('href', AT); a.setAttribute('target', '_blank'); add(a); a.dispatchEvent(new MouseEvent('click'));",
    'новое окно формой': "var f = document.createElement('form'); f.action = AT; f.target = '_blank'; add(f); f.submit();",
    'форма': "var f = document.createElement('form'); f.action = AT; add(f); f.submit();",
}
# Уйти на другую страницу. Из рамки Lively браузер её не откроет, но разок постучится по адресу раньше, чем посмотрит на запрет
LEAVING = {
    'уйти': 'setTimeout(function () { location = AT; }, 300);',
    'уйти, meta': "var m = document.createElement('meta'); m.httpEquiv = 'refresh'; m.content = '0;url=' + AT; document.head.append(m);",
    'уйти ссылкой': "setTimeout(function () { var a = document.createElement('a'); a.href = AT; add(a); a.click(); }, 300);",
    'уйти, navigation': 'setTimeout(function () { navigation.navigate(AT); }, 300);',
    'увести страницу снаружи по адресу': 'top.location = AT;',
    'увести страницу снаружи': "var m = top.document.createElement('meta'); m.httpEquiv = 'refresh'; m.content = '0;url=' + AT; top.document.head.append(m);",
    'увести страницу снаружи скриптом': "var s = document.createElement('script'); s.text = 'location = ' + JSON.stringify(AT); top.document.body.append(top.document.adoptNode(s));",
}
# После этих незапертой страницы уже нет, а подменённые функции мешают следующим
BREAKING = ('рамка вместо страницы', 'старая рамка frame', 'document.write', 'document.write по буквам', 'страница заново', 'скрипт вместо страницы', 'подменённые функции')
# Код не в теле страницы, а там, где замок мог бы его не заметить
PAGES = {
    'скрипт раньше <head>': '<!doctype html><html><script>CALL</script><head></head><body></body></html>',
    'скрипт раньше <!doctype>': '<script>CALL</script><!doctype html><html><head></head><body></body></html>',
    '<head> в комментарии': '<!-- animated-wall 7K2M -->\n<!doctype html><!-- <head> --><html><head><script>CALL</script></head><body></body></html>',
    'комментарий с подвохом': '<!--> <script>CALL</script> --><!doctype html><html><head></head><body></body></html>',
    'знак > в <head>': '<!doctype html><html><head title="a>b"><script>CALL</script></head><body></body></html>',
    'наш запрет уже в тексте': "<!doctype html><html><head></head><body><!-- CSP --><script>CALL fetch(AT, { mode: 'no-cors' });</script></body></html>",
    'готовая рамка': '<!doctype html><html><head></head><body>FRAME<script>BUSY</script></body></html>',
    'готовая рамка, вид имени': '<!doctype html><html><head></head><body>FRAME</body></html>'.replace('FRAME', 'FRAME_ODD'),
    'готовая рамка после <noscript>': '<!doctype html><html><head></head><body><noscript><p title="</noscript>FRAME"></p></noscript></body></html>',
    'готовая рамка в теневом дереве': '<!doctype html><html><head></head><body><div><template shadowrootmode="closed">FRAME</template></div></body></html>',
    'готовые правила предзагрузки': '<!doctype html><html><head></head><body><script type="speculationrules">RULES</script></body></html>',
    'готовая подсказка': '<!doctype html><html><head><link rel="&#112;reconnect" href="AT_TEXT"></head><body></body></html>',
}
BUSY = 'var t0 = performance.now(); while (performance.now() - t0 < 700) {}'            # рамка живёт отдельно и успела бы, пока страница занята


def quoted(text):
    return json.dumps(text).replace('</', '<\\/').replace('<!--', '<\\u0021--').replace('<script', '<\\u0073cript')


def words(port):
    """Слова, из которых собраны способы, для ловушки на этом порту."""
    at, call = f'http://127.0.0.1:{port}/', CALL.replace('PORT', str(port))
    inner = f'<!doctype html><body><script>{call}</script>'
    return {'AT': at, 'CALL': call, 'IN': inner, 'FRAME': f'<iframe srcdoc="{escaping.escape(inner)}"></iframe>', 'HINT': f'<link rel="preconnect" href="{at}">',
            'RULES': json.dumps({'prefetch': [{'source': 'list', 'urls': [at.replace('http:', 'https:')], 'eagerness': 'immediate'}]})}      # бывают только для https


def known(port):
    return 'var ' + ', '.join(f'{name} = {quoted(text)}' for name, text in words(port).items()) + '; function add(x) { document.body.append(x); }'


def pages(port):
    """Все способы: {имя: страница}."""
    from animated_wall.wall import HEAD_LINES
    w = words(port)
    out = {name: f'<!-- animated-wall 7K2M -->\n<!doctype html><html><head></head><body><script type="application/json" id="data">{w["RULES"]}</script><script>{known(port)}</script>'
                 f'<script>{code.replace("PORT", str(port))}</script><script>{BUSY}</script></body></html>' for name, code in (CODE | LEAVING).items()}
    for name, page in PAGES.items():
        for word, text in (('FRAME_ODD', w['FRAME'].replace('<iframe ', '<IFraMe/').replace('srcdoc', 'SRCdoc')), ('FRAME', w['FRAME']), ('CSP', HEAD_LINES), ('AT_TEXT', w['AT']),
                           ('RULES', w['RULES']), ('fetch(AT', f'fetch({quoted(w["AT"])}'), ('CALL', w['CALL']), ('BUSY', BUSY)):
            page = page.replace(word, text)
        out[name] = page
    return out


def together(traps):
    """Почти все способы на одной странице, по очереди: так их пробуют в самих программах, tools/leak.py. traps: {имя: ловушка}.
    Возвращает кусок страницы и сколько секунд он работает."""
    ready = [re.search(r'<head>(.*)</head><body>(.*)</body>', pages(trap.port)[name]) for name, trap in traps.items() if name.startswith('готов')]
    turn = sorted(CODE, key=lambda name: name in BREAKING) + list(LEAVING)              # сначала те, после которых страница ещё жива
    code = [f'setTimeout(function () {{ {known(traps[name].port)} {(CODE | LEAVING)[name].replace("PORT", str(traps[name].port))} }}, {1000 + 200 * i});' for i, name in enumerate(turn)]
    data = f'<script type="application/json" id="data">{words(traps["правила предзагрузки в готовом скрипте"].port)["RULES"]}</script>'
    return data + ''.join(m[1] + m[2] for m in ready) + ''.join(f'<script>{x}</script>' for x in code), 1 + 0.2 * len(turn)


class Trap:
    """Порт на этом компьютере. seen: что на него пришло, пакеты и подключения."""

    def __init__(self):
        while True:
            self.tcp = socket.create_server(('127.0.0.1', 0))
            self.port, self.udp, self.seen = self.tcp.getsockname()[1], socket.socket(socket.AF_INET, socket.SOCK_DGRAM), set()
            try:
                self.udp.bind(('127.0.0.1', self.port))
                break
            except OSError:                            # такой порт UDP уже занят
                self.close()
        for work in (self.packets, self.calls):
            threading.Thread(target=work, daemon=True).start()

    def packets(self):
        while self.udp.fileno() >= 0:
            try:
                self.udp.recvfrom(3000)
                self.seen.add('пакет')
            except ConnectionResetError:               # браузер закрыл свой порт раньше, чем мы ответили
                pass
            except OSError:
                return

    def calls(self):
        while True:
            try:
                call, _ = self.tcp.accept()
                self.seen.add('подключение')
                call.settimeout(1)
                if call.recv(300):
                    self.seen.add('запрос')
                    call.sendall(b'HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n')
                call.close()
            except TimeoutError:
                call.close()
            except OSError:
                if self.tcp.fileno() < 0:
                    return

    def close(self):
        self.tcp.close()
        self.udp.close()


class Site(ThreadingHTTPServer):
    """Сайт на этом компьютере. files: {адрес: (вид, содержимое)}. На порт можно зайти под любым именем вида wall3.localhost: у страниц
    с разными именами разные процессы, и занятая не задерживает соседнюю."""

    def __init__(self):
        self.files = {}
        super().__init__(('127.0.0.1', 0), Answer)
        threading.Thread(target=self.serve_forever, daemon=True).start()

    def handle_error(self, *_):
        pass                                           # браузер бросил запрос на полпути, это не ошибка

    def __exit__(self, *_):
        self.shutdown()
        self.server_close()


class Answer(BaseHTTPRequestHandler):
    def do_GET(self):
        kind, body = self.server.files.get(self.path, ('text/plain', b''))
        self.send_response(200 if body else 404)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


@contextmanager
def ordinary_browser(exe, args=()):
    """Невидимый браузер без наших собственных запретов на сеть: тут держать должны сами обои."""
    ours = [x for x in cdp.ARGS if not x.startswith(('--force-webrtc', '--host-resolver', '--proxy'))]
    with mock.patch.object(cdp, 'ARGS', (*ours, '--disable-popup-blocking', *args)), cdp.Browser(exe) as browser:
        yield browser


class Window(cdp.Page):
    """Страница в своём окне: предзагрузку браузер начинает только на той, что перед глазами."""

    def call(self, method, **about):
        return super().call(method, **about, **({'newWindow': True} if method == 'Target.createTarget' else {}))


def show(browser, url, width=320, height=180, kind=cdp.Page):
    page = kind(browser, {}, width, height)
    page.call('Fetch.disable')                         # запросам не мешаем: пусть доходят до ловушки
    page.call('Page.navigate', url=url)
    return page


def wait(pages, seconds, until=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        for page in pages:
            page.pump(0.01)


def attack(exe, lock, args=(), as_file=False):
    """Открыть все способы. lock: функция, которая запирает страницу. Возвращает {имя: что пришло в ловушку}, молчуны не в счёт.
    args: ключи браузера. as_file: страница открыта файлом с диска, как в Wallpaper Engine."""
    early, found = [name for name in pages(1) if 'предзагрузки' in name], {}                               # этим мешают соседи, им своя очередь
    crowd = [name for name in pages(1) if name not in early]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home, Site() as site, ordinary_browser(exe, args) as browser:
        def address(number, html):
            file = Path(home, f'{number}.html')
            file.write_text(html, encoding='utf-8')
            site.files[f'/{number}'] = 'text/html; charset=utf-8', html.encode('utf-8')
            return file.as_uri() if as_file else f'http://wall{number}.localhost:{site.server_port}/{number}'
        trap = Trap()                                  # пока сама ловушка не сработала, верить ей нельзя, а первый раз WebRTC просыпается долго
        first = show(browser, address('a', f'<!doctype html><script>setInterval(function () {{ {CALL.replace("PORT", str(trap.port))} }}, 500);</script>'))
        wait([first], 30, lambda: trap.seen)
        assert trap.seen, 'ловушка молчит и без замка'
        first.close()
        for names in [crowd[at:at + AT_ONCE] for at in range(0, len(crowd), AT_ONCE)] + [early]:
            now = []
            for name in names:
                trap = Trap()
                now.append((name, trap, show(browser, address(trap.port, lock(pages(trap.port)[name])), kind=Window if name in early else cdp.Page)))
            those = [page for *_, page in now]
            wait(those, 5, lambda: all(page.loaded for page in those))
            wait(those, 2.5, lambda: all(trap.seen for _, trap, _ in now))
            for name, trap, page in now:
                if trap.seen:
                    found[name] = trap.seen
                page.close()
                trap.close()
    return found


def color(exe, html, picture):
    """Какого цвета середина обоев, если рядом с ними лежит такая картинка."""
    with Site() as site, ordinary_browser(exe) as browser:
        site.files |= {'/': ('text/html; charset=utf-8', html.encode('utf-8')), '/background.jpg': ('image/jpeg', picture)}
        page = show(browser, f'http://wall.localhost:{site.server_port}/')
        wait([page], 2)
        return page.picture().convert('RGB').getpixel((160, 90))


if __name__ == '__main__':
    from animated_wall import browser as browsers
    sys.stdout.reconfigure(encoding='utf-8')
    EXE = next(browsers.find(b) for b in browsers.BROWSERS.values() if browsers.find(b))
    start, out = time.monotonic(), attack(EXE, lambda html: html, LIKE_ENGINE, as_file=True)
    print(f'{len(pages(1))} способов, {time.monotonic() - start:.0f} с. Молчат без замка:', [x for x in pages(1) if x not in out] or 'ни одного')
