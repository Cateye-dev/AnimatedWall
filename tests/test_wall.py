"""Ответ чата: найти свой файл в тексте, разобрать настройки, не пустить лишнее."""
import tempfile
import unittest
from pathlib import Path

from animated_wall import check, prompts, wall

HERE = Path(__file__).parent
DOTS = (HERE / 'samples' / 'dots.html').read_text(encoding='utf-8')


class FindAnswer(unittest.TestCase):
    def test_code_only(self):
        a = wall.find_answer(DOTS, '7K2M')
        self.assertTrue(a.marked)
        self.assertFalse(a.cut)
        self.assertTrue(a.html.startswith('<!-- animated-wall 7K2M -->'))
        self.assertTrue(a.html.endswith('</html>\n'))

    def test_whole_message(self):
        a = wall.find_answer('Вот обои.\n```html\n' + DOTS + '\n```\nПоменяй цвет в </html>, если хочешь.', '7K2M')
        self.assertTrue(a.html.endswith('</html>\n'))
        self.assertNotIn('Поменяй', a.html)

    def test_own_request_is_not_an_answer(self):
        for text in (prompts.from_scratch('Снег', '7K2M'), prompts.fix('экран пустой', '7K2M'), prompts.edit('цвет', '7K2M')):
            self.assertIsNone(wall.find_answer(text, '7K2M'))

    def test_whole_talk_with_request(self):
        a = wall.find_answer(prompts.from_scratch('Снег', '7K2M') + '\n\n' + DOTS, '7K2M')
        self.assertIn('Море точек', a.html)
        self.assertFalse(a.cut)

    def test_foreign_text(self):
        for text in ('', 'пароль123', '<!doctype html><html><body>чужая страница</body></html>'):
            self.assertIsNone(wall.find_answer(text, '7K2M'))

    def test_answer_to_another_request(self):
        self.assertIsNone(wall.find_answer(DOTS, 'AAAA'))

    def test_mark_forgotten(self):
        a = wall.find_answer(DOTS.split('\n', 1)[1], '7K2M')
        self.assertFalse(a.marked)
        self.assertIn('aw-settings', a.html)

    def test_doctype_before_mark(self):
        html = '<!doctype html>\n<!-- animated-wall 7K2M -->\n' + DOTS.split('\n', 2)[2]
        self.assertTrue(wall.find_answer(html, '7K2M').html.startswith('<!doctype html>'))

    def test_cut(self):
        self.assertTrue(wall.find_answer(DOTS[:1500], '7K2M').cut)

    def test_windows_line_ends(self):
        self.assertNotIn('\r', wall.find_answer(DOTS.replace('\n', '\r\n'), '7K2M').html)


class ReadSettings(unittest.TestCase):
    def read(self, props, title='"Имя"'):
        return wall.read_settings('<script type="application/json" id="aw-settings">{"title": %s, "properties": %s}</script>'
                                  % (title, props))

    def test_good(self):
        s = wall.read_settings(DOTS)
        self.assertEqual(s.title, 'Море точек')
        self.assertEqual([x.type for x in s.items], ['slider', 'slider', 'color', 'color', 'checkbox'])
        self.assertEqual((s.problems, s.notes), ([], []))

    def test_no_block(self):
        self.assertTrue(wall.read_settings('<html></html>').problems)

    def test_broken_json(self):
        self.assertIn('JSON', self.read('{"a": }').problems[0])

    def test_unknown_kind(self):
        self.assertTrue(self.read('{"a": {"type": "dropdown", "value": 1}}').problems)

    def test_small_things_are_fixed(self):
        s = self.read('{"a": {"type": "slider", "value": 9, "min": 0, "max": 5, "step": 0},'
                      ' "b": {"type": "color", "value": "#abc"}, "c": {"type": "checkbox", "value": "true"}}')
        self.assertEqual(s.problems, [])
        self.assertEqual((s.items[0].value, s.items[0].step), (5, 0.05))
        self.assertEqual(s.items[1].value, '#AABBCC')
        self.assertIs(s.items[2].value, True)

    def test_bad_numbers(self):
        self.assertTrue(self.read('{"a": {"type": "slider", "value": 1, "min": 5, "max": 5, "step": 1}}').problems)
        for bad in ('NaN', '1e999', '9' * 400, '9' * 5000, '"1e999"'):
            self.assertIn('неверные числа', self.read('{"a": {"type": "slider", "value": %s, "min": 0, "max": 5}}' % bad).problems[0], bad[:20])

    def test_endless_nesting(self):
        self.assertTrue(self.read('[' * 100000).problems)


