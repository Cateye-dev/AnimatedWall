"""Портативный режим (маркер portable -> ./data) и ручная проверка обновлений без телеметрии."""
import email.message
import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from animated_wall import __version__, app, desktop, lang, library, program, updates
from animated_wall.library import Library
from tools import build


def _http_error(code, location=''):
    headers = email.message.Message()
    if location:
        headers['Location'] = location
    return urllib.error.HTTPError(updates.LATEST_URL, code, 'Redirect', headers, None)


class PortableMode(unittest.TestCase):
    def test_portable_marker_switches_home_to_local_data(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIsNone(library.portable_home(root))
            (root / library.PORTABLE_MARKER).write_text('', encoding='utf-8')
            self.assertEqual(library.portable_home(root), root / library.PORTABLE_DATA)
            (root / library.PORTABLE_MARKER).unlink()
            (root / f'{library.PORTABLE_MARKER}.txt').write_text('ok', encoding='utf-8')
            self.assertEqual(library.portable_home(root), root / library.PORTABLE_DATA)

    def test_default_home_respects_frozen_exe_marker(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d).resolve()                      # на серверах GitHub папка TEMP записана коротко: RUNNER~1
            exe = d / 'Animated Wall.exe'
            exe.write_bytes(b'')
            with mock.patch.object(sys, 'executable', str(exe)), mock.patch.object(sys, 'frozen', True, create=True):
                self.assertEqual(library.default_home(), (library.HOME, False))
                (d / library.PORTABLE_MARKER).write_text('', encoding='utf-8')
                self.assertEqual(library.default_home(), (d / library.PORTABLE_DATA, True))

    def test_foreign_dpapi_pixabay_key_is_not_erased_by_other_settings(self):
        """На чужом ПК ключ Pixabay с флешки не расшифруется, но сохранение языка или окна не должно его стирать."""
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            foreign = desktop.DPAPI_PREFIX + 'Zm9yZWlnbi1tYWNoaW5lLWtleQ=='
            (home / 'settings.json').write_text(json.dumps({'pixabay': foreign, 'language': 'ru'}), encoding='utf-8')
            with mock.patch.object(desktop, 'unprotect_secret', return_value=''):
                lib = Library(home)
                self.assertEqual(lib.choices['pixabay'], '')
                lib.choose(language='en')
            saved = json.loads((home / 'settings.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['language'], 'en')
            self.assertEqual(saved['pixabay'], foreign)
            # Явная очистка ключа человеком стирает его с диска
            lib.choose(pixabay='')
            saved2 = json.loads((home / 'settings.json').read_text(encoding='utf-8'))
            self.assertEqual(saved2['pixabay'], '')

    def test_readonly_portable_folder_reports_and_exits(self):
        self.addCleanup(lang.use, lang.now)            # main() берёт язык Windows, следующим проверкам нужен прежний
        with tempfile.TemporaryDirectory() as d:
            data = Path(d) / 'data'
            with (mock.patch.object(sys, 'argv', ['Animated Wall.exe']),
                  mock.patch.object(app, 'default_home', return_value=(data, True)),
                  mock.patch.object(app, 'writable', return_value=False),
                  mock.patch.object(app, 'say') as say):
                self.assertEqual(app.main(), 1)
                say.assert_called_once()
                self.assertIn(str(Path(d)), say.call_args[0][0])

    def test_build_portable_zip_contains_marker_without_polluting_dist(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            fake_dist = tmp / 'dist'
            fake_app = fake_dist / build.NAME
            fake_app.mkdir(parents=True)
            (fake_app / f'{build.NAME}.exe').write_bytes(b'MZ')
            (fake_app / f'{build.NAME}.exe.config').write_text(build.DOTNET_CONFIG, encoding='utf-8')
            (fake_app / '_internal').mkdir()
            (fake_app / '_internal' / 'a.txt').write_text('ok', encoding='utf-8')
            with mock.patch.object(build, 'DIST', fake_dist):
                archive = build.portable(fake_app)
            self.assertFalse((fake_app / library.PORTABLE_MARKER).exists())
            with zipfile.ZipFile(archive) as zf:
                names = set(zf.namelist())
                self.assertIn(f'{build.NAME}/{library.PORTABLE_MARKER}', names)
                self.assertIn(f'{build.NAME}/{build.NAME}.exe', names)
                self.assertIn(f'{build.NAME}/{build.NAME}.exe.config', names)
                self.assertIn('loadFromRemoteSources', zf.read(f'{build.NAME}/{build.NAME}.exe.config').decode('utf-8'))
                self.assertIn(f'{build.NAME}/_internal/a.txt', names)


class ManualUpdates(unittest.TestCase):
    def test_parse_and_compare_versions(self):
        self.assertEqual(updates.parse_version('v1.2.2'), (1, 2, 2))
        self.assertEqual(updates.parse_version('1.10'), (1, 10))
        self.assertEqual(updates.parse_version('V2.0.1-rc1'), (2, 0, 1))
        for bad in ('', 'latest', 'v1', 'abc', None, '1.2.3.4.5'):
            self.assertIsNone(updates.parse_version(bad), bad)
        self.assertTrue(updates.is_newer('v1.2.3', '1.2.2'))
        self.assertTrue(updates.is_newer('v1.10.0', '1.2.9'))
        self.assertTrue(updates.is_newer('2.0', '1.9.9'))
        self.assertFalse(updates.is_newer('v1.2.2', '1.2.2'))
        self.assertFalse(updates.is_newer('v1.2', '1.2.0'))
        self.assertFalse(updates.is_newer('v1.2.1', '1.2.2'))

    def test_safe_release_url_whitelists_only_repo_releases(self):
        self.assertEqual(updates.safe_release_url(updates.RELEASES_URL), updates.RELEASES_URL)
        self.assertEqual(updates.safe_release_url(updates.TAG_PREFIX + 'v1.3.0'), updates.TAG_PREFIX + 'v1.3.0')
        for bad in (
            '',
            'https://evil.example/releases/tag/v1.3.0',
            'https://github.com/other/repo/releases/tag/v1.3.0',
            'http://github.com/Cateye-dev/AnimatedWall/releases/tag/v1.3.0',
            updates.TAG_PREFIX + '../evil',
            updates.TAG_PREFIX + 'v1.3.0?x=1',
            updates.TAG_PREFIX + 'v1.3.0#frag',
            updates.TAG_PREFIX + 'v1.3.0/extra',
            'file:///C:/Windows/calc.exe',
        ):
            self.assertEqual(updates.safe_release_url(bad), '', bad)

    def test_check_head_redirect_available_latest_fallback_and_zero_telemetry(self):
        seen_requests = []

        def fake_open(req, timeout=10):
            seen_requests.append((req.get_method(), req.full_url, dict(req.header_items())))
            raise _http_error(302, 'https://github.com/Cateye-dev/AnimatedWall/releases/tag/v1.3.0')

        fake_opener = mock.Mock(open=fake_open)
        with mock.patch.object(updates, 'opener', return_value=fake_opener):
            res = updates.check('1.2.2')
        self.assertEqual(res, {
            'status': 'available',
            'current': '1.2.2',
            'latest': '1.3.0',
            'url': 'https://github.com/Cateye-dev/AnimatedWall/releases/tag/v1.3.0',
        })
        self.assertEqual(len(seen_requests), 1)
        method, url, headers = seen_requests[0]
        self.assertEqual((method, url), ('HEAD', updates.LATEST_URL))
        # Ноль телеметрии: ни текущей версии, ни ID в User-Agent нет
        self.assertEqual(headers.get('User-agent'), updates.USER_AGENT)
        self.assertNotIn('1.2.2', headers.get('User-agent', ''))

        # Та же версия -> latest
        with mock.patch.object(updates, 'opener', return_value=mock.Mock(open=fake_open)):
            self.assertEqual(updates.check('1.3.0')['status'], 'latest')
            self.assertEqual(updates.check('1.4.0')['status'], 'latest')

        # 405 на HEAD -> fallback на GET
        calls = []

        def head_405(req, timeout=10):
            calls.append(req.get_method())
            if req.get_method() == 'HEAD':
                raise _http_error(405)
            raise _http_error(302, '/Cateye-dev/AnimatedWall/releases/tag/v1.2.5')

        with mock.patch.object(updates, 'opener', return_value=mock.Mock(open=head_405)):
            res2 = updates.check('1.2.2')
        self.assertEqual(calls, ['HEAD', 'GET'])
        self.assertEqual((res2['status'], res2['latest']), ('available', '1.2.5'))

        # Редирект на чужой домен или сетевая ошибка -> error
        for side_effect in (
            _http_error(302, 'https://evil.example/releases/tag/v9.9.9'),
            OSError('network down'),
            _http_error(500),
        ):
            with mock.patch.object(updates, 'opener', return_value=mock.Mock(open=mock.Mock(side_effect=side_effect))):
                err = updates.check('1.2.2')
                self.assertEqual(err['status'], 'error')
                self.assertEqual(err['url'], updates.RELEASES_URL)

        # Если релизов ещё нет, GitHub редиректит на /releases
        with mock.patch.object(updates, 'opener', return_value=mock.Mock(open=mock.Mock(side_effect=_http_error(302, updates.RELEASES_URL)))):
            self.assertEqual(updates.check('1.2.2')['status'], 'latest')

    def test_program_begin_check_and_open_updates(self):
        with tempfile.TemporaryDirectory() as d:
            lib = Library(d)
            prog = program.Program(lib, portable=True)
            done = threading.Event()
            news = []

            def fake_send(text):
                data = json.loads(text)
                if data.get('news') == 'updates':
                    news.append(data['value'])
                    done.set()

            prog.send = fake_send
            started = prog.begin()
            self.assertEqual(started['version'], __version__)
            self.assertIs(started['portable'], True)

            expected = {'status': 'available', 'current': __version__, 'latest': '9.9.9', 'url': updates.TAG_PREFIX + 'v9.9.9'}
            with mock.patch.object(updates, 'check', return_value=expected):
                self.assertTrue(prog.check_updates())
                self.assertTrue(done.wait(5))
            self.assertEqual(news, [expected])

            with mock.patch.object(program.webbrowser, 'open') as opened:
                prog.open_updates()
                opened.assert_called_once_with(updates.RELEASES_URL)
                opened.reset_mock()
                prog.open_updates(updates.TAG_PREFIX + 'v9.9.9')
                opened.assert_called_once_with(updates.TAG_PREFIX + 'v9.9.9')
                opened.reset_mock()
                prog.open_updates('https://evil.example/phish')
                opened.assert_not_called()
            prog.finish()


if __name__ == '__main__':
    unittest.main()
