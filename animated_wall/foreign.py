"""Слова для поиска по чужим собраниям: их подписи по-английски, а человек пишет на своём языке.

Обычные для обоев слова знаем сами: русские здесь, по корням, остальные в glossary.py. Незнакомое спрашиваем у Википедии на этом
же языке: у её статьи есть ссылка на такую же английскую.
"""
import re
from urllib.parse import urlencode

from . import glossary

WIKI = 'https://{}.wikipedia.org/w/api.php?'
RUSSIAN = re.compile('[а-яё]', re.I)
EMPTY = re.compile(r'(?:в|во|на|над|под|с|со|и|или|а|но|у|к|ко|по|из|за|для|до|от|об|о|не|без|где|как|чтобы|был[аои]?|есть|очень|мне|мой|мо[её]|хочу|найди|покажи|покажите|дай|нужн\w+|люб\w+|какой-\w+|какие-\w+|что-\w+|врем\w+|сам\w{0,3}|'
                   r'обо[ие]\w*|картин(?:к\w+|а|у)|фон\w{0,2}|фото\w*|заставк\w+|рабоч\w+|стол\w{0,2}|красив\w+|крут\w+|классн\w+|живы?е)')
DESCRIBES = re.compile(r'(?:ый|ий|ой|ая|яя|ое|ее|ые|ие|ого|его|ых|их|ую|юю|ым|им|ыми|ими)$')
PHRASES = [(re.compile(rf'\b(?:{words})\b'), english) for words, english in (
    (r'северн\w+ сияни\w+|полярн\w+ сияни\w+', 'aurora borealis'), (r'млечн\w+ пут\w+', 'milky way'), (r'звездн\w+ (?:неб\w+|ноч\w+)', 'starry sky'),
    (r'падающ\w+ лист\w+|листопад\w*', 'falling leaves'), (r'подводн\w+ мир\w*|под водой', 'underwater'), (r'ночн\w+ город\w*', 'city night'), (r'цветущ\w+ (?:вишн|сакур)\w+', 'cherry blossom'),
    (r'рабоч\w+ стол\w*', ''), (r'восход\w* солнц\w+', 'sunrise'), (r'заход\w* солнц\w+', 'sunset'), (r'полн\w+ лун\w+|полнолуни\w+', 'full moon'), (r'нов\w+ год\w*', 'christmas'),
    (r'горн\w+ озер\w+', 'mountain lake'), (r'морск\w+ бере\w+', 'sea coast'), (r'стар\w+ город\w*', 'old town'), (r'космическ\w+ корабл\w+', 'spaceship'), (r'поле цветов', 'flower field'),
    (r'осенн\w+ лес\w*', 'autumn forest'), (r'зимн\w+ лес\w*', 'winter forest'), (r'летн\w+ луг\w*', 'summer meadow'), (r'больш\w+ каньон\w*', 'grand canyon'))]
