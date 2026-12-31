"""Окно программы: обои на диске, свои страницы, просьбы страницы и само окно в работе.

Настоящее окно открывается на невидимом рабочем столе (tests/hidden.py), на экране ничего не появляется.
"""
import ctypes
import json
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import zlib
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from animated_wall import browser, cdp, check, desktop, gallery, job, lang, making, receive, scene, single, wall
from animated_wall.job import Job, Stopped, Trouble
from animated_wall.library import CHOICES, Library, Version, fit
from animated_wall.pages import UI, WALL, Pages
from animated_wall.program import Program
from tests import hidden

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / 'tests' / 'samples'
EDGE = browser.find(browser.BROWSERS['edge'])
OWN = ROOT / '.venv' / 'Scripts' / 'python.exe'
PYTHON = str(OWN) if OWN.exists() else sys.executable
HAS_WINDOW = subprocess.run([PYTHON, '-c', 'import webview'], capture_output=True).returncode == 0
DOTS = (SAMPLES / 'dots.html').read_text(encoding='utf-8')
COVER = Image.linear_gradient('L').resize((960, 540)).convert('RGB')
BEEN = '{"met": true, "language": "ru"}'               # человек здесь уже был. Знакомство проверяет tests/test_chat.py, First


def slider(name='speed', value=1, low=0, high=3):
    return wall.Setting(name, 'slider', name, value, low, high, 0.1)


def clean(folder, seconds=15):
    """Удалить папку проверки. Браузер и антивирус отпускают файлы не сразу, поэтому пробуем несколько раз."""
    end = time.monotonic() + seconds
    while folder.exists() and time.monotonic() < end:
        shutil.rmtree(folder, ignore_errors=True)
        time.sleep(0.1)


class Home(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix='aw-test-'))
        self.addCleanup(clean, self.home)
        (self.home / 'settings.json').write_text(BEEN, encoding='utf-8')
        self.library = Library(self.home)

    def dots(self):
        saved = self.library.new('Море точек', '7K2M')
        saved.add(DOTS, wall.read_settings(DOTS).items, COVER)
        return saved


