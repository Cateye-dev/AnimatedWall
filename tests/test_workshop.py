"""Лист 7, подготовка к Steam Workshop: жанр, описание, обложка и подписи кнопок Wallpaper Engine."""
import json
import unittest

from PIL import Image

from animated_wall import lang, wengine, workshop
from tests.test_window import Home

GENRES = {
    'Снег над озером ночью': 'Landscape', 'Дождь за окном': 'Nature', 'Комната с камином, вечер': 'Relaxing', 'Кот спит на крыше, идёт снег': 'Animal',
    'Который час? Код матрицы': 'Technology', 'Море из светящихся точек.': 'Abstract', 'Море точек': 'Abstract', 'Ночное море и маяк': 'Landscape', 'Космос, планеты и туманность': 'Sci-Fi',
    'Замок на скале, рыцари': 'Medieval', 'Дракон над замком': 'Fantasy', 'Неоновый город под дождём, киберпанк': 'Cyberpunk', 'Эквалайзер по кругу': 'Music',
    'Снегопад ночью, под музыку сильнее.': 'Nature', 'Мягкие светящиеся волны, под музыку выше и ярче.': 'Abstract', 'Ночной город, горят окна': 'Unspecified',
    'Пиксельный лес': 'Pixel art', 'Аниме, девушка у окна': 'Anime', 'Лестница в никуда': 'Unspecified', 'Машинное масло': 'Unspecified', '': 'Unspecified',
    'Snow over a lake at night': 'Landscape', 'A sea of glowing dots': 'Abstract', 'Neon city in the rain': 'Cyberpunk', 'A cozy room with a fireplace': 'Relaxing',
    'Cartoon carpet': 'Unspecified', 'Starry sky with a falling star': 'Nature', 'Two wolves on a hill': 'Animal',
    'Schnee über einem See bei Nacht': 'Landscape', 'Gemütliches Zimmer mit Kamin': 'Relaxing', 'Katze auf dem Dach': 'Animal'}


class Texts(unittest.TestCase):
    def tearDown(self):
        lang.use('ru')

    def test_genre(self):
        for text, genre in GENRES.items():
            self.assertEqual(workshop.guess(text), genre, text)
        self.assertLessEqual(set(workshop.ABOUT), set(wengine.GENRES))                 # других Steam не примет

    def test_story_says_where_it_was_made(self):
        for text, whole in (('Ночное озеро', 'Ночное озеро. Сделано в Animated Wall.'), (' Идёт снег! ', 'Идёт снег! Сделано в Animated Wall.'),
                            ('', 'Сделано в Animated Wall.')):
            self.assertEqual(workshop.story(text), whole)
        lang.use('en')
        self.assertEqual(workshop.story('A lake'), 'A lake. Made with Animated Wall.')
        lang.use('de')
        self.assertEqual(workshop.story('Ein See'), 'Ein See. Erstellt mit Animated Wall.')