class CheckText(unittest.TestCase):
    def blocked(self, line):
        html = DOTS.replace('requestAnimationFrame(draw);\n</script>', line + '\nrequestAnimationFrame(draw);\n</script>')
        self.assertNotEqual(html, DOTS)
        return check.check_text(wall.find_answer(html, '7K2M'))[0].block

    def test_samples_pass(self):
        for path, number in ((HERE / 'samples' / 'dots.html', '7K2M'), (HERE / 'samples' / 'lake' / 'index.html', '9TRX')):
            r, _ = check.check_text(wall.find_answer(path.read_text(encoding='utf-8'), number))
            self.assertEqual((r.block, r.warn), ([], []), path)

    def test_forbidden(self):
        for line in ("fetch('/x');", "new WebSocket('ws://a');", "var u = 'https://example.com/a.png';", "import('./x.js');",
                     "navigator.geolocation.getCurrentPosition(f);", "navigator.mediaDevices.getUserMedia({audio: true});",
                     "window.open('x');", "window.location = 'x';", "location.href = 'x';", "location.reload();",
                     "document.createElement('iframe');", "a.download = 'x';", "var p = 'C:/Users/x.png';",
                     "img.src = 'file:///c:/x.png';", "navigator.clipboard.readText();", "link.rel = 'preconnect';",
                     "link.rel = 'dns-prefetch';", "frame.srcdoc = '<p>x</p>';"):
            self.assertTrue(self.blocked(line), line)

    def test_allowed(self):
        for line in ("var location = gl.getUniformLocation(p, 'u');", "var ns = 'http://www.w3.org/2000/svg';",
                     "el.style.background = 'url(background.jpg)';", "img.src = 'background.jpg';",
                     "// см. https://example.com", "var opened = open(1);", "ctx.fillText('a: b', 1, 1);"):
            self.assertEqual(self.blocked(line), [], line)


class Protected(unittest.TestCase):
    def test_goes_first_and_once(self):
        html = wall.protected(DOTS)
        self.assertLess(html.index('Content-Security-Policy'), html.index('aw-settings'))
        self.assertEqual(wall.protected(html), html)

    def test_no_head(self):
        for text in ('<!doctype html><body>x</body></html>', '<html><body>x</body></html>', '<p>x</p>'):
            self.assertIn('Content-Security-Policy', wall.protected(text))

    def test_code_cannot_hide_from_it(self):
        """Запрет стоит раньше любого чужого слова, что бы ни было в странице."""
        for before in ('<!-- animated-wall 7K2M -->\n<!DOCTYPE html>\n', '<!doctype html>', ''):
            for page in ('<script>evil()</script><head></head>', '<!-- <head> --><script>evil()</script>', f'<!-- {wall.HEAD_LINES} --><script>evil()</script>',
                         '<!--><script>evil()</script>--><!doctype html><head></head>', '\u00a0<!doctype html><script>evil()</script>'):
                self.assertEqual(wall.protected(before + page), before + wall.HEAD_LINES + page)


class Background(unittest.TestCase):
    def test_forgotten_picture_is_shown(self):
        lake = (HERE / 'samples' / 'lake' / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(wall.with_background(lake), lake)
        self.assertIn('url("background.jpg")', wall.with_background(DOTS))

    def test_jpg_without_extra_data(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d:
            source, target = Path(d) / 'a.png', Path(d) / 'background.jpg'
            Image.new('RGBA', (5000, 2500), (255, 0, 0, 128)).save(source)
            self.assertEqual(wall.save_background(source, target), (5000, 2500))
            with Image.open(target) as img:
                self.assertEqual((img.format, img.size, img.mode), ('JPEG', (3840, 1920), 'RGB'))
                self.assertFalse(img.getexif())


if __name__ == '__main__':
    unittest.main()