class Shelf(Home):
    def test_every_change_is_on_disk(self):
        saved = self.dots()
        self.assertEqual(saved.put('speed', 2.5), 2.5)
        self.assertEqual(saved.put('height', 1000), 140)                               # не больше, чем разрешают сами обои
        self.assertEqual(saved.put('dotColor', '#f0a'), '#FF00AA')
        self.assertIs(saved.put('music', False), False)
        again = Library(self.home).open(saved.id)
        self.assertEqual(again.version().values, {'speed': 2.5, 'height': 140, 'dotColor': '#FF00AA', 'music': False})
        self.assertEqual([s.value for s in again.wall().settings], [2.5, 140, '#FF00AA', '#07121F', False])
        again.put('speed', 1)                                                          # вернули как было: хранить нечего
        self.assertNotIn('speed', again.version().values)

    def test_wrong_values_are_refused(self):
        saved = self.dots()
        for name, value in (('speed', 'быстро'), ('speed', None), ('dotColor', 'красный'), ('music', 1), ('nothing', 1)):
            with self.assertRaises((ValueError, KeyError), msg=(name, value)):
                saved.put(name, value)
        self.assertEqual(saved.version().values, {})

    def test_changed_settings_stay_after_an_edit(self):
        saved = self.dots()
        saved.put('speed', 2.5)
        saved.put('height', 130)
        old = saved.version().settings
        new = [slider('speed', 1, 0.1, 2), *old[1:2], wall.Setting('dotColor', 'checkbox', 'точки', True)]
        saved.put('dotColor', '#FF0000')
        saved.add(DOTS, new, COVER, asked='помедленнее')
        self.assertEqual(saved.version().values, {'speed': 2, 'height': 130})          # цвет стал галочкой: старое не подходит
        saved.pick(1)
        self.assertEqual((saved.current, saved.version().values['speed']), (1, 2.5))
        saved.add(DOTS, new, COVER)
        self.assertEqual([v.n for v in saved.versions], [1, 2, 3])                     # правка от старой версии ничего не стирает

    def test_the_same_file_twice_is_two_wallpapers(self):
        a, b = self.dots(), self.dots()
        self.assertNotEqual(a.id, b.id)
        self.assertEqual(len(self.library.recent()), 2)

    def test_removed_can_come_back(self):
        saved, other = self.dots(), self.dots()
        saved.add(DOTS, saved.version().settings, COVER, asked='крупнее')
        saved.add(DOTS, saved.version().settings, COVER, asked='медленнее')
        saved.pick(2)
        back = saved.drop([2], self.library.away)
        self.assertEqual(([v.n for v in saved.versions], saved.current, saved.place(2).exists()), ([1, 3], 1, False))              # показали соседнюю
        back()
        again = self.library.open(saved.id)
        self.assertEqual(([v.n for v in again.versions], again.current, 'aw-settings' in again.html()), ([1, 2, 3], 2, True))
        with self.assertLogs('animated_wall.library', 'WARNING'):                      # одна папка не поддалась: остальные всё равно убраны
            back = self.library.away([saved.folder, other.folder, self.library.walls / 'нет такой'])
        self.assertEqual(self.library.recent(), [])
        back()
        self.assertEqual({w.id for w in self.library.recent()}, {saved.id, other.id})
        self.library.away([other.folder])
        self.library.away([saved.place(3)])                                            # второе удаление стирает первое насовсем
        self.assertEqual([p.name for p in (self.home / 'trash').iterdir()], ['0'])
        self.library.empty()
        self.assertFalse((self.home / 'trash').exists())

    def test_held_folder_comes_back_when_it_can(self):
        """Удалённое держит другая программа. «Вернуть» не вышло: можно нажать ещё раз, и насовсем ничего не стирается."""
        saved = self.dots()
        saved.add(DOTS, saved.version().settings, COVER, asked='крупнее')
        saved.put('speed', 2.5)
        back = saved.drop([2], self.library.away)
        with open(self.home / 'trash' / '0' / 'index.html', encoding='utf-8'), self.assertLogs('animated_wall.library', 'WARNING'):
            self.assertFalse(back())
            self.assertEqual([v.n for v in saved.versions], [1])
            self.library.settle()                                                      # закрыли программу, а папку всё ещё держат
        self.assertTrue(back())
        self.assertEqual(([v.n for v in saved.versions], saved.current, saved.version().values), ([1, 2], 2, {'speed': 2.5}))
        saved.drop([2], self.library.away)()
        self.library.settle()
        self.assertFalse((self.home / 'trash').exists())

        # не вернули и закрыли программу: вернётся при следующем запуске, вместе с тем, что человек настроил
        for places in (lambda: saved.drop([2], self.library.away), lambda: self.library.away([saved.folder])):
            back = places()
            held = next((self.home / 'trash').rglob('index.html')).open(encoding='utf-8')
            with held, self.assertLogs('animated_wall.library', 'WARNING'):
                self.assertFalse(back())
            other = self.dots()
            self.library.away([other.folder])                                          # удалили ещё что-то: просьба вернуть первое не забыта
            again = Library(self.home)
            again.settle()
            saved = again.open(saved.id)
            self.assertEqual([(v.n, v.values) for v in saved.versions], [(1, {}), (2, {'speed': 2.5})])
            self.assertEqual(([w.id for w in again.recent()], (self.home / 'trash').exists()), ([saved.id], False))

    def test_undo_can_be_pressed_again(self):
        saved = self.dots()
        program = Program(self.library, saved.id)
        program.saved = saved
        program.erase('wall', saved.id)
        with open(self.home / 'trash' / '0' / 'wall.json', encoding='utf-8'), self.assertLogs('animated_wall.library', 'WARNING'):
            self.assertTrue(program.undo()['held'])
        self.assertNotIn('held', program.undo())
        self.assertEqual([w.id for w in self.library.recent()], [saved.id])

    def test_broken_record_is_taken_from_the_last_copy(self):
        """Пропало электричество, и вместо записи об обоях остались нули."""
        saved = self.dots()
        saved.put('speed', 2.5)
        saved.put('height', 130)
        for text in ('', '\0' * 400, '[]', '{"versions": 5}'):
            (saved.folder / 'wall.json').write_text(text, encoding='utf-8')
            again = Library(self.home)
            self.assertEqual([w.id for w in again.recent()], [saved.id], text[:5])
            self.assertEqual(again.open(saved.id).version().values, {'speed': 2.5})    # нет только последней правки
        with self.assertLogs('animated_wall.library', 'WARNING'):
            again.open(saved.id).put('height', 120)
        self.assertEqual(Library(self.home).open(saved.id).version().values, {'speed': 2.5, 'height': 120})
        # в прошлой записи версия, которую с тех пор удалили: показываем ту, что есть
        saved = again.open(saved.id)
        saved.add(DOTS, saved.version().settings, COVER, asked='крупнее')
        saved.drop([2], self.library.away)
        self.library.settle()
        (saved.folder / 'wall.json').write_text('', encoding='utf-8')
        self.assertEqual([(v.n, 'aw-settings' in w.html()) for w in again.recent() for v in w.versions], [(1, True)])

    def test_words_make_a_new_version(self):
        saved = self.dots()
        saved.put('speed', 2)
        saved.twin('медленнее')
        saved.put('speed', 1.5)
        self.assertEqual([(v.n, v.asked, v.values) for v in self.library.open(saved.id).versions], [(1, '', {'speed': 2}), (2, 'медленнее', {'speed': 1.5})])
        self.assertEqual(saved.html(1), saved.html(2))

    def test_only_own_folders_open(self):
        saved = self.dots()
        (self.home / 'wall.json').write_text('{}', encoding='utf-8')
        for name in ('..', '.', '', f'../walls/{saved.id}', str(saved.folder), 'C:', 'nothing', f'{saved.id}/versions'):
            with self.assertRaises(KeyError, msg=name):
                self.library.open(name)

    def test_broken_files_do_not_stop_the_program(self):
        good = self.dots()
        for i, text in enumerate(('', '[]', '{}', '{"versions": [{"n": 1}], "current": 7}', '{"versions": 5}')):
            place = self.library.walls / f'broken{i}'
            place.mkdir()
            (place / 'wall.json').write_text(text, encoding='utf-8')
        self.assertEqual([s.id for s in self.library.recent()], [good.id])
        for text in ('', '[]', '{"chat": 5, "claude_sends": "yes", "evil": 1}'):
            (self.home / 'settings.json').write_text(text, encoding='utf-8')
            self.assertEqual(Library(self.home).choices, CHOICES)

    def test_second_start_while_the_first_is_closing(self):
        """Окно закрыли и сразу открыли снова. Прежний запуск ещё убирает за собой, его окна уже нет: ждём, пока он отпустит папку."""
        first = single.claim(self.home)
        self.assertEqual(single.enter(self.home, seconds=0.3), (None, False))          # держит и не показывается: открываемся и так
        threading.Timer(1, single.release, [first]).start()
        start = time.monotonic()
        held, shown = single.enter(self.home)
        self.assertTrue(held and not shown)
        self.assertLess(time.monotonic() - start, 3)
        single.release(held)

    def test_uninstaller_knows_that_the_program_is_open(self):
        name = f"CheckForMutexes('{single.OPEN}')"
        self.assertIn(name, (ROOT / 'tools' / 'installer.iss').read_text(encoding='utf-8'))
        single.mark(None, self.home)
        single.kernel32.CloseHandle(single.kernel32.CreateMutexW(None, False, single.OPEN))
        self.assertEqual(ctypes.get_last_error(), 183)                                 # такой уже есть: окно открыто

    def test_second_window_does_not_empty_the_bin(self):
        """Прежнее окно так и не показалось, и открылось второе. «Вернуть» в первом после этого всё ещё работает."""
        saved, other = self.dots(), self.dots()
        back = self.library.away([saved.folder])
        guest = Library(self.home, alone=False)
        guest.settle()                                                                 # так начинается и кончается каждый запуск
        guest.away([other.folder])
        self.assertTrue(back())
        self.assertEqual([s.id for s in self.library.recent()], [saved.id])
        Library(self.home).settle()                                                    # следующий обычный запуск убирает всё
        self.assertFalse((self.home / 'trash').exists())

    def test_unfinished_leaves_no_folder(self):
        """Кончилось место, пока складывали новые обои: пустой папки от них не остаётся."""
        self.dots()
        before, maker = sorted(self.library.walls.iterdir()), making.Maker(self.library, None)
        page, settings = self.home / 'dots.html', wall.read_settings(DOTS)
        page.write_text(DOTS, encoding='utf-8')
        with unittest.mock.patch('animated_wall.library.Saved.add', side_effect=OSError('нет места')), \
                unittest.mock.patch.object(Job, 'check', return_value=(check.Report(), settings, COVER)):
            for name, make in (('готовый файл', lambda: maker.file(Job(), page)), ('ответ чата', lambda: maker.keep(None, making.Made('7K2M', DOTS, settings, COVER), 'точки')),
                               ('картинки уже нет', lambda: maker.keep(None, making.Made('7K2M', DOTS, settings, COVER), 'точки', self.home / 'нет.jpg'))):
                with self.assertRaises(OSError, msg=name):
                    make()
                self.assertEqual(sorted(self.library.walls.iterdir()), before, name)

    def test_file_of_a_newer_program_opens(self):
        v = Version.read({'n': 1, 'future': 1, 'settings': [{'name': 'a', 'type': 'checkbox', 'text': 'a', 'value': True, 'new': 2}]})
        self.assertEqual((v.n, v.settings[0].name), (1, 'a'))

    def test_fit(self):
        self.assertEqual([fit(slider(), x) for x in (-5, 1.25, 99)], [0, 1.25, 3])