WORDS = [(re.compile(roots), english) for roots, english in (
    ('озер', 'lake'), ('город', 'city'), ('горн|гор(?:а|ы|у|е|ой|ам|ах|ами)?$', 'mountains'), ('мор(?:е|я|ю|ем|ск|ями|ях)', 'sea'), ('океан', 'ocean'), ('пляж', 'beach'), ('берег|побереж', 'coast'), ('остров', 'island'),
    ('рек(?:а|и|у|е|ой|ах)?$|речн|речк', 'river'), ('водопад', 'waterfall'), ('ручь?[ей]', 'stream'), ('пруд', 'pond'), ('волн', 'waves'), ('вод(?:а|ы|у|е|ой|н)', 'water'), ('болот', 'swamp'), ('лесн|лес(?:а|у|ом|ов|е)?$', 'forest'),
    ('джунгл', 'jungle'), ('деревн|деревен|село$', 'village'), ('деревян', 'wooden'), ('дерев', 'trees'), ('березн?|берез', 'birch'), ('сосн|елк|ели$|ель$|хво', 'pine forest'), ('пол(?:е|я|ю|ем|ях|ей)$', 'field'), ('луг', 'meadow'), ('трав', 'grass'), ('сад(?:а|у|ом|ы|е|ов)?$', 'garden'),
    ('парк', 'park'), ('цвет(?:ы|ок|ов|ами|ник|ущ|ет)', 'flowers'), ('роз(?:а|ы|у|е|ой)?$', 'roses'), ('тюльпан', 'tulips'), ('лаванд', 'lavender'), ('подсолн', 'sunflowers'), ('сакур|вишн', 'cherry blossom'), ('лотос', 'lotus'),
    ('лист(?:ья|ьев|в|ь)', 'leaves'), ('закат', 'sunset'), ('рассвет', 'sunrise'), ('утр', 'morning'), ('вечер', 'evening'), ('ноч', 'night'), ('звезд', 'stars'), ('неб', 'sky'), ('облак|облач', 'clouds'), ('туч', 'storm clouds'),
    ('туман(?!но)', 'fog'), ('дожд|ливен', 'rain'), ('гроз|молни', 'lightning'), ('шторм|буря', 'storm'), ('радуг', 'rainbow'), ('снег|снеж', 'snow'), ('метел|вьюг', 'blizzard'), ('лед(?:$|ян|ник|ни)|льд', 'ice'), ('зим', 'winter'), ('весн|весен', 'spring'),
    ('лет(?:о|а|ом|н)', 'summer'), ('осен', 'autumn'), ('сияни', 'aurora borealis'), ('лун(?:а|ы|у|е|ой|н)', 'moon'), ('солн', 'sun'), ('космос|косми|вселен', 'space'), ('галактик', 'galaxy'), ('туманност', 'nebula'), ('планет', 'planet'),
    ('земл', 'earth'), ('марс', 'mars'), ('сатурн', 'saturn'), ('комет', 'comet'), ('астрон', 'astronomy'), ('ракет', 'rocket'), ('вулкан', 'volcano'), ('пустын', 'desert'), ('дюн', 'dunes'), ('каньон', 'canyon'), ('пещер', 'cave'),
    ('скал', 'cliffs'), ('утес', 'cliff'), ('долин', 'valley'), ('холм', 'hills'), ('пейзаж', 'landscape'), ('природ', 'nature'), ('улиц|улоч', 'street'), ('мост', 'bridge'), ('дом(?:а|ик|у|ом|ов)?$', 'house'), ('небоскреб', 'skyscrapers'),
    ('замок|замк', 'castle'), ('маяк', 'lighthouse'), ('дворец|дворц', 'palace'), ('храм|церк|церкв|собор', 'church'), ('башн', 'tower'), ('порт|гаван|причал|пристан', 'harbor'), ('площад', 'square'), ('метро', 'subway'),
    ('дорог', 'road'), ('поезд', 'train'), ('машин|автомоб', 'car'), ('мотоцикл', 'motorcycle'), ('корабл|парусн', 'sailing ship'), ('лодк|лодо', 'boat'), ('самолет', 'airplane'), ('комнат|интерьер', 'cozy room'), ('камин', 'fireplace'),
    ('костер|костр', 'campfire'), ('огни|огней|огоньк', 'lights'), ('огонь|огня|огне|пламя|пламен', 'fire'), ('свеч', 'candles'), ('фонар', 'lantern'), ('окн|окон', 'window'), ('кафе$', 'cafe'), ('кофе|кофейн', 'coffee'), ('библиотек', 'library'),
    ('книг', 'books'), ('неон', 'neon'), ('киберпанк', 'cyberpunk'), ('будущ|футур', 'futuristic city'), ('аниме', 'anime'), ('фэнтези|фентези', 'fantasy'), ('волшеб|магич|сказ', 'fantasy'), ('дракон', 'dragon'), ('ретро', 'retro'), ('пиксел', 'pixel art'),
    ('абстрак', 'abstract'), ('узор', 'pattern'), ('градиент', 'gradient'), ('минимал', 'minimalism'), ('черн', 'black'), ('бел(?:ы|ая|ое|о)', 'white'), ('красн', 'red'), ('син(?:и|я|е)', 'blue'), ('голуб', 'blue'), ('зелен', 'green'),
    ('желт', 'yellow'), ('оранж', 'orange'), ('фиолет|сирен', 'purple'), ('розов', 'pink'), ('золот', 'golden'), ('темн', 'dark'), ('стар(?:ы|ая|ое|ин)', 'old'), ('нов(?:ы|ая|ое)', 'new'), ('древн', 'ancient'), ('заброш', 'abandoned'), ('светл', 'bright'), ('тих|спокой', 'calm'), ('уют', 'cozy'), ('пустой|пустын', 'empty'), ('туманн', 'foggy'),
    ('япон', 'japan'), ('токио', 'tokyo'), ('кита(?:й|я|е)', 'china'), ('итали', 'italy'), ('венеци', 'venice'), ('париж', 'paris'), ('франци', 'france'), ('лондон', 'london'), ('нью-йорк', 'new york'), ('норвеги', 'norway'), ('исланди', 'iceland'),
    ('швейцар', 'switzerland'), ('альп', 'alps'), ('росси', 'russia'), ('москв|москов', 'moscow'), ('петербург|питер', 'saint petersburg'), ('байкал', 'baikal'), ('кавказ', 'caucasus'), ('алта', 'altai'), ('карел', 'karelia'), ('камчат', 'kamchatka'),
    ('кот(?:а|у|ом|ы|ик|ен|ят|ов)?$|кошк|кошек|котен|котят', 'cat'), ('собак|щен', 'dog'), ('волк|волч', 'wolf'), ('лис(?:а|ы|иц|ен)', 'fox'), ('медвед', 'bear'), ('олен', 'deer'), ('лошад|кон(?:ь|и|ей)$', 'horses'), ('птиц', 'birds'),
    ('сов(?:а|ы)$', 'owl'), ('рыб', 'fish'), ('медуз', 'jellyfish'), ('дельфин', 'dolphin'), ('кит(?:ы|а)?$', 'whale'), ('черепах', 'turtle'), ('коралл|риф', 'coral reef'), ('бабоч', 'butterfly'), ('тигр', 'tiger'), ('лев$|льв', 'lion'),
    ('живопис|холст', 'painting'), ('импрессион', 'impressionism'), ('акварел', 'watercolor'), ('айвазов', 'aivazovsky'), ('левитан', 'levitan'), ('шишкин', 'shishkin'), ('моне$', 'monet'), ('ван$|гог', 'van gogh'), ('рождеств', 'christmas'), ('елочн|елка', 'christmas tree'))]


