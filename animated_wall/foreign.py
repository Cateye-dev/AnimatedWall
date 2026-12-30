"""Слова для поиска по чужим собраниям: их подписи по-английски, а человек может писать на своём языке.

Обычные для обоев слова знаем сами, по корням. Незнакомое спрашиваем у Википедии на этом языке: у её статьи есть ссылка
на такую же английскую.
"""
import re
from urllib.parse import urlencode

from . import lang

WIKI = 'https://ru.wikipedia.org/w/api.php?'
WIKI_DE = 'https://de.wikipedia.org/w/api.php?'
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

DE_EMPTY = re.compile(r'(?:in|im|am|an|auf|über|unter|bei|beim|mit|ohne|und|oder|aber|für|von|vom|zu|zum|zur|aus|durch|vor|hinter|neben|der|die|das|den|dem|des|ein|eine|einem|einen|einer|eines|sehr|schön\w*|hintergrund\w*|live-hintergrund\w*|bild\w*|foto\w*|desktop)')
DE_PHRASES = [(re.compile(rf'\b(?:{words})\b'), english) for words, english in (
    (r'polarlicht\w*|nordlicht\w*', 'aurora borealis'), (r'milchstraße', 'milky way'), (r'sternenhimmel|sternennacht', 'starry sky'),
    (r'fallende blätter|herbstblätter|laubfall', 'falling leaves'), (r'unterwasser\w*|unter wasser', 'underwater'), (r'stadt bei nacht|nächtliche stadt', 'city night'),
    (r'kirschblüte\w*', 'cherry blossom'), (r'sonnenaufgang', 'sunrise'), (r'sonnenuntergang', 'sunset'), (r'vollmond', 'full moon'),
    (r'bergsee\w*', 'mountain lake'), (r'meeresküste', 'sea coast'), (r'altstadt', 'old town'), (r'raumschiff\w*', 'spaceship'),
    (r'blumenfeld\w*|blumenwiese\w*', 'flower field'), (r'herbstwald', 'autumn forest'), (r'winterwald', 'winter forest'), (r'sommerwiese', 'summer meadow'))]
DE_WORDS = [(re.compile(roots), english) for roots, english in (
    (r'see(?:n)?$', 'lake'), (r'stadt$|städte', 'city'), (r'berg(?:e|en)?$', 'mountains'), (r'meer(?:es)?$', 'sea'), (r'ozean', 'ocean'), (r'strand|strände', 'beach'), (r'küste', 'coast'), (r'insel', 'island'),
    (r'fluss|flüsse', 'river'), (r'wasserfall|wasserfälle', 'waterfall'), (r'bach$|bäche', 'stream'), (r'teich', 'pond'), (r'wellen?', 'waves'), (r'wasser', 'water'), (r'sumpf', 'swamp'), (r'wald$|wälder', 'forest'),
    (r'dschungel', 'jungle'), (r'dorf|dörfer', 'village'), (r'bäume|baum$', 'trees'), (r'birke', 'birch'), (r'kiefern|tannen|nadelwald', 'pine forest'), (r'feld$|felder', 'field'), (r'wiese', 'meadow'), (r'gras$', 'grass'), (r'garten|gärten', 'garden'),
    (r'blume', 'flowers'), (r'rose(?:n)?$', 'roses'), (r'tulpe', 'tulips'), (r'lavendel', 'lavender'), (r'sonnenblume', 'sunflowers'), (r'blätter|laub$', 'leaves'), (r'morgen(?:dämmerung)?$', 'morning'), (r'abend', 'evening'), (r'nacht|nächte', 'night'),
    (r'stern(?:e|en)?$', 'stars'), (r'himmel', 'sky'), (r'wolke', 'clouds'), (r'gewitterwolke', 'storm clouds'), (r'nebel$', 'fog'), (r'regen$', 'rain'), (r'gewitter|blitz', 'lightning'), (r'sturm|stürme', 'storm'), (r'regenbogen', 'rainbow'),
    (r'schnee', 'snow'), (r'schneesturm', 'blizzard'), (r'eis$|eisig', 'ice'), (r'winter', 'winter'), (r'frühling', 'spring'), (r'sommer', 'summer'), (r'herbst', 'autumn'), (r'mond$', 'moon'), (r'sonne$', 'sun'), (r'weltraum|weltall', 'space'),
    (r'galaxie', 'galaxy'), (r'nebelwolke|sternennebel', 'nebula'), (r'planet', 'planet'), (r'erde$', 'earth'), (r'komet', 'comet'), (r'rakete', 'rocket'), (r'vulkan', 'volcano'), (r'wüste', 'desert'), (r'düne', 'dunes'), (r'schlucht', 'canyon'), (r'höhle', 'cave'),
    (r'klippe|felsen', 'cliffs'), (r'tal$|täler', 'valley'), (r'hügel', 'hills'), (r'landschaft', 'landscape'), (r'natur$', 'nature'), (r'straße', 'street'), (r'brücke', 'bridge'), (r'haus$|häuser', 'house'), (r'wolkenkratzer', 'skyscrapers'),
    (r'burg(?:en)?$|schloss|schlösser', 'castle'), (r'leuchtturm|leuchttürme', 'lighthouse'), (r'palast|paläste', 'palace'), (r'kirche|kathedrale|dom$', 'church'), (r'turm$|türme', 'tower'), (r'hafen|häfen', 'harbor'),
    (r'zug$|züge', 'train'), (r'auto(?:s)?$', 'car'), (r'motorrad', 'motorcycle'), (r'segelschiff|schiff(?:e)?$', 'sailing ship'), (r'boot(?:e)?$', 'boat'), (r'flugzeug', 'airplane'), (r'zimmer|innenraum', 'cozy room'), (r'kamin', 'fireplace'),
    (r'lagerfeuer', 'campfire'), (r'lichter', 'lights'), (r'feuer$|flamme', 'fire'), (r'kerze', 'candles'), (r'laterne', 'lantern'), (r'fenster', 'window'), (r'kaffee', 'coffee'), (r'bibliothek', 'library'), (r'bücher|buch$', 'books'),
    (r'zukunft|futuristisch', 'futuristic city'), (r'drache', 'dragon'), (r'abstrakt', 'abstract'), (r'muster', 'pattern'), (r'farbverlauf', 'gradient'), (r'schwarz', 'black'), (r'weiß', 'white'), (r'rot(?:e|es|en|er)?$', 'red'),
    (r'blau', 'blue'), (r'grün', 'green'), (r'gelb', 'yellow'), (r'lila|violett', 'purple'), (r'rosa$', 'pink'), (r'golden', 'golden'), (r'dunkel', 'dark'), (r'alt(?:e|es|en|er)?$', 'old'), (r'verlassen', 'abandoned'), (r'ruhig', 'calm'), (r'gemütlich', 'cozy'), (r'neblig', 'foggy'),
    (r'italien', 'italy'), (r'venedig', 'venice'), (r'frankreich', 'france'), (r'norwegen', 'norway'), (r'island$', 'iceland'), (r'schweiz', 'switzerland'), (r'alpen', 'alps'), (r'deutschland', 'germany'), (r'österreich', 'austria'),
    (r'katze', 'cat'), (r'hund(?:e)?$', 'dog'), (r'wolf|wölfe', 'wolf'), (r'fuchs|füchse', 'fox'), (r'bär(?:en)?$', 'bear'), (r'hirsch|reh', 'deer'), (r'pferd', 'horses'), (r'vögel|vogel', 'birds'), (r'eule', 'owl'), (r'fisch', 'fish'),
    (r'qualle', 'jellyfish'), (r'delfin', 'dolphin'), (r'wal(?:e)?$', 'whale'), (r'schildkröte', 'turtle'), (r'korallenriff', 'coral reef'), (r'schmetterling', 'butterfly'), (r'löwe', 'lion'),
    (r'malerei|gemälde', 'painting'), (r'aquarell', 'watercolor'), (r'weihnachten', 'christmas'), (r'weihnachtsbaum|tannenbaum', 'christmas tree'))]


