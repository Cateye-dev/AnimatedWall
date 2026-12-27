"""Папки для Lively и Wallpaper Engine."""
import ctypes
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from ctypes import wintypes as W
from pathlib import Path
from unittest import mock

from animated_wall import cage, desktop, export, files, job, lively, wall, wengine
from animated_wall.walls import Wall
from animated_wall.winapi import WNDPROC, kernel32, user32

HERE = Path(__file__).parent
kernel32.CreateFileW.restype = W.HANDLE
kernel32.CreateFileW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.c_void_p, W.DWORD, W.DWORD, W.HANDLE]


@contextmanager
def held(path, seconds, share=0):
    """Другая программа открыла файл и отпустит его через столько секунд. share: 0 его и не прочитать, 3 нельзя только заменить."""
    handle = kernel32.CreateFileW(str(path), 0x80000000, share, None, 3, 0, None)                              # GENERIC_READ, OPEN_EXISTING
    timer = threading.Timer(seconds, kernel32.CloseHandle, (handle,))
    timer.start()
    try:
        yield
    finally:
        timer.join()


def lake(**changed):
    html = (HERE / 'samples' / 'lake' / 'index.html').read_text(encoding='utf-8')
    s = wall.read_settings(html)
    return Wall(**{'number': '9TRX', 'title': s.title, 'html': html, 'settings': s.items, 'genre': 'Landscape',
                   'background': HERE / 'samples' / 'lake' / 'background.jpg', 'description': 'Ночное озеро', **changed})


class Names(unittest.TestCase):
    def test_folder(self):
        self.assertEqual(files.folder_name('Снег над озером', '9TRX'), 'animated-wall-sneg-nad-ozerom-9trx')
        self.assertEqual(files.folder_name('Щёлк! / "Ночь"', 'AB2C'), 'animated-wall-schelk-noch-ab2c')
        self.assertEqual(files.folder_name('夜', 'AB2C'), 'animated-wall-ab2c')

    def test_engine_keys(self):
        make = lambda *names: [wall.Setting(n, 'checkbox', n, True) for n in names]
        self.assertEqual(wengine.keys_for(make('dotColor', 'dotcolor', 'volume', 'wec_x', 'a_1')),
                         {'dotColor': 'dotcolor', 'dotcolor': 'dotcolor2', 'volume': 'awvolume', 'wec_x': 'awwec_x',
                          'a_1': 'a_1'})


class EngineProject(unittest.TestCase):
    def test_new(self):
        p = wengine.project(lake())
        self.assertEqual((p['type'], p['file'], p['tags'], p['contentrating']), ('web', 'index.html', ['Landscape'], 'Everyone'))
        self.assertEqual(p['description'], lake().description)
        props = p['general']['properties']
        self.assertEqual(props['speed'], {'order': 100, 'text': 'Скорость снега', 'type': 'slider', 'min': 0.1, 'max': 3,
                                          'value': 1, 'fraction': True, 'precision': 3, 'step': 0.01})
        self.assertEqual(props['flakes']['fraction'], False)
        self.assertNotIn('step', props['flakes'])
        self.assertEqual(props['snowcolor']['value'], '0.95686 0.9451 0.87843')
        self.assertIs(props['wind']['value'], False)

    def test_own_fields_of_the_engine_stay(self):
        old = {'type': 'web', 'file': 'index.html', 'workshopid': '123', 'workshopurl': 'steam://x', 'version': 7,
               'preview': 'preview.gif', 'title': 'Старое', 'general': {'supportsaudioprocessing': False, 'properties': {
                   'schemecolor': {'type': 'color', 'value': '1 0 0'}, 'gone': {'type': 'bool', 'value': True}}}}
        p = wengine.project(lake(), old)
        self.assertEqual([p[k] for k in ('workshopid', 'workshopurl', 'version', 'preview')],
                         ['123', 'steam://x', 7, 'preview.gif'])
        self.assertEqual(p['title'], 'Снег над озером')
        self.assertIn('schemecolor', p['general']['properties'])
        self.assertNotIn('gone', p['general']['properties'])

    def test_music_is_turned_on_and_never_off(self):
        """Без этой пометки Wallpaper Engine звука обоям не даёт. А включил её человек, так и останется."""
        quiet, loud = lake(html=lake().html.replace('livelyAudioListener', 'nobody')), lake()
        hears = lambda now, old=None: wengine.project(now, old)['general']['supportsaudioprocessing']
        self.assertEqual((hears(quiet), hears(loud)), (False, True))
        self.assertIs(hears(loud, wengine.project(quiet)), True)                       # музыку добавили правкой
        self.assertIs(hears(quiet, wengine.project(loud)), True)

    def test_wrong_genre(self):
        with self.assertRaises(ValueError):
            wengine.project(lake(genre='Снег'))

    def test_page(self):
        for own in (True, False):
            html = wengine.page(lake(own=own))
            self.assertLess(html.index('Content-Security-Policy'), html.index('wallpaperPropertyListener'))
            self.assertLess(html.index('wallpaperPropertyListener'), html.index('function livelyPropertyListener'))
            self.assertIn('"snowcolor": ["snowColor", "color"]', html)
            self.assertEqual("require-trusted-types-for 'script'" in html, not own)
            self.assertNotIn('<iframe', html)          # из рамки в Wallpaper Engine видно всю страницу, запереть в ней нельзя

    def test_foreign_page_cannot_close_its_cage(self):
        html = cage.caged('<!doctype html><html><head></head><body>"></iframe><script>evil()</script></body></html>')
        self.assertEqual(html.count('</iframe>'), 1)
        self.assertNotIn('<script>evil()', html)


