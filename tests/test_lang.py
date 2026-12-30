"""Два языка: у каждого слова есть пара, и в парах совпадают места для подстановки."""
import ast
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from string import Formatter

from animated_wall import lang, prompts, prompts_en, prompts_ru, scene, wall
from tests import test_wall

PACKAGE = Path(lang.__file__).parent
RUSSIAN = re.compile('[а-яё]', re.I)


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
        for where, text in [*spoken(), *(('константа', t) for t in named)]:
            self.assertIn(text, lang.EN, where)
        for russian, english in lang.EN.items():
            self.assertEqual(places(russian), places(english), russian)
            self.assertFalse(RUSSIAN.search(english), english)
            self.assertNotIn('\u2014', russian + english)

    def test_requests(self):
        names = [n for n in vars(prompts_ru) if n.isupper()]
        self.assertEqual(names, [n for n in vars(prompts_en) if n.isupper()])
        for n in names:
            russian, english = getattr(prompts_ru, n), getattr(prompts_en, n)
            self.assertEqual(places(russian), places(english), n)
            self.assertFalse(RUSSIAN.search(english), n)
            self.assertEqual(russian.count('\n'), english.count('\n'), n)                 # строка в строку: так видно, что ничего не потеряли
        for kind in scene.KINDS:
            self.assertRegex(prompts_en.MARKUP, rf'(?m)^{kind}: ')
            self.assertRegex(prompts_ru.MARKUP, rf'(?m)^{kind}: ')

    @unittest.skipUnless(shutil.which('node'), 'нужен Node.js')
    def test_window(self):
        """Слова окна: те же имена, ни одного пустого и ни одного забытого."""
        text = (PACKAGE / 'window' / 'words.js').read_text(encoding='utf-8')
        node = subprocess.run(['node', '-e', text + ';process.stdout.write(JSON.stringify(WORDS))'], capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(node.returncode, 0, node.stderr)
        import json
        words = json.loads(node.stdout)

        def flat(x, name=''):
            if isinstance(x, (dict, list)):
                for k, v in x.items() if isinstance(x, dict) else enumerate(x):
                    yield from flat(v, f'{name}.{k}')
            else:
                yield name, x
        russian, english = dict(flat(words['ru'])), dict(flat(words['en']))
        self.assertEqual(list(russian), list(english))
        for name, word in english.items():
            self.assertTrue(word and russian[name], name)
            self.assertFalse(RUSSIAN.search(word), name)
            self.assertEqual(re.findall(r'\{\w*\}', russian[name]), re.findall(r'\{\w*\}', word), name)
            self.assertNotIn('\u2014', word + russian[name])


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


if __name__ == '__main__':
    unittest.main()
