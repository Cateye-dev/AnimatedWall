"""Программа сама видит, что на картинке движется, без чата и без сети. Окно с этим проверяет tests/chat_run.py, сценарий alive."""
import base64
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageOps

from animated_wall import browser, cdp, check, gallery, look, scene, wall, wishes
from animated_wall.library import Version
from animated_wall.library import Library
from tests.test_scene import flash, share

EDGE = browser.find(browser.BROWSERS['edge'])
LAKE = Path(__file__).parent / 'samples' / 'lake' / 'background.jpg'
SKY, SEA, LAMP = {'type': 'clouds', 'name': 'Небо'}, {'type': 'water', 'name': 'Море', 'off': True}, {'type': 'light', 'name': 'Лампа'}
SPARES = [{'type': kind, 'name': name} for kind, name in (('rain', 'Дождь'), ('snow', 'Снег'), ('stars', 'Звёзды'), ('fog', 'Туман'), ('glow', 'Светлячки'))]


class Wishes(unittest.TestCase):
    """Что человек написал рядом с картинкой, пока её не оживили."""

    def granted(self, text):
        """(что двигаем, что выключили, спросить ли ещё и чат)"""
        plan = wishes.grant(text, [SKY, SEA, LAMP], SPARES)
        self.assertEqual(len(plan.effects) + len(plan.spares), 3 + len(SPARES))        # ничего не пропало
        return [e['name'] for e in plan.effects if not e.get('off')], [e['name'] for e in plan.effects if e.get('off')], plan.more

    def test_what_we_can_do_ourselves(self):
        for text, on, off in (('', ['Небо', 'Лампа'], ['Море']),
                              ('Пусть идёт снег, а вода чуть блестит.', ['Небо', 'Море', 'Лампа', 'Снег'], []),
                              ('Let it snow and the water shimmer', ['Небо', 'Море', 'Лампа', 'Снег'], []),
                              ('без облаков, добавь туман', ['Лампа', 'Туман'], ['Небо', 'Море']),
                              ('Не надо снега', ['Небо', 'Лампа'], ['Море']),
                              ('светлячки над травой', ['Небо', 'Лампа', 'Светлячки'], ['Море'])):
            self.assertEqual(self.granted(text), (on, off, False), text)

    def test_what_only_the_chat_can_do(self):
        for text, extra in (('за окном снег, кот спит', ['Снег']), ('пусть кошка моргает', []), ('дождь и ветер качает ветки', ['Дождь']),
                            ('снеговик машет рукой', [])):
            on, _, more = self.granted(text)
            self.assertEqual((on, more), (['Небо', 'Лампа', *extra], True), text)

    def test_simple_words_wait_for_the_wallpaper(self):
        """Скорость, музыка и сочность есть только у готовых обоев. А «быстрый кот» это о коте."""
        for text, later, more in (('Падают осенние листья, всё чуть медленнее', ['всё чуть медленнее'], False), ('without music', ['without music'], False),
                                  ('быстрый кот', [], True), ('спокойное море', [], False), ('больше цвета', ['больше цвета'], False), ('сад цветёт', [], True)):
            plan = wishes.grant(text, [SKY, SEA, LAMP], SPARES)
            self.assertEqual((plan.later, plan.more), (later, more), text)

    def test_no_more_places_than_the_engine_has(self):
        plan = wishes.grant('снег и дождь', [LAMP] * scene.MAX_EFFECTS, SPARES, scene.MAX_EFFECTS)
        self.assertEqual((len(plan.effects), len(plan.spares), plan.more), (scene.MAX_EFFECTS, len(SPARES), True))