def english(text, ask):
    """Эти же слова по-английски. ask(адрес): ответ Википедии, спросим её только о незнакомом слове."""
    text = ' '.join(text.split())
    if not RUSSIAN.search(text):
        return glossary.english(text, lambda word: wiki(word, ask, glossary.code()))
    left, out = text.lower().replace('ё', 'е'), []
    for words, meaning in PHRASES:
        for m in words.finditer(left):
            out.append((m.start(), meaning))
        left = words.sub(lambda m: ' ' * len(m[0]), left)
    strange = []
    for m in re.finditer(r"[\w'-]+", left):
        if not RUSSIAN.search(m[0]) or known(m[0]):
            out.append((m.start(), known(m[0]) or m[0]))
        elif not EMPTY.fullmatch(m[0]):
            strange.append(m)
    for m in strange:                                  # прилагательное без своей статьи только собьёт поиск, но если других слов нет, спросим и о нём
        if not DESCRIBES.search(m[0]) or not out:
            out.append((m.start(), wiki(m[0], ask)))
    return ' '.join(dict.fromkeys(' '.join(meaning for _, meaning in sorted(out) if meaning).split())) or ' '.join(m[0] for m in strange)      # никто их не знает: ищем как есть


def known(word):
    return next((meaning for roots, meaning in WORDS if roots.match(word)), '')


def wiki(word, ask, where='ru'):
    """Как это слово зовут в английской Википедии. Статьи с таким названием нет: ищем похожую. Не нашлось: пусто."""
    for how in ({'titles': word, 'redirects': 1}, {'generator': 'search', 'gsrsearch': word, 'gsrlimit': 1}):
        answer = ask(WIKI.format(where) + urlencode({'action': 'query', 'format': 'json', 'formatversion': 2, **how, 'prop': 'langlinks', 'lllang': 'en'}))
        for page in answer.get('query', {}).get('pages', []):
            for link in page.get('langlinks', []):
                return re.sub(r'\s*\(.*', '', link.get('title', '')).lower()
    return ''
