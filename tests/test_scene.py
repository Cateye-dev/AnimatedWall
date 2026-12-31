"""Разметка картинки от чата: что берём, что отбрасываем и как подгоняем под настоящие края."""
import base64
import io
import json
import math
import random
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat

from animated_wall import browser, cdp, check, live, prompts, scene, wall

EDGE = browser.find(browser.BROWSERS['edge'])
spread = live.spread


def marked(number='7K2M', **more):
    e = {'type': 'water', 'name': 'Море', 'area': [[0, 60], [100, 60], [100, 100], [0, 100]]} | more
    return json.dumps({'animated-wall': number, 'title': 'Берег', 'effects': [e]}, ensure_ascii=False)


class Answer(unittest.TestCase):
    def test_own_request_is_not_an_answer(self):
        self.assertIsNone(scene.find(prompts.markup('волны', '7K2M'), '7K2M'))
        self.assertIsNone(scene.find(prompts.markup_again('нет воды', '7K2M'), '7K2M'))

    def test_found_among_other_text(self):
        self.assertEqual(scene.find('Вот разметка:\n```json\n' + marked() + '\n```', '7K2M')['title'], 'Берег')
        self.assertIsNone(scene.find(marked('AAAA'), '7K2M'))

    def test_small_mistakes_are_forgiven(self):
        text = marked().replace('"effects": [', '// места\n"effects": [').replace(']]}]', ']],}, ]')
        self.assertEqual(len(scene.find(text, '7K2M')['effects']), 1)
        self.assertEqual(scene.find(marked()[:60], '7K2M'), {})                        # наше, но оборвано

    def test_percents_become_shares(self):
        e = scene.clean(json.loads(marked(type='light', at=[12, 64.5], size=1.8, color='#ffc98a')))[1][0]
        self.assertEqual((e['at'], e['size'], e['color']), ([0.12, 0.645], 0.018, '#FFC98A'))

    def test_only_known_things_pass(self):
        data = json.loads(marked(evil='<script>', dir=[0, 0], color='красный', waves=7, kind='bomb'))
        data['effects'] += [{'type': 'explosion', 'area': [[1, 1], [2, 2], [3, 1]]}, {'type': 'fire'}, 'мусор']
        title, effects, notes = scene.clean(data)
        self.assertEqual(len(effects), 1)
        self.assertEqual(set(effects[0]), {'type', 'name', 'area', 'waves'})
        self.assertEqual(effects[0]['waves'], 1)
        self.assertEqual(len(notes), 2)

    def test_not_more_than_eight(self):
        data = json.loads(marked())
        data['effects'] *= 12
        self.assertEqual(len(scene.clean(data)[1]), scene.MAX_EFFECTS)

    def test_nothing_impossible(self):
        area = [[50, 10], [90, 10], [90, 50], [50, 50]]
        room = [{'type': 'rain', 'glass': True, 'area': area}, {'type': 'glow', 'area': area}, {'type': 'sway', 'area': area}]
        rain, lights, blanket = scene.clean({'effects': room})[1]
        self.assertEqual(lights['type'], 'twinkle')                                  # под дождём пылинки не летают, это огни города
        self.assertEqual(blanket['strength'], 0.3)                                   # в комнате нет ветра
        dust, branch = scene.clean({'effects': room[1:]})[1]
        self.assertEqual((dust['type'], branch.get('strength', 1)), ('glow', 1))

    def test_rays_from_one_point(self):
        """Чат назвал местом лучей одну и ту же точку: веера из неё не выйдет, но и ошибки нет."""
        rays, = scene.clean(json.loads(marked(type='rays', area=[[50, 20]] * 3)))[1]
        self.assertIs(rays['fan'], False)

    def test_impossible_numbers(self):
        """NaN, бесконечность и число в тысячу знаков: такое место или свойство пропускаем, до страницы оно не доходит."""
        huge = '9' * 5000
        for bad in ('NaN', 'Infinity', '-Infinity', '1e999', huge):
            text = marked(area=[[0, 60], [100, 60], ['?', 80], [100, 100], [0, 100]], strength='?', dir=['?', 0.5]).replace('"?"', bad)
            title, (water,), _ = scene.clean(scene.find(text, '7K2M'))
            self.assertEqual((title, water['area'], set(water)), ('Берег', [[[0, 0.6], [1, 0.6], [1, 1], [0, 1]]], {'type', 'name', 'area'}), bad[:20])
        self.assertEqual(scene.find(marked(area=['?']).replace('"?"', '[' * 100000), '7K2M'), {})

    def test_nothing_to_move(self):
        for data in ({}, None, {'effects': 'вода'}, {'effects': []}):
            self.assertEqual(scene.clean(data)[1], [])


