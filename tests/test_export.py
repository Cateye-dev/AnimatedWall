"""Папки для Lively и Wallpaper Engine."""
import json
import tempfile
import unittest
from pathlib import Path

from animated_wall import cage, files, lively, wall, wengine
from animated_wall.walls import Wall

HERE = Path(__file__).parent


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

    def test_wrong_genre(self):
        with self.assertRaises(ValueError):
            wengine.project(lake(genre='Снег'))

    def test_page(self):
        for own in (True, False):
            html = wengine.page(lake(own=own))
            self.assertLess(html.index('Content-Security-Policy'), html.index('wallpaperPropertyListener'))
            self.assertLess(html.index('wallpaperPropertyListener'), html.index('function livelyPropertyListener'))
            self.assertIn('"snowcolor": ["snowColor", "color"]', html)
            self.assertEqual('<iframe id="wall" sandbox="allow-scripts"' in html, not own)

    def test_foreign_page_cannot_close_its_cage(self):
        html = cage.caged('<!doctype html><html><head></head><body>"></iframe><script>evil()</script></body></html>')
        self.assertEqual(html.count('</iframe>'), 1)
        self.assertNotIn('<script>evil()', html)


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
