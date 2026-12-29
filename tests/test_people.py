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
            cls.open = cls.shoot('blink', 900, value=0.5)
            cls.shut = min((cls.shoot('blink', at, value=0.5) for at in range(1040, 1240, 33)), key=lambda f: iris(f)[0])
            cls.again = cls.shoot('blink', 1800, value=0.5)
            cls.asked = min((cls.shoot('blink', at, value=1.5) for at in range(1880, 2110, 33)), key=lambda f: iris(f)[0])

    @classmethod
    def shoot(cls, on, at, mouse=None, value=1):
        """Кадр в это мгновение, когда включено только одно движение."""
        cls.page.js("livelyPropertyListener('speed', 1)")
        for i, e in enumerate(cls.effects, 1):
            cls.page.js(f"livelyPropertyListener('fx{i}', {value if on and on in (e['type'], e.get('kind')) else 0})")
        for part in ('chest', 'arms', 'hips', 'legs'):
            cls.page.js(f"livelyPropertyListener('{part}', {value if on == 'breath' else 0})")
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


@unittest.skipUnless(EDGE, 'нужен Edge')
class BangsAndLegacy(unittest.TestCase):
    def test_bangs_stay_over_eyes_and_legacy_renders(self):
        """Пряди чёлки поверх глаз не стираются при моргании и не двоятся при взгляде; старая 21-числовая разметка работает без ошибок."""
        def brown_count(frame):
            crop = frame.crop(EYES)
            return sum(1 for r, g, b in crop.getdata() if 55 <= r <= 125 and 25 <= g <= 75 and 10 <= b <= 55 and r - b > 28)

        with tempfile.TemporaryDirectory() as folder, Image.open(GIRL) as picture, cdp.Browser(EDGE) as b:
            picture, path = picture.convert('RGB'), Path(folder) / 'bangs.jpg'
            draw = ImageDraw.Draw(picture)
            for x0, x1, width in ((544, 539, 3), (558, 554, 4), (574, 571, 3), (618, 622, 4), (636, 642, 3)):
                draw.line([(x0, 145), (x1, 238)], fill=(86, 46, 30), width=width)
            picture.save(path, quality=94)
            found = look.see(b, path)
            effects = scene.clean({'effects': found['effects']})[1]
            baked, masks = scene.fit(b, effects, path, found['who'])
            eye_fx = next(e for e in baked if e['type'] == 'blink')
            self.assertGreaterEqual(eye_fx.get('tile', 0), 64)
            self.assertEqual(len(eye_fx['people'][0]['eyes'][0]), 29)
            html = scene.page('Чёлка', baked, masks).replace(WINK, 'wink: 41')
            files = {'/index.html': ('text/html; charset=utf-8', html.encode('utf-8')), '/background.jpg': ('image/jpeg', path.read_bytes())}

            def run_steps(kind, steps):
                page = cdp.Page(b, files, W, H)
                page.before_load(live.CLOCK)
                page.open()
                page.pump(1)
                page.js("livelyPropertyListener('speed', 1)")
                for i, e in enumerate(baked, 1):
                    val = (0.5 if kind == 'blink' else 1) if e['type'] == kind else 0
                    page.js(f"livelyPropertyListener('fx{i}', {val})")
                for part in ('chest', 'arms', 'hips', 'legs'):
                    page.js(f"livelyPropertyListener('{part}', 0)")
                now, out = 0, []
                for at, mouse in steps:
                    while now < at:
                        if mouse:
                            page.js(f"dispatchEvent(new MouseEvent('mousemove', {{ clientX: {mouse[0] * W}, clientY: {mouse[1] * H} }}))")
                        st = min(33, at - now)
                        page.js(f'__awStep({st}, false)')
                        now += st
                    out.append(page.picture().convert('RGB'))
                errs = list(page.errors)
                page.close()
                return out, errs

            frames_b, errs_b = run_steps('blink', [(900, None), (1072, None)])         # моргание началось на тысячной: веки сомкнуты с 65-й по 79-ю мс
            frames_g, errs_g = run_steps('gaze', [(100, None), (3000, (0.04, 0.42)), (6000, (0.96, 0.42))])
            self.assertEqual(errs_b + errs_g, [])
            open_f, shut_f = frames_b
            self.assertLess(iris(shut_f)[0], 0.12 * iris(open_f)[0])
            brown_open, brown_shut = brown_count(open_f), brown_count(shut_f)
            self.assertGreater(brown_open, 180)
            self.assertGreater(brown_shut, 0.78 * brown_open)                          # пряди чёлки не стёрлись кожей века
            (_, still_x), (_, left_x), (_, right_x) = (iris(f) for f in frames_g)
            self.assertLess(left_x + 1.5, still_x)
            self.assertLess(still_x + 1.5, right_x)
            self.assertLess(brown_count(frames_g[1]), 1.25 * brown_count(frames_g[0])) # чёлка не сдублировалась вбок при взгляде

            # Совместимость со старыми обоями v1.2.1 (21 число на глаз, без поля tile)
            legacy = []
            for e in baked:
                e2 = {k: v for k, v in e.items() if k != 'tile'}
                if 'people' in e2:
                    e2['people'] = [dict(h, eyes=[x[:21] for x in h['eyes']]) if h.get('eyes') else h for h in e2['people']]
                legacy.append(e2)
            leg_html = scene.page('Старые', legacy, masks).replace(WINK, 'wink: 41')
            page = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', leg_html.encode('utf-8')), '/background.jpg': ('image/jpeg', path.read_bytes())}, W, H)
            page.before_load(live.CLOCK)
            page.open()
            page.pump(1)
            page.js('__awStep(1200, false)')
            self.assertEqual(page.errors, [])
            page.close()

    def test_two_tone_glowing_iris_and_heavy_bangs(self):
        """Двухцветная радужка (тёмный верх + яркий золотой низ) не режется пополам, а глаза под густой чёлкой всё равно моргают."""
        with tempfile.TemporaryDirectory() as folder, Image.open(GIRL) as picture, cdp.Browser(EDGE) as b:
            amber = picture.convert('RGB')
            px = amber.load()
            for y in range(195, 245):
                for x in range(525, 655):
                    r, g, bl = px[x, y]
                    if bl - r > 35 and g - r > 35:
                        px[x, y] = (42, 24, 14) if y < 222 else (245, 175, 45)
            amber_path = Path(folder) / 'amber.jpg'
            amber.save(amber_path, quality=95)
            found = look.see(b, amber_path)
            eyes = found['who']['people'][0]['eyes']
            self.assertEqual(len(eyes), 2)
            for e in eyes:
                self.assertGreater(e[4], 0.10)                                         # верхнее веко не съехало в середину радужки
                self.assertLess(e[14] - e[13], 0.72)                                   # радужка не слилась со всем белком

            heavy = picture.convert('RGB')
            ImageDraw.Draw(heavy).polygon([(520, 140), (665, 140), (665, 224), (630, 218), (605, 225), (585, 210), (560, 219), (535, 208), (520, 215)], fill=(92, 52, 34))
            heavy_path = Path(folder) / 'heavy.jpg'
            heavy.save(heavy_path, quality=94)
            found_h = look.see(b, heavy_path)
            self.assertIn('blink', [e['type'] for e in found_h['effects']])
            self.assertEqual(len(found_h['who']['people'][0]['eyes']), 2)

    def test_pose_limb_and_chest_physics(self):
        """RTMPose-s находит 12 суставов (вкл. бёдра, колени, лодыжки); грудь (2.2x), руки, бёдра и ноги регулируются отдельными независимыми ползунками."""
        with tempfile.TemporaryDirectory() as folder, Image.open(GIRL) as picture, cdp.Browser(EDGE) as b:
            bg = Image.new('RGB', (W, H), (14, 22, 46))
            dr = ImageDraw.Draw(bg)
            for y in range(H):
                t = y / H
                dr.line([(0, y), (W, y)], fill=(int(14 + 14 * t), int(20 + 24 * t), int(46 + 38 * t)))
            dr.ellipse((65, 45, 145, 125), fill=(235, 240, 255))                       # луна слева: должна остаться неподвижной
            dr.rectangle((0, 495, W, H), fill=(26, 30, 44))
            cx = 480
            skin, skin_sh = (242, 206, 186), (210, 166, 145)
            top_c, top_hi, top_sh = (54, 76, 134), (88, 116, 184), (34, 48, 92)
            skirt_c, skirt_hi, boot_c = (162, 56, 76), (195, 78, 98), (44, 34, 38)
            dr.polygon([(cx - 44, 78), (cx + 44, 78), (cx + 54, 178), (cx - 54, 178)], fill=(92, 52, 34))
            for hx, kx, ax in ((cx - 24, cx - 28, cx - 32), (cx + 24, cx + 28, cx + 32)):
                dr.line([(hx, 268), (kx, 375)], fill=skin, width=28)
                dr.ellipse((kx - 13, 362, kx + 13, 388), fill=skin)
                dr.line([(kx, 375), (ax, 476)], fill=skin, width=22)
                dr.line([(kx - 12, 368), (kx + 12, 368)], fill=(230, 235, 245), width=5)
                dr.rounded_rectangle((ax - 16, 476, ax + 18, 504), radius=6, fill=boot_c, outline=(95, 78, 86), width=2)
            for sh, el, wr, ha in (((cx - 46, 150), (cx - 74, 224), (cx - 88, 294), (cx - 92, 314)),
                                   ((cx + 46, 150), (cx + 74, 224), (cx + 88, 294), (cx + 92, 314))):
                dr.line([sh, el], fill=top_c, width=24)
                dr.ellipse((sh[0] - 12, sh[1] - 12, sh[0] + 12, sh[1] + 12), fill=top_c)
                dr.ellipse((el[0] - 11, el[1] - 11, el[0] + 11, el[1] + 11), fill=top_c)
                dr.line([el, wr], fill=skin, width=17)
                dr.line([(wr[0] - 8, wr[1]), (wr[0] + 8, wr[1])], fill=(235, 195, 70), width=5)
                dr.ellipse((ha[0] - 9, ha[1] - 11, ha[0] + 9, ha[1] + 11), fill=skin, outline=skin_sh, width=2)
            dr.polygon([(cx - 46, 144), (cx + 46, 144), (cx + 34, 236), (cx - 34, 236)], fill=top_c)
            dr.rectangle((cx - 11, 118, cx + 11, 148), fill=skin)
            dr.ellipse((cx - 38, 162, cx - 1, 206), fill=top_hi, outline=top_sh, width=3)
            dr.ellipse((cx + 1, 162, cx + 38, 206), fill=top_hi, outline=top_sh, width=3)
            dr.polygon([(cx - 34, 236), (cx + 34, 236), (cx + 50, 305), (cx - 50, 305)], fill=skirt_c)
            dr.line([(cx - 44, 272), (cx + 44, 272)], fill=skirt_hi, width=6)
            dr.rectangle((cx - 35, 232, cx + 35, 243), fill=(225, 190, 95))
            head = picture.convert('RGB').crop((495, 102, 685, 326)).resize((100, 118), Image.LANCZOS)      # чуть крупнее порога: у мелких фигур вдали тело не трогаем
            mask = Image.new('L', head.size, 0)
            ImageDraw.Draw(mask).ellipse((9, 4, 91, 111), fill=255)
            bg.paste(head, (cx - 50, 8), mask)
            path = Path(folder) / 'fullbody.jpg'
            bg.save(path, quality=95)

            found = look.see(b, path)
            person = found['who']['people'][0]
            self.assertEqual(len(person.get('pose') or []), 12)
            self.assertEqual(person.get('parts'), {'chest': True, 'arms': True, 'hips': True, 'legs': True})
            effects = scene.clean({'effects': found['effects']})[1]
            baked, masks = scene.fit(b, effects, path, found['who'])
            html = scene.page('Физика', baked, masks)
            from animated_wall import wall
            parsed = wall.read_settings(html)
            self.assertEqual(parsed.problems, [])
            by_name = {s.name: s for s in parsed.items}
            for key in ('chest', 'arms', 'hips', 'legs'):
                self.assertIn(key, by_name)
            self.assertAlmostEqual(by_name['speed'].value, 0.35, delta=0.01)
            self.assertFalse(by_name['music'].value)                                   # «Под музыку» выключена по умолчанию
            self.assertLessEqual(by_name['chest'].value, 0.30)

            def snap_only(part, at):
                page = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', html.encode('utf-8')), '/background.jpg': ('image/jpeg', path.read_bytes())}, W, H)
                page.before_load(live.CLOCK)
                page.open()
                page.pump(1)
                page.js("livelyPropertyListener('speed', 1)")
                for i in range(1, len(baked) + 1):
                    page.js(f"livelyPropertyListener('fx{i}', 0)")                    # дыхание выключено: проверяем полную независимость
                for k in ('chest', 'arms', 'hips', 'legs'):
                    page.js(f"livelyPropertyListener('{k}', {1 if k == part else 0})")
                now = 0
                while now < at:
                    st = min(33, at - now)
                    page.js(f'__awStep({st}, false)')
                    now += st
                im = page.picture().convert('RGB')
                self.assertEqual(page.errors, [])
                page.close()
                return im

            still = snap_only(None, 100)
            s_chest = snap_only('chest', 1900)
            s_arms = snap_only('arms', 4500)
            s_hips = snap_only('hips', 1900)
            s_legs = snap_only('legs', 3200)
            self.assertGreater(change(still, s_chest, (435, 155, 525, 215)), 3.5)      # выраженная (2.2x) грудь работает при breath=0
            self.assertLess(change(still, s_chest, (380, 210, 425, 325)), 0.4)         # руки при этом стоят
            self.assertGreater(change(still, s_arms, (380, 210, 425, 325)), 6.0)       # руки двигаются независимо
            self.assertGreater(max(change(still, s_hips, (425, 240, 535, 310)), change(still, snap_only('hips', 4500), (425, 240, 535, 310))), 1.5)  # бёдра двигаются независимо
            self.assertGreater(change(still, s_legs, (430, 340, 530, 420)), 4.0)       # колени/ноги двигаются независимо
            self.assertLess(change(still, s_legs, (430, 470, 530, 515)), 0.4)          # стопы остаются приклеены к полу
            self.assertLess(change(still, s_chest, (60, 40, 150, 130)), 0.4)           # луна стоит

            # Подсветка зон тела awShow(100..103) и реакция на звук при включённой «Под музыку»
            page = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', html.encode('utf-8')), '/background.jpg': ('image/jpeg', path.read_bytes())}, W, H)
            page.before_load(live.CLOCK)
            page.open()
            page.pump(1)
            page.js('__awStep(100, false)')
            base_im = page.picture().convert('RGB')
            page.js('awShow(100); for (let i = 0; i < 15; i++) { __awStep(33, false); }')
            lit_ch = page.picture().convert('RGB')
            self.assertGreater(change(base_im, lit_ch, (60, 40, 150, 130)), 80)        # луна затемнена при наведении на «Грудь»
            self.assertLess(change(base_im, lit_ch, (450, 170, 510, 200)), 35)         # сама зона груди остаётся светлой
            page.js('awShow(-1); for (let i = 0; i < 20; i++) { __awStep(33, false); }')
            quiet_im = page.picture().convert('RGB')
            page.js("livelyPropertyListener('music', true); for (let i = 0; i < 12; i++) { livelyAudioListener(new Array(128).fill(0.9)); __awStep(33, false); }")
            beat_im = page.picture().convert('RGB')
            self.assertGreater(change(quiet_im, beat_im, (420, 140, 540, 320)), 2.0)   # сцена откликается на басы при включённой галочке
            self.assertEqual(page.errors, [])
            page.close()

    def test_micro_expressions_closed_eyes_and_defaults(self):
        """Пункт 0 (+0 МБ): микромимика губ/бровей, дефолт «Моргание» = 50% и отсеивание закрытых глаз (без «Взгляда» и «Моргания»)."""
        with tempfile.TemporaryDirectory() as folder, Image.open(GIRL) as picture, cdp.Browser(EDGE) as b:
            found = look.see(b, GIRL)
            girl, = found['who']['people']
            self.assertEqual(len(girl.get('mouth') or []), 4)                          # рот найден для микромимики
            effects = scene.clean({'effects': found['effects']})[1]
            baked, masks = scene.fit(b, effects, GIRL, found['who'])
            gaze_fx = next(e for e in baked if e['type'] == 'gaze')
            self.assertEqual(len(gaze_fx['people'][0].get('mouth') or []), 4)
            html = scene.page('Мимика и дефолты', baked, masks)
            from animated_wall import wall
            parsed = wall.read_settings(html)
            self.assertEqual(parsed.problems, [])
            blink_s = next(s for s in parsed.items if 'Морган' in s.text or 'Blink' in s.text)
            self.assertAlmostEqual(blink_s.value, 0.50, delta=0.01)                    # Моргание по умолчанию = 50%
            page = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', html.encode('utf-8')), '/background.jpg': ('image/jpeg', GIRL.read_bytes())}, W, H)
            page.before_load(live.CLOCK)
            page.open()
            page.pump(1)
            page.js("livelyPropertyListener('speed', 1)")
            for i in range(1, len(baked) + 1):
                page.js(f"livelyPropertyListener('fx{i}', 0)")
            for part in ('chest', 'arms', 'hips', 'legs'):
                page.js(f"livelyPropertyListener('{part}', 0)")
            page.js('__awStep(100, false)')
            still = page.picture().convert('RGB')
            for i, e in enumerate(baked, 1):
                page.js(f"livelyPropertyListener('fx{i}', {1 if e['type'] == 'gaze' else 0})")
            now = 100
            while now < 3000:
                page.js("dispatchEvent(new MouseEvent('mousemove', { clientX: 600, clientY: 60 }))")
                page.js('__awStep(33, false)')
                now += 33
            live_gaze = page.picture().convert('RGB')
            self.assertGreater(change(still, live_gaze, (555, 278, 632, 314)), 1.0)    # деликатная микромимика губ
            self.assertGreater(change(still, live_gaze, (525, 175, 655, 206)), 2.0)    # деликатный отклик бровей на взгляд вверх
            self.assertEqual(page.errors, [])
            page.close()

            # Закрытые глаза: закрашиваем просветы глаз цветом века + тёмной дугой ресниц — «Взгляд» и «Моргание» не должны назначаться
            shut = picture.convert('RGB')
            dr = ImageDraw.Draw(shut)
            lid_col = shut.getpixel((560, 196))
            for bx in (558, 622):
                dr.ellipse((bx - 22, 202, bx + 22, 236), fill=lid_col)
                dr.arc((bx - 18, 210, bx + 18, 228), start=15, end=165, fill=(46, 30, 26), width=3)
            shut_path = Path(folder) / 'closed_eyes.jpg'
            shut.save(shut_path, quality=95)
            found_c = look.see(b, shut_path)
            types_c = [e['type'] for e in found_c['effects']]
            self.assertNotIn('gaze', types_c)
            self.assertNotIn('blink', types_c)


if __name__ == '__main__':
    unittest.main()
