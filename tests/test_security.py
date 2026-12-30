"""Проверки исправлений всех 10 пунктов аудита безопасности."""
import ctypes
import io
import json
import re
import socket
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from PIL import Image

from animated_wall import browser, cage, chats, desktop, gallery, library, making, program, server, single, talk, wall, wengine
from animated_wall.library import Library, Version
from animated_wall.walls import Wall

ROOT = Path(__file__).resolve().parent.parent


class GallerySecurity(unittest.TestCase):
    """#1: SSRF через DNS/редиректы и защита ключа Pixabay от утечки в логи."""

    def test_proper_blocks_bad_urls_and_redacts_query(self):
        bad = (
            'https://pixabay.com/api/?key=SUPER_SECRET_KEY_123',  # ок — ниже проверим плохой URL с ключом
        )
        _ = bad
        for url in (
            'http://pixabay.com/api/?key=SUPER_SECRET_KEY_123',
            'https://user:pass@pixabay.com/api/?key=SUPER_SECRET_KEY_123',
            'https://pixabay.com:8443/api/?key=SUPER_SECRET_KEY_123',
            'https://127.0.0.1/api/?key=SUPER_SECRET_KEY_123',
            'https://[::1]/api/?key=SUPER_SECRET_KEY_123',
            'https://host.lan/a?key=SUPER_SECRET_KEY_123',
            'https://host.home.arpa/a?key=SUPER_SECRET_KEY_123',
            'https://host.localdomain/a?key=SUPER_SECRET_KEY_123',
            'https://pixabay.com/a\r\nb?key=SUPER_SECRET_KEY_123',
        ):
            with self.assertRaises(gallery.Silence, msg=url) as err:
                gallery.proper(url)
            self.assertNotIn('SUPER_SECRET_KEY_123', str(err.exception))
        gallery.proper('https://pixabay.com/api/?key=SUPER_SECRET_KEY_123')
        gallery.proper('https://pixabay.com:443/api/?q=lake')

    def test_redact_masks_secret_query(self):
        self.assertEqual(gallery.redact('error at https://pixabay.com/api/?key=ABC999&q=lake'),
                         'error at https://pixabay.com/api/?key=***&q=lake')

    def test_public_ip_and_dns_resolution(self):
        for private in ('127.0.0.1', '10.0.0.1', '172.16.0.1', '192.168.1.1', '169.254.169.254', '0.0.0.0', '::1', '::ffff:127.0.0.1', 'fc00::1', 'fe80::1'):
            self.assertFalse(gallery.public_ip(private), private)
        for pub in ('8.8.8.8', '1.1.1.1', '2606:4700::1111'):
            self.assertTrue(gallery.public_ip(pub), pub)
        fake_dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('169.254.169.254', 443))]
        with mock.patch.object(gallery.socket, 'getaddrinfo', return_value=fake_dns), self.assertRaises(gallery.Silence):
            gallery.resolve_public('metadata.evil.example', 443)

    def test_a_proxy_or_a_vpn_is_not_in_the_way(self):
        """Защита не должна отрезать тех, кто выходит в интернет через прокси или VPN: он часто стоит на этом же компьютере."""
        def proxy():
            line, _ = server.accept()
            with line:
                heard.append(line.recv(4096).split(b' HTTP/')[0])
                line.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
        heard, context = [], mock.Mock(**{'wrap_socket.side_effect': lambda sock, server_hostname: sock})
        with socket.create_server(('127.0.0.1', 0)) as server:
            answering = threading.Thread(target=proxy, daemon=True)
            answering.start()
            way = gallery.SafeHTTPSConnection('127.0.0.1', server.getsockname()[1], context=context, timeout=5)
            way.set_tunnel('api.artic.edu', 443)
            way.connect()
            way.close()
            answering.join(5)
        self.assertEqual(heard, [b'CONNECT api.artic.edu:443'])
        self.assertEqual(context.wrap_socket.call_args.kwargs, {'server_hostname': 'api.artic.edu'})      # сертификат спрашиваем с сайта, а не с прокси
        # Программы VPN отвечают вместо адреса сайта выдуманным. Настоящий внутренний адрес рядом с внешним по-прежнему нельзя
        dns = lambda *found: [(socket.AF_INET6 if ':' in ip else socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, 443)) for ip in found]
        with mock.patch.object(gallery.socket, 'getaddrinfo', return_value=dns('198.18.0.7', 'fc00::7')):
            self.assertEqual([to[0] for *_, to in gallery.resolve_public('api.artic.edu', 443)], ['198.18.0.7'])
        with mock.patch.object(gallery.socket, 'getaddrinfo', return_value=dns('8.8.8.8', '192.168.1.1')), self.assertRaises(gallery.Silence):
            gallery.resolve_public('rebind.example', 443)

    def test_redirect_blocks_cross_host_key_leak_and_strips_headers(self):
        handler = gallery.Safe()
        req = urllib.request.Request('https://pixabay.com/api/?key=SECRET123&q=lake', headers={'Authorization': 'Bearer x', 'Cookie': 'a=1', 'AIC-User-Agent': 'AW'})
        with self.assertRaises(gallery.Silence):
            handler.redirect_request(req, None, 302, 'Found', {}, 'https://evil.example/steal')
        req2 = urllib.request.Request('https://api.artic.edu/api/v1/artworks', headers={'Authorization': 'Bearer x', 'Cookie': 'a=1', 'AIC-User-Agent': 'AW'})
        nxt = handler.redirect_request(req2, None, 302, 'Found', {}, 'https://cdn.example.org/img.jpg')
        self.assertIsNone(nxt.get_header('Authorization'))
        self.assertIsNone(nxt.get_header('Cookie'))
        self.assertIsNone(nxt.get_header('Aic-user-agent'))