class Ready(Home):
    def setUp(self):
        super().setUp()
        self.addCleanup(lang.use, 'ru')
        self.engine = wengine.Engine(self.home / 'engine', self.home / 'engine' / 'wallpaper64.exe')
        (self.engine.folder / 'locale').mkdir(parents=True)

    def words(self, name, **words):
        (self.engine.folder / 'locale' / f'ui_{name}.json').write_text(json.dumps(words), encoding='utf-8-sig')

    def speaks(self, language):
        (self.engine.folder / 'config.json').write_text(json.dumps({'?installdirectory': 'C:/', 'Home': {'general': {'user': {'language': language}}}}), encoding='utf-8')

    def test_buttons_are_named_as_in_wallpaper_engine(self):
        usual = {'editor': 'Open in Editor', 'menu': 'Workshop', 'item': 'Share Wallpaper on Workshop', 'publish': 'Publish'}
        self.assertEqual(workshop.labels(self.engine), usual)                          # ни настроек, ни словаря
        self.words('de-de', ui_editor_publish_modal_button_publish='Veröffentlichen')
        self.speaks('de-de')
        self.assertEqual(workshop.labels(self.engine), usual | {'publish': 'Veröffentlichen'})
        self.speaks('..\\..\\evil')
        self.assertEqual(workshop.labels(self.engine), usual)

    def test_genres_are_in_our_language(self):
        self.words('ru-ru', ui_workshop_tags_pixel_art='Пиксель-арт', ui_workshop_tags_sci_fi='Научная фантастика', ui_workshop_tags_unspecified='Неопределенный жанр')
        found = workshop.genres(self.engine)
        self.assertEqual((len(found), found[-1]), (len(wengine.GENRES), ('Unspecified', 'Неопределенный жанр')))
        self.assertIn(('Pixel art', 'Пиксель-арт'), found)
        self.assertIn(('Sci-Fi', 'Научная фантастика'), found)
        lang.use('en')
        self.assertIn(('Sci-Fi', 'Sci-Fi'), workshop.genres(self.engine))
        self.words('de-de', ui_workshop_tags_landscape='Landschaft', ui_workshop_tags_unspecified='Nicht spezifiziert')
        lang.use('de')
        found_de = workshop.genres(self.engine)
        self.assertIn(('Landscape', 'Landschaft'), found_de)
        self.assertEqual(found_de[-1], ('Unspecified', 'Nicht spezifiziert'))

    def test_what_the_person_wrote_goes_to_the_project(self):
        saved, picture = self.library.new('Озеро', '7K2M', description='Сделай мне ночное озеро, чтоб красиво'), Image.new('RGB', (960, 540), '#335577')
        saved.add('<html></html>', [], picture)
        p = wengine.project(saved.wall())
        self.assertEqual((p['title'], p['description'], p['tags'], p['contentrating']), ('Озеро', 'Сделано в Animated Wall.', ['Landscape'], 'Everyone'))       # просьба в чат не для всех
        saved.add('<html></html>', [], picture, about='Ночь, озеро и луна')            # что вышло, чат сказал сам
        self.assertEqual(wengine.project(saved.wall())['description'], 'Ночь, озеро и луна. Сделано в Animated Wall.')
        saved.add('<html></html>', [], picture)                                        # в этой версии промолчал: обои те же
        self.assertEqual(wengine.project(saved.wall())['description'], 'Ночь, озеро и луна. Сделано в Animated Wall.')
        for name, value in (('title', ' Тихое озеро '), ('story', 'Снято <b>мной</b>'), ('genre', 'Relaxing'), ('rating', 'Mature')):
            self.assertTrue(saved.tell(name, value))
        for name, value in (('title', '  '), ('title', 'x' * 129), ('story', 'x' * 8001), ('genre', 'Снег'), ('rating', 'Все'), ('number', 'AAAA'), ('folder', 'C:/')):
            self.assertFalse(saved.tell(name, value), name)
        again = self.library.open(saved.id)
        p = wengine.project(again.wall(), {'workshopid': '123', 'preview': 'preview.jpg'})
        self.assertEqual((p['title'], p['description'], p['tags'], p['contentrating'], p['workshopid'], p['preview']),
                         ('Тихое озеро', 'Снято <b>мной</b>', ['Relaxing'], 'Mature', '123', 'preview.jpg'))                # чужие поля не тронули
        self.assertEqual(again.description, 'Сделай мне ночное озеро, чтоб красиво')                            # просьбам в чат описание для всех не мешает

    def test_cover_is_square_and_light(self):
        saved = self.dots()
        path = workshop.cover(saved)
        with Image.open(path) as image:
            self.assertEqual((image.size, image.format, image.info['comment']), ((540, 540), 'JPEG', wengine.OURS))
        self.assertLess(path.stat().st_size, 1_000_000)
        self.assertEqual(path.parent, saved.folder)


if __name__ == '__main__':
    unittest.main()