class Change(unittest.TestCase):
    """«Что изменить?» без интернета: готовые обои и простые слова."""

    def change(self, text, snow=1):
        settings = [wall.Setting('speed', 'slider', 'Скорость', 1, 0.1, 3, 0.1), wall.Setting('fx1', 'slider', 'Снег', 1, 0, 2, 0.05),
                    wall.Setting('fx2', 'slider', 'Вода', 1, 0, 2, 0.05), wall.Setting('juice', 'slider', 'Сочность', 0.55, 0, 1, 0.05),
                    wall.Setting('music', 'checkbox', 'Под музыку', True, 0, 1, 0.01)]
        version = Version(1, own=True, settings=settings, values={'fx1': snow})
        saved = SimpleNamespace(version=lambda: version, effects=lambda: [{'type': 'snow', 'name': 'Снег'}, {'type': 'water', 'name': 'Вода'}],
                                spares=lambda: {'effects': [{'type': 'rain', 'name': 'Дождь'}, {'type': 'fog', 'name': 'Туман'}]})
        plan = wishes.change(text, saved)
        return [step[1:] for step in plan.steps], plan.more

    def test_simple_words(self):
        for text, steps in (('добавь туман', [('Туман',)]), ('снега побольше и воду помедленнее', [('fx1', 1.4), ('speed', 0.7)]), ('убери снег', [('fx1', 0)]),
                            ('без воды, быстрее', [('fx2', 0), ('speed', 1.4)]), ('слишком быстро', [('speed', 0.7)]), ('сделай ярче', [('juice', 0.75)]),
                            ('не так ярко', [('juice', 0.35)]), ('без музыки', [('music', False)]), ('More snow, slower', [('fx1', 1.4), ('speed', 0.7)]),
                            ('снег сильнее, вода слабее', [('fx1', 1.4), ('fx2', 0.7)]), ('Remove the snow', [('fx1', 0)])):
            self.assertEqual(self.change(text), (steps, False), text)

    def test_switched_off_comes_back(self):
        self.assertEqual(self.change('верни снег', snow=0), ([('fx1', 1)], False))

    def test_no_place_for_it_here(self):
        """Звёзд днём и птиц без неба не будет, и дело не в том, что программа их не умеет."""
        saved = SimpleNamespace(version=lambda: Version(1, own=True), effects=lambda: [], spares=lambda: {'effects': [{'type': 'fog', 'name': 'Туман'}]})
        for text, nowhere in (('добавь звёзды', ['добавь звёзды']), ('стая птиц вдали', ['стая птиц вдали']), ('деревья качаются', []), ('дождя поменьше', []), ('добавь туман', [])):
            self.assertEqual(wishes.change(text, saved).nowhere, nowhere, text)

    def test_the_rest_is_for_the_chat(self):
        for text, steps in (('пусть кот бежит', []), ('снег крупнее', []), ('добавь дождь и грозу', [('Дождь',)]), ('цветочки качаются', []), ('дождя меньше', [])):
            self.assertEqual(self.change(text), (steps, True), text)


class Outline(unittest.TestCase):
    """Места нашла программа, а правит их чат: ему хватит короткой обводки, в обоях остаётся точная."""

    def setUp(self):
        shore = [[x, 60 + (x * 7 % 5) / 10] for x in range(0, 101, 2)]
        self.full = {'title': 'Берег', 'effects': [{'type': 'clouds', 'name': 'Небо', 'off': True, 'area': [[[0, 0], [100, 0], [100, 40]]]},
                                                   {'type': 'water', 'name': 'Море', 'area': [[*shore, [100, 100], [0, 100]]], 'except': [[[10, 80], [20, 80], [15, 90]]]}]}

    def test_chat_gets_a_short_one(self):
        sea, = scene.brief(self.full)['effects']                                       # то, в чём программа не уверена, не называем
        self.assertLessEqual(len(sea['area'][0]), 12)
        self.assertEqual((sea['area'][0][0], sea['except']), ([0, 60], [[[10, 80], [20, 80], [15, 90]]]))

    def test_unchanged_place_keeps_the_exact_one(self):
        answer = scene.brief(self.full)
        answer['effects'][0]['waves'] = 0.9
        sea, = scene.sharper(answer, self.full)['effects']
        self.assertEqual((sea['area'], sea['waves']), (self.full['effects'][1]['area'], 0.9))
        answer['effects'][0]['area'] = [[[0, 70], [100, 70], [100, 100], [0, 100]]]    # чат место поправил: верим ему
        self.assertEqual(scene.sharper(answer, self.full)['effects'][0]['area'], answer['effects'][0]['area'])
        self.assertEqual(scene.sharper({}, self.full), {})                             # ответ оборван