class EngineFolder(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.engine = wengine.Engine(self.home, self.home / 'wallpaper64.exe')

    def picture(self, name, color, comment=b''):
        from PIL import Image
        Image.new('RGB', (64, 64), color).save(self.home / name, 'JPEG', comment=comment)
        return self.home / name

    def test_library_picture_is_ours_until_the_person_makes_another(self):
        """Без картинки в библиотеке Wallpaper Engine вместо обоев перечёркнутый значок."""
        read = lambda: json.loads((place / 'project.json').read_text(encoding='utf-8'))
        red, blue = self.picture('red.jpg', 'red', wengine.OURS), self.picture('blue.jpg', 'blue', wengine.OURS)
        place = wengine.make_folder(self.engine, 'x', lake(), red)
        self.assertEqual((read()['preview'], (place / 'preview.jpg').read_bytes()), ('preview.jpg', red.read_bytes()))
        wengine.make_folder(self.engine, 'x', lake(), blue)                            # новая версия обоев
        self.assertEqual((place / 'preview.jpg').read_bytes(), blue.read_bytes())
        shot = self.picture('x.jpg', 'green').read_bytes()                             # человек снял свою в редакторе
        (place / 'preview.jpg').write_bytes(shot)
        wengine.make_folder(self.engine, 'x', lake(), red)
        self.assertEqual((read()['preview'], (place / 'preview.jpg').read_bytes()), ('preview.jpg', shot))
        files.write_json(place / 'project.json', read() | {'preview': 'preview.gif'})  # или записал живую
        (place / 'preview.gif').write_bytes(shot)
        wengine.make_folder(self.engine, 'x', lake(), red)
        self.assertEqual((read()['preview'], (place / 'preview.jpg').read_bytes()), ('preview.gif', shot))

    def test_number_in_the_workshop_is_not_lost(self):
        """project.json пишет и сама Wallpaper Engine. Без номера предмета следующая публикация создала бы в Мастерской второй."""
        file = wengine.make_folder(self.engine, 'x', lake()) / 'project.json'
        own = {'version': 3, 'workshopid': '123', 'workshopurl': 'steam://url/CommunityFilePage/123', 'visibility': 'public'}
        files.write_json(file, json.loads(file.read_text(encoding='utf-8')) | own)
        good = file.read_text(encoding='utf-8')

        def again(title, **more):
            wengine.make_folder(self.engine, 'x', lake(title=title), **more)
            now = json.loads(file.read_text(encoding='utf-8'))
            self.assertEqual((now['title'], now['type'], now['file']), (title, 'web', 'index.html'))
            return {k: now[k] for k in own if k in now}
        with held(file, 0.6):
            self.assertEqual(again('Занят'), own)
        with held(file, 0.5, share=3):
            self.assertEqual(again('Читают'), own)
        file.write_text(good[:200], encoding='utf-8')                                  # как раз записывает
        late = threading.Timer(0.5, file.write_text, (good,), {'encoding': 'utf-8'})
        late.start()
        self.assertEqual(again('Дописала'), own)
        file.write_text(good.replace(',', '', 1), encoding='utf-8')                    # человек правил сам и стёр запятую
        self.assertEqual(again('Без запятой'), own)
        for broken in ('', good[:200], '[]', '\0' * 300):
            file.write_text(broken, encoding='utf-8')
            with self.assertRaises(wengine.Broken):
                wengine.make_folder(self.engine, 'x', lake())
            self.assertEqual(file.read_text(encoding='utf-8'), broken)                 # без спроса не трогаем
        self.assertEqual(again('Согласился', anew=True), {})
        self.assertEqual([p.name for p in file.parent.iterdir() if p.suffix == '.new'], [])

    def test_person_is_asked_before_a_broken_record_is_replaced(self):
        file = wengine.make_folder(self.engine, 'x', lake()) / 'project.json'
        file.write_text('{"title": "Сн', encoding='utf-8')
        saved, asked = mock.Mock(id='x', folder=self.home, wall=lake), []
        work = job.Job(lambda news: news['question'] and (asked.append(news['question']), work.again()))
        with mock.patch.object(export.workshop, 'cover', lambda saved: None):
            self.assertIs(export.put(work, saved, [export.Place('engine', 'Wallpaper Engine', self.engine, False)], None), False)
        self.assertIn('второй предмет', asked[0])
        self.assertEqual(json.loads(file.read_text(encoding='utf-8'))['title'], lake().title)
        self.assertEqual((self.home / 'project.broken.json').read_text(encoding='utf-8'), '{"title": "Сн')

    def test_window_opens_even_if_the_engine_is_still_starting(self):
        told, seen = [], [(0, False), (0x55, True), (0x55, True), (0x55, True), (0x77, False)]              # с прошлого раза открыт редактор
        with mock.patch.multiple(wengine, turn_on=lambda *a: told.append('turn'), running=lambda: True, browse=lambda e: told.append('browse'),
                                 window=lambda: seen.pop(0) if seen else (0, False), AGAIN=0.4, OPENING=1.2):
            self.assertTrue(wengine.show(self.engine, self.home))
            self.assertEqual((told[:2], told.count('browse') > 1), (['turn', 'browse'], True))                          # попросили ещё раз
            self.assertFalse(wengine.show(self.engine, self.home))                     # не дождались: так и скажем

    def test_editor_is_told_from_the_library(self):
        """Снаружи окна одинаковы, разница в ключах, с которыми запущен процесс."""
        started = [subprocess.Popen([sys.executable, '-c', 'input()', '-window', name], stdin=subprocess.PIPE) for name in ('browsewallpapers', 'editor')]
        try:
            for p, editor in zip(started, (False, True)):
                with mock.patch.multiple(desktop, windows=lambda: [5, 7], window_class=lambda h: 'WPEUI' if h == 7 else 'Edit', window_pid=lambda h: p.pid):
                    self.assertEqual(wengine.window(), (7, editor))
            with mock.patch.multiple(desktop, windows=lambda: [5], window_class=lambda h: 'Edit'):
                self.assertEqual(wengine.window(), (0, False))
            self.assertEqual(desktop.command_line(0), '')
        finally:
            for p in started:
                p.communicate(b'\n')


class WNDCLASS(ctypes.Structure):
    _fields_ = [('style', W.UINT), ('proc', WNDPROC), ('a', ctypes.c_int), ('b', ctypes.c_int), ('instance', W.HINSTANCE), ('icon', W.HICON),
                ('cursor', W.HANDLE), ('brush', W.HBRUSH), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]


class Calm(unittest.TestCase):
    """Окна редактора понарошку: классы те же, на экране их не видно."""

    def setUp(self):
        for name in ('WPEUI', 'WPEUIPreview', 'WPEDesktopCEFWindow'):
            ctypes.windll.user32.RegisterClassW(ctypes.byref(WNDCLASS(proc=ctypes.cast(ctypes.windll.user32.DefWindowProcW, WNDPROC), name=name)))
        self.editor, self.other = self.make('WPEUI'), self.make('WPEUI')
        self.pane, self.foreign = self.make('WPEUIPreview', self.editor), self.make('WPEUIPreview', self.other)
        self.inner = self.make('WPEDesktopCEFWindow', self.pane, 0x40000000)
        self.make('WPEDesktopCEFWindow', self.foreign, 0x40000000)

    def tearDown(self):
        for hwnd in (self.editor, self.other):
            user32.DestroyWindow(hwnd)

    def make(self, name, parent=None, style=0x80000000):
        hwnd = user32.CreateWindowExW(0, name, None, style, 0, 0, 10, 10, parent, None, None, None)
        self.assertTrue(hwnd, name)
        return hwnd

    def until(self, what):
        end, message = time.monotonic() + 5, W.MSG()
        while not what() and time.monotonic() < end:
            user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1)
            time.sleep(0.01)
        return bool(what())

    def deaf(self):
        return not user32.IsWindowEnabled(self.pane)

    def test_picture_in_the_editor_takes_no_mouse(self):
        self.assertEqual(wengine.picture(self.editor), self.pane)
        watch = wengine.Calm.over(self.editor)
        self.assertIs(wengine.Calm.over(self.editor), watch)
        self.assertTrue(self.until(self.deaf))
        user32.EnableWindow(self.pane, True)                               # после формы публикации редактор показывает просмотр заново
        self.assertTrue(self.until(self.deaf))
        self.assertTrue(user32.IsWindowEnabled(self.foreign))              # чужое окно не наше дело
        user32.DestroyWindow(self.inner)                                   # вместо веб-обоев открыли сцену: ей мышка нужна
        self.assertTrue(self.until(lambda: not self.deaf()))
        self.make('WPEDesktopCEFWindow', self.pane, 0x40000000)
        self.assertTrue(self.until(self.deaf))
        threading.Thread(target=wengine.Calm.stop).start()                 # нашу программу закрыли
        self.assertTrue(self.until(lambda: not self.deaf() and not wengine.Calm.watched))

    def test_watch_ends_with_the_editor(self):
        wengine.Calm.over(self.editor)
        self.assertTrue(self.until(self.deaf))
        user32.DestroyWindow(self.editor)
        self.assertTrue(self.until(lambda: not wengine.Calm.watched))


