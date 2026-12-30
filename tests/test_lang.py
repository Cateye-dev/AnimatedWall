"""Языки программы: у каждого слова есть перевод, и во всех парах совпадают места для подстановки."""
import ast
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from string import Formatter
from unittest import mock

from animated_wall import lang, prompts, prompts_de, prompts_en, prompts_ru, scene, wall
from tests import test_wall

PACKAGE = Path(lang.__file__).parent
RUSSIAN = re.compile('[а-яё]', re.I)
PROMPT_MODULES = {'en': prompts_en, 'de': prompts_de}      # на остальных языках просьбы в чат английские
WIDEST = 52                                            # знаков в подсказке над чатом: длиннее она закроет кнопки


def spoken():
    """Всё, что код пропускает через tr(): строки прямо в вызове и константы, которые туда передают по имени."""
    for file in PACKAGE.glob('*.py'):
        tree = ast.parse(file.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'tr':
                for part in ast.walk(node.args[0]):
                    if isinstance(part, ast.Constant) and isinstance(part.value, str) and RUSSIAN.search(part.value):
                        yield file.name, part.value


def places(text):
    return sorted(name or '{}' for _, name, *_ in Formatter().parse(text) if name is not None)


class Pairs(unittest.TestCase):
    def test_every_phrase_of_the_program_has_a_pair(self):
        from animated_wall import app, check, live, making, paste, talk
        named = [*paste.WHY.values(), talk.CLOSED, making.GIVE_UP, live.STILL, app.NO_WEBVIEW, app.BROKEN, app.PORTABLE_READONLY, *(name for name, _ in scene.KINDS.values()),
                 *(what for _, what in check.BLOCKED)]
        self.assertEqual(set(lang.LANGUAGES) - {'ru'}, set(lang.TRANSLATIONS))
        for code, table in lang.TRANSLATIONS.items():
            for where, text in [*spoken(), *(('константа', t) for t in named)]:
                self.assertIn(text, table, (code, where))
            self.assertEqual(set(table), set(lang.EN), code)
            for russian, translated in table.items():
                self.assertEqual(places(russian), places(translated), (code, russian))
                self.assertFalse(RUSSIAN.search(translated), (code, translated))
                self.assertNotIn('\u2014', russian + translated, (code, russian))
                self.assertEqual(russian.count('\n'), translated.count('\n'), (code, russian))
                if code == 'de':
                    self.assertEqual(russian.rstrip('\n').endswith('.'), translated.rstrip('\n').endswith('.'), (code, russian))

    def test_tips_over_the_chat_are_short(self):
        from animated_wall import talk
        for text in talk.TIPS.values():
            for translated in lang.both(text):
                width = sum(2 if ord(c) > 0x2E80 else 1 for c in translated)      # иероглиф вдвое шире буквы
                self.assertLessEqual(width, WIDEST, translated)

    def test_tips_have_all_the_letters(self):
        """Подсказку рисуем сами: буква, которой нет в шрифте, вышла бы пустым квадратом."""
        from animated_wall import talk, tip
        self.addCleanup(lang.use, 'ru')
        for code in lang.LANGUAGES:
            lang.use(code)
            for names in (tip.BOLD, tip.USUAL):
                font = tip.font(names, 32)
                if code in tip.ASIA and font.path not in tip.ASIA[code][names] and not font.path.endswith(tip.ASIA[code][names]):
                    continue                           # на серверах GitHub этих шрифтов нет, в обычной Windows есть
                none = bytes(font.getmask('\uffff'))
                for letter in set(''.join(lang.tr(text) for text in talk.TIPS.values())) - {' ', '\u00a0'}:
                    self.assertNotEqual(bytes(font.getmask(letter)), none, (code, font.path, letter))
        lang.use('en')                                 # программа английская, а кнопки Wallpaper Engine японские
        self.assertEqual([tip.font(tip.BOLD, 32, words).path for words in ('エディタで開く', 'Open')], [tip.font((*tip.ASIA['ja'][tip.BOLD], *tip.BOLD), 32).path, tip.font(tip.BOLD, 32).path])

    def test_requests(self):
        names = [n for n in vars(prompts_ru) if n.isupper()]
        self.assertEqual(set(PROMPT_MODULES) | set(lang.ENGLISH), set(lang.TRANSLATIONS))
        for code, mod in PROMPT_MODULES.items():
            self.assertEqual(names, [n for n in vars(mod) if n.isupper()], code)
            for n in names:
                russian, translated = getattr(prompts_ru, n), getattr(mod, n)
                self.assertEqual(places(russian), places(translated), (code, n))
                self.assertFalse(RUSSIAN.search(translated), (code, n))
                self.assertNotIn('\u2014', translated, (code, n))
                self.assertEqual(russian.count('\n'), translated.count('\n'), (code, n))      # строка в строку: так видно, что ничего не потеряли
            for kind in scene.KINDS:
                self.assertRegex(mod.MARKUP, rf'(?m)^{kind}: ', (code, kind))
        for kind in scene.KINDS:
            self.assertRegex(prompts_ru.MARKUP, rf'(?m)^{kind}: ')

    @unittest.skipUnless(shutil.which('node'), 'нужен Node.js')
    def test_window(self):
        """Слова окна: те же имена, ни одного пустого и ни одного забытого."""
        text = (PACKAGE / 'window' / 'words.js').read_text(encoding='utf-8')
        node = subprocess.run(['node'], input=text + ';process.stdout.write(JSON.stringify(WORDS))', capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(node.returncode, 0, node.stderr)
        words = json.loads(node.stdout)
        self.assertEqual(set(words) | set(lang.FILES), set(lang.LANGUAGES))
        words |= {code: file['window'] for code, file in lang.FILES.items()}

        def flat(x, name=''):
            if isinstance(x, (dict, list)):
                for k, v in x.items() if isinstance(x, dict) else enumerate(x):
                    yield from flat(v, f'{name}.{k}')
            else:
                yield name, x
        russian = dict(flat(words['ru']))
        for code in lang.TRANSLATIONS:
            translated = dict(flat(words[code]))
            self.assertEqual(list(russian), list(translated), code)
            for name, word in translated.items():
                self.assertTrue(word and russian[name], (code, name))
                self.assertFalse(RUSSIAN.search(word), (code, name))
                self.assertEqual(re.findall(r'\{\w*\}', russian[name]), re.findall(r'\{\w*\}', word), (code, name))
                self.assertNotIn('\u2014', word + russian[name], (code, name))
                if code == 'de' and name != '.comma':
                    self.assertEqual(russian[name].endswith('.'), word.endswith('.'), (code, name, russian[name], word))
        # в немецких подсказках названия кнопок совпадают с самими кнопками буква в букву
        de = words['de']
        for hint, button in ((de['starts']['web'][1], de['animate']), (de['starts']['own'][1], de['animate']),
                             (de['aliveLeft'], de['send']), (de['nothing'], de['add']),
                             (de['bSkip'], de['offline']), (de['dTip'], de['create'])):
            self.assertIn(f'„{button}“', hint)


class English(unittest.TestCase):
    def setUp(self):
        lang.use('en')
        self.addCleanup(lang.use, 'ru')

    def test_our_own_request_is_not_an_answer(self):
        for text in (prompts.from_scratch('Snow', '7K2M'), prompts.from_scratch('Snow', '7K2M', False), prompts.fix('empty screen', '7K2M'), prompts.edit('colour', '7K2M'),
                     prompts.cut('7K2M')):
            self.assertIsNone(wall.find_answer(text, '7K2M'), text[:60])
        for text in (prompts.markup('Rain', '7K2M'), prompts.markup_again('cut off', '7K2M'), prompts.markup_edit('stronger', '7K2M')):
            self.assertIsNone(scene.find(text, '7K2M'), text[:60])
        answer = wall.find_answer(prompts.from_scratch('Snow', '7K2M') + '\n\n' + test_wall.DOTS, '7K2M')
        self.assertTrue(answer and answer.marked)

    def test_phrases(self):
        self.assertEqual(lang.tr('{}: строка {}, {}', lang.tr('код обращается в интернет'), 7, 'fetch('), 'the code uses the internet: line 7, fetch(')
        self.assertEqual(lang.tr('нет такой фразы {}', 1), 'нет такой фразы 1')              # забыли перевести: лучше по-русски, чем упасть
        self.assertIn('What should move: everything that would move', prompts.markup('', 'AB12'))


class German(unittest.TestCase):
    def setUp(self):
        lang.use('de')
        self.addCleanup(lang.use, 'ru')

    def test_our_own_request_is_not_an_answer(self):
        for text in (prompts.from_scratch('Schnee', '7K2M'), prompts.from_scratch('Schnee', '7K2M', False), prompts.fix('leerer Bildschirm', '7K2M'), prompts.edit('Farbe', '7K2M'),
                     prompts.cut('7K2M')):
            self.assertIsNone(wall.find_answer(text, '7K2M'), text[:60])
        for text in (prompts.markup('Regen', '7K2M'), prompts.markup_again('abgeschnitten', '7K2M'), prompts.markup_edit('stärker', '7K2M')):
            self.assertIsNone(scene.find(text, '7K2M'), text[:60])
        answer = wall.find_answer(prompts.from_scratch('Schnee', '7K2M') + '\n\n' + test_wall.DOTS, '7K2M')
        self.assertTrue(answer and answer.marked)

    def test_phrases_and_windows_detection(self):
        self.assertEqual(lang.tr('{}: строка {}, {}', lang.tr('код обращается в интернет'), 7, 'fetch('), 'der Code greift auf das Internet zu: Zeile 7, fetch(')
        self.assertIn('Was sich bewegen soll: alles, was sich auf so einem Bild von selbst bewegen würde', prompts.markup('', 'AB12'))
        self.assertIn('Der Hintergrund steht unter derselben Lizenz.', lang.both('Обои под той же лицензией.'))
        for lcid, expected in ((0x0419, 'ru'), (0x0407, 'de'), (0x0807, 'de'), (0x0C07, 'de'), (0x0409, 'en'), (0x0422, 'en'), (0x0C0A, 'es'), (0x080A, 'es'), (0x0C0C, 'fr'), (0x0416, 'pt-BR'),
                               (0x0816, 'pt-BR'), (0x0804, 'zh-CN'), (0x1004, 'zh-CN'), (0x0404, 'zh-TW'), (0x0C04, 'zh-TW'), (0x0411, 'ja'), (0x0412, 'ko'), (0x0415, 'pl'), (0x0405, 'cs'),
                               (0x041F, 'tr'), (0x0421, 'id'), (0x042A, 'vi')):
            with mock.patch.object(lang.ctypes.windll.kernel32, 'GetUserDefaultUILanguage', return_value=lcid):
                self.assertEqual(lang.of_windows(), expected, hex(lcid))


class FromFiles(unittest.TestCase):
    """Двенадцать языков из папки translations."""

    def setUp(self):
        self.addCleanup(lang.use, 'ru')

    def test_a_new_language_is_complete(self):
        from animated_wall import glossary, workshop
        self.assertEqual({file.stem for file in (PACKAGE / 'translations').iterdir()}, set(lang.ENGLISH))
        self.assertEqual(set(lang.WINDOWS.values()) | {'zh-TW', 'en'}, set(lang.LANGUAGES))
        self.assertEqual(set(workshop.SPEAKS) | {'en'}, set(lang.LANGUAGES))
        for code in lang.LANGUAGES:
            self.assertEqual(lang.use(code), code)
            self.assertEqual(bool(glossary.code()), code not in ('ru', 'en'), code)
            self.assertEqual(lang.window() is not None, code in lang.ENGLISH, code)

    def test_the_chat_is_told_the_language(self):
        for code, name in lang.ENGLISH.items():
            lang.use(code)
            self.assertEqual(lang.tr('Снег'), lang.FILES[code]['messages']['Снег'])
            text = prompts.from_scratch('x', '7K2M')
            self.assertIn(f'labels (text) in {name}.', text)
            self.assertIn(f'All in {name}.', prompts.markup('x', '7K2M'))
            self.assertIsNone(wall.find_answer(text, '7K2M'), code)
            self.assertTrue(wall.find_answer(text + '\n\n' + test_wall.DOTS, '7K2M').marked, code)


if __name__ == '__main__':
    unittest.main()
