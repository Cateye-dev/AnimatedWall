"""Просьбы и поиск на остальных тринадцати языках: то же самое, что по-русски, и ничего лишнего."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from animated_wall import foreign, glossary, lang, things, wishes, workshop
from tests.test_wishes import SEA, SKY, Ready, says

PACKAGE = Path(lang.__file__).parent
ABROAD = [code for code in lang.LANGUAGES if code not in ('ru', 'en')]
FX = [{'type': kind, 'name': kind} for kind in ('snow', 'rain', 'fog')]      # это программа умеет добавить на любую картинку

SAID = {                                               # как говорят люди: (без дождя, без дождя иначе, лепестки без снега, снег над озером, не так быстро, слишком быстро, красные бабочки, оживи картинку)
    'de': ('Regen entfernen', 'Mach den Regen weg', 'Blütenblätter ohne Schnee', 'Schnee über dem See', 'nicht so schnell', 'viel zu schnell', 'rote Schmetterlinge', 'belebe das Bild'),
    'es': ('quita la lluvia', 'sin lluvia', 'pétalos sin nieve', 'nieve sobre el lago', 'no tan rápido', 'demasiado rápido', 'mariposas rojas', 'anima la imagen'),
    'fr': ('enlève la pluie', 'sans pluie', 'des pétales sans neige', 'de la neige sur le lac', 'pas si vite', 'trop vite', 'papillons rouges', 'anime l’image'),
    'id': ('hilangkan hujan', 'tanpa hujan', 'kelopak tanpa salju', 'salju di atas danau', 'jangan terlalu cepat', 'terlalu cepat', 'kupu-kupu merah', 'hidupkan gambar'),
    'pl': ('usuń deszcz', 'bez deszczu', 'płatki bez śniegu', 'śnieg nad jeziorem', 'nie tak szybko', 'za szybko', 'czerwone motyle', 'ożyw obraz'),
    'pt-BR': ('tire a chuva', 'sem chuva', 'pétalas sem neve', 'neve sobre o lago', 'não tão rápido', 'rápido demais', 'borboletas vermelhas', 'anime a imagem'),
    'vi': ('bỏ mưa', 'không có mưa', 'cánh hoa không có tuyết', 'tuyết trên hồ', 'đừng nhanh thế', 'nhanh quá', 'bướm đỏ', 'làm sống động bức ảnh'),
    'tr': ('yağmuru kaldır', 'yağmur olmasın', 'kar olmadan çiçek yaprakları', 'gölün üzerinde kar', 'o kadar hızlı değil', 'çok hızlı', 'kırmızı kelebekler', 'resmi canlandır'),
    'cs': ('odstraň déšť', 'bez deště', 'okvětní lístky bez sněhu', 'sníh nad jezerem', 'ne tak rychle', 'příliš rychle', 'červení motýli', 'oživ obrázek'),
    'ja': ('雨を消して', '雨なし', '雪なしで花びら', '湖に雪', 'そんなに速くしないで', '速すぎる', '赤い蝶', '画像を動かして'),
    'ko': ('비를 없애 줘', '비 없이', '눈 없이 꽃잎', '호수 위에 눈', '그렇게 빠르지 않게', '너무 빨라요', '빨간 나비', '그림을 움직이게 해줘'),
    'zh-CN': ('去掉雨', '不要下雨', '花瓣，不要雪', '湖上飘雪', '不要那么快', '太快了', '红色蝴蝶', '让图片动起来'),
    'zh-TW': ('去掉雨', '不要下雨', '花瓣，不要雪', '湖上飄雪', '不要那麼快', '太快了', '紅色蝴蝶', '讓圖片動起來')}
GARLANDS = {                                           # (убери гирлянду, убери лампу)
    'de': ('Lichterkette entfernen', 'Lampe entfernen'), 'es': ('quita la guirnalda', 'quita la lámpara'), 'fr': ('enlève la guirlande', 'enlève la lampe'),
    'id': ('hilangkan lampu hias', 'hilangkan lampu'), 'pl': ('usuń girlandę', 'usuń lampę'), 'pt-BR': ('tire a guirlanda', 'tire a lâmpada'),
    'vi': ('bỏ dây đèn nháy', 'bỏ đèn'), 'tr': ('ışık zincirini kaldır', 'lambayı kaldır'), 'cs': ('odstraň girlandu', 'odstraň lampu'),
    'ja': ('イルミネーションを消して', 'ランプを消して'), 'ko': ('꼬마전구를 없애 줘', '램프를 없애 줘'), 'zh-CN': ('去掉彩灯', '去掉灯'), 'zh-TW': ('去掉燈串', '去掉燈'),
    'en': ('remove the fairy lights', 'remove the lamp'), 'ru': ('убери гирлянду', 'убери лампу')}
STRANGERS = {                                          # кота, машину и человека двигает только чат
    'de': 'die Katze springt; ein Auto fährt; der Mann winkt; ein Kind läuft', 'es': 'el gato salta; un coche pasa; el hombre saluda; un niño corre', 'fr': 'le chat saute; une voiture roule; l’homme salue; un enfant court',
    'id': 'kucing melompat; mobil lewat; pria melambai; anak berlari', 'pl': 'kot skacze; jedzie samochód; mężczyzna macha; dziecko biegnie', 'pt-BR': 'o gato pula; o carro passa; o homem acena; uma criança corre',
    'vi': 'con mèo nhảy; ô tô chạy; người đàn ông vẫy tay; em bé chạy', 'tr': 'kedi zıplıyor; araba geçiyor; adam el sallıyor; çocuk koşuyor', 'cs': 'kočka skáče; jede auto; muž mává; dítě běží',
    'ja': '猫が跳ねる; 車が走る; 男性が手を振る; 子供が走る', 'ko': '고양이가 뛰어요; 자동차가 지나가요; 남자가 손을 흔들어요; 아이가 달려요', 'zh-CN': '猫在跳; 汽车开过; 男人挥手; 孩子在跑', 'zh-TW': '貓在跳; 汽車開過; 男人揮手; 孩子在跑'}


def silent(url):
    raise AssertionError('в Википедию незачем: ' + url)


@unittest.skipUnless(shutil.which('node'), 'нужен Node.js')
class Buttons(unittest.TestCase):
    """Что программа сама подсказывает написать, она обязана понять."""

    @classmethod
    def setUpClass(cls):
        text = (PACKAGE / 'window' / 'words.js').read_text(encoding='utf-8')
        words = json.loads(subprocess.run(['node'], input=text + ';process.stdout.write(JSON.stringify(WORDS))', capture_output=True, text=True, encoding='utf-8').stdout)
        cls.words = words | {code: file['window'] for code, file in lang.FILES.items()}

    def setUp(self):
        self.addCleanup(lang.use, 'ru')

    def both(self, text):
        """Что выйдет на картинке и в готовых обоях."""
        plan = wishes.grant(text, [SKY, SEA], FX)
        ready = Ready().plan(text)
        return (sorted(kind for kind, _ in plan.new), [e['type'] for e in plan.effects], len(plan.later), plan.more, plan.doubt,
                [step[:2] if step[0] == 'plant' else step for step in ready.steps], ready.more, len(ready.nowhere))

    def test_quick_wishes(self):
        for code in ABROAD:
            for (_, russian), (_, own) in zip(self.words['ru']['quickWishes'], self.words[code]['quickWishes'], strict=True):
                lang.use('ru')
                want = self.both(russian)
                lang.use(code)
                self.assertEqual(self.both(own), want, (code, own, glossary.wish(own).text))

    def test_examples(self):
        for code in ABROAD:
            lang.use('ru')
            want = self.both(self.words['ru']['wishPlain'])
            lang.use(code)
            self.assertEqual(self.both(self.words[code]['wishPlain']), want, code)
            self.assertEqual(set(foreign.english(self.words[code]['fWhat'], silent).split()), {'lake', 'sunrise', 'castle', 'mountains'}, code)
            for hint in (self.words[code]['cannot'], self.words[code]['noPlace'].replace('{what}', '')) if 'cannot' in self.words[code] else ():
                asked = re.search('[«“„‘「](.+?)[»”“’」]', hint)[1]
                self.assertEqual(self.both(asked)[0], ['petal'], (code, asked))


class Wishes(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lang.use, 'ru')

    def test_people_say_it_their_own_way(self):
        rain = {'type': 'rain', 'name': 'Rain'}
        for code in ABROAD:
            lang.use(code)
            no, no_too, petals, lake, slower, too_fast, red, alive = SAID[code]
            for text in (no, no_too):
                plan = wishes.grant(text, [SKY, rain], [])
                self.assertEqual((plan.refused, plan.more), (['Rain'], False), (code, text))
            plan = wishes.grant(petals, [SKY, SEA], FX)
            self.assertEqual(([kind for kind, _ in plan.new], [e['type'] for e in plan.effects], plan.more), (['petal'], ['clouds', 'water'], False), (code, petals))
            self.assertEqual([e['type'] for e in wishes.grant(lake, [SKY], FX).effects], ['clouds', 'snow'], (code, lake))
            self.assertFalse(wishes.grant(lake, [SKY], FX).more, (code, lake))         # озеро здесь только место
            for text in (slower, too_fast):
                self.assertEqual((Ready().plan(text).steps, Ready().plan(text).more), ([('put', 'speed', 0.7)], False), (code, text))
            (kind, words), = wishes.grant(red, [SKY], []).new
            self.assertEqual((kind, things.said(words, kind)), ('butterfly', {'color': '#E5383B'}), (code, red))
            self.assertTrue(wishes.just(alive), (code, alive))
            self.assertFalse(wishes.just(red), (code, red))
            for text in STRANGERS[code].split('; '):
                plan = wishes.grant(text, [SKY, SEA], FX)
                self.assertEqual((plan.more, plan.new, plan.later), (True, [], []), (code, text, glossary.wish(text).text))

    def test_garland_is_not_a_lamp(self):
        """«Убери гирлянду» выключает её, а лампа рядом горит дальше. И наоборот."""
        shown = [{'type': 'twinkle', 'kind': 'garland', 'name': 'Гирлянда'}, {'type': 'light', 'kind': 'lamp', 'name': 'Лампа'}]
        for code, (garland, lamp) in GARLANDS.items():
            with self.subTest(code):
                lang.use(code)
                self.assertEqual(wishes.grant(garland, shown, []).refused, ['Гирлянда'], garland)
                self.assertEqual(wishes.grant(lamp, shown, []).refused, ['Лампа'], lamp)

    def test_stand_still(self):
        """«Море не двигается»: волны выключить, остальное оставить."""
        for code, text in (('de', 'das Meer soll stillstehen'), ('es', 'el mar quieto'), ('pt-BR', 'o mar parado'), ('fr', 'la mer immobile'), ('pl', 'morze nieruchome'), ('cs', 'nehybné moře'), ('tr', 'deniz dursun'),
                           ('id', 'laut diam'), ('vi', 'biển đứng yên'), ('ja', '海を止めて'), ('ko', '바다는 가만히'), ('zh-CN', '海静止'), ('zh-TW', '海靜止')):
            lang.use(code)
            plan = wishes.grant(text, [SKY, SEA], FX)
            self.assertEqual((plan.refused, plan.more, plan.new), (['Море'], False, []), (code, glossary.wish(text).text))

    def test_own_words_come_back(self):
        """Что программа не сделала сама, она показывает словами человека, а не своим переводом."""
        lang.use('de')
        self.assertEqual(wishes.grant('Blütenblätter fallen, alles etwas langsamer', [SKY], []).later, ['alles etwas langsamer'])
        ear = says(dust=0.29, feather=0.17)
        self.assertEqual(wishes.grant('Romantik', [SKY], [], ear=ear).doubt, [])     # слова нет в словаре: модель его тоже не поймёт
        self.assertEqual(ear.asked, [])
        plan = wishes.grant('Winter, Nacht', [SKY], [], ear=ear)
        self.assertEqual((ear.asked, [words for words, _ in plan.doubt]), (['winter', 'night'], ['Winter', 'Nacht']))
        lang.use('ja')
        with mock.patch.object(wishes, 'possible', return_value=False):
            self.assertEqual(Ready().plan('赤い鳥').nowhere, ['赤い鳥'])

    def test_unknown_words_are_not_guessed(self):
        for code, text in (('id', 'jalan raya'), ('de', 'Rockstar'), ('fr', 'un raisin'), ('es', 'el rainbowista'), ('ja', '水族館'), ('zh-CN', '火锅'), ('tr', 'raylar')):
            lang.use(code)
            plan = wishes.grant(text, [SKY, SEA], FX)
            self.assertEqual((plan.new, [e['type'] for e in plan.effects], plan.more), ([], ['clouds', 'water'], True), (code, text))

    def test_other_languages_stay_understood(self):
        """Русскую и английскую просьбу программа понимает на любом языке, а русский и английский словарь не трогает."""
        for code in ABROAD:
            lang.use(code)
            for text in ('падают лепестки', 'falling petals', 'petals flying in the wind', 'more petals'):
                self.assertEqual([kind for kind, _ in wishes.grant(text, [SKY], []).new], ['petal'], (code, text))
        for code in ('ru', 'en'):
            lang.use(code)
            for text in ('a rock by the lake', 'mantelpiece', 'Regen', 'rot', 'snow links'):
                self.assertEqual(glossary.wish(text).text, text)
        self.assertEqual(wishes.named('a rock near the mantelpiece, bach is playing'), (set(), set()))

    def test_tables(self):
        for name in glossary.TABLES:
            seen = {}
            for line in glossary.TABLES[name].strip().splitlines():
                meaning, colon, words = line.partition(':')
                self.assertTrue(colon and words.strip(), (name, line))
                for word in words.split(','):
                    self.assertTrue(word.strip(), (name, line))
                    self.assertNotIn(word.strip(), seen, (name, line, seen.get(word.strip())))
                    seen[word.strip()] = meaning
                    self.assertEqual(glossary.plain(word.strip().replace('*', ''), name)[0], word.strip().replace('*', ''), (name, 'в словаре лежат уже без значков'))


class Search(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lang.use, 'ru')

    def test_known_words(self):
        for code, text, words in (('de', 'See bei Sonnenaufgang, Burg in den Bergen', 'lake sunrise castle mountains'), ('de', 'Polarlicht über einem Winterwald', 'aurora borealis winter forest'),
                                  ('de', 'Wolkenkratzer', 'skyscrapers'), ('es', 'gato en el tejado', 'cat roof'), ('fr', 'ciel étoilé', 'starry sky'), ('pl', 'zamek we mgle', 'castle fog'),
                                  ('ja', '夜の街', 'night city'), ('zh-TW', '雪山', 'mountains'), ('ko', '벚꽃', 'cherry blossom'), ('vi', 'mùa thu', 'autumn'), ('tr', 'gece şehir', 'night city'), ('de', 'lake at night', 'lake at night')):
            lang.use(code)
            self.assertEqual(foreign.english(text, silent), words, (code, text))

    def test_unknown_words_come_from_wikipedia(self):
        asked = []

        def ask(url):
            asked.append(url)
            return {'query': {'pages': [{'langlinks': [{'title': 'Eiffel Tower (Paris)'}]}]}}
        lang.use('fr')
        self.assertEqual(foreign.english('la Tour Eiffel la nuit', ask), 'tower eiffel night')
        self.assertTrue(asked[0].startswith('https://fr.wikipedia.org/w/api.php?'), asked)
        lang.use('pt-BR')
        foreign.english('Cristo Redentor', ask)
        self.assertTrue(asked[-1].startswith('https://pt.wikipedia.org/w/api.php?') and 'titles=Cristo+Redentor' in asked[-1], asked)
        foreign.english('Pão de Açúcar', ask)          # «de» внутри имени не разрывает его
        self.assertIn('titles=P%C3%A3o+de+A%C3%A7%C3%BAcar', asked[-1])
        lang.use('de')
        self.assertEqual(foreign.english('Neuschwanstein', lambda url: {}), 'Neuschwanstein')      # не знает никто: ищем как есть
        lang.use('tr')                                 # целиком такого имени нет: спрашиваем по слову
        alone = {'Kapadokya': 'Cappadocia', 'balonlar': 'Balloon'}
        self.assertEqual(foreign.english('Kapadokya balonlar', lambda url: {'query': {'pages': [{'langlinks': [{'title': t}]} for word, t in alone.items() if url.count('=' + word + '&')]}}), 'cappadocia balloon')

    def test_genres(self):
        for code, text, genre in (('de', 'Schnee über einem See bei Nacht', 'Landscape'), ('de', 'Gemütliches Zimmer mit Kamin', 'Relaxing'), ('de', 'Katze auf dem Dach', 'Animal'),
                                  ('es', 'Un castillo en la niebla', 'Medieval'), ('ja', '宇宙と銀河', 'Sci-Fi'), ('ko', '애니메이션 소녀', 'Anime'), ('zh-CN', '像素森林', 'Landscape'), ('fr', 'Rien du tout', 'Unspecified')):
            lang.use(code)
            self.assertEqual(workshop.guess(text), genre, (code, text))


if __name__ == '__main__':
    unittest.main()