def night():
    """Тёмная комната: слева рыжая кошачья голова, справа огонёк."""
    room = Image.new('RGB', (1920, 1080), '#16131c')
    draw = ImageDraw.Draw(room)
    for box, colour in (((380, 430, 580, 630), '#fcb85c'), ((420, 490, 465, 550), 'white'), ((500, 490, 545, 550), 'white'), ((436, 510, 454, 532), 'black'), ((516, 510, 534, 532), 'black')):
        draw.ellipse(box, fill=colour, outline='#3a2010', width=6)
    glow = ImageOps.invert(Image.radial_gradient('L').resize((420, 420))).point(lambda v: min(255, int(v * v / 150)))
    room.paste((255, 222, 140), (1230, 330), glow)
    return room


def burn(picture, at):
    """Нарисовать пламя. at: его левый верхний угол."""
    heat = ImageOps.invert(Image.radial_gradient('L')).resize((520, 640)).point(lambda v: max(0, min(255, int((v - 76) * 1.9))))      # у пламени от края к середине: красное, жёлтое, белое
    flame = Image.merge('RGB', [heat.point(lambda v, a=a, b=b: max(0, min(255, int((v - a) * b)))) for a, b in ((0, 3), (70, 1.8), (190, 4))])
    picture.paste(flame, at, heat.point(lambda v: min(255, v * 4)))
    return picture


def bonfire():
    """Ночь, слева костёр, справа апельсин."""
    dark = Image.new('RGB', (1920, 1080), '#0c0d12')
    draw = ImageDraw.Draw(dark)
    draw.rectangle((0, 800, 1920, 1080), fill='#15100c')
    draw.ellipse((1300, 560, 1560, 820), fill='#fca03c')
    return burn(dark, (380, 240))