def english(text, ask):
    """Эти же слова по-английски. ask(адрес): ответ Википедии, спросим её только о незнакомом слове."""
    text = ' '.join(text.split())
    if RUSSIAN.search(text):
        return _translate(text.lower().replace('ё', 'е'), PHRASES, WORDS, EMPTY, ask, WIKI, RUSSIAN, DESCRIBES)
    if lang.now == 'de':
        return _translate_de(text.lower(), ask)
    return text


def _translate(left, phrases, words, empty, ask, wiki_url, native, describes):
    out = []
    for pattern, meaning in phrases:
        for m in pattern.finditer(left):
            out.append((m.start(), meaning))
        left = pattern.sub(lambda m: ' ' * len(m[0]), left)
    strange = []
    for m in re.finditer(r"[\w'-]+", left):
        found = known(m[0], words)
        if not native.search(m[0]) or found:
            out.append((m.start(), found or m[0]))
        elif not empty.fullmatch(m[0]):
            strange.append(m)
    for m in strange:                                  # прилагательное без своей статьи только собьёт поиск, но если других слов нет, спросим и о нём
        if not describes.search(m[0]) or not out:
            out.append((m.start(), wiki(m[0], ask, wiki_url)))
    return ' '.join(dict.fromkeys(' '.join(meaning for _, meaning in sorted(out) if meaning).split())) or ' '.join(m[0] for m in strange)      # никто их не знает: ищем как есть


def _translate_de(left, ask):
    out = []
    for pattern, meaning in DE_PHRASES:
        for m in pattern.finditer(left):
            out.append((m.start(), meaning))
        left = pattern.sub(lambda m: ' ' * len(m[0]), left)
    strange = []
    for m in re.finditer(r"[\w'-]+", left):
        found = known(m[0], DE_WORDS)
        if found:
            out.append((m.start(), found))
        elif not DE_EMPTY.fullmatch(m[0]):
            strange.append(m)
    for m in strange:
        out.append((m.start(), wiki(m[0], ask, WIKI_DE) or m[0]))
    return ' '.join(dict.fromkeys(' '.join(meaning for _, meaning in sorted(out) if meaning).split())) or ' '.join(m[0] for m in strange)


def known(word, words=WORDS):
    return next((meaning for roots, meaning in words if roots.match(word)), '')


def wiki(word, ask, base=WIKI):
    """Как это слово зовут в английской Википедии. Статьи с таким названием нет: ищем похожую. Не нашлось: пусто."""
    for how in ({'titles': word, 'redirects': 1}, {'generator': 'search', 'gsrsearch': word, 'gsrlimit': 1}):
        answer = ask(base + urlencode({'action': 'query', 'format': 'json', 'formatversion': 2, **how, 'prop': 'langlinks', 'lllang': 'en'}))
        for page in answer.get('query', {}).get('pages', []):
            for link in page.get('langlinks', []):
                return re.sub(r'\s*\(.*', '', link.get('title', '')).lower()
    return ''