class Page(unittest.TestCase):
    def test_names_cannot_break_the_page(self):
        bad = '</script><script>fetch("//x")</script>'
        effects = scene.clean(json.loads(marked(name=bad)))[1]
        html = scene.page(bad, effects, 'data:,')
        self.assertEqual(html.count('<script>'), 1)
        r, s = check.check_text(wall.Answer(html, own=True))
        self.assertTrue(r.ok, r.block)
        self.assertEqual([x.name for x in s.items], ['speed', 'fx1', 'juice', 'music'])

    def test_outline_stays_out_of_the_page(self):
        self.assertNotIn('"area"', scene.page('Берег', scene.clean(json.loads(marked()))[1], 'data:,'))

    def test_grid_keeps_proportions(self):
        with tempfile.TemporaryDirectory() as d:
            Image.new('RGB', (1000, 500), 'navy').save(Path(d, 'a.png'))
            with Image.open(scene.grid(Path(d, 'a.png'), Path(d, 'b.png'))) as img:
                self.assertEqual(img.size, (1536, 768))


# ---- картинки с известным ответом: рисуем сами, поэтому точно знаем, где что ----

W, H = 960, 540


def rough(img, amount, seed):
    """Живая неровность, как на настоящей картинке."""
    random.seed(seed)
    small = Image.new('L', (W // 6, H // 6))
    small.putdata([random.randrange(256) for _ in range(small.width * small.height)])
    grain = small.resize((W, H), Image.BICUBIC).filter(ImageFilter.GaussianBlur(2))
    return Image.composite(img, Image.blend(img, Image.new('RGB', (W, H), 'black'), amount), grain)


def layer(img, colour, amount, seed, draw):
    """Дорисовать предмет. Возвращает (картинка, где он на ней)."""
    where = Image.new('L', (W, H))
    draw(ImageDraw.Draw(where))
    return Image.composite(rough(Image.new('RGB', (W, H), colour), amount, seed), img, where), where


def points(*xy):
    return [(x * W, y * H) for x, y in xy]


def flash(size, seed, start, end, thick=2):
    """Молния: ломаная линия с ветками. Возвращает картинку, где она белая на чёрном. start и end в долях."""
    w, h = size
    rnd, where = random.Random(seed), Image.new('L', (2 * w, 2 * h))                    # рисуем вдвое крупнее: края выйдут мягкими
    draw = ImageDraw.Draw(where)

    def line(a, b, width):
        way, step = [a, b], 0.16 * math.dist(a, b)
        while step > 3:
            way = [p for q, r in zip(way, way[1:]) for p in (q, ((q[0] + r[0]) / 2 + rnd.uniform(-step, step), (q[1] + r[1]) / 2 + rnd.uniform(-step, step) / 3))] + [b]
            step /= 2
        draw.line(way, fill=255, width=width)
        return way

    way = line(*((2 * w * x, 2 * h * y) for x, y in (start, end)), 2 * thick)
    for share, side in ((0.3, 1), (0.5, -1), (0.7, 1)):
        x, y = way[int(share * len(way))]
        line((x, y), (x + side * 0.12 * h, y + 0.2 * h), thick)
    return where.resize((w, h), Image.LANCZOS)


def share(mask, where):
    """Какая доля места закрыта маской, от 0 до 1."""
    whole = sum(where.histogram()[128:]) or 1
    both = Image.composite(mask, Image.new('L', mask.size), where)
    return sum(both.histogram()[128:]) / whole


@unittest.skipUnless(EDGE, 'нужен Edge')
class Masks(unittest.TestCase):
    """Чат обвёл мимо на несколько процентов, как и бывает. Маски должны лечь по настоящим краям."""

    def bake(self, img, effects):
        with tempfile.TemporaryDirectory() as d:
            img.save(Path(d, 'background.jpg'), quality=95)
            better, strip = scene.bake(EDGE, effects, Path(d, 'background.jpg'))
        tiles = Image.open(io.BytesIO(base64.b64decode(strip.split(',')[1]))).getchannel('R')      # красный: где двигать, зелёный: насколько сильно
        h = tiles.height // len(effects)
        return better, [tiles.crop((0, h * i, tiles.width, h * (i + 1))).resize((W, H)) for i in range(len(effects))]

    def test_sea_cliff_and_moon(self):
        sky = Image.linear_gradient('L').resize((W, H))
        img = Image.composite(Image.new('RGB', (W, H), (110, 140, 185)), Image.new('RGB', (W, H), (25, 45, 95)), sky)
        img, moon = layer(img, (240, 240, 225), 0.1, 1, lambda d: d.ellipse(
            (0.25 * W - 0.05 * H, 0.15 * H, 0.25 * W + 0.05 * H, 0.25 * H), fill=255))
        img, sea = layer(img, (18, 80, 92), 0.4, 2, lambda d: d.rectangle((0, 0.6 * H, W, H), fill=255))
        img, cliff = layer(img, (120, 92, 60), 0.5, 3, lambda d: d.polygon(
            points((0.7, 0.42), (1, 0.36), (1, 1), (0.6, 1), (0.64, 0.7)), fill=255))
        sea.paste(0, mask=cliff)
        water = {'type': 'water', 'name': 'Море', 'area': [[[0, 0.56], [0.72, 0.56], [0.68, 0.72], [0.65, 1], [0, 1]]]}
        light = {'type': 'light', 'name': 'Луна', 'kind': 'moon', 'at': [0.235, 0.215], 'size': 0.042}
        (water, light), (m, _) = self.bake(img, [water, light])
        self.assertGreater(share(m, sea), 0.93)
        self.assertLess(share(m, cliff), 0.03)
        self.assertAlmostEqual(water['box'][1], 0.6, delta=0.01)
        self.assertAlmostEqual(light['at'][0], 0.25, delta=0.006)
        self.assertAlmostEqual(light['at'][1], 0.2, delta=0.01)
        self.assertAlmostEqual(light['size'], 0.05, delta=0.006)

    def test_rain_outside_and_fire_inside(self):
        img = rough(Image.new('RGB', (W, H), (52, 40, 32)), 0.4, 4)
        img, _ = layer(img, (74, 48, 32), 0.3, 5, lambda d: d.rectangle((0.18 * W, 0.12 * H, 0.47 * W, 0.66 * H), fill=255))
        panes = [(0.2 + 0.13 * i, 0.15 + 0.25 * j) for i in range(2) for j in range(2)]
        img, glass = layer(img, (44, 66, 118), 0.4, 6, lambda d: [
            d.rectangle((x * W, y * H, (x + 0.12) * W, (y + 0.23) * H), fill=255) for x, y in panes])
        img, chair = layer(img, (150, 130, 104), 0.35, 7, lambda d: d.rounded_rectangle(
            (0.33 * W, 0.5 * H, 0.6 * W, 0.92 * H), 30, fill=255))
        glass.paste(0, mask=chair)
        img, bricks = layer(img, (128, 70, 38), 0.4, 8, lambda d: d.rectangle((0.72 * W, 0.5 * H, 0.95 * W, 0.86 * H), fill=255))
        img, coals = layer(img, (255, 170, 60), 0.2, 9, lambda d: d.ellipse(
            (0.8 * W, 0.74 * H, 0.88 * W, 0.82 * H), fill=255))
        bricks.paste(0, mask=coals.filter(ImageFilter.MaxFilter(25)))
        rain = {'type': 'rain', 'name': 'Дождь', 'glass': True,
                'area': [[[0.185, 0.13], [0.46, 0.13], [0.46, 0.65], [0.185, 0.65]]]}            # про кресло чат забыл
        fire = {'type': 'fire', 'name': 'Огонь', 'area': [[[0.76, 0.6], [0.92, 0.6], [0.92, 0.84], [0.76, 0.84]]]}
        _, (r, f) = self.bake(img, [rain, fire])
        self.assertGreater(share(r, glass), 0.8)
        self.assertLess(share(r, chair), 0.005)
        self.assertGreater(share(f, coals), 0.8)
        self.assertLess(share(f, bricks), 0.005)

    def test_window_sill_is_dry_and_street_lamp_is_wet(self):
        """Обводка окна залезла на раму и подоконник. Фонарь на улице у самой рамы мокрый, кружка перед окном сухая."""
        img = rough(Image.new('RGB', (W, H), (58, 40, 28)), 0.4, 11)
        img, street = layer(img, (40, 58, 96), 0.45, 12, lambda d: d.rectangle((0.2 * W, 0.1 * H, 0.8 * W, 0.6 * H), fill=255))
        img, frame = layer(img, (26, 24, 30), 0.3, 13, lambda d: d.rectangle((0.2 * W, 0.6 * H, 0.8 * W, 0.63 * H), fill=255))
        img, sill = layer(img, (74, 80, 104), 0.3, 14, lambda d: d.rectangle((0.2 * W, 0.63 * H, 0.8 * W, 0.67 * H), fill=255))
        img, lamp = layer(img, (255, 205, 120), 0.1, 15, lambda d: d.ellipse(
            (0.205 * W, 0.16 * H, 0.205 * W + 0.1 * H, 0.26 * H), fill=255))
        img, mug = layer(img, (196, 150, 120), 0.2, 16, lambda d: d.rounded_rectangle(
            (0.55 * W, 0.45 * H, 0.65 * W, 0.8 * H), 12, fill=255))
        for m in (street, frame, sill):
            m.paste(0, mask=mug)
        rain = {'type': 'rain', 'name': 'Дождь', 'glass': True, 'area': [[[0.19, 0.1], [0.8, 0.1], [0.8, 0.64], [0.19, 0.64]]]}
        _, (r,) = self.bake(img, [rain])
        self.assertGreater(share(r, street), 0.85)
        self.assertGreater(share(r, lamp), 0.8)
        for dry in (frame, sill, mug):
            self.assertLess(share(r, dry), 0.02)


    def test_sky_goes_on_behind_the_rock(self):
        """Облака плывут, и из-за скалы выходит кусок неба, которого на картинке не было. Он должен быть таким же небом: ни камня, ни гладкого пятна."""
        puffs = Image.new('L', (W, H), 0)
        for size, power in ((18, 1.0), (40, 0.6)):
            puffs = ImageChops.add(puffs, Image.effect_noise((W // size, H // size), 90).resize((W, H), Image.BICUBIC).point(lambda v: max(0, v - 120) * power))
        img = Image.composite(Image.new('RGB', (W, H), (235, 238, 240)), Image.new('RGB', (W, H), (60, 120, 200)), puffs)
        img, rock = layer(img, (120, 84, 50), 0.4, 21, lambda d: d.polygon(points((0.5, 0.3), (0.64, 0.42), (0.7, 1), (0.36, 1), (0.42, 0.4)), fill=255))
        clouds = {'type': 'clouds', 'name': 'Облака', 'area': [[[0, 0], [1, 0], [1, 0.9], [0, 0.9]]]}
        (better,), (m,) = self.bake(img, [clouds])
        self.assertLess(share(m, rock), 0.05)
        sky = Image.open(io.BytesIO(base64.b64decode(better['sky'].split(',')[1]))).convert('RGB')
        x0, y0, x1, y1 = better['cut']
        whole = Image.new('RGB', (W, H))
        whole.paste(sky.resize((round((x1 - x0) * W), round((y1 - y0) * H))), (round(x0 * W), round(y0 * H)))
        box = tuple(int(v) for v in (0.44 * W, 0.45 * H, 0.62 * W, 0.8 * H))
        behind, real = ImageStat.Stat(whole.crop(box)), ImageStat.Stat(img.crop((0, int(0.1 * H), int(0.35 * W), int(0.85 * H))))
        for a, b in zip(behind.mean, real.mean):
            self.assertAlmostEqual(a, b, delta=30)
        self.assertGreater(behind.stddev[0], 0.5 * real.stddev[0])


    def test_lightning_stays_where_it_is(self):
        """Молния стоит на месте, тучи идут сквозь неё и ни её, ни её света не уносят. Чат обвёл её примерно и концы не захватил."""
        clouds = Image.effect_noise((W // 40, H // 40), 60).resize((W, H), Image.BICUBIC).point(lambda v: max(0, v - 90) * 2)
        img = Image.composite(Image.new('RGB', (W, H), (74, 92, 132)), Image.new('RGB', (W, H), (18, 26, 48)), clouds)
        where = flash((W, H), 4, (0.6, 0.06), (0.52, 0.55))
        glow = where.filter(ImageFilter.GaussianBlur(18)).point(lambda v: min(255, 7 * v))
        img = ImageChops.add(img, Image.composite(Image.new('RGB', (W, H), (90, 100, 110)), Image.new('RGB', (W, H)), glow))
        img = Image.composite(Image.new('RGB', (W, H), (232, 238, 255)), img, where)
        img, _ = layer(img, (16, 40, 52), 0.4, 22, lambda d: d.rectangle((0, 0.75 * H, W, H), fill=255))
        sky = {'type': 'clouds', 'name': 'Тучи', 'area': [[[0, 0], [1, 0], [1, 0.75], [0, 0.75]]]}
        bolt = {'type': 'lightning', 'name': 'Молния', 'area': [[[0.55, 0.12], [0.63, 0.12], [0.6, 0.45], [0.5, 0.45]]]}
        (sky, _), (m, line) = self.bake(img, [sky, bolt])
        self.assertGreater(share(line, where), 0.9)
        self.assertLess(share(line, ImageChops.invert(where.filter(ImageFilter.MaxFilter(25)))), 0.005)
        self.assertGreater(share(m, where), 0.9)                                       # тучи проходят и здесь
        carried = Image.open(io.BytesIO(base64.b64decode(sky['sky'].split(',')[1]))).convert('L')      # а с собой её не несут
        self.assertLess(carried.getextrema()[1], 170)
        x0, y0, x1, y1 = sky['cut']
        whole = Image.new('L', (W, H))
        whole.paste(carried.resize((round((x1 - x0) * W), round((y1 - y0) * H))), (round(x0 * W), round(y0 * H)))
        ring = ImageChops.subtract(where.filter(ImageFilter.MaxFilter(31)), where.filter(ImageFilter.MaxFilter(13))).point(lambda v: 255 * (v > 128))
        self.assertLess(ImageStat.Stat(whole, ring).mean[0], 1.2 * ImageStat.Stat(whole.crop((0, 0, int(0.4 * W), int(0.6 * H)))).mean[0])


@unittest.skipUnless(EDGE, 'нужен Edge')
class WeakCard(unittest.TestCase):
    """Слабую видеокарту изображаем так: время кадра, которое она сообщает движку, умножаем."""
    SLOW = '''(() => { const P = WebGL2RenderingContext.prototype, ask = P.getQueryParameter, make = P.texStorage2D, draw = P.drawArrays;
      window.__small = null; window.__draws = 0; window.__asked = 0;
      P.getQueryParameter = function (q, n) { const v = ask.call(this, q, n); if (n !== this.QUERY_RESULT) return v; __asked++; return MS * 1e6 * (__small ? __small[0] * __small[1] / innerWidth / innerHeight : 1); };
      P.texStorage2D = function (t, l, f, w, h) { __small = [w, h]; return make.apply(this, arguments); };
      P.drawArrays = function () { __draws++; return draw.apply(this, arguments); }; })();'''

    @classmethod
    def setUpClass(cls):
        img = rough(Image.new('RGB', (W, H), (40, 80, 120)), 0.5, 31)
        with tempfile.TemporaryDirectory() as d:
            img.save(Path(d, 'background.jpg'), quality=95)
            effects = scene.clean({'effects': [{'type': 'water', 'area': [[0, 50], [100, 50], [100, 100], [0, 100]]}, {'type': 'snow', 'area': [[0, 0], [100, 0], [100, 100], [0, 100]]}]})[1]
            html = scene.page('Проба', *scene.bake(EDGE, effects, Path(d, 'background.jpg')))
            cls.files = {'/index.html': ('text/html; charset=utf-8', html.encode()), '/background.jpg': ('image/jpeg', Path(d, 'background.jpg').read_bytes())}

    def open(self, browser, ms, seconds):
        p = cdp.Page(browser, self.files, 960, 540)
        p.before_load(self.SLOW.replace('MS', str(ms)))
        self.assertTrue(p.open())
        p.pump(seconds)
        if not p.js('__asked'):
            self.skipTest('браузер не сообщает, сколько рисовала видеокарта')
        return p

    def test_it_makes_the_moving_part_smaller(self):
        with cdp.Browser(EDGE) as b:
            p = self.open(b, 30, 4)                          # кадр 30 мс: на полном размере такая карта занята на 90% и при 30 кадрах
            small = p.js('__small')
            self.assertTrue(small and small[0] < 0.8 * 960, small)
            n = p.js('__draws')
            p.pump(1)
            self.assertGreater(p.js('__draws'), n)           # но всё ещё движется
            self.assertEqual(p.errors, [])

    def test_glow_never_falls_on_one_frame(self):
        """Свечение целиком на каждом кадре стоило лишней миллисекунды, и снег с туманом роняли обои до 30 кадров (1.2.6). На ходу кадр
        делает только треть этой работы, а за три кадра сделана вся. Кто стоит на месте, получает кадр целиком."""
        spy = """(() => { const P = WebGL2RenderingContext.prototype, draw = P.drawArrays, bind = P.bindFramebuffer; let to = null, now = [];
          window.__frames = [];
          P.bindFramebuffer = function (t, f) { to = f; return bind.apply(this, arguments); };
          P.drawArrays = function () { const v = this.getParameter(this.VIEWPORT), s = this.isEnabled(this.SCISSOR_TEST) ? this.getParameter(this.SCISSOR_BOX) : v;
            now.push([v[2], s[3]]); if (!to) { __frames.push(now); now = []; } return draw.apply(this, arguments); }; })();"""
        with cdp.Browser(EDGE) as b:
            p = cdp.Page(b, self.files, 960, 540)
            p.before_load(self.SLOW.replace('MS', '1') + spy)
            self.assertTrue(p.open())
            p.pump(15, lambda: p.js('__frames.length') > 24)
            frames = p.js('__frames.slice(0, 24)')
            if max(len(f) for f in frames) < 2:
                self.skipTest('без видеокарты свечения нет')
            whole = [[240, 135], [240, 135], [120, 67], [60, 33], [120, 67], [240, 135], [960, 540]]      # сцена в четверть, порог, два шага вниз, два вверх, сам кадр
            going = frames[frames.index(whole) + 1:]
            self.assertGreater(len(going), 12)
            for n, f in enumerate(going):                    # половина сцены, другая половина, размытие и снова по кругу
                self.assertEqual(f, ([[240, 67], [960, 540]], [[240, 68], [960, 540]], whole[1:])[n % 3])
            p.js('livelyWallpaperPlaybackChanged(`{"IsPaused": true}`); undefined')
            p.pump(0.3)
            p.js('__frames = []; awShot(() => {}); undefined')
            self.assertEqual(p.js('__frames'), [whole])
            self.assertEqual(p.errors, [])

    def test_hopeless_card_shows_a_still_picture(self):
        with cdp.Browser(EDGE) as b:
            p = self.open(b, 900, 5)
            n = p.js('__draws')
            p.pump(1.5)
            self.assertEqual(p.js('__draws'), n)
            self.assertGreater(spread(p.picture()), 2)
            self.assertEqual(p.errors, [])

    def test_very_long_frames_are_noticed_too(self):
        """По одному долгие кадры бывают и на быстром компьютере: он был занят другим. А когда они все такие, видеокарта не тянет."""
        late = """(() => { const raf = window.requestAnimationFrame.bind(window);
          window.requestAnimationFrame = f => setTimeout(() => raf(f), MS * (window.__small ? __small[0] * __small[1] / innerWidth / innerHeight + 0.08 : 1)); })();"""
        none = """(() => { const P = WebGL2RenderingContext.prototype, get = P.getParameter;
          P.getParameter = function (n) { return n === 0x9246 ? 'ANGLE (Microsoft, Microsoft Basic Render Driver)' : get.call(this, n); }; })();"""
        def stopped():
            n = p.js('__draws')
            return p.pump(1.5, lambda: p.js('__draws') > n) is False
        with cdp.Browser(EDGE) as b:                         # следующий кадр приходит, когда готов прошлый, как и на самом деле
            for ms, more, done in ((100, '', lambda: p.js('__small')), (300, '', lambda: p.js('__small')), (700, none, stopped)):      # последней нет вовсе: так у серверов
                p = cdp.Page(b, self.files, 960, 540)
                p.before_load((self.SLOW + late).replace('MS', str(ms)) + more)
                self.assertTrue(p.open())
                self.assertTrue(p.pump(9, done), ms)
                self.assertGreater(spread(p.picture()), 2)
                self.assertEqual(p.errors, [])
                p.close()

    def test_no_card_shows_a_still_picture_at_once(self):
        """Видеокарты нет, а браузер не говорит, сколько рисовал: один кадр, и процессор свободен. Ползунки его меняют."""
        with cdp.Browser(EDGE) as b:
            p = cdp.Page(b, self.files, 960, 540)
            p.before_load(self.SLOW.replace('MS', '1') + """(() => { const P = WebGL2RenderingContext.prototype, get = P.getParameter, ext = P.getExtension, card = 0x9246;
              P.getParameter = function (n) { return n === card ? 'ANGLE (Microsoft, Microsoft Basic Render Driver)' : get.call(this, n); };
              P.getExtension = function (n) { return n.startsWith('EXT_disjoint') ? null : ext.call(this, n); }; })();""")
            self.assertTrue(p.open())
            p.pump(1.5)
            n, first = p.js('__draws'), p.picture()
            p.pump(1)
            self.assertEqual((p.js('__draws'), n), (n, n))
            self.assertLess(n, 4)
            self.assertGreater(spread(first), 2)
            self.assertEqual(p.js("document.getElementById('c').style.visibility"), '')
            p.js("livelyPropertyListener('juice', 1); undefined")
            p.pump(0.3)
            self.assertGreater(live.difference(first, p.picture()), 0.01)
            self.assertEqual(p.errors, [])

    def test_lost_card_comes_back(self):
        """Драйвер перезапустился или ноутбук проснулся: браузер отбирает видеокарту, потом возвращает."""
        with cdp.Browser(EDGE) as b:
            p = self.open(b, 1, 1.5)
            p.js("window.__card = document.querySelector('canvas').getContext('webgl2').getExtension('WEBGL_lose_context'); __card.loseContext(); undefined")
            p.pump(0.7)
            self.assertGreater(spread(p.picture()), 2)       # видна сама картинка, а не чёрный экран
            p.js('__card.restoreContext(); undefined')
            p.pump(2)
            n = p.js('__draws')
            p.pump(1)
            self.assertGreater(p.js('__draws'), n + 20)
            self.assertEqual(p.errors, [])


@unittest.skipUnless(EDGE, 'нужен Edge')
class Engine(unittest.TestCase):
    """Каждое движение из списка собирается, рисует и двигается, и каждый ползунок что-то меняет."""

    def run_all(self, effects):
        random.seed(3)
        img = rough(Image.composite(Image.new('RGB', (W, H), (190, 150, 90)), Image.new('RGB', (W, H), (30, 50, 110)),
                                    Image.linear_gradient('L').resize((W, H))), 0.5, 10)
        d = ImageDraw.Draw(img)
        for _ in range(400):                              # «звёзды»: мерцать должно то, что уже есть на картинке
            x, y = random.randrange(W), random.randrange(H)
            d.rectangle((x, y, x + 1, y + 1), fill=(255, 250, 235))
        if any(kind == 'lightning' for kind, _, _ in effects):
            img.paste((240, 244, 255), mask=flash((W, H), 5, (0.6, 0.03), (0.58, 0.4)))
        with tempfile.TemporaryDirectory() as folder:
            background = Path(folder, 'background.jpg')
            img.save(background, quality=95)
            data = {'effects': [{'type': kind, 'area': [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]} | more
                                for kind, (x0, y0, x1, y1), more in effects]}
            html = scene.page('Всё сразу', *scene.bake(EDGE, scene.clean(data)[1], background))
            r, s = check.check_text(wall.Answer(html, own=True))
            live.check_live(EDGE, html, s, r, background, own=True)
        self.assertEqual(r.block, [])
        self.assertEqual(r.facts['dead'], [])
        self.assertTrue(all(r.facts[k] for k in ('alive', 'moves', 'pause', 'fits', 'exact', 'music')), r.facts)

    def test_water_and_sky(self):
        self.run_all([('water', (0, 55, 100, 100), {}), ('clouds', (0, 0, 50, 45), {}), ('stars', (50, 0, 100, 45), {}),
                      ('fog', (0, 40, 100, 70), {}), ('rays', (20, 0, 60, 60), {'from': [20, 0]}), ('snow', (0, 0, 100, 100), {}),
                      ('light', (70, 10, 80, 20), {'kind': 'sun', 'at': [75, 15], 'size': 6}), ('glow', (0, 0, 100, 100), {'kind': 'dust'})])

    def test_storm_and_home(self):
        self.run_all([('water', (0, 55, 100, 100), {'waves': 1}), ('rain', (5, 5, 45, 45), {'glass': True}),
                      ('smoke', (60, 20, 70, 45), {'at': [65, 45], 'size': 20}), ('sway', (50, 0, 100, 45), {}),
                      ('twinkle', (0, 0, 50, 55), {}), ('fire', (55, 60, 75, 85), {}), ('lightning', (52, 2, 68, 42), {}),
                      ('light', (80, 20, 84, 30), {'kind': 'candle', 'at': [82, 25], 'size': 5})])

    def test_stars_blink_whole_and_clouds_do_not(self):
        """Звезда мерцает целиком, а край облака рядом не рябит. И в первую минуту, и когда обои идут второй час."""
        img = Image.new('RGB', (W, H), (14, 22, 50))
        clouds = Image.new('L', (W, H))
        for n in range(7):
            ImageDraw.Draw(clouds).ellipse((130 * n, 250 + n % 3 * 30, 130 * n + 190, 330 + n % 2 * 40), fill=170)
        img.paste((190, 205, 235), mask=clouds.filter(ImageFilter.GaussianBlur(3)))
        stars = [(round(x * H / 46), round(y * H / 46)) for x in range(3, 80, 5) for y in (3, 9, 15)]      # ровно там, где у движка свой ритм
        for x, y in stars:
            img.paste((250, 248, 240), (x - 1, y - 1, x + 2, y + 2))
        with tempfile.TemporaryDirectory() as folder, cdp.Browser(EDGE) as b:
            background, start = Path(folder, 'background.jpg'), 'time = 40,'
            img.save(background, quality=95)
            data = {'effects': [{'type': 'stars', 'name': 'Звёзды', 'falling': False, 'area': [[0, 0], [100, 0], [100, 80], [0, 80]]}]}
            html = scene.page('Звёзды', *scene.bake(EDGE, scene.clean(data)[1], background))
            self.assertEqual(html.count(start), 1)
            for clock in ('40', '4000'):
                page = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', html.replace(start, f'time = {clock},').encode()), '/background.jpg': ('image/jpeg', background.read_bytes())}, W, H)
                page.before_load(live.CLOCK)
                page.open()
                page.pump(1)
                bright = 0
                for _ in range(4):
                    shots = []
                    for value in (0, 1):
                        page.js(f"livelyPropertyListener('fx1', {value}); for (let i = 0; i < 20; i++) {{ __awStep(33, false); }}")
                        shots.append(page.picture().convert('RGB'))
                    change = ImageChops.difference(*shots).convert('L')
                    self.assertLess(change.crop((0, 220, W, 400)).getextrema()[1], 8, clock)
                    for x, y in stars:
                        least, most = change.crop((x - 1, y - 1, x + 2, y + 2)).getextrema()
                        if most > 40:
                            bright += 1
                            self.assertGreater(least, 0.3 * most, (clock, x, y))
                self.assertEqual(page.errors, [])
                self.assertGreater(bright, 20, clock)
                page.close()

    def test_clouds_float_the_same_after_a_month(self):
        """Компьютер не выключали месяц. Облака прошли тысячи полных кругов и должны быть ровно там же, где и после первого."""
        img = Image.new('RGB', (W, H), (60, 110, 190))
        for n in range(6):
            ImageDraw.Draw(img).ellipse((160 * n, 60 + n % 3 * 60, 160 * n + 120, 130 + n % 3 * 60), fill=(240, 244, 250))
        with tempfile.TemporaryDirectory() as folder, cdp.Browser(EDGE) as b:
            background, start, shots = Path(folder, 'background.jpg'), '(e.gone || 0)', []
            img.save(background, quality=95)
            html = scene.page('Облака', *scene.bake(EDGE, scene.clean({'effects': [{'type': 'clouds', 'area': [[0, 0], [100, 0], [100, 60], [0, 60]]}]})[1], background))
            self.assertEqual(html.count(start), 1)
            for circles in (0, 15000):
                gone = f'{circles} * 0.78 * (e.b[2] - e.b[0]) / 0.0046'                # полный круг: ширина неба без полосы, где края сходятся
                page = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', html.replace(start, f'(e.gone || {gone})').encode()), '/background.jpg': ('image/jpeg', background.read_bytes())}, W, H)
                page.before_load(live.CLOCK)
                page.open()
                page.pump(1)
                shots.append([])
                for _ in range(4):
                    page.js('for (let i = 0; i < 25; i++) { __awStep(33, false); }')
                    shots[-1].append(page.picture().convert('RGB'))
                self.assertEqual(page.errors, [])
                page.close()
        self.assertGreater(max(x[1] for x in ImageChops.difference(shots[0][0], shots[0][3]).getextrema()), 30)                  # облака плывут
        for early, late in zip(*shots):
            self.assertLess(max(x[1] for x in ImageChops.difference(early, late).getextrema()), 6)

    def test_old_lights_do_not_flash_together(self):
        """Обои, сделанные до версии 1.2.6: в их маске у огней нет своих номеров. Мигают сами огни, а место вокруг стоит."""
        img, places = Image.new('RGB', (W, H), (40, 46, 60)), [(120 + 90 * n, 200 + n % 3 * 60) for n in range(8)]
        for x, y in places:
            ImageDraw.Draw(img).ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 226, 150))
        with tempfile.TemporaryDirectory() as folder, cdp.Browser(EDGE) as b:
            background = Path(folder, 'background.jpg')
            img.save(background, quality=95)
            baked, masks = scene.bake(EDGE, scene.clean({'effects': [{'type': 'twinkle', 'name': 'Огни', 'area': [[5, 20], [95, 20], [95, 85], [5, 85]]}]})[1], background)
            html = scene.page('Огни', baked, scene.glue([row.convert('RGB').getchannel('R').convert('RGB') for row in scene.rows(masks, len(baked))]))
            page = cdp.Page(b, {'/index.html': ('text/html; charset=utf-8', html.encode()), '/background.jpg': ('image/jpeg', background.read_bytes())}, W, H)
            page.before_load(live.CLOCK)
            page.open()
            page.pump(1)
            shots = []
            for _ in range(12):
                page.js('for (let i = 0; i < 9; i++) { __awStep(33, false); }')
                shots.append(page.picture().convert('RGB'))
            self.assertEqual(page.errors, [])
            page.close()
        blink = around = 0
        for shot in shots[1:]:
            change = ImageChops.difference(shots[0], shot).convert('L')
            blink = max(blink, *(change.crop((x - 4, y - 4, x + 4, y + 4)).getextrema()[1] for x, y in places))
            around = max(around, change.crop((60, 340, W - 60, 430)).getextrema()[1])
        self.assertGreater(blink, 12)
        self.assertLess(around, 5)

    def test_garland_bloom_and_procedural_lightning_with_and_without_depth(self):
        """Гирлянда, свечение, молния и снег вместе. Глубины у новых обоев нет, но у сделанных первой сборкой 1.2.6 она есть."""
        img = Image.new('RGB', (W, H), (14, 22, 46))
        d = ImageDraw.Draw(img)
        d.rectangle((0, int(0.62 * H), W, H), fill=(18, 28, 36))
        # Силуэт ёлки на переднем плане с 16 яркими огоньками гирлянды + ветка для sway inpainting
        d.polygon([(int(0.5 * W), int(0.24 * H)), (int(0.32 * W), int(0.88 * H)), (int(0.68 * W), int(0.88 * H))], fill=(18, 52, 28))
        d.polygon([(0, int(0.25 * H)), (int(0.22 * W), int(0.32 * H)), (int(0.18 * W), int(0.56 * H)), (0, int(0.60 * H))], fill=(22, 46, 30))
        colors = ((255, 220, 110), (255, 75, 65), (75, 200, 255), (90, 245, 130))
        for idx, (bx, by) in enumerate(((0.50, 0.34), (0.46, 0.42), (0.54, 0.43), (0.43, 0.52), (0.50, 0.51), (0.57, 0.53),
                                        (0.40, 0.62), (0.47, 0.61), (0.54, 0.63), (0.60, 0.64), (0.37, 0.74), (0.45, 0.73),
                                        (0.53, 0.74), (0.62, 0.75), (0.42, 0.82), (0.58, 0.82))):
            cx, cy = round(bx * W), round(by * H)
            d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=colors[idx % 4])
            d.ellipse((cx - 3, cy - 3, cx + 3, cy + 3), fill=(255, 255, 255))
        d.ellipse((int(0.80 * W) - 18, int(0.42 * H) - 18, int(0.80 * W) + 18, int(0.42 * H) + 18), fill=(70, 210, 255))
        d.ellipse((int(0.80 * W) - 7, int(0.42 * H) - 7, int(0.80 * W) + 7, int(0.42 * H) + 7), fill=(255, 255, 255))
        with tempfile.TemporaryDirectory() as folder:
            background = Path(folder, 'background.jpg')
            img.save(background, quality=95)
            data = {'effects': [
                {'type': 'twinkle', 'name': 'Гирлянда', 'kind': 'garland', 'area': [[30, 22], [70, 22], [70, 90], [30, 90]]},
                {'type': 'lightning', 'name': 'Молнии', 'fresh': True, 'area': [[0, 0], [100, 0], [100, 58], [0, 58]]},
                {'type': 'sway', 'name': 'Ветки', 'kind': 'foliage', 'anchor': 'left', 'area': [[0, 22], [24, 22], [24, 62], [0, 62]]},
                {'type': 'light', 'name': 'Лампа', 'kind': 'lamp', 'exact': True, 'at': [80, 42], 'size': 4},
                {'type': 'snow', 'name': 'Снег', 'area': [[0, 0], [100, 0], [100, 100], [0, 100]]},
            ]}
            near = Image.linear_gradient('L').resize((W, H))
            ImageDraw.Draw(near).polygon([(int(0.5 * W), int(0.24 * H)), (int(0.32 * W), int(0.88 * H)), (int(0.68 * W), int(0.88 * H))], fill=235)
            near.convert('RGB').save(Path(folder, 'near.png'))
            drawn = 'data:image/png;base64,' + base64.b64encode(Path(folder, 'near.png').read_bytes()).decode()
            for depth in (None, drawn):
                with self.subTest(depth=bool(depth)):
                    meta = {}
                    with cdp.Browser(EDGE) as browser:
                        baked, masks = scene.fit(browser, scene.clean(data)[1], background, depth=depth, meta=meta)
                    self.assertGreater(scene.rows(masks, len(baked))[0].getextrema()[1][1], 50)          # запечены уникальные ID огоньков в G-канале
                    html = scene.page('Зима 2.0', baked, masks, depth=meta.get('depth'))
                    self.assertEqual(scene.read_depth(html), meta.get('depth'))
                    r, s = check.check_text(wall.Answer(html, own=True))
                    self.assertEqual('depth' in [x.name for x in s.items], bool(depth))
                    live.check_live(EDGE, html, s, r, background, own=True)
                    self.assertEqual(r.block, [])
                    self.assertEqual(r.facts['dead'], [])
                    self.assertTrue(all(r.facts[k] for k in ('alive', 'moves', 'pause', 'fits', 'exact', 'music')), r.facts)


if __name__ == '__main__':
    unittest.main()
