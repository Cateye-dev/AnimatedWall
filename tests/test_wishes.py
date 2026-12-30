"""Просьбы словами без чата: чего на картинке не было (лепестки, птицы, сияние), что о них сказали и что думает маленькая модель.
Простые «добавь снег» и «быстрее» проверяет tests/test_look.py."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from PIL import Image

from animated_wall import browser, cdp, check, hear, scene, things, wall, wishes
from animated_wall.job import Trouble
from animated_wall.library import Library, Version

EDGE = browser.find(browser.BROWSERS['edge'])
LAKE = Path(__file__).parent / 'samples' / 'lake' / 'background.jpg'
SKY, SEA, FIRE = {'type': 'clouds', 'name': 'Небо'}, {'type': 'water', 'name': 'Море'}, {'type': 'fire', 'name': 'Огонь', 'box': [0.4, 0.5, 0.6, 0.7]}
WINDOW = {'type': 'rain', 'name': 'Дождь за окном', 'glass': True}


def says(**heard):
    """Модель, которая на всё отвечает одинаково. Просьбы, с которыми к ней пришли, лежат в asked."""
    def ear(text):
        ear.asked.append(text)
        return sorted(heard.items(), key=lambda x: -x[1])
    ear.asked = []
    return ear


class Words(unittest.TestCase):
    def test_what_is_named(self):
        for text, want in (('падают розовые лепестки', 'petal'), ('осенние листья кружатся', 'leaf'), ('листопад', 'leaf'), ('летают перья', 'feather'),
                           ('конфетти сыплется', 'confetti'), ('сердечки поднимаются вверх', 'heart'), ('синие бабочки', 'butterfly'), ('чайки над морем', 'bird'),
                           ('мыльные пузыри', 'bubble'), ('волшебная пыль', 'star'), ('искры от костра', 'spark'), ('оранжевые искорки', 'spark'), ('стая лебедей пролетает', 'bird'), ('дождь стучит, вода рябит', 'rain water'), ('летит пух', 'dust'),
                           ('северное сияние', 'aurora'), ('радуга после дождя', 'rainbow rain'), ('падающие звёзды', 'meteors'), ('звездопад над озером', 'meteors'),
                           ('cherry blossoms fall', 'petal'), ('autumn leaves', 'leaf'), ('a flock of birds', 'bird'), ('shooting stars', 'meteors'), ('northern lights', 'aurora'),
                           ('Blütenblätter fallen', 'petal'), ('Herbstblätter fallen', 'leaf'), ('Vogelschwarm', 'bird'), ('Sternschnuppen', 'meteors'), ('Polarlicht', 'aurora'),
                           ('es schneit', 'snow'), ('Nebel hinzufügen', 'fog')):
            self.assertEqual(wishes.named(text), (set(want.split()), set()), text)

    def test_look_alikes_are_not_taken(self):
        for text, want in (('сияние луны', {'light'}), ('ветки качаются', {'branch'}), ('листья качаются на ветру', {'branch'}), ('ветер', {'sway'}), ('ветер несёт лепестки', {'petal'}), ('звёзды мерцают', {'stars'}),
                           ('птичьи перья', {'feather'}), ('голубое небо', {'clouds'}), ('искренняя улыбка', set()), ('далёкие огни', set()), ('который час', set())):
            self.assertEqual(wishes.named(text)[0], want, text)
        for text, refuse in (('без бабочек, пожалуйста', 'butterfly'), ('вода не двигается', 'water'), ('пусть облака не плывут', 'clouds'), ('снег не нужен', 'snow'), ('the water should not move', 'water')):
            self.assertEqual(wishes.named(text), (set(), {refuse}), text)

    def test_place_is_only_a_place(self):
        for text, want in (('туман над тихой рекой', {'fog'}), ('над водой туман', {'fog'}), ('звёзды в тёмном небе', {'stars'}), ('в небе звёзды', {'stars'}), ('на крыше снег', {'snow'}),
                           ('тёплый свет из окна', {'light'}), ('рябь на воде', {'water'}), ('чайки летят среди облаков', {'bird'}), ('fog over the lake', {'fog'})):
            self.assertEqual(wishes.named(text)[0], want, text)

    def test_people_animals_and_machines(self):
        for text in ('кот', 'котёнок спит', 'пусть она моргает', 'машина едет', 'оживи людей', 'рыцарь поднимает меч', 'кони скачут', 'the girl smiles', 'cars on the road', 'пусть бабочка сядет, а собака лает'):
            self.assertTrue(any(wishes.others(part, wishes.named(part)[0] - set(wishes.BODY)) for part in wishes.split(text)), text)
        for text in ('который час', 'котёл', 'листья на лице', 'снег вокруг дома', 'огоньки танцуют', 'лепестки падают на девушку', 'поездка в осень', 'звёзды', 'starry sky'):
            self.assertFalse(wishes.others(text, wishes.named(text)[0] - set(wishes.BODY)), text)

    def test_what_is_said_about_it(self):
        for text, kind, said in (('много мелких розовых лепестков', 'petal', {'amount': 1.7, 'scale': 0.6, 'color': '#FFA9C6'}),
                                 ('пара больших птиц летит влево', 'bird', {'amount': 0.5, 'scale': 1.6, 'dir': [-1, 0]}),
                                 ('птицы взлетают вверх', 'bird', {}), ('жёлтые листья медленно падают', 'leaf', {'color': '#E8B83C', 'speed': 0.45, 'dir': [0, 1]}),
                                 ('зелёное северное сияние', 'aurora', {'color': '#7BE495'}), ('красная радуга', 'rainbow', {})):
            self.assertEqual(things.said(text, kind), said, text)

    def test_one_wish_is_not_torn_apart(self):
        for text, parts in (('красные и жёлтые листья', ['красные жёлтые листья']), ('лепестки крупнее и медленнее', ['лепестки крупнее медленнее']),
                            ('снег и дождь', ['снег', 'дождь']), ('птицы над морем, вода спокойнее', ['птицы над морем', 'вода спокойнее'])):
            self.assertEqual(wishes.split(text), parts, text)


class Places(unittest.TestCase):
    def test_each_thing_where_it_belongs(self):
        for kind, text, effects, place in (('petal', '', [SKY, SEA], None), ('bird', '', [SEA, SKY], 1), ('petal', 'лепестки', [SEA, WINDOW], 1),
                                           ('petal', 'лепестки в комнате', [SEA, WINDOW], None), ('bubble', 'пузыри в воде', [SKY, SEA], 1), ('bubble', 'пузыри', [SKY, SEA], None),
                                           ('aurora', '', [WINDOW], 0)):
            self.assertEqual(things.where(kind, text, effects), place, (kind, text))
        with self.assertRaises(KeyError):
            things.where('bird', '', [SEA])

    def test_only_what_fits_is_offered(self):
        self.assertEqual(set(things.NAMES) - set(things.offers([SEA])), set(things.SKY))
        self.assertNotIn('leaf', things.offers([SKY, {'type': 'leaf', 'name': 'Листья'}]))

    def test_sparks_come_from_the_fire(self):
        self.assertEqual(things.fire([SKY, FIRE]), {'at': [0.5, 0.6]})

    def test_names_do_not_repeat(self):
        self.assertEqual(things.make('petal', 'белые лепестки', {'Лепестки'}), {'type': 'petal', 'name': 'Лепестки 2', 'color': '#FFFFFF'})


class Picture(unittest.TestCase):
    """Просьба рядом с картинкой, пока её не оживили."""

    def test_new_things(self):
        plan = wishes.grant('Падают розовые лепестки, без моря', [SKY, SEA], [])
        self.assertEqual((plan.new, plan.more, [e['type'] for e in plan.effects if e.get('off')]), ([('petal', 'Падают розовые лепестки')], False, ['water']))
        self.assertTrue(wishes.grant('летят птицы', [SEA], []).more)                   # неба нет: лететь им негде
        plan = wishes.grant('лепестки, перья', [SKY] * (scene.MAX_EFFECTS - 1), [])
        self.assertEqual((len(plan.new), plan.more), (1, True))

    def test_model_is_asked_only_about_the_unknown(self):
        ear = says(heart=0.69, star=0.04)
        plan = wishes.grant('снег, сделай романтично', [SKY], [{'type': 'snow', 'name': 'Снег'}], ear=ear)
        self.assertEqual((ear.asked, plan.new, plan.doubt, plan.more), (['сделай романтично'], [('heart', 'сделай романтично')], [], False))

    def test_unsure_model_leaves_it_to_the_person(self):
        plan = wishes.grant('шарики летают', [SKY], [], ear=says(spark=0.22, bubble=0.21, none=0.2, bird=0.12, confetti=0.11))
        self.assertEqual((plan.doubt, plan.new, plan.more), ([('шарики летают', ['spark', 'bubble', 'bird'])], [], False))
        self.assertEqual(wishes.grant('шарики летают', [SEA], [], ear=says(bird=0.3, bubble=0.2)).doubt, [('шарики летают', ['bubble'])])

    def test_a_person_the_program_has_found(self):
        """Человек, у которого нашлись глаза и волосы, моргает и без чата. Рукой он машет только с чатом."""
        body = [{'type': 'breath', 'name': 'Дыхание'}, {'type': 'blink', 'name': 'Моргание', 'off': True}, {'type': 'gaze', 'name': 'Взгляд'}, {'type': 'sway', 'kind': 'hair', 'name': 'Волосы'}]
        for text, off, more in (('девушка моргает', [], False), ('глаза следят за мышкой', ['Моргание'], False), ('оживи девушку', [], False), ('сделай её живой', ['Моргание'], False),
                                ('ветер, но волосы пусть не шевелятся', ['Моргание', 'Волосы'], False), ('без ветра', ['Моргание', 'Волосы'], False), ('she blinks', [], False),
                                ('девушка моргает и машет рукой', [], True), ('кот моргает', [], True), ('платье колышется', ['Моргание'], True), ('море дышит', ['Моргание'], False)):
            plan = wishes.grant(text, [*body, SEA], [])
            self.assertEqual(([e['name'] for e in plan.effects if e.get('off')], plan.more), (off, more), text)
        self.assertEqual(wishes.grant('без дыхания', [*body, SEA], []).refused, ['Дыхание'])
        for text, more in (('девушка моргает', True), ('ветер в волосах', True), ('море дышит', False)):      # на этой картинке никого
            self.assertEqual(wishes.grant(text, [SEA], []).more, more, text)

    def test_just_make_it_alive(self):
        for text in ('оживи картинку', 'просто оживи', 'сделай живые обои', 'пусть всё двигается', 'make it alive', 'animate this picture'):
            ear = says(none=1)
            self.assertEqual((wishes.grant(text, [SKY], [], ear=ear).more, ear.asked), (False, []), text)
        self.assertTrue(wishes.grant('оживи цветы', [SKY], [], ear=says(none=1)).more)

    def test_people_and_animals_go_to_the_chat(self):
        plan = wishes.grant('кот моргает', [SKY], [], ear=says(none=0.69, fog=0.06))
        self.assertEqual((plan.more, plan.doubt, plan.new), (True, [], []))
        ear = says(bird=0.9)
        plan = wishes.grant('кони скачут, летят бабочки', [SKY], [], ear=ear)          # знакомое слово надёжнее модели
        self.assertEqual((ear.asked, plan.more, plan.new), ([], True, [('butterfly', 'летят бабочки')]))
        self.assertTrue(wishes.grant('сделай небо зелёным', [SKY], []).more)           # перекрасить картинку умеет только чат


class Ready(unittest.TestCase):
    """Просьба о готовых обоях."""

    def plan(self, text, ear=None):
        settings = [wall.Setting('speed', 'slider', 'Скорость', 1, 0.1, 3, 0.1), wall.Setting('fx1', 'slider', 'Небо', 1, 0, 2, 0.05), wall.Setting('fx2', 'slider', 'Лепестки', 1, 0, 2, 0.05),
                    wall.Setting('juice', 'slider', 'Сочность', 0.55, 0, 1, 0.05)]
        version = Version(1, own=True, settings=settings)
        saved = SimpleNamespace(version=lambda: version, effects=lambda: [SKY, {'type': 'petal', 'name': 'Лепестки', 'scale': 1.6}], spares=lambda: {})
        return wishes.change(text, saved, ear)

    def test_steps(self):
        for text, steps in (('добавь синих бабочек', [('plant', 'butterfly', 'добавь синих бабочек')]), ('лепестков побольше', [('put', 'fx2', 1.4)]),
                            ('без лепестков', [('put', 'fx2', 0)]), ('пусть лепестки будут белые и крупнее', [('tune', 1, {'scale': 2.5, 'color': '#FFFFFF'})]),
                            ('птицы летят медленно', [('plant', 'bird', 'птицы летят медленно')]),
                            ('alles etwas langsamer', [('put', 'speed', 0.7)]), ('ohne Blütenblätter', [('put', 'fx2', 0)]),
                            ('blaue Schmetterlinge hinzufügen', [('plant', 'butterfly', 'blaue Schmetterlinge hinzufügen')])):
            plan = self.plan(text)
            self.assertEqual((plan.steps, plan.more), (steps, False), text)

    def test_what_the_model_thinks(self):
        self.assertEqual(self.plan('золотая осень', says(leaf=0.8)).steps, [('plant', 'leaf', 'золотая осень')])
        self.assertEqual(self.plan('весна пришла', says(petal=0.7)).steps, [('put', 'fx2', 1.4)])      # лепестки уже есть: пусть их будет больше
        plan = self.plan('паутинки', says(dust=0.29, feather=0.17))
        self.assertEqual((plan.steps, plan.doubt), ([], [('паутинки', ['dust', 'feather'])]))
        self.assertTrue(self.plan('кот моргает', says(none=0.7)).more)
        plan = self.plan('пусть машина едет быстрее', says(fire=0.9))
        self.assertEqual((plan.steps, plan.more), ([], True))                          # быстрее просили не всё подряд
        self.assertEqual(self.plan('убери романтику', says(petal=0.9)).steps, [('put', 'fx2', 0)])


class Planting(unittest.TestCase):
    """Новая вещь ложится в готовые обои сразу: место для неё уже есть."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        sky, sea = Image.new('RGB', (64, 36)), Image.new('RGB', (64, 36))
        sky.paste((255, 255, 255), (0, 0, 64, 18))
        sea.paste((255, 255, 255), (0, 18, 64, 36))
        html = scene.page('Озеро', [SKY, SEA], scene.glue([sky, sea]))
        _, settings = check.check_text(wall.Answer(html, own=True))
        self.saved = Library(self.home).new('Озеро', '7K2M', LAKE)
        with Image.open(LAKE) as cover:
            marks = [SKY | {'area': [[[0, 0], [100, 0], [100, 50], [0, 50]]]}, SEA | {'area': [[[0, 50], [100, 50], [100, 100], [0, 100]]]}]
            self.saved.add(html, settings.items, cover, True, markup={'title': 'Озеро', 'effects': marks})

    def test_plant_and_tune(self):
        self.assertIn('Лепестки', self.saved.offers())
        self.saved.grow('Птицы')
        self.saved.plant('petal', 'много белых лепестков')
        self.saved.tune(3, {'color': '#FFA9C6'})
        again = Library(self.home).open(self.saved.id)
        self.assertEqual([s.text for s in again.version().settings if s.name.startswith('fx')], ['Небо', 'Море', 'Птицы', 'Лепестки'])
        _, effects, masks = scene.read(again.html())
        self.assertEqual({k: effects[3][k] for k in ('type', 'color', 'amount')}, {'type': 'petal', 'color': '#FFA9C6', 'amount': 1.7})
        birds, petals = scene.rows(masks, 4)[2:]
        self.assertEqual([birds.getpixel((32, y))[0] for y in (5, 30)], [255, 0])       # птицы только в небе
        self.assertEqual(petals.getextrema()[0], (255, 255))                            # лепестки везде
        marks = again.markup()['effects']
        self.assertEqual(([m['type'] for m in marks], marks[2]['area'], marks[3]['color']), (['clouds', 'water', 'bird', 'petal'], marks[0]['area'], '#FFA9C6'))
        self.assertNotIn('Птицы', again.offers())

    def test_a_clear_sky_is_only_a_place(self):
        """В чистом небе плыть нечему, поэтому само оно не предлагается. А птицы в нём летают."""
        title, (_, sea), masks = scene.read(self.saved.html())
        sky, water = scene.rows(masks, 2)
        spares = {'effects': [SKY | {'still': True}], 'marks': [SKY | {'still': True, 'area': [[[0, 0], [100, 0], [100, 50], [0, 50]]]}], 'masks': scene.glue([sky])}
        html = scene.page(title, [sea], scene.glue([water]))
        with Image.open(LAKE) as cover:
            self.saved.add(html, check.check_text(wall.Answer(html, own=True))[1].items, cover, True, markup={'title': title, 'effects': [SEA]}, spares=spares)
        self.assertNotIn('Небо', self.saved.offers())
        self.assertEqual([(p.steps, p.more) for p in (wishes.change('пусть плывут облака', self.saved), wishes.change('пусть летят птицы', self.saved))],
                         [([], True), ([('plant', 'bird', 'пусть летят птицы')], False)])
        self.saved.grow('Птицы')
        self.assertIn('Радуга', self.saved.offers())                                   # место никуда не делось
        birds = scene.rows(scene.read(self.saved.html())[2], 2)[1]
        self.assertEqual([birds.getpixel((32, y))[0] for y in (5, 30)], [255, 0])


class Deaf(unittest.TestCase):
    def test_no_browser_is_left_to_the_chat(self):
        """Невидимый браузер взять неоткуда: просьбу поймёт чат, а программа не срывается."""
        with mock.patch.object(hear, 'checker', side_effect=Trouble('для проверки нужен Edge или Chrome')), self.assertLogs(hear.log, 'WARNING'):
            self.assertEqual(hear.Ear()('романтика'), [])


@unittest.skipUnless(EDGE, 'нужен Edge')
class Hearing(unittest.TestCase):
    """Настоящая модель в настоящем браузере."""

    def test_moods_and_seasons(self):
        with cdp.Browser(EDGE) as b, hear.Ear(b) as ear:
            for text, kind in (('хочу волшебства', 'star'), ('сделай романтично', 'heart'), ('что-то праздничное', 'confetti'), ('мистика', 'fog'), ('огоньки', 'spark'),
                               ('girl waves her hand', 'none'), ('поезд едет', 'none')):
                self.assertEqual(ear(text)[0][0], kind, text)
            self.assertAlmostEqual(sum(sure for _, sure in ear('осень')), 1, 5)


if __name__ == '__main__':
    unittest.main()