class Served(Home):
    def setUp(self):
        super().setUp()
        self.saved, self.pages = self.dots(), Pages(self.library)

    def test_window_page_runs_only_its_own_scripts(self):
        kind, body, rules = self.pages.answer(UI + '/index.html')
        self.assertIn("script-src 'self'", rules)
        self.assertNotIn('<script>', body.decode())
        self.assertNotIn(' onclick=', body.decode())

    def test_wallpapers_live_in_their_cage(self):
        address = f'{WALL.format(4)}/{self.saved.id}/1/index.html'
        kind, body, rules = self.pages.answer(address)
        self.assertEqual(rules, 'sandbox allow-scripts')
        self.assertIn(b'Content-Security-Policy', body)
        self.saved.version().own = True
        self.saved.save()
        self.assertEqual(self.pages.answer(address)[2], '')                            # в своей картинке чужого кода нет

    def test_nothing_else_is_served(self):
        i = self.saved.id
        for url in ('https://example.com/', UI, f'{UI}/{i}/1/index.html', f'{UI}/../library.py', f'{UI}/{i}/1/wall.json',
                    f'{WALL.format(1)}/{i}/9/index.html', f'{WALL.format(1)}/{i}/1/cover.jpg', f'{WALL.format(1)}/../1/index.html',
                    f'{WALL.format(1)}/{i}/1/background.jpg', 'https://wall-1.example.com/x/1/index.html', 'file:///C:/Windows/win.ini'):
            self.assertIsNone(self.pages.answer(url), url)

    def test_found_pictures(self):
        """Маленькие картинки листа «Взять готовую» лежат только в памяти."""
        self.assertEqual(Pages(self.library, {'7': b'\xff\xd8'}).answer(f'{UI}/find/7.jpg'), ('image/jpeg', b'\xff\xd8', ''))
        self.assertIsNone(self.pages.answer(f'{UI}/find/7.jpg'))

    def test_covers(self):
        for name in ('cover', 'aura'):
            self.assertEqual(self.pages.answer(f'{UI}/{self.saved.id}/1/{name}.jpg')[1][:2], b'\xff\xd8')


