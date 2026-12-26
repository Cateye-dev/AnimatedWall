"""Человек на рисунке: программа сама находит глаза, плечи, волосы и одежду, и движется только то, что должно."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageChops, ImageDraw, ImageStat

from animated_wall import browser, cdp, live, look, scene, wishes

EDGE = browser.find(browser.BROWSERS['edge'])
GIRL = Path(__file__).parent / 'samples' / 'girl' / 'background.jpg'                   # нарисована кодом для этого проекта
LAKE = Path(__file__).parent / 'samples' / 'lake' / 'background.jpg'
W, H = 960, 540
EYES, IRIS = (520, 200, 660, 245), lambda p: p[2] - p[0] > 40 and p[1] - p[0] > 40     # голубого на лице больше нет нигде
FACE, MOON, TIPS, CHEST, SEA = (540, 180, 645, 320), (160, 70, 240, 180), (240, 130, 420, 330), (430, 400, 780, 530), (0, 430, 150, 530)
WINK = 'wink: 41.5 + 2.6 * dice()'                                                     # часы обоев идут с сорока секунд


def change(a, b, box):
    """Насколько в этом месте различаются два кадра, от 0 до 255."""
    return ImageStat.Stat(ImageChops.difference(a.crop(box), b.crop(box)).convert('L')).mean[0]


def iris(frame):
    """Сколько видно радужки и где её середина по горизонтали."""
    eyes = frame.crop(EYES)
    at = [i % eyes.width for i, p in enumerate(eyes.getdata()) if IRIS(p)]
    return len(at), sum(at) / max(1, len(at))


@unittest.skipUnless(EDGE, 'нужен Edge')
class Person(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with cdp.Browser(EDGE) as b:
            cls.found = look.see(b, GIRL)
            effects = scene.clean({'effects': cls.found['effects']})[1]
            cls.effects, masks = scene.fit(b, effects, GIRL, cls.found['who'])
            html = scene.page('Девушка', cls.effects, masks)
            cls.wink, cls.html = html.count(WINK), html
            files = {'/index.html': ('text/html; charset=utf-8', html.replace(WINK, 'wink: 41').encode('utf-8')), '/background.jpg': ('image/jpeg', GIRL.read_bytes())}
            cls.page = cdp.Page(b, files, W, H)
            cls.page.before_load(live.CLOCK)
            cls.page.open()
            cls.page.pump(1)
            cls.now, cls.frames = 0, {}
            for name, on, at, mouse in (('still', None, 100, None), ('breath', 'breath', 1900, None), ('hair', 'hair', 2200, None), 
                                        ('left', 'gaze', 4500, (0.02, 0.5)), ('right', 'gaze', 7000, (0.98, 0.5))):
                cls.frames[name] = cls.shoot(on, at, mouse)
            cls.errors = list(cls.page.errors)
            wink = cdp.Page(b, files, W, H)
            wink.before_load(live.CLOCK)
            wink.open()
            wink.pump(1)
            cls.page, cls.now = wink, 0
            cls.open = cls.shoot('blink', 900)
            cls.shut = min((cls.shoot('blink', at) for at in range(1040, 1240, 33)), key=lambda f: iris(f)[0])
            cls.again = cls.shoot('blink', 1800)
            cls.asked = min((cls.shoot('blink', at, value=1.5) for at in range(1880, 2110, 33)), key=lambda f: iris(f)[0])

    @classmethod
    def shoot(cls, on, at, mouse=None, value=1):
        """Кадр в это мгновение, когда включено только одно движение."""
        for i, e in enumerate(cls.effects, 1):
            cls.page.js(f"livelyPropertyListener('fx{i}', {value if on and on in (e['type'], e.get('kind')) else 0})")
        while cls.now < at:
            if mouse:
                cls.page.js(f"dispatchEvent(new MouseEvent('mousemove', {{ clientX: {mouse[0] * W}, clientY: {mouse[1] * H} }}))")
            step = min(33, at - cls.now)
            cls.page.js(f'__awStep({step}, false)')
            cls.now += step
        return cls.page.picture().convert('RGB')

    def moved(self, name, *boxes):
        return [round(change(self.frames['still'], self.frames[name], box), 2) for box in boxes]

    def test_finds_a_person(self):
        names = [e['name'] for e in self.found['effects']]
        self.assertEqual(names[:5], ['Дыхание', 'Взгляд за мышкой', 'Моргание', 'Волосы', 'Одежда'])
        self.assertEqual([e['name'] for e in self.effects if e.get('lost')], ['Одежда'])      # накидка у края картинки: качать нечего, ползунка не будет
        self.assertIn('Луна', names)                                                   # всё остальное на картинке тоже живое
        girl, = self.found['who']['people']
        self.assertEqual(len(girl['eyes']), 2)
        for value, right in zip([*girl['at'], girl['size']], (1.096, 0.398, 0.206)):   # доли высоты: середина лица и сколько в нём
            self.assertAlmostEqual(value, right, delta=0.02)
        self.assertEqual((self.errors, self.wink), ([], 1))

    def test_only_the_body_breathes(self):
        chest, moon, sea = self.moved('breath', CHEST, MOON, SEA)
        self.assertGreater(chest, 1)
        self.assertLess(max(moon, sea), 0.4)

    def test_hair_moves_and_the_face_does_not(self):
        tips, face, moon, chest = self.moved('hair', TIPS, FACE, (160, 60, 215, 110), CHEST)
        self.assertGreater(tips, 1.2)
        self.assertLess(max(face, moon, chest), 0.4)

    def test_eyes_follow_the_mouse(self):
        (_, still), (_, left), (_, right) = (iris(self.frames[name]) for name in ('still', 'left', 'right'))
        self.assertLess(left + 2, still)
        self.assertLess(still + 2, right)
        self.assertLess(self.moved('left', MOON)[0], 0.4)

    def test_blinks_and_opens_the_eyes_again(self):
        was, now, after = (iris(f)[0] for f in (self.open, self.shut, self.again))
        self.assertGreater(was, 300)
        self.assertLess(now, 0.08 * was)
        self.assertGreater(after, 0.95 * was)
        self.assertLess(change(self.open, self.shut, (540, 250, 645, 330)), 0.4)       # рот и подбородок стоят
        self.assertLess(iris(self.asked)[0], 0.08 * was)                               # сдвинули ползунок «Моргание», и сразу видно, что он делает

    def test_runs_for_days(self):
        """Видеокарта не помнит большое время точно, поэтому после паузы часы начинаются сначала. И девушка моргает дальше."""
        spy = '''(() => { const p = WebGL2RenderingContext.prototype, one = p.uniform1f, three = p.uniform1fv; window.seen = { time: 0, shut: 0 };
          p.uniform1f = function (at, v) { seen.time = Math.max(seen.time, v); one.call(this, at, v); };
          p.uniform1fv = function (at, v) { if (v.length === 3) { seen.shut = Math.max(seen.shut, ...v); } three.call(this, at, v); }; })()'''
        files = {'/index.html': ('text/html; charset=utf-8', self.html.replace('time = 40,', 'time = 20000,').encode()), '/background.jpg': ('image/jpeg', GIRL.read_bytes())}
        with cdp.Browser(EDGE) as b:
            page = cdp.Page(b, files, W, H)
            page.before_load(live.CLOCK)
            page.open()
            page.pump(1)
            page.js(spy)
            for i, e in enumerate(self.effects, 1):
                page.js(f"livelyPropertyListener('fx{i}', {int(e['type'] == 'blink')})")
            page.js('__awStep(100, false)')
            self.assertGreater(page.js('seen.time'), 20000)                            # у человека на глазах картинка не прыгает
            for paused in ('true', 'false'):
                page.js(f"livelyWallpaperPlaybackChanged('{{\"IsPaused\": {paused}}}')")
            page.js('seen.time = seen.shut = 0; __awStep(6500, false)')
            self.assertLess(page.js('seen.time'), 60)
            self.assertGreater(page.js('seen.shut'), 0.9)
            self.assertEqual(page.errors, [])


@unittest.skipUnless(EDGE, 'нужен Edge')
class FromTheChat(unittest.TestCase):
    """Чат сказал, что на картинке человек. Точное место всё равно ищет программа."""
    FACE = [[53, 32], [69, 32], [69, 62], [53, 62]]

    def test_rough_places_are_enough(self):
        given = [{'type': 'blink', 'name': 'Глаза', 'area': self.FACE}, {'type': 'sway', 'kind': 'hair', 'name': 'Локоны', 'area': [[20, 20], [55, 20], [55, 65], [20, 65]]},
                 {'type': 'light', 'kind': 'moon', 'name': 'Луна', 'at': [22.4, 23], 'size': 9}]
        effects, masks = scene.bake(EDGE, scene.clean({'effects': given})[1], GIRL)
        self.assertEqual([e['name'] for e in effects], ['Глаза', 'Локоны', 'Луна'])
        self.assertEqual(len(effects[0]['people'][0]['eyes']), 2)
        self.assertTrue(masks.startswith('data:image/png'))

    def test_nobody_there(self):
        """Чат ошибся: на озере никого нет. Моргать некому, а ветку, которую он принял за волосы, качнём там, где он её показал."""
        given = [{'type': 'blink', 'area': self.FACE}, {'type': 'breath'}, {'type': 'sway', 'kind': 'hair', 'area': [[2, 30], [20, 30], [20, 55], [2, 55]]}, {'type': 'water', 'area': [[0, 62], [100, 62], [100, 100], [0, 100]]}]
        effects, _ = scene.bake(EDGE, scene.clean({'effects': given})[1], LAKE)
        self.assertEqual([e['type'] for e in effects], ['sway', 'water'])
        self.assertNotIn('people', effects[0])


@unittest.skipUnless(EDGE, 'нужен Edge')
class FromBehind(unittest.TestCase):
    def test_no_face_no_blinking(self):
        """Лицо закрыто волосами: моргать и смотреть нечем, а дышать можно."""
        with tempfile.TemporaryDirectory() as folder, Image.open(GIRL) as picture, cdp.Browser(EDGE) as b:
            picture, path = picture.convert('RGB'), Path(folder) / 'back.jpg'
            ImageDraw.Draw(picture).ellipse((505, 120, 685, 345), fill=picture.getpixel((500, 330)))
            picture.save(path, quality=92)
            found = look.see(b, path)
        self.assertFalse(any(h['eyes'] for h in found['who']['people']))
        names = [e['name'] for e in found['effects']]
        self.assertEqual((names[0], [n for n in names if n in ('Взгляд за мышкой', 'Моргание')]), ('Дыхание', []))


@unittest.skipUnless(EDGE, 'нужен Edge')
class Trouble(unittest.TestCase):
    def test_the_rest_comes_alive_anyway(self):
        """Персонажей найти не вышло, например не хватило памяти. Небо и вода всё равно оживают, а причина видна в журнале."""
        broken = '<script>awPeople = async function () { throw Error("мало памяти"); };</script><script src="/look.js">'
        with mock.patch.object(look, 'PAGE', look.PAGE.replace('<script src="/look.js">', broken)), cdp.Browser(EDGE) as b:
            found = look.see(b, GIRL)
        self.assertEqual((found['who'], found['seen']['trouble']), (None, 'мало памяти'))
        self.assertEqual([e['name'] for e in found['effects']], ['Звёзды', 'Луна', 'Вода'])


class Words(unittest.TestCase):
    def test_places_of_a_person_may_be_missing(self):
        kinds = [{'type': 'breath'}, {'type': 'gaze'}, {'type': 'blink'}, {'type': 'sway', 'kind': 'hair'}, {'type': 'sway', 'kind': 'cloth'}, {'type': 'sway'}]
        _, effects, notes = scene.clean({'effects': kinds})
        self.assertEqual([e['name'] for e in effects], ['Дыхание', 'Взгляд за мышкой', 'Моргание', 'Волосы', 'Одежда'])
        self.assertEqual(len(notes), 1)                                                # ветке без места взяться неоткуда

    def test_a_person_in_the_request(self):
        breath, hair, cloth = {'type': 'breath', 'name': 'Дыхание'}, {'type': 'sway', 'kind': 'hair', 'name': 'Волосы'}, {'type': 'sway', 'kind': 'cloth', 'name': 'Одежда'}
        for text, off, more in (('пусть волосы развеваются на ветру, а она дышит', [], False), ('без волос', ['Волосы'], False), ('без ветра', ['Волосы', 'Одежда'], False),
                                ('hair in the wind', [], False), ('пусть моргает', [], True)):
            plan = wishes.grant(text, [breath, hair, cloth], [])
            self.assertEqual(([e['name'] for e in plan.effects if e.get('off')], plan.more), (off, more), text)


if __name__ == '__main__':
    unittest.main()