class LocalPathAndIpcSecurity(unittest.TestCase):
    """#2: UNC/SMB-пути и проверка отправителя WM_COPYDATA."""

    def test_local_file_rejects_unc_and_device_paths(self):
        for bad in (r'\\attacker.example\share\pic.jpg', '//attacker.example/share/pic.jpg', r'\\?\UNC\attacker\share\a.html',
                    r'\\.\pipe\evil', 'C:\\bad\npath.jpg', '', 'relative/without/flag.jpg'):
            self.assertIsNone(single.local_file(bad, must_exist=False), bad)
        with tempfile.TemporaryDirectory() as d:
            real = Path(d) / 'ok.jpg'
            real.write_bytes(b'123')
            self.assertEqual(single.local_file(str(real)), real)
            self.assertIsNone(single.local_file(str(Path(d) / 'missing.jpg')))

    def test_wm_copydata_requires_token_and_local_file(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            real = home / 'ok.html'
            real.write_text('<html></html>', encoding='utf-8')
            hwnd = 0x123456
            single.mark(hwnd, home)
            self.addCleanup(single.unmark, hwnd, home)
            token = (home / single.TOKEN_FILE).read_text(encoding='ascii').strip()

            def call(payload):
                raw = payload.encode('utf-16-le')
                buf = ctypes.create_string_buffer(raw, len(raw))
                data = single.COPYDATASTRUCT(single.SIGN, len(raw), ctypes.cast(buf, ctypes.c_void_p))
                return single.given(ctypes.addressof(data), hwnd)

            self.assertEqual(call(f'{token}\n{real}'), str(real))
            self.assertIsNone(call(str(real)))                                         # без токена
            self.assertIsNone(call(f'wrongtoken\n{real}'))                             # неверный токен
            self.assertIsNone(call(f'{token}\n\\\\evil.example\\share\\ok.html'))      # UNC-путь
            self.assertIsNone(single.given(0, 0x999999))                               # чужое окно без токена

    def test_drop_rejects_unc_and_given_does_not_hijack_active_job(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            real = home / 'wall.html'
            real.write_text('<html></html>', encoding='utf-8')
            prog = program.Program(Library(home))
            prog.window = mock.Mock()
            active = mock.Mock()
            prog.job = active
            # UNC-путь в drop() отклоняется до job.give
            prog.drop([r'\\evil.example\share\wall.html'])
            active.give.assert_not_called()
            # WM_COPYDATA через given() не может подсунуть файл в активный job
            prog._open_given(real)
            active.give.assert_not_called()
            prog.job = None
            prog.finish()


class ChatUrlAndBlindTrustSecurity(unittest.TestCase):
    """#3 и #10: валидация saved.talk / other, отказ от слепого доверия пустому page_url, reopen_chat."""

    def test_other_and_chosen_reject_tampered_settings(self):
        for bad in ('file:///C:/Windows/calc.exe', 'javascript:alert(1)', 'https://evil.com/" --gpu-launcher=calc', 'https://a.com/\r\nfoo'):
            self.assertEqual(chats.address(bad), '', bad)
            self.assertEqual(chats.other(bad).id, 'chatgpt', bad)
            self.assertEqual(chats.chosen({'chat': 'other', 'other': bad}).id, 'chatgpt', bad)

    def test_is_page_of_is_fail_closed(self):
        self.assertFalse(talk.is_page_of(chats.CHATS['claude'], ''))
        self.assertFalse(talk.is_page_of(chats.CHATS['claude'], None))
        self.assertFalse(talk.is_page_of(chats.CHATS['chatgpt'], 'http://chatgpt.com/c/123'))

    def test_ready_rejects_empty_url_on_login_or_foreign_title(self):
        with mock.patch.object(talk, 'UiaWorker'):
            t = talk.Talk(chats.CHATS['claude'], mock.Mock())
        t.hwnd = 1
        for title in ('Sign in - Google Accounts', 'Log in | Claude', 'Войти в аккаунт', 'Online Bank', ''):
            alive = iter([True, True, False])
            with (mock.patch.object(talk.desktop, 'window_alive', side_effect=lambda _: next(alive)),
                  mock.patch.object(talk.desktop, 'window_title', return_value=title),
                  mock.patch.object(talk, 'BLIND', -1),
                  mock.patch.object(t, 'look', lambda name: ('ok', '') if name == 'has_input' else '')):
                self.assertFalse(t.ready(mock.Mock()), title)

    def test_browser_open_chat_rejects_bad_url(self):
        with mock.patch.object(browser, 'find', return_value='C:\\msedge.exe'), mock.patch.object(browser.subprocess, 'Popen') as popen:
            self.assertIsNone(browser.open_chat(browser.BROWSERS['edge'], chats.CHATS['chatgpt'], (0, 0, 800, 600), 'file:///C:/evil.html'))
            self.assertIsNone(browser.open_chat(browser.BROWSERS['edge'], chats.CHATS['chatgpt'], (0, 0, 800, 600), 'https://chatgpt.com/" --no-sandbox'))
            popen.assert_not_called()

    def test_reopen_chat_and_has_talk_validate_saved_talk(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Library(d)
            saved = lib.new('Тест', '7K2M')
            saved.add('<!doctype html><html></html>', [], Image.new('RGB', (64, 36), '#223344'))
            saved.chat, saved.talk = 'chatgpt', 'https://evil.example/c/1234567890abcdef'
            saved.save()
            prog = program.Program(lib, saved.id)
            prog.window = mock.Mock()
            self.assertFalse(prog.view(saved)['has_talk'])
            with mock.patch.object(prog, 'work') as work:
                prog.reopen_chat()
                work.assert_not_called()
            saved.talk = 'https://chatgpt.com/c/1234567890abcdef'
            saved.save()
            self.assertTrue(prog.view(saved)['has_talk'])
            prog.finish()


class SandboxAndPolicySecurity(unittest.TestCase):
    """#4: запрет Web Workers, meta refresh и Navigation API в песочнице обоев."""

    def test_csp_disables_workers_and_tame_neutralizes_meta_refresh(self):
        self.assertIn("worker-src 'none'", wall.CSP)
        self.assertNotIn('worker-src blob:', wall.CSP)
        tamed = cage.tame('<meta http-equiv="refresh" content="0;url=http://127.0.0.1/"><link http-equiv="refresh" content="0;url=http://127.0.0.1/">')
        self.assertIn('<meta\v', tamed)
        self.assertIn('<link\v', tamed)
        js = cage.lock()
        self.assertIn("'Worker'", js)
        self.assertIn("'SharedWorker'", js)
        self.assertIn('createScriptURL: function () { return null; }', js)
        self.assertIn('Navigation.prototype', js)


class SecretsAndClipboardSecurity(unittest.TestCase):
    """#5: DPAPI-шифрование ключа Pixabay и пометки исключения Win+V / Cloud Clipboard."""

    def test_dpapi_roundtrip_and_library_migration(self):
        enc = desktop.protect_secret('my-pixabay-api-key')
        self.assertTrue(enc.startswith(desktop.DPAPI_PREFIX))
        self.assertNotIn('my-pixabay-api-key', enc)
        self.assertEqual(desktop.unprotect_secret(enc), 'my-pixabay-api-key')
        self.assertEqual(desktop.unprotect_secret('dpapi:!!!not-base64!!!'), '')
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            lib = Library(home)
            lib.choose(pixabay='secret-key-42')
            raw = json.loads((home / 'settings.json').read_text(encoding='utf-8'))
            self.assertTrue(raw['pixabay'].startswith(desktop.DPAPI_PREFIX))
            self.assertNotIn('secret-key-42', (home / 'settings.json').read_text(encoding='utf-8'))
            self.assertEqual(Library(home).choices['pixabay'], 'secret-key-42')
            # Старый открытый ключ на диске мягко мигрирует в DPAPI
            (home / 'settings.json').write_text(json.dumps({'pixabay': 'legacy-plain-key'}), encoding='utf-8')
            migrated = Library(home)
            self.assertEqual(migrated.choices['pixabay'], 'legacy-plain-key')
            raw2 = json.loads((home / 'settings.json').read_text(encoding='utf-8'))
            self.assertTrue(raw2['pixabay'].startswith(desktop.DPAPI_PREFIX))

    def test_clipboard_private_marks(self):
        items = desktop._clip_private()
        self.assertEqual(len(items), 3)
        self.assertEqual([payload for _, payload in items], [b'\0', bytes(4), bytes(4)])


class PathTraversalSecurity(unittest.TestCase):
    """#6: Path Traversal в Library.settle() (back.json) и wengine.make_folder() (preview)."""

    def test_settle_rejects_traversal_in_back_json(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            outside = home / 'victim'
            outside.mkdir()
            (outside / 'secret.txt').write_text('keep', encoding='utf-8')
            trash = home / 'trash'
            (trash / '0').mkdir(parents=True)
            (trash / '0' / 'payload.txt').write_text('evil', encoding='utf-8')
            (trash / 'back.json').write_text(json.dumps([
                {'kept': '../victim', 'place': 'walls/stolen', 'version': None},
                {'kept': '0', 'place': '../escaped', 'version': None},
                {'kept': '0', 'place': 'walls/a/versions/../../escaped2', 'version': {'n': 1}},
                {'kept': '0', 'place': str(home / 'abs_escape'), 'version': None},
            ]), encoding='utf-8')
            with self.assertLogs('animated_wall.library', 'WARNING'):
                Library(home).settle()
            self.assertTrue((outside / 'secret.txt').is_file())
            self.assertFalse((home / 'escaped').exists())
            self.assertFalse((home / 'escaped2').exists())
            self.assertFalse((home / 'abs_escape').exists())

    def test_wengine_blocks_preview_traversal_and_bad_folder_name(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            engine = wengine.Engine(home, home / 'wallpaper64.exe')
            with self.assertRaises(ValueError):
                wengine.folder(engine, '../escape')
            place = wengine.folder(engine, 'safe-wall')
            place.mkdir(parents=True)
            secret = home / 'secret.jpg'
            Image.new('RGB', (32, 32), 'green').save(secret, 'JPEG')
            cover = home / 'cover.jpg'
            Image.new('RGB', (32, 32), 'red').save(cover, 'JPEG', comment=wengine.OURS)
            for bad_preview in ('../../../secret.jpg', r'\\evil.example\share\p.jpg', str(secret)):
                (place / 'project.json').write_text(json.dumps({'preview': bad_preview}), encoding='utf-8')
                w = Wall('7K2M', 'Test', '<html></html>', [], own=True)
                with mock.patch.object(wengine, 'ours', wraps=wengine.ours) as spy:
                    wengine.make_folder(engine, 'safe-wall', w, cover=cover)
                    called_paths = [args[0] for args, _ in spy.call_args_list]
                    self.assertTrue(all(p.resolve().is_relative_to(place.resolve()) for p in called_paths), called_paths)
                saved_proj = json.loads((place / 'project.json').read_text(encoding='utf-8'))
                self.assertEqual(saved_proj['preview'], wengine.PREVIEW)


class OriginAndServerSecurity(unittest.TestCase):
    """#7 и #8: Program.origin() валидация и byte/char-лимит в server.py."""

    def test_origin_opens_only_clean_https(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Library(d)
            saved = lib.new('Озеро', '7K2M')
            saved.add('<!doctype html><html></html>', [], Image.new('RGB', (64, 36), '#223344'))
            prog = program.Program(lib, saved.id)
            with mock.patch.object(program.webbrowser, 'open') as opened:
                for bad in ('https://127.0.0.1/a', 'https://a.local/x', 'https://user:pass@example.com/', 'https://example.com:8443/x',
                            'https://example.com/" --flag', 'http://example.com/a', 'javascript:alert(1)'):
                    prog.saved.source = {'page': bad}
                    prog.origin()
                opened.assert_not_called()
                prog.saved.source = {'page': 'https://commons.wikimedia.org/wiki/File:Lake.jpg'}
                prog.origin()
                opened.assert_called_once_with('https://commons.wikimedia.org/wiki/File:Lake.jpg')
                opened.reset_mock()
                for bad in ('https://evil.example/releases/tag/v2.0.0', 'https://github.com/other/repo/releases', 'javascript:alert(1)', 'file:///C:/calc.exe'):
                    prog.open_updates(bad)
                opened.assert_not_called()
                prog.open_updates('https://github.com/Cateye-dev/AnimatedWall/releases/tag/v1.3.0')
                opened.assert_called_once_with('https://github.com/Cateye-dev/AnimatedWall/releases/tag/v1.3.0')
            prog.finish()

    def test_server_caps_output_by_chars_and_line_bytes(self):
        chunk = json.dumps({'choices': [{'delta': {'content': 'A' * 60}}]}).encode()
        body = b'data: ' + chunk + b'\n' + b'data: ' + chunk + b'\n' + b'data: ' + chunk + b'\ndata: [DONE]\n'

        class FakeResp:
            status = 200

            def __init__(self, data):
                self.buf = io.BytesIO(data)

            def readline(self, n=-1):
                return self.buf.readline(n)

        class FakeConn:
            def __init__(self, data):
                self.sock = mock.Mock()
                self.data = data

            def request(self, *a, **k):
                pass

            def getresponse(self):
                return FakeResp(self.data)

            def close(self):
                pass

        srv = server.Server(chats.Chat('other', 'Model', 'http://127.0.0.1:11434/v1#m', '', '127.0.0.1', True, False, True))
        with mock.patch.object(server, 'LONGEST', 100), mock.patch.object(server, 'link', return_value=FakeConn(body)):
            out = srv.answer(mock.Mock())
        self.assertEqual(len(out), 100)
        # Слишком длинная строка без переноса обрывается сразу по MAX_LINE
        huge = b'data: ' + b'x' * 500
        with mock.patch.object(server, 'MAX_LINE', 128), mock.patch.object(server, 'link', return_value=FakeConn(huge)):
            out2 = srv.answer(mock.Mock())
        self.assertEqual(out2, '')


class SupplyChainAndLowSecurity(unittest.TestCase):
    """#9 и #10: CI SHA pinning + hashes, безопасный Popen в wengine, валидация glow и keep_chat."""

    def test_ci_pins_actions_by_sha_and_requires_pip_hashes(self):
        yml = (ROOT / '.github' / 'workflows' / 'build.yml').read_text(encoding='utf-8')
        uses = re.findall(r'uses:\s*([^\s#]+)', yml)
        self.assertTrue(uses)
        for ref in uses:
            self.assertRegex(ref, r'^[\w.-]+/[\w.-]+@[0-9a-f]{40}$', ref)
        self.assertNotIn('pip install -r', yml)
        self.assertIn('pip install --require-hashes -r requirements.txt', yml)

    def test_wengine_turn_on_uses_argv_and_apply_uses_executable(self):
        engine = wengine.Engine(Path('C:/WE'), Path('C:/WE/wallpaper64.exe'))
        with mock.patch.object(wengine.subprocess, 'Popen') as popen:
            wengine.turn_on(engine, Path('C:/WE/projects/myprojects/wall "1"'))
            args = popen.call_args[0][0]
            self.assertIsInstance(args, list)
            self.assertEqual(args[:3], ['C:\\WE\\wallpaper64.exe', '-control', 'openWallpaper'])
        w = Wall('7K2M', 'Test', '<html></html>', [wall.Setting('speed', 'slider', 'Speed', 1, 0, 2, 0.1)], own=True)
        with mock.patch.object(wengine.subprocess, 'Popen') as popen:
            wengine.apply(engine, w)
            self.assertEqual(popen.call_args.kwargs['executable'], 'C:\\WE\\wallpaper64.exe')
        with self.assertRaises(ValueError):
            wengine.send(engine, 'bad\nline')

    def test_version_glow_and_keep_chat_validation(self):
        v = Version.read({'n': 1, 'glow': 'red; background-image: url(https://evil.example/x)'})
        self.assertEqual(v.glow, '#4A3F33')
        v2 = Version.read({'n': 2, 'glow': '#abc'})
        self.assertEqual(v2.glow, '#AABBCC')
        with tempfile.TemporaryDirectory() as d:
            prog = program.Program(Library(d))
            self.assertFalse(prog.keep_chat())
            self.assertFalse(prog.maker.keep_chat)
            prog.finish()


if __name__ == '__main__':
    unittest.main()