class Asked(Home):
    """Просьбы страницы."""

    def setUp(self):
        super().setUp()
        self.saved, self.answers, self.news = self.dots(), {}, []
        self.program = Program(self.library, self.saved.id)
        self.program.send, self.program.window = self.got, unittest.mock.Mock()

    def got(self, text):
        data = json.loads(text)
        if 'news' in data:
            self.news.append(data)
        else:
            self.answers[data['id']] = data

    def ask(self, name, *args, files=()):
        n = len(self.answers) + 1
        self.program.receive(json.dumps({'id': n, 'name': name, 'args': args}), files)
        self.until(lambda: n in self.answers)
        return self.answers[n]

    def until(self, ready, seconds=5):
        end = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), end, 'не дождались')
            time.sleep(0.005)

    def test_page_can_ask_only_what_is_meant_for_it(self):
        with self.assertLogs('animated_wall.program', 'ERROR'):
            for name in ('view', 'recent', '_work', 'tell', 'library', '__init__', 'work', 'jobs', 'nothing', 'fallen', 'given', 'finish'):
                self.assertIn('error', self.ask(name), name)
            self.program.receive('не JSON')
            self.program.receive('[]')
            self.assertIn('error', self.ask('put', 'speed', 'быстро'))
        self.assertEqual(self.ask('put', 'speed', 9)['value'], 3)                       # после всего этого программа жива

    def test_buttons_of_the_window_do_not_wait(self):
        """Программа думает над просьбой, а крестик и «Свернуть» срабатывают сразу. То, о чём просили раньше, при этом не теряется."""
        busy, go = threading.Event(), threading.Event()

        def think():
            busy.set()
            go.wait(5)
        think.for_page = True
        self.program.tweak = think
        self.addCleanup(go.set)

        def ask(name, *args):
            self.program.receive(json.dumps({'id': 0, 'name': name, 'args': args}))
        ask('tweak')
        self.assertTrue(busy.wait(2))
        ask('put', 'speed', 2.5)                                                       # последний сдвиг ползунка ещё в очереди
        ask('create', 'Море', 0)
        for name in ('minimize', 'maximize', 'fullscreen', 'close'):
            ask(name, *([True] if name == 'fullscreen' else []))
            self.assertEqual(getattr(self.program.window, name).call_count, 1, name)
        threading.Timer(0.2, go.set).start()
        self.program.finish()
        self.assertTrue(self.program.gallery.shut)                                     # и картинки листа «Взять готовую» больше не качает
        self.assertEqual(Library(self.home).open(self.saved.id).version().values, {'speed': 2.5})
        self.assertIsNone(self.program.job)                                            # новую работу после крестика не начинаем

    def test_cross_at_the_very_start_of_a_work(self):
        """Крестик нажали в тот миг, когда работа только начинается. На медленном компьютере этот миг длится доли секунды."""
        thread, job, seen = threading.Thread.start, Job, []

        def work(job):
            seen.append('пошла')
            job.sleep(5)
            seen.append('доделала')
        for name, slow in (('threading.Thread.start', lambda t: (late.set(), time.sleep(0.3), thread(t))),
                           ('animated_wall.program.Job', lambda *args: (late.set(), time.sleep(0.3), job(*args))[-1])):
            program, late = Program(self.library, self.saved.id), threading.Event()
            program.window, program.tweak = unittest.mock.Mock(), lambda: program.work(work)
            program.tweak.for_page = True
            with unittest.mock.patch(name, slow):
                program.receive('{"id": 1, "name": "tweak", "args": []}')
                self.assertTrue(late.wait(2))
                program.finish()
            self.assertIsNone(program.job, name)
        self.assertEqual(seen, ['пошла', 'пошла'])                                     # и ни одна не осталась работать без окна

    def test_two_threads_keep_choices_at_once(self):
        """Место окна записывает поток окна, всё остальное поток просьб. Человек что-то выбрал и сразу закрыл программу."""
        troubles = []

        def choose(name, values):
            try:
                for value in values:
                    self.library.choose(**{name: value})
            except OSError as e:
                troubles.append(e)
        threads = [threading.Thread(target=choose, args=(name, values)) for name, values in
                   (('window', [[0, 0, 900 + n, 700, 0] for n in range(15)]), ('pixabay', ['1' * n for n in range(15)]))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(troubles, [])
        kept = Library(self.home).choices
        self.assertEqual((kept['window'], kept['pixabay']), ([0, 0, 914, 700, 0], '1' * 14))

    def test_only_real_choices_are_kept(self):
        kept = lambda: {k: self.library.choices[k] for k in ('to', 'show_in', 'language', 'chat', 'claude_sends', 'met')}
        usual = kept()
        for name, value in (('to', ['engine', 'C:/']), ('to', 'engine'), ('to', [['engine']]), ('show_in', ['engine']), ('language', []), ('chat', {}), ('claude_sends', 1), ('met', True), ('no', 1)):
            self.assertNotIn('error', self.ask('choose', name, value), name)
        self.assertEqual(kept(), usual)
        self.ask('choose', 'to', ['lively', 'engine'])
        self.assertEqual((usual['to'], kept()['to']), ([], ['lively', 'engine']))

    def test_sheet(self):
        now = self.ask('begin')['value']
        self.assertEqual([c['id'] for c in now['chats']], ['chatgpt', 'gemini', 'claude'])
        self.assertEqual((now['wall']['title'], now['chat']), ('Море точек', 'chatgpt'))
        self.assertEqual([s['name'] for s in now['wall']['settings']], ['speed', 'height', 'dotColor', 'sky', 'music'])
        a, b = (self.ask('pick', 1)['value']['wall']['page'] for _ in 'ab')
        self.assertNotEqual(a.split('/')[2], b.split('/')[2])                          # у каждого показа свой адрес
        self.assertIsNone(self.ask('leave')['value']['wall'])
        self.assertIsNone(self.ask('put', 'speed', 2)['value'])
        self.ask('choose', 'chat', 'gemini')
        self.ask('choose', 'chat', 'вирус')
        self.ask('choose', 'claude_sends', 'да')
        self.ask('choose', 'home', 'C:/')
        self.ask('choose', 'chat', 'other')                                            # адрес своего чата ещё не вписан
        self.ask('choose', 'language', 'xx')
        self.ask('turn', 'куда-то')
        self.assertEqual(Library(self.home).choices, CHOICES | {'chat': 'gemini', 'language': 'ru', 'met': True})
        self.assertIsNone(self.ask('site', 'просто слова')['value'])
        self.assertEqual(self.ask('site', 'chat.example.com')['value']['chat'], 'other')
        self.assertEqual(Library(self.home).choices, CHOICES | {'chat': 'other', 'other': 'https://chat.example.com', 'language': 'ru', 'met': True})
        self.assertEqual(self.ask('site', 'https://claude.ai')['value']['chat'], 'claude')             # это знакомый чат: у него свои правила
        self.assertEqual(self.ask('choose', 'chat', 'other')['value']['chat'], 'other')
        self.ask('choose', 'claude_sends', True)
        self.assertIs(Library(self.home).choices['claude_sends'], True)
        self.ask('turn', 'own')
        self.assertEqual(Program(Library(self.home)).sheet()['tab'], 'own')            # в следующий раз начнём с того же

    def test_one_job_at_a_time_and_stop(self):
        started, runs = threading.Event(), []

        def long(job):
            runs.append(job)
            started.set()
            while not job.stopped:
                time.sleep(0.005)
            raise Stopped
        self.program.work(long)
        self.program.work(long)
        started.wait(5)
        self.ask('stop')
        self.until(lambda: self.news and self.news[-1]['news'] == 'sheet')
        self.assertEqual(len(runs), 1)
        self.assertEqual(self.news[-1]['value']['trouble'], '')
        self.assertEqual(self.news[-1]['value']['wall']['id'], self.saved.id)          # прежние обои остались открыты

    def test_trouble_is_told(self):
        def bad(job):
            raise Trouble('файл больше 1 МБ')

        def broken(job):
            raise OSError('диск')
        self.program.work(bad)
        self.until(lambda: len(self.news) == 1)
        self.assertEqual(self.news[-1]['value']['trouble'], 'файл больше 1 МБ')
        with self.assertLogs('animated_wall.program', 'ERROR'):
            self.program.work(broken)
            self.until(lambda: len(self.news) == 2)
        self.assertIn('диск', self.news[-1]['value']['trouble'])

    def test_ready_picture_keeps_its_author(self):
        """«Взять готовую»: сама скачала, автора запомнила. Не скачалась: возвращаемся к находкам."""
        about = {'source': 'WordPress', 'title': 'Lake', 'author': 'Ann', 'licence': 'CC BY 4.0', 'terms': 'https://by', 'page': 'https://x.org/lake', 'free': True}

        def take(key, target, going):
            target.parent.mkdir(parents=True, exist_ok=True)
            COVER.save(target, 'JPEG')
            return unittest.mock.Mock(title='Lake', about=lambda: about)
        shop, self.program.saved = self.program.gallery, None
        shop.found['1'] = object()
        with unittest.mock.patch.object(shop, 'take', side_effect=gallery.Silence('нет сети')), self.assertLogs('animated_wall.making', 'WARNING'):
            self.ask('take', '1')
            self.until(lambda: self.news and self.news[-1]['news'] == 'sheet')
        sheet = self.news[-1]['value']
        self.assertEqual((sheet['at'], sheet['done'], 'не скачалась' in sheet['trouble']), ('find', False, True))
        with unittest.mock.patch.object(shop, 'take', take), unittest.mock.patch.object(making.Maker, 'alive', return_value=None):       # модели здесь нет: остаётся чат
            self.ask('take', '1')
            self.until(lambda: self.news[-1]['news'] == 'sheet' and self.news[-1]['value']['done'])
        draft = self.program.drafts['own']
        self.assertEqual((draft.source, draft.name, self.news[-1]['value']['tab'], [p.name for p in draft.folder.iterdir()]), (about, 'Lake', 'web', ['1.jpg']))
        self.ask('take', '2')                                                          # такой карточки нет
        self.assertIsNone(self.program.job)

    def test_too_big_picture_is_said_plainly(self):
        """200 миллионов точек Pillow открывать отказывается: говорим простыми словами, а не её ошибкой."""
        def part(name, data):
            return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))
        huge = self.home / 'huge.png'
        huge.write_bytes(b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', 20000, 10000, 8, 0, 0, 0, 0)) + part(b'IDAT', zlib.compress(b'\0' * 100)) + part(b'IEND', b''))
        with self.assertRaisesRegex(Trouble, 'слишком большая'):
            self.program.maker.attach(huge)
        self.assertFalse(receive.readable_image(huge))

    def test_silent_checker_is_nobodys_fault(self):
        """Невидимый браузер не запустился. Картинку чату не отдаём и чинить обои не просим: спрашиваем, попробовать ли ещё раз."""
        mark = {'type': 'water', 'name': 'Вода', 'area': [[[0, 0], [100, 0], [100, 50], [0, 50]]]}
        picture, silent = self.home / 'lake.jpg', cdp.NoBrowser('браузер для проверки не запустился')
        COVER.save(picture)
        with unittest.mock.patch.object(making.cdp, 'Browser', side_effect=[silent, silent, unittest.mock.MagicMock()]), self.assertLogs('animated_wall.job', 'WARNING'), \
                unittest.mock.patch.object(making.scene, 'fit', lambda browser, effects, *_, **__: (effects, scene.glue([Image.new('RGB', (64, 36))]))), \
                unittest.mock.patch.object(making.look, 'see', return_value={'effects': [mark], 'spares': [], 'seen': {}, 'ms': {}}):
            self.ask('drop', files=[str(picture)])
            for _ in 'ab':
                self.until(lambda: self.news and self.news[-1]['news'] == 'work' and self.news[-1]['value']['question'])
                self.assertIn('не запустился. Попробовать ещё раз?', self.news[-1]['value']['question'])
                self.news.clear()
                self.ask('again')
            self.until(lambda: self.news and self.news[-1]['news'] == 'sheet' and self.news[-1]['value']['done'])
        self.assertEqual((self.news[0]['value']['hint'], self.news[-1]['value']['wall']['title'], self.news[-1]['value']['trouble']), ('look', 'lake', ''))

        class Check:
            left = [silent, None]

            def __init__(self, *_):
                self.cover = COVER

            def run(self):
                if trouble := self.left.pop(0):
                    raise trouble
            stop = run
        told = []

        def tell(news):
            told.append(news['question'] or news['hint'])
            if news['question']:
                going.again()
        going = Job(tell)
        going.plan('check', 'show')
        going.step('check')
        with unittest.mock.patch.object(job, 'LiveCheck', Check), self.assertLogs('animated_wall.job', 'WARNING'):
            report, _, cover = going.check(wall.find_answer(DOTS, '7K2M') or wall.ready_file(DOTS)[0])
        self.assertEqual((report.block, cover, told[0], told[2], len(told)), ([], COVER, 'check', 'check', 3))

    def test_refused_is_off_and_not_unsure(self):
        """«Без воды» выключает воду, как галочка. «Не уверена» стоит только там, где сомневается модель."""
        area = {'area': [[[0, 0], [100, 0], [100, 50], [0, 50]]]}
        marks = [{'type': 'clouds', 'name': 'Небо'} | area, {'type': 'water', 'name': 'Вода'} | area, {'type': 'fog', 'name': 'Туман', 'off': True} | area]
        masks = scene.glue([Image.new('RGB', (64, 36), (255, 255, 255))] * len(marks))
        picture = self.home / 'lake.jpg'
        COVER.save(picture)
        with unittest.mock.patch.object(making.cdp, 'Browser'), unittest.mock.patch.object(making.scene, 'fit', lambda browser, effects, *_, **__: (effects, masks)), \
                unittest.mock.patch.object(making.look, 'see', return_value={'effects': marks, 'spares': [], 'seen': {}, 'ms': {}}):
            self.ask('drop', 'без воды', files=[str(picture)])
            self.until(lambda: self.news and self.news[-1]['news'] == 'sheet' and self.news[-1]['value']['done'])
        places = [(s['text'], s['now'], s['sure']) for s in self.news[-1]['value']['wall']['settings'] if s['place'] >= 0]
        self.assertEqual(places, [('Небо', 0.35, True), ('Вода', 0, True), ('Туман', 0, False)])

    def author_stays(self, saved):
        """Автор, лицензия и ссылка остаются с чужой картинкой, что бы человек ни стёр. Уже сказанное второй раз не пишем."""
        saved.source |= {'licence': 'CC BY-SA 4.0', 'terms': 'https://by-sa'}
        who, licence, moved = whole = gallery.credit(saved.source).split('\n')
        own = 'Снято у озера. Lake, фото: Ann (https://x.org/lake), CC BY-SA 4.0, https://by-sa. Оживлено в Animated Wall. Обои под той же лицензией.'
        for story, left in (('Моё озеро, https://x.org/lake', whole), (f'Моё озеро\n\n{licence}\n{moved}', [who]), (f'Моё озеро\n\n{who}\n{moved}', [licence]), (f'{who}\n{licence}', [moved]),
                            (f'{who}\n{licence}\nДвижение добавлено в Animated Wall.', [moved]), (f'Joanna, Lake. https://x.org/lake\n{licence}\n{moved}', [who]), (own, []), ('\n'.join(whole), [])):
            saved.tell('story', story)
            self.assertEqual(saved.wall().description, '\n\n'.join([story, *(['\n'.join(left)] if left else [])]))
        self.addCleanup(lang.use, 'ru')
        lang.use('en')
        self.assertEqual(saved.wall().description, '\n'.join(whole))                   # язык поменяли: по-английски то же самое не повторяем

    def test_somebody_elses_picture_stays_at_home(self):
        self.assertEqual((self.ask('begin')['value']['wall']['origin'], self.saved.wall().author), ('', ''))
        self.saved.source = {'title': 'Lake', 'author': 'Ann', 'licence': 'CC BY 4.0', 'terms': 'https://by', 'page': 'https://x.org/lake', 'free': True}
        self.saved.save()
        saved = self.library.open(self.saved.id)
        self.assertEqual((saved.source, saved.wall().author, saved.wall().licence), (self.saved.source, 'Ann', 'CC BY 4.0'))
        self.assertIn(gallery.credit(saved.source), saved.wall().description)
        self.assertNotIn('Сделано в Animated Wall.', saved.wall().description)         # это уже сказано рядом с автором
        saved.tell('story', 'Моё озеро')
        self.assertEqual(saved.wall().description, 'Моё озеро\n\n' + gallery.credit(saved.source))
        saved.tell('story', saved.wall().description)
        self.assertEqual(saved.wall().description.count('https://x.org/lake'), 1)      # второй раз автора не дописываем
        self.author_stays(saved)
        with unittest.mock.patch('animated_wall.wengine.find'):
            self.program.saved = saved
            saved.source['free'] = False
            self.assertIsNone(self.ask('post')['value'])
            self.assertTrue(self.ask('to_engine')['value'])

    def test_fallen_preview_opens_again_only_once(self):
        self.ask('pick', 1)
        self.program.fallen()
        self.assertEqual(len(self.news), 1)
        self.program.fallen()                                                          # упали и во второй раз: дальше снимок
        self.ask('pick', 1)
        self.program.fallen()
        self.assertEqual([n['news'] for n in self.news], ['sheet', 'fell', 'sheet'])


@unittest.skipUnless(EDGE, 'нужен Edge')
class ReadyFile(Home):
    def open(self, path):
        return making.Maker(self.library, None).file(Job(), path)

    def test_with_a_picture(self):
        saved = self.open(SAMPLES / 'lake' / 'index.html')
        self.assertEqual((saved.title, saved.number, len(saved.version().settings)), ('Снег над озером', '9TRX', 5))
        self.assertTrue(saved.background and (saved.place(1) / 'cover.jpg').exists())
        self.assertRegex(saved.version().glow, r'^#[0-9A-F]{6}$')

    def test_dangerous_or_wrong(self):
        big = self.home / 'big.html'
        big.write_bytes(b'<html>' + b' ' * (making.MAX_FILE + 1))
        half = self.home / 'half.html'
        half.write_text(DOTS[:1500], encoding='utf-8')
        for path in (SAMPLES / 'leak.html', big, half):
            with self.assertRaises(Trouble, msg=path.name):
                self.open(path)
        self.assertEqual(self.library.recent(), [])


@unittest.skipUnless(EDGE and HAS_WINDOW, 'нужны Edge и pywebview')
class RealWindow(unittest.TestCase):
    """Настоящее окно на невидимом рабочем столе. Каждый сценарий в своём процессе: tests/window_run.py."""

    def setUp(self):
        """У каждого сценария своя копия папки: они добавляют обои и меняют настройки."""
        self.home = Path(tempfile.mkdtemp(prefix='aw-test-'))
        self.addCleanup(clean, self.home)
        shutil.copytree(self.sample, self.home, dirs_exist_ok=True)

    @classmethod
    def setUpClass(cls):
        cls.sample = Path(tempfile.mkdtemp(prefix='aw-test-'))
        cls.addClassCleanup(clean, cls.sample)
        (cls.sample / 'settings.json').write_text(BEEN, encoding='utf-8')
        library = Library(cls.sample)
        random.seed(5)
        picture = Image.composite(Image.new('RGB', (1366, 768), (190, 150, 90)), Image.new('RGB', (1366, 768), (30, 50, 110)),
                                  Image.linear_gradient('L').resize((1366, 768)))
        draw = ImageDraw.Draw(picture)
        for _ in range(900):                           # пятна: на гладкой картинке движения не видно
            x, y, r = random.randrange(1366), random.randrange(768), random.randrange(3, 14)
            draw.ellipse((x - r, y - r, x + r, y + r), fill=tuple(random.randrange(40, 230) for _ in 'rgb'))
        background = cls.sample / 'picture.jpg'
        picture.filter(ImageFilter.GaussianBlur(1)).save(background, quality=95)
        effects = scene.clean({'effects': [
            {'type': 'water', 'name': 'Вода', 'area': [[0, 60], [100, 60], [100, 100], [0, 100]]},
            {'type': 'snow', 'name': 'Снег', 'area': [[0, 0], [100, 0], [100, 60], [0, 60]]}]})[1]
        page = scene.page('Проба', *scene.bake(EDGE, effects, background))
        own = library.new('Проба', 'PRBA', background)
        own.add(page, wall.read_settings(page).items, picture, own=True)
        dots = library.new('Море точек', '7K2M')
        for asked in ('', 'медленнее'):
            dots.add(DOTS, wall.read_settings(DOTS).items, COVER, asked=asked)

    def run_window(self, scenario, seconds=55):
        code, text = hidden.run([PYTHON, '-W', 'ignore', '-m', 'tests.window_run', scenario, self.home], seconds * (3 if hidden.SERVER else 1), ROOT)
        lines = text.strip().splitlines()
        self.assertEqual(code, 0, text[-3000:])
        out = json.loads(lines[-1])
        self.assertNotIn('error', out, out.get('error'))
        return out

    def alive(self, moves, least):
        """Обои из картинки двигаются. На серверах GitHub видеокарты нет, и движок ставит неподвижный кадр: так и задумано."""
        if hidden.SERVER:
            self.assertLess(moves, 0.0005)
        else:
            self.assertGreater(moves, least)

    def test_pause_keeps_the_picture(self):
        """Новый размер стирает холст, а на паузе его некому нарисовать: обои не должны стать чёрными."""
        for title, (seen, moves) in self.run_window('resting').items():
            self.assertLess(max(seen) - min(seen), 0.25 * seen[0], (title, seen))
            self.assertLess(moves, 0.0005, title)

    def test_nothing_hides_under_the_bottom_bar(self):
        out = self.run_window('fits')
        self.assertEqual(len(out), 12)
        self.assertEqual({name: over for name, over in out.items() if max(over) > 0}, {})

    def test_usual_work(self):
        out = self.run_window('usual')
        self.assertEqual(out['start'][1:], ['Создать', 2])                             # на первом листе видны обе прежние работы
        self.assertIn('start', out['start'][0])
        self.assertGreater(out['Море точек']['moves'], 0.002)
        self.alive(out['Проба']['moves'], 0.002)
        for title in ('Море точек', 'Проба'):
            self.assertLess(out[title]['still'], 0.0005, title)
            self.assertGreater(out[title]['on_pause'], 0.002, title)                   # ползунок виден в деле и на паузе
            self.assertGreater(out[title]['wide_on_pause'], 0.9, title)                # и во весь экран обои на месте, а не чёрный лист
        self.assertEqual(out['values'], {'speed': 2.5, 'height': 140, 'dotColor': '#FF00AA', 'music': False})
        self.assertEqual(out['clean'], ['1000', '140'])                                # в поле встаёт то, что правда записано
        self.assertEqual(out['picked'][1:], [1, '1'])                                  # у первой версии свои значения
        times, sizes, size, low, high, after = out['sound']                            # обои слышат музыку: 128 чисел от 0 до 1
        self.assertEqual((sizes, size, after), (1, 128, 0))
        self.assertGreater(times, 15)
        self.assertGreaterEqual(low, 0)
        self.assertTrue(0.4 < high <= 1, high)
        self.assertAlmostEqual(out['mouse'][0], 0, delta=5)                            # мышка на ползунке справа, и обои это знают
        self.assertAlmostEqual(out['mouse'][1], 0, delta=0.003)
        self.assertIn('код обращается в интернет', out['dangerous'][0])
        self.assertEqual(out['dangerous'][1], 'Море точек')
        self.assertEqual(out['strangers'], [])
        frame = out['frame']
        self.assertEqual(frame['edges'], [12, 13, 11])                                 # за верх, угол и правый край окно тянется
        self.assertEqual(frame['big'], [True, [True, True]])
        self.assertEqual(frame['full'], [True, True, True])
        self.assertEqual((frame['back'], frame['back_from_full']), (frame['start'], frame['start']))
        self.assertEqual(frame['small'], [True, 'hidden'])                             # свёрнутое окно ничего не рисует

    def test_a_ready_picture_and_two_wishes(self):
        """«Взять готовую»: значки на карточке, выбор, движения, автор рядом. Потом две просьбы словами. Чата нет нигде."""
        out = self.run_window('ready', 150)
        self.assertEqual((out['cards'], sorted(out['will'])), ([['Lake Bled from the mountain', 'Ann Lee, CC BY-SA 4.0']], ['sky', 'water']))
        self.assertEqual((out['before'], out['chosen'][0]), (True, False))             # «Оживить» нажимается, когда уже есть что
        self.assertIn('Ann Lee, CC BY-SA 4.0', out['chosen'][1])
        self.assertEqual((out['made'], out['title']), ({'Звёзды': 0.4, 'Луна': 0.35, 'Море': 0.3}, ['Lake Bled from the mountain', 'Картинка: Ann Lee, CC BY-SA 4.0']))
        self.assertEqual((out['words'][1], out['after_words']), (0, out['made'] | {'Море': 0, 'Птицы': 0.25}))
        self.assertEqual((out['mood'][1], out['after_mood']), (0, out['after_words'] | {'Сердечки': 0.25}))                       # «романтично» в списке слов нет: поняла модель
        self.alive(out['moves'], 0.0005)

    def test_second_start_opens_the_file_in_the_first_window(self):
        out = self.run_window('twice')
        self.assertEqual((out['second'], out['small'], out['title'], out['versions']), (0, False, 'Море точек', 1))
        self.assertLess(out['took'], 5)

    def test_opens_the_way_it_was_left(self):
        first, second, third = (self.run_window('kept', 25) for _ in range(3))
        self.assertEqual((first['big'], first['saved']), (True, []))                   # в первый раз во весь экран
        left, top, right, bottom = desktop.monitors()[0][1]
        x, y, r, b = first['rect']
        self.assertTrue(left < x and top < y and r < right and b < bottom, first['rect'])                   # обычный вид: посередине, чуть меньше
        self.assertEqual((second['big'], second['rect']), (False, first['moved']))
        self.assertEqual((third['big'], third['rect']), (True, first['moved']))                             # развёрнуто, а место обычного вида прежнее

    def test_waits_for_the_previous_window_to_close(self):
        out = self.run_window('busy')['second']
        self.assertEqual(out.get('title'), 'Animated Wall', out)
        self.assertGreater(out['tries'], 1)

    def test_fallen_processes(self):
        out = self.run_window('fallen')
        self.assertEqual(out['once'], [True, 'Нравится? Забирай на рабочий стол.', False])         # обои открылись заново
        self.assertEqual((out['twice'][0], out['twice'][2]), (False, False))                       # теперь вместо них снимок
        self.assertIn('упали два раза', out['twice'][1])
        self.assertEqual(out['next'], [True, 'Нравится? Забирай на рабочий стол.'])
        self.assertIs(out['restart'], True)

    def test_buttons_of_the_window_do_not_wait(self):
        out = self.run_window('thinking')
        self.assertLess(max(out['minimize'], out['close']), 1.5, out)                  # а просьба идёт четыре секунды

    def test_page_says_when_it_did_not_work(self):
        """Программа не справилась с просьбой: одна строка внизу, и ничего не заперто. Подробности лежат в log.txt."""
        out, said = self.run_window('refused'), 'Не вышло. Попробуй ещё раз'
        for name in ('tweak', 'undo', 'export', 'to_engine', 'fill', 'drop', 'take'):
            self.assertEqual(out[name], [said, True, False], name)
        for name in ('gone', 'back', 'exported', 'looks', 'later', 'away', 'shown'):
            self.assertIs(out[name], True, name)
        self.assertEqual((out['find'][:2], out['empty'], out['free'], out['quiet']), ([said, True], ['none', said + 'Ещё раз', False], [False, True], 'тихо'))
        self.assertEqual(out['meet'], ['trouble', said])

    def test_closed_in_the_middle_of_a_check(self):
        out = self.run_window('closing')
        self.assertTrue(out['checking'])
        self.assertFalse(Path(out['folder']).exists(), 'временная папка невидимого браузера осталась')

    def test_no_webview(self):
        """WebView2 на компьютере нет: говорим об этом, а не молчим."""
        code = ('import os, sys; os.environ["WEBVIEW2_BROWSER_EXECUTABLE_FOLDER"] = sys.argv[2]\nfrom animated_wall import app\n'
                'app.say = lambda text, ask=False: print(text)\nsys.argv[1:] = ["--home", sys.argv[1]]\nsys.exit(app.main())')
        out = subprocess.run([PYTHON, '-X', 'utf8', '-W', 'ignore', '-c', code, str(self.home / 'nothing'), str(self.home)], cwd=ROOT,
                             capture_output=True, text=True, encoding='utf-8', timeout=30)
        self.assertEqual(out.returncode, 1, out.stderr)
        self.assertIn('Microsoft Edge WebView2', out.stdout)                          # на каком языке, решает Windows

    @unittest.skipIf(hidden.SERVER, 'без видеокарты каждая настройка рисуется минутами')
    def test_every_setting_changes_the_picture(self):
        out = self.run_window('settings')
        for title, seen in out.items():
            noise = seen.pop('noise')
            self.assertLess(noise, 0.0005, title)
            for name, changed in seen.items():
                self.assertGreater(changed, max(0.001, noise * 3), f'{title}: {name}')

    def test_workshop(self):
        out = self.run_window('post')
        filled = out['filled']
        self.assertEqual((filled['title'], filled['story'], filled['genre'], filled['age']), ('Море точек', 'Сделано в Animated Wall.', 'Abstract', 'Для всех'))
        self.assertEqual((filled['next'], filled['hint'], filled['back']), (['Открыть Wallpaper Engine', False], 'Всё заполнено. Последние нажатия в Wallpaper Engine.', True))
        self.assertEqual([s.split('\n')[0] for s in filled['steps']],
                         ['Нажми «Open in Editor»', 'Меню «Workshop», пункт «Share Wallpaper on Workshop»', 'Проверь и нажми «Publish»'])
        self.assertEqual((filled['cover'], out['empty']['next'][1], out['empty']['hint']), (960, True, 'Впиши название.'))
        self.assertEqual(out['project'], {'title': 'Тихие точки', 'description': 'Просто точки.', 'tags': ['Relaxing'], 'contentrating': 'Everyone'})
        self.assertIn('«Тихие точки»', out['changed']['steps'][0])
        self.assertEqual((filled['safe'], out['adult']), ('Уже в проекте. Другую можно сделать в редакторе.', 'Обложка должна подходить всем, даже если обои для взрослых. Другую можно сделать в редакторе.'))
        self.assertEqual((out['opened'], out['files']), (['animated-wall-more-tochek-7k2m'] * 2, ['index.html', 'preview.jpg', 'project.json']))
        self.assertEqual((out['opening'], out['shown'], out['failed']), (['Открываю Wallpaper Engine…', True], ['Wallpaper Engine открыта. Осталось три нажатия в ней.', False],
                                                                       ['Не получилось: окно Wallpaper Engine не открылось. Щёлкни два раза по её значку у часов', False]))
        self.assertEqual(out['tips'], [['1 из 2.', 'Нажми «Open in Editor»', True, True, 'снизу'],
                                       ['2 из 2.', 'Меню «Workshop», «Share Wallpaper on Workshop», потом «Publish»', True, True, 'сверху']])
        self.assertEqual(out['calm'], [False, True])                       # от зависания бережём только редактор
        self.assertEqual(out['tips_after'], [False, False])                            # ушли с листа: подсказок нет
        self.assertEqual(out['back'], ['Тихие точки', 'Экспортировать в Wallpaper Engine'])

    def test_language(self):
        out = self.run_window('speaks')
        self.assertEqual([out[k]['next'] for k in ('start', 'start_en', 'start_de', 'start_ja', 'tune', 'tune_en', 'tune_de', 'tune_ja', 'export_de', 'export')],
                         ['Создать', 'Create', 'Erstellen', '作成', 'Экспорт', 'Export', 'Exportieren', '書き出し', 'In Wallpaper Engine exportieren', 'Экспортировать в Wallpaper Engine'])
        self.assertEqual([out[k]['head'] for k in ('start', 'start_en', 'start_de', 'start_ja')], ['Настройки', 'Settings', 'Einstellungen', '設定'])
        self.assertEqual((out['start_en']['lang'], out['start_en']['chat']), ('en', 'Chat: ChatGPT'))
        self.assertEqual((out['start_de']['lang'], out['start_de']['chat']), ('de', 'Chat: ChatGPT'))
        self.assertEqual((out['start_ja']['lang'], out['start_ja']['chat']), ('ja', 'チャット: ChatGPT'))
        self.assertEqual([(out[k]['speed'], out[k]['title']) for k in ('tune', 'tune_en', 'tune_de', 'tune_ja')], [('2,5', 'Море точек'), ('2.5', 'Море точек'), ('2,5', 'Море точек'), ('2.5', 'Море точек')])        # обои открыты те же
        self.assertIn('installiert', out['export_de']['places'])
        self.assertIn('установлена', out['export']['places'])
        self.assertEqual(out['search'], {'focused': True, 'eng': ['English'], 'ger': ['Deutsch'], 'wipeOn': True, 'empty': [0, True], 'reset': ['', 15, True], 'closed': True, 'code': 'RU'})
        self.assertEqual(out['told'], ['ru', 'ru'])

    def test_export(self):
        out = self.run_window('share')
        first, both = out['first'], out['both']
        self.assertEqual((first['hint'], first['next'], first['checked'], first['workshop']), ('Обои добавятся в Wallpaper Engine.', 'Экспортировать в Wallpaper Engine', [True, False], True))
        self.assertEqual((both['hint'], both['next'], both['checked'], both['workshop']), ('Обои добавятся в обе программы.', 'Экспортировать в обе', [True, True], True))
        self.assertEqual(both['rows'], ['Wallpaper Engine сейчас запущена обои включатся здесь', 'Lively установлена'])
        self.assertEqual((out['done']['hint'], out['done']['next']), ('Готово, обои на рабочем столе.', 'Посмотреть'))
        self.assertEqual(len(out['told']), 1)                                          # включили только в одной программе
        self.assertRegex(out['told'][0], r'^engine openWallpaper -file ".*animated-wall-more-tochek-7k2m\\project\.json"$')
        names = {f.split('/', 1)[0] + '/' + f.rsplit('/', 1)[1] for f in out['files']}
        self.assertEqual(names, {'lively/index.html', 'lively/LivelyInfo.json', 'lively/LivelyProperties.json', 'lively/thumbnail.jpg', 'lively/preview.jpg',
                                 'engine/index.html', 'engine/preview.jpg', 'engine/project.json'})
        self.assertEqual(out['speed'], [2.5, 2.5])                                     # с теми значениями, которые выбрал человек
        self.assertTrue(out['looked'])
        self.assertEqual(out['back'], [False, 'Экспорт', 'Нравится? Забирай на рабочий стол.', True])
        self.assertEqual((out['asks']['hint'], out['asks']['choice'], out['asks']['next']), ('Где включить обои на рабочем столе?', ['Wallpaper Engine', 'Lively'], False))
        self.assertEqual((out['asks_back']['choice'], out['asks_back']['next']), (False, 'Экспортировать в обе'))
        self.assertEqual(out['again']['hint'], 'Готово, обои на рабочем столе.')
        self.assertEqual(out['told_again'], ['lively setwp --file C:\\Lively\\wallpapers\\animated-wall-more-tochek-7k2m',
                                             'lively setprop --property lively_default_settings_reload=true'])         # обновили: прежние значения сброшены
        self.assertEqual(out['remembered'], 'lively')
        self.assertEqual(out['moved']['rows'], ['Wallpaper Engine сейчас запущена обои включатся здесь', 'Lively сейчас запущена включить здесь'])
        self.assertEqual((out['one']['hint'], out['one']['next']), ('Обои добавятся в Lively.', 'Экспортировать в Lively'))
        self.assertEqual((out['none']['hint'], out['none']['next'], out['one']['workshop'], out['none']['workshop']), ('Отметь, куда добавить обои.', False, True, True))       # Workshop от галочек не зависит
        self.assertEqual(out['ticks'], [['engine', 'lively'], ['lively'], ['lively']])   # отмеченное помним, и на диске тоже
        self.assertEqual((out['fails']['hint'], out['fails']['next']), ('Обои добавлены. Открой программу и выбери их в библиотеке.', 'Экспортировать'))
        self.assertEqual((out['nothing']['hint'], out['nothing']['next'], out['nothing']['workshop']), ('Установишь, и я увижу её сама.', False, False))
        self.assertIn('Установить', out['nothing']['rows'][1])
        self.assertEqual(out['found']['next'], 'Экспортировать в Lively')

    def test_evil_and_hung_code(self):
        out = self.run_window('attack')
        self.assertEqual(out['seen'], [])                                              # до сервера на этом же компьютере не дошло ничего
        self.assertEqual((out['asked'], out['window']), ([], '/index.html'))
        self.assertEqual((out['reached']['title'], out['reached']['away']), ('SecurityError', 'SecurityError'))
        self.assertLess(out['after_hang'], 8)


if __name__ == '__main__':
    unittest.main()