class Places(unittest.TestCase):
    def found(self, *stands):
        app, engine = lively.Lively(True, '', Path(), Path(), ''), wengine.Engine(Path(), Path('wallpaper64.exe'))
        with mock.patch.object(lively, 'find', lambda: app if 'lively' in stands else None), mock.patch.object(wengine, 'find', lambda: engine if 'engine' in stands else None):
            return export.places()

    def test_only_wallpaper_engine_is_marked_at_first(self):
        both = self.found('engine', 'lively')
        self.assertEqual([p.id for p in both], ['engine', 'lively'])
        self.assertEqual(export.marked(both), ['engine'])
        self.assertEqual(export.marked(self.found('lively')), ['lively'])
        self.assertEqual(export.marked([]), [])

    def test_the_choice_is_remembered(self):
        both = self.found('engine', 'lively')
        self.assertEqual(export.marked(both, ['lively']), ['lively'])
        self.assertEqual(export.marked(both, ['lively', 'engine']), ['engine', 'lively'])
        self.assertEqual(export.marked(self.found('engine'), ['lively']), ['engine'])  # ту, что он выбирал, убрали с компьютера


class LivelyFolder(unittest.TestCase):
    def test_files(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            app = lively.Lively(False, 'Lively.exe', Path(d), Path(d), d)
            folder = lively.make_folder(app, 'animated-wall-x', lake(), Image.new('RGB', (1920, 1080)))
            self.assertEqual({p.name for p in folder.iterdir()}, {'index.html', 'LivelyInfo.json', 'LivelyProperties.json',
                                                                  'background.jpg', 'thumbnail.jpg', 'preview.jpg'})
            info = json.loads((folder / 'LivelyInfo.json').read_text(encoding='utf-8'))
            self.assertEqual((info['Type'], info['FileName'], info['Arguments']), (1, 'index.html', '--audio --pause-event true'))
            props = json.loads((folder / 'LivelyProperties.json').read_text(encoding='utf-8'))
            self.assertEqual(props['snowColor'], {'type': 'color', 'text': 'Цвет снега', 'value': '#F4F1E0'})


if __name__ == '__main__':
    unittest.main()