def relief():
    """Карта глубины, какую считала первая сборка 1.2.6: внизу близко, вверху далеко. data URL."""
    keep = io.BytesIO()
    Image.linear_gradient('L').convert('RGB').save(keep, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(keep.getvalue()).decode()


def embers():
    """Костёр крупно: пламя на полкадра, а вокруг угольки и искры."""
    dark = burn(burn(burn(Image.new('RGB', (1920, 1080), '#0c0d12'), (250, 40)), (640, 0)), (1050, 60))
    spark = ImageOps.invert(Image.radial_gradient('L').resize((44, 44))).point(lambda v: min(255, int(v * v / 150)))
    for n in range(48):
        x, y = 120 + n % 16 * 108, 760 + n // 16 * 95 + n * 37 % 50
        dark.paste((255, 130, 50), (x - 22, y - 22), spark)
        dark.paste((255, 236, 190), (x - 6, y - 6, x + 6, y + 6))
    return dark


def clear():
    """Луг, горы и небо без единого облака."""
    day = Image.linear_gradient('L').resize((1920, 1080)).point(lambda v: v // 3)
    day = Image.composite(Image.new('RGB', day.size, 'white'), Image.new('RGB', day.size, '#2f74c8'), day)
    draw = ImageDraw.Draw(day)
    draw.polygon([(0, 640), (260, 430), (520, 600), (800, 380), (1100, 610), (1420, 420), (1700, 590), (1920, 480), (1920, 1080), (0, 1080)], fill='#6d7f92')
    draw.polygon([(0, 740), (400, 690), (900, 730), (1500, 680), (1920, 720), (1920, 1080), (0, 1080)], fill='#4f7f3a')
    return day


def christmas_tree():
    """Тёмная уютная комната с новогодней ёлкой и разноцветной гирляндой (вкл. пересвеченные белые центры)."""
    room = Image.new('RGB', (1920, 1080), '#11131a')
    draw = ImageDraw.Draw(room)
    draw.rectangle((0, 860, 1920, 1080), fill='#1b1512')
    for y0, y1, half in ((130, 420, 170), (310, 640, 270), (500, 890, 370)):
        draw.polygon([(960, y0), (960 - half, y1), (960 + half, y1)], fill='#163d24')
    bulbs = [
        (960, 200, (255, 220, 110)), (910, 285, (255, 70, 60)), (1015, 295, (70, 195, 255)),
        (865, 375, (255, 210, 95)), (960, 365, (85, 245, 130)), (1055, 385, (255, 85, 140)),
        (820, 475, (80, 185, 255)), (915, 465, (255, 220, 110)), (1005, 475, (255, 70, 55)),
        (1100, 490, (255, 205, 95)), (770, 580, (255, 75, 65)), (870, 570, (75, 225, 255)),
        (965, 585, (255, 225, 125)), (1065, 575, (90, 245, 135)), (1155, 595, (255, 90, 150)),
        (730, 695, (255, 215, 100)), (835, 685, (255, 70, 60)), (940, 705, (80, 190, 255)),
        (1045, 690, (255, 220, 110)), (1145, 705, (255, 80, 65)), (1225, 720, (85, 235, 145)),
        (790, 800, (80, 195, 255)), (955, 810, (255, 215, 100)), (1120, 805, (255, 75, 65)),
    ]
    halo = ImageOps.invert(Image.radial_gradient('L').resize((72, 72))).point(lambda v: min(255, int(v * v / 150)))
    core = ImageOps.invert(Image.radial_gradient('L').resize((24, 24))).point(lambda v: min(255, int(v * 1.4)))
    for x, y, col in bulbs:
        room.paste(col, (x - 36, y - 36), halo)
        room.paste((255, 255, 255), (x - 12, y - 12), core)
    return room


def colored_lamp():
    """Тёмная комната: слева голубая лампа с белым ядром на (35%, 45%), рядом белая стена-помеха."""
    room = Image.new('RGB', (1920, 1080), '#10141c')
    draw = ImageDraw.Draw(room)
    draw.rectangle((910, 240, 1280, 720), fill='#b8bec8')
    halo = ImageOps.invert(Image.radial_gradient('L').resize((260, 260))).point(lambda v: min(255, int(v * v / 145)))
    core = ImageOps.invert(Image.radial_gradient('L').resize((70, 70))).point(lambda v: min(255, int(v * 1.5)))
    cx, cy = round(0.35 * 1920), round(0.45 * 1080)
    room.paste((65, 200, 255), (cx - 130, cy - 130), halo)
    room.paste((255, 255, 255), (cx - 35, cy - 35), core)
    return room


@unittest.skipUnless(EDGE, 'нужен Edge')
class Looking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.home = Path(folder.name)
        with cdp.Browser(EDGE) as b:
            cls.found = look.see(b, LAKE)
            Image.new('RGB', (1920, 1080), '#777777').save(cls.home / 'grey.jpg')
            cls.grey = look.see(b, cls.home / 'grey.jpg')
            with Image.open(LAKE) as lake:                                             # то же озеро в грозу
                cls.line = flash(lake.size, 3, (0.2, 0.02), (0.3, 0.45), 3)
                storm = lake.convert('RGB')
                storm.paste((228, 236, 255), mask=cls.line)
            storm.save(cls.home / 'storm.jpg', quality=92)
            cls.storm = look.see(b, cls.home / 'storm.jpg')
            night().save(cls.home / 'night.jpg', quality=92)
            cls.night = look.see(b, cls.home / 'night.jpg')
            bonfire().save(cls.home / 'bonfire.jpg', quality=92)
            cls.fires = [look.see(b, cls.home / 'bonfire.jpg', fire) for fire in (0, 1, 2)]
            with Image.open(LAKE) as lake:
                burn(lake.convert('RGB'), (lake.width // 8, lake.height - 660)).save(cls.home / 'camp.jpg', quality=92)
            cls.camps = [look.see(b, cls.home / 'camp.jpg', 1), look.see(b, cls.home / 'camp.jpg', 2), look.see(b, LAKE, 3)]
            embers().save(cls.home / 'embers.jpg', quality=94)
            cls.embers = look.see(b, cls.home / 'embers.jpg')
            clear().save(cls.home / 'clear.jpg', quality=92)
            cls.clear = look.see(b, cls.home / 'clear.jpg')
            cls.free = scene.fit(b, scene.clean({'effects': cls.clear['spares']})[1], cls.home / 'clear.jpg')
            christmas_tree().save(cls.home / 'tree.jpg', quality=94)
            cls.tree = look.see(b, cls.home / 'tree.jpg')
            colored_lamp().save(cls.home / 'lamp.jpg', quality=94)
            cls.lamp = look.see(b, cls.home / 'lamp.jpg')
            cls.lamp_baked = scene.fit(b, scene.clean({'effects': cls.lamp['effects']})[1], cls.home / 'lamp.jpg')
            pairs = [(m, e) for m in [*cls.found['effects'], *cls.found['spares']] for e in scene.clean({'effects': [m]})[1]]
            cls.meta = {}
            cls.marks, cls.baked = [m for m, _ in pairs], scene.fit(b, [e for _, e in pairs], LAKE, depth=relief(), meta=cls.meta)

    def test_finds_what_moves(self):
        stars, moon, sea = self.found['effects']
        self.assertEqual([e['name'] for e in self.found['effects']], ['Звёзды', 'Луна', 'Море'])
        self.assertFalse(any(e.get('off') for e in self.found['effects']))
        for value, right in zip([*moon['at'], moon['size']], (66, 19.8, 4.5)):
            self.assertAlmostEqual(value, right, delta=0.7)
        self.assertGreater(min(y for shape in sea['area'] for _, y in shape), 58)      # горы и лес не поплывут
        self.assertLess(max(y for shape in stars['area'] for _, y in shape), 55)
        self.assertEqual([e['name'] for e in self.found['spares']], ['Дождь', 'Снег', 'Туман', 'Светлячки'])

    def test_lightning(self):
        """Молнию видно, и звёзды рядом с ней остались звёздами."""
        self.assertEqual([e['name'] for e in self.storm['effects']], ['Звёзды', 'Луна', 'Молния', 'Море'])
        where = Image.new('L', self.line.size)
        for shape in self.storm['effects'][2]['area']:
            ImageDraw.Draw(where).polygon([(x / 100 * where.width, y / 100 * where.height) for x, y in shape], fill=255)
        self.assertGreater(share(where, self.line), 0.9)
        self.assertLess(sum(where.histogram()[128:]), 0.05 * where.width * where.height)

    def test_small_copies_one_after_another(self):
        """Значки на листе «Взять готовую»: модель загружаем один раз, а лист закрыли, и она ушла из памяти."""
        news = []
        shop = gallery.Gallery(lambda name, value: news.append(value))
        for key, path, fire in (('1', LAKE, ''), ('2', self.home / 'grey.jpg', 'candles')):
            with Image.open(path) as image:
                image.thumbnail(gallery.PREVIEW)
                image.convert('RGB').save(self.home / 'small.jpg')
            shop.shots[key], shop.found[key] = (self.home / 'small.jpg').read_bytes(), SimpleNamespace(fire=fire)
        shop.eyes.watch(['1', '2', 'нет такой'])
        worker, end = shop.eyes.thread, time.monotonic() + 60
        while len(news) < 2 and time.monotonic() < end:
            time.sleep(0.05)
        self.assertEqual(news, [{'key': '1', 'kinds': ['sky', 'water']}, {'key': '2', 'kinds': ['fire']}])      # про огонь известно заранее: снимок отобран
        shop.eyes.watch([])
        worker.join(20)
        self.assertFalse(worker.is_alive())
        self.assertIsNone(shop.eyes.thread)
        shop.pool.shutdown()

    def test_an_orange_cat_is_not_a_candle(self):
        """Оба яркие и жёлтые, но светит только огонёк."""
        self.assertEqual([round(e['at'][0]) for e in self.night['effects'] if e['type'] == 'light'], [75])

    def test_a_bonfire_waits_for_a_word(self):
        """Большой огонь программа видит, но с тыквой и лампой может спутать: сам он горит, только когда о нём известно."""
        for found, sure in zip(self.fires, (False, True, True)):
            fire, = [e for e in found['effects'] if e['type'] == 'fire']
            self.assertEqual((fire['name'], fire.get('off', False)), ('Огонь', not sure))
            xs, ys = zip(*(p for area in fire['area'] for p in area))
            self.assertTrue(20 < min(xs) and max(xs) < 47 and 22 < min(ys) and max(ys) < 82, (min(xs), max(xs), min(ys), max(ys)))
        self.assertTrue(any(e['type'] == 'fire' and not e.get('off') for e in wishes.grant('пусть горит костёр', self.fires[0]['effects'], []).effects))

    def test_a_picture_picked_for_its_fire(self):
        """Снимки с листа «Взять готовую», отобранные ради огня: горит только он, а за воду и звёзды модель часто принимает его отблески."""
        moving = [[e['name'] for e in found['effects'] if not e.get('off')] for found in self.camps]
        self.assertEqual(moving, [['Звёзды', 'Луна', 'Море', 'Огонь'], ['Огонь'], []])

    def test_sparks_are_not_a_garland(self):
        self.assertEqual([e['name'] for e in self.embers['effects'] if e['type'] == 'twinkle'], [])

    def test_birds_fly_in_a_clear_sky(self):
        """Небо без облаков стоит, но место для птиц и сияния в нём есть. Горы под маску не попали."""
        self.assertEqual((self.clear['effects'], [e['name'] for e in self.clear['spares'] if e.get('still')]), ([], ['Небо']))
        for text, new, more in (('пусть летят птицы', ['bird'], False), ('northern lights', ['aurora'], False), ('пусть плывут облака', [], True)):
            plan = wishes.grant(text, [], self.clear['spares'])
            self.assertEqual((plan.effects, [kind for kind, _ in plan.new], plan.more), ([], new, more), text)
        effects, masks = self.free
        sky = scene.rows(masks, len(effects))[[bool(e.get('still')) for e in effects].index(True)].convert('L')
        self.assertEqual([sky.getpixel((round(x * sky.width), round(y * sky.height))) > 128 for x, y in ((0.1, 0.1), (0.5, 0.3), (0.42, 0.45), (0.5, 0.8))], [True, True, False, False])

    def test_nothing_to_move(self):
        self.assertEqual(self.grey['effects'], [])
        self.assertTrue(self.grey['spares'])                                           # добавить своё всё равно можно

    def test_add_to_a_ready_wallpaper(self):
        """«Добавить»: движение приходит в готовые обои сразу, края и маски подогнаны заранее."""
        n, (effects, masks) = len(self.found['effects']), self.baked
        rest, ours = {'effects': effects, 'marks': self.marks, 'masks': masks}, range(len(self.found['effects']))
        now = scene.only(rest, ours)
        html = scene.page('Озеро', now['effects'], now['masks'])
        _, settings = check.check_text(wall.Answer(html, own=True))
        saved = Library(self.home).new('Озеро', '7K2M', LAKE)
        with Image.open(LAKE) as cover:
            saved.add(html, settings.items, cover, True, markup={'title': 'Озеро', 'effects': self.marks[:n]},
                      spares=scene.only(rest, range(n, len(effects))), looked=True, raw=True)
        saved.put('fx3', 0.5)
        saved.snap(Image.new('RGB', (960, 540), '#aa5500'))
        self.assertFalse(saved.version().raw)
        saved.grow('Снег')
        again = Library(self.home).open(saved.id)                                      # всё это лежит на диске
        self.assertEqual([s.text for s in again.version().settings if s.name.startswith('fx')], ['Звёзды', 'Луна', 'Море', 'Снег'])
        self.assertEqual((again.version().values['fx3'], again.version().raw, len(again.versions)), (0.5, True, 1))
        self.assertEqual([e['name'] for e in again.spares()['effects']], ['Дождь', 'Туман', 'Светлячки'])
        self.assertEqual([e['type'] for e in again.markup()['effects']], ['stars', 'light', 'water', 'snow'])
        _, kept, _ = scene.read(again.html())
        self.assertEqual(json.dumps(kept[:n], sort_keys=True), json.dumps(scene.read(html)[1], sort_keys=True))
        with self.assertRaises(KeyError):
            saved.grow('Снег')

    def test_garland_colored_lamp_and_procedural_lightning(self):
        """Гирлянда на ёлке, точная цветная лампа и добавление молний, в том числе у обоев с глубиной из первой сборки 1.2.6."""
        garlands = [e for e in self.tree['effects'] if e['type'] == 'twinkle' and e.get('kind') == 'garland']
        self.assertTrue(garlands, self.tree['effects'])
        self.assertEqual(garlands[0]['name'], 'Гирлянда')
        self.assertFalse(garlands[0].get('off'))
        for sw in self.tree['effects']:
            if sw['type'] == 'sway':
                self.assertTrue(sw.get('off'), sw)                                     # ёлка с гирляндой в комнате не шатается
        self.assertNotIn('depth', self.tree)                                           # модели глубины в программе нет
        self.assertTrue((self.meta.get('depth') or {}).get('map', '').startswith('data:image/png;base64,'))
        self.assertEqual(wishes.grant('убери гирлянду', self.tree['effects'], []).refused, ['Гирлянда'])

        lamps = [e for e in self.lamp_baked[0] if e['type'] == 'light']
        self.assertTrue(lamps, self.lamp['effects'])
        self.assertAlmostEqual(lamps[0]['at'][0], 0.35, delta=0.04)
        self.assertAlmostEqual(lamps[0]['at'][1], 0.45, delta=0.05)
        col = lamps[0].get('color', '')
        self.assertTrue(col.startswith('#') and len(col) == 7, col)
        r_c, g_c, b_c = int(col[1:3], 16), int(col[3:5], 16), int(col[5:7], 16)
        self.assertGreater(b_c, r_c + 30, col)                                         # реальный холодный цвет ореола, а не жёсткий #FFC98A

        # Глубина сохраняется при «Добавить» (в т.ч. процедурных молний)
        n, (effects, masks) = len(self.found['effects']), self.baked
        rest, ours = {'effects': effects, 'marks': self.marks, 'masks': masks}, range(n)
        now = scene.only(rest, ours)
        html = scene.page('Озеро 3D', now['effects'], now['masks'], depth=self.meta['depth'])
        _, settings = check.check_text(wall.Answer(html, own=True))
        self.assertIn('depth', [s.name for s in settings.items])
        saved = Library(self.home).new('Озеро 3D', '8L3N', LAKE)
        with Image.open(LAKE) as cover:
            saved.add(html, settings.items, cover, True, markup={'title': 'Озеро 3D', 'effects': self.marks[:n]},
                      spares=scene.only(rest, range(n, len(effects))), looked=True, raw=True)
        self.assertIn('Молнии', saved.offers())
        saved.grow('Молнии')
        again_html = Library(self.home).open(saved.id).html()
        _, again_fx, _ = scene.read(again_html)
        self.assertTrue(any(e['type'] == 'lightning' and e.get('fresh') for e in again_fx), again_fx)
        self.assertEqual(scene.read_depth(again_html), self.meta['depth'])


if __name__ == '__main__':
    unittest.main()
