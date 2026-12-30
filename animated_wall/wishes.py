"""Что человек попросил словами из того, что программа умеет сама, без чата: дождь, снег, туман, лепестки, птицы, северное
сияние, а в готовых обоях ещё «быстрее», «ярче», «снега поменьше». Человек, которого она нашла на картинке, тоже её дело:
дыхание, взгляд, волосы.

Сначала ищем знакомые слова, по корням. Если их нет, спрашиваем маленькую модель (hear.py), на что это похоже: «романтика»
это сердечки, «осень» листья. Когда она не уверена, решает человек. Зверей, машины и всё, что человек делает руками, умеет
двигать только чат, поэтому здесь же видно, осталось ли в просьбе что-то ещё.
"""
import re
from dataclasses import dataclass, field

from . import things

KINDS = {name: re.compile(words, re.I) for name, words in {
    'rain': r'\bдожд|\bлив(?:ень|н)|\bморос|\brain|\bdrizzl|\bregen(?!bogen)|\bregn|\bniesel',
    'snow': r'\bснег(?!у\b|ов|ир)|\bснежин|\bметел|\bвьюг|\bпург|\bsnow(?!y|m[ae]n|-?cap)|\bblizzard|\bschnee|\bschnei',
    'stars': r'\bзв[её]зд(?!оч|опад)|\bstar(?:s|ry|lit)?\b|\bstern(?:e|en)?(?!schnupp|enstaub|chen|lein)\b|\bsternenhimmel',
    'fog': r'\bтуман|\bдымк|\bfog|\bmist|\bhaze|\bnebel|\bdunst',
    'glow': r'\bсветляч|\bпылин|\bfirefl|\bdust\b|\bglühwürm|\bstaub\b',
    'water': r'\bвод[аеуыо]|\bмор[еяю]|\bозер|\bреч?к|\bрек[аеиу]|\bволн|\bприбо|\bруч(?:ей|ь)|\bводопад|\bряб(?:ь|и)|\bwater|\bsea\b|\bocean|\blake|\briver|\bwave(?!s? (?:his|her|its|their|a)\b)|\bstream'
             r'|\bwasser|\bmeer\b|\bozean|\bbergsee|(?-i:\bSee\b)|\bfluss|\bfl[uü]ss|\bwellen?\b|\bbach\b|\bwasserfall',
    'clouds': r'\bнеб[аоеу]|\bоблак|\bтуч|\bsky|\bcloud|\bhimmel|\bwolke',
    'fire': r'\bог(?:онь\b|ня|не(?!й|нн))|\bкост[её]?р|\bкамин|\bплам|\bуг(?:л(?:и|ей|ях)\b|оль)|\bлав(?:[аеуы]|ой)\b|\bfire(?!f|w)|\bflame|\blava\b'
            r'|\bfeuer|\bflamme|\bkamin|\blagerfeuer|\bglut\b',
    'light': r'\bламп|\bсвеч|\bфонар|\bлун[аеуы]|\bсолнц|\bгирлянд|\bсвет(?:а|ом|у|ит|ят|ить)?\b|\blamp|\bcandle|\blantern|\bmoon|\bsun\b|\blight'
             r'|\bkerze|\blaterne|\bmond\b|\bsonne\b|\blicht(?:er|erkette)?\b',
    'twinkle': r'\bок(?:на|нах|ошк)|\bгород|\bwindow|\bcity|\bfenster|\bstadt',
    'sway': r'\bвет(?:ер|р)|\bwind(?!ow)',
    'branch': r'\bвет(?:к|в)|\bлист(?:ья|в)|\bтрав|\bдерев|\bфлаг|\bштор|\bзанавес|\bbranch|\bleaves|\bgrass|\btree|\bflag|\bcurtain'
              r'|\bzweig|\b[aä]ste?\b|\bbl[aä]tter\b|\bgras\b|\bbaum|\bb[aä]ume|\bflagge|\bfahne|\bvorh[aä]ng|\bgardine',
    'hair': r'\bволос|\bпряд[ьи]|\bлокон|\bч[её]лк|\bприч[её]ск|\bкос(?:а|ы|ички)\b|\bhair|\bbraid|\bhaar|\bstr[aä]hne|\blocke|\bzopf',
    'cloth': r'\bодежд|\bплать|\bплащ|\bткан|\bюбк|\bнакидк|\bшарф|\bрукав|\bcloth|\bdress|\bcape|\bcloak|\bskirt|\bscarf|\bsleeve'
             r'|\bkleid|\bmantel|\bumhang|\brock\b|\bschal\b|\b[aä]rmel',
    'breath': r'\bды[шх]|\bвздох|\bвздых|\bвдох(?!н)|\bbreath(?!tak)|\batme|\batmung|\batem\b',
    'blink': r'\bморг|\bblink|\bblinzel',
    'gaze': r'\bвзгля[дн]|\b(?:по)?смотр(?:ит|ят|ел[аи]?|еть)\b|\bгляд(?:ит|ят|ел|я)|\bслед(?:и|ит|ят|ил[аи]?|ить|ящ\w+)\b|\bглаз\w*\W+(?:\w+\W+)?(?:двига|бега|движ)|\b(?:двига|бега|вод)\w*\W+(?:\w+\W+)?глаз'
            r'|\bgaze|\blook(?:s|ing)?\W+at|\beyes?\W+(?:\w+\W+)?(?:follow|mov|track)|\b(?:follow|watch)\w*\W+(?:the\W+)?(?:mouse|cursor)'
            r'|\bblick\w*\W+(?:folgt|zur|auf)|\baugen\W+(?:\w+\W+)?(?:folgen|beweg|maus)|\bfolg\w*\W+(?:der\W+)?(?:maus|cursor)',
    'smoke': r'\bпар\b|\bпара\b|\bдым(?!к)|\bsteam|\bsmoke|\bdampf|\brauch\b',
    'rays': r'\bлуч|\bray|\bbeam|\bstrahl|\blichtstrahl',
    'lightning': r'\bмолни|\bгроз[аеуы]|\blightning|\bthunder|\bblitz|\bgewitter|\bdonner',
}.items()}
NOT = re.compile(r'(?:\b(?:без|не|нет|убери|убрать|no|not|without|remove|ohne|kein|keine|keinen|nicht|entfern\w*)\W+(?:\w+\W+)?)$', re.I)      # «без дождя», «no more rain»
STILL = re.compile(r'\w*\W+(?:\w+\W+){0,2}?(?:не\W+(?:\w+\W+)?(?:двиг|движ|шевел|кача|колы|развев|морга|дыш|лет|пада|ид[её]т|плы|теч|мерца|гор|нуж|надо)|неподвижн|замер|застыл'
                   r'|(?:not|(?:do|does|should)n.?t|never)\W+(?:move|sway|blink|fly|fall|flow)|(?:stay|stand|be)s?\W+still'
                   r'|nicht\W+(?:\w+\W+)?(?:beweg|wehen|blinzel|flieg|fall|flie[ßs]|zieh|schwank)|still\W*bleib|unbeweglich)', re.I)      # «волосы пусть не шевелятся»
PARTS = re.compile(r'([,.;:!?\n]+|\s(?:и|а|но|and|but|with|und|aber|mit)\s)', re.I)

# «светлячки над травой», «туман по тихой реке»: трава и река здесь только место, двигать их не просили
PLACE = ('water', 'clouds', 'stars', 'fire', 'light', 'twinkle', 'sway', 'branch')
THERE = re.compile(r'\b(?:в|во|на|по|из|от|до|для|вокруг|возле|около|мимо|сквозь|среди|у)\W+(?:\w+(?:[оеыи]м|[оеё]й|[ую]ю|[ыи]х|[ое]го|[ое]му|[ыи]е|[ыи]й|[ое]е|ая|яя)\W+)?$'
                   r'|\b(?:over|on|in|at|above|under|among|around|near|from|through|behind)\W+(?:(?:the|a|an|my|this)\W+)?(?:\w+\W+)?$'
                   r'|\b(?:über|auf|im|ins|unter|zwischen|hinter|vor|neben|durch|beim)\W+(?:(?:dem|der|den|des|einem|einer)\W+)?(?:\w+\W+)?$', re.I)
ABOVE = re.compile(r'\b(?:над|под|перед|за|между|рядом с)\W+(?:\w+\W+)?$', re.I)
ABOVE_WHAT = re.compile(r'\w*(?:[оеё]м|[оеё]й|ью|[аяыи]ми)\b')      # «над водой», но «над водой туман»: туман это уже не место

# зверей, машины и вещи двигать умеет только чат. Людей тоже, если просят не о том, что программа у них нашла (BODY)
OTHERS = re.compile(r"""\b(?:
    кот(?:а|у|ом|ы|ов|ик\w*|[её]н\w*|ят\w*)?\b | кош[кеч] | собак | собач | щен(?:ок|к|я) | п[её]с(?:ик)?\b | пс(?:а|ы|у|ом)\b | волк | волч | лис(?:а|ы|у|е|ой|иц\w*|[её]н\w*|ичк\w*)\b | медвед |
    зай[цкч] | заяц | кроли[кч] | олен | лошад | кон(?:ь|и|я|ей|ём)\b | дракон | единорог | тигр | лев\b | льв | слон | обезьян | бел(?:к[аиу]|оч)\w* | [её]жик | рыб | акул | дельфин |
    кит(?:ы|а)?\b | медуз | осьминог | пч[её]л | мух[аиу]?\b | жук | паук | пау(?:ки|чок) | стрекоз | зме[яию] | лягуш | черепах | сов[аыу]\b | животн | звер(?!об) | питом |
    машин | автомоб | автобус | грузовик | трамва | поезд(?!к) | электрич | паровоз | мотоцикл | велосипед | самол[её]т | вертол[её]т | дрон(?!т) | дирижабл | воздушн\w+\ шар | ракет(?!к) | звездол[её]т |
    корабл | лодк | лодоч | яхт | парусник | катер(?:а|ом)?\b | танк(?:и|а|ом)?\b | тарелк | нло\b | робот | двер[ьи]\b | часы\b | часов\b | мельниц | карусел | качел(?:и|ь)\b | колес(?:о|а)\b |
    cats?\b | kitten | dogs?\b | pupp(?:y|ies) | wol(?:f|ves)\b | fox | bears?\b | rabbit | deer\b | horse | dragon(?!fl) | unicorn | fish(?:es)?\b | dolphin | whale | bees?\b | animal |
    cars?\b | bus(?:es)?\b | truck | trains?\b | (?:air)?planes?\b | helicopter | rocket | space\ ?ship | ships?\b | boats?\b | robot | doors?\b | clocks?\b | windmill |
    katzen?\b | k[aä]tzchen | hunde?\b | welpen?\b | w[oö]lfe?\b | f[uü]chse?\b | b[aä]ren?\b | hasen?\b | kaninchen | hirsche?\b | pferde?\b | drachen?\b | einhorn | fische?\b | delfine?\b | wale?\b | bienen?\b | tiere?\b |
    autos?\b | lkw\b | z[uü]ge?\b | zug\b | flugzeuge?\b | hubschrauber | raketen?\b | raumschiff | schiffe?\b | boote?\b | roboter | t[uü]ren?\b | uhren?\b | windm[uü]hl )""", re.I | re.X)
PEOPLE = re.compile(r"""\b(?:
    люд(?:и|ей|ям|ьми|ях)\b | человек | человеч | девуш | девоч | девчон | женщин | мужчин | мальчи | пар(?:ень|ня|ни|ню|нем)\b | реб[её]н | дет(?:и|ей|ям)\b | малыш | бабушк | дедушк | геро[йияе]\w{0,3}\b |
    персонаж | толп[аыу]\b | прохож | воин(?!а\b|ы\b) | рыцар | самура | принцесс | ведьм | демон | лиц(?:о|а|е|у)\b | глаз(?:а|ам|ами|ки)?\b |
    people | person | (?:wo)?m[ae]n\b | girl | boys?\b | child | kids?\b | character | hero(?:es)?\b | crowd | knight | soldier | eyes?\b | faces?\b |
    mensch | leute\b | personen?\b | frauen?\b | m[aä]nner?\b | m[aä]dchen | jungen?\b | kinder?\b | figur(?:en)?\b | charakter | held(?:en|in)?\b | ritter | soldat | augen?\b | gesicht )""", re.I | re.X)
BODY = ('breath', 'blink', 'gaze', 'hair', 'cloth')
# LIVE: просто оживить кого-то. ALIVE: так делают только живые, и это уже не каждое из BODY
LIVE = re.compile(r'\bожив|\bжив(?:ая|ой|ую|ым|ее)\b|\bанимир|\b(?:двига|шевел)(?:ется|ются|л[аи]?сь|лся|ится|ятся)|\balive|\bto life|\banimat|\bmov(?:es?|ing)\b(?!\W+(?:her|his|their|its|the|an?)\b)'
                  r'|\bbeleb|\blebendig|\bbeweg(?:t|en)\b', re.I)
ALIVE = re.compile(r'\bморга|\bподмиг|\bулыб|\bкива[еют]|\bвиля[еют]|\bзева[еют]|\bдыш[иа]т|\bговор[ия]т|\bоглядыв|\bповор\w+ голов|\bмаш\w+ (?:рук|хвост|лап)|\bшевел\w+ (?:ух|уш|хвост|губ|пальц)'
                   r'|\bblink|\bsmil|\bwink|\bbreath|\bnods?\b|\bwaves? (?:his|her|its|their|a) '
                   r'|\bblinzel|\bl[aä]chel|\bzwinker|\batmet|\bnickt|\bwinkt', re.I)
RECOLOR = re.compile(r'\b(?:сдела|стан|стал|перекрас|покрас|раскрас|окрас|make|turn|paint|recolou?r|mach|f[aä]rb|umf[aä]rb)', re.I)      # «сделай небо зелёным»

# «оживи картинку», «сделай живые обои», «пусть всё двигается»: это программа и так делает
JUST = re.compile(r'(?=.*(?:\bожив|\bжив|\bанимир|\bдвига|\bдвиж|\bшевел|\balive|\blife|\bliv(?:e|ing)\b|\banimate|\bmov|\bbeleb|\blebendig|\bbeweg))\W*(?:(?:просто|пожалуйста|пусть|сдела\w+|хочу|чтобы?|вс[её]|эт[ауио]|е[её]|его|их|она|мне|мо[йяюеёи]|ну|как|и|тут|здесь|на|в|будет|будто|был[аои]?'
                  r'|картин\w*|фото\w*|рисун\w*|изображ\w*|обо(?:и|ев|ями)|фон\w*|арт\w*|сцен\w*|ожив\w*|жив\w*|анимир\w*|двига\w*|движ\w*|шевел\w*|the|this|that|it|its|my|me|please|just|make|let|everything|all|on|in|a|an|i|want|be|come|bring|to'
                  r'|pictures?|image|photo|wallpaper|background|scene|alive|life|live|living|animated?|moves?|moving'
                  r'|einfach|bitte|lass|mach|alles|das|dieses|den|die|es|sich|bild|foto|hintergrund|live-hintergrund|szene|beleb\w*|lebendig\w*|animier\w*|beweg\w*)\b\W*)+', re.I)
COLORED = re.compile(r'^\W*(?:[\w-]+\W+)?[\w-]+\W*$')      # «красные и жёлтые листья»: до «и» только прилагательное
SURE = 0.4                                             # с такой уверенностью модель почти не ошибается
MEANS = {'waves': ('water',), 'light': ('light', 'rays', 'twinkle'), 'clouds': ('clouds', 'stars')}      # как её вещи называются у движка


def split(text):
    """Просьба по частям. Слова, оторванные от своей вещи союзом «и», возвращаем к ней: «красные и жёлтые листья», «птицы крупнее и быстрее»."""
    pieces, out = PARTS.split(text), []
    for i in range(0, len(pieces), 2):
        part, joined = pieces[i].strip(), i and pieces[i - 1].strip().lower() in ('и', 'and', 'und')
        if not part:
            continue
        last = out[-1] if out else ''
        if joined and last and (things.color(last) and COLORED.match(last) and not any(named(last)) and any(named(part))
                                or named(last)[0] & things.NAMES.keys() and not any(named(part)) and (things.said(part, '') and COLORED.match(part))):
            out[-1] = f'{last} {part}'
        else:
            out.append(part)
    return out


def place(text, start):
    """Слово, которое стоит здесь, говорит только, где всё происходит."""
    before = text[:start]
    return bool(THERE.search(before) or ABOVE.search(before) and ABOVE_WHAT.match(text[start:]))


def calls(e):
    """Какими словами из KINDS зовут это движение, от общего к точному: ветер качает и ветки, и волосы, и одежду."""
    return (e['type'],) if e['type'] != 'sway' else ('sway', e['kind'] if e.get('kind') in BODY else 'branch')


def named(text, places=False):
    """Какие движения названы в просьбе: (хочет, не хочет). places: считать и те слова, которые называют только место."""
    want, refuse, left = set(), set(), text

    def hear(kind, m):
        (refuse if NOT.search(text[:m.start()]) or STILL.match(text[m.end():]) else want).add(kind)
    for kind, words in things.WORDS.items():
        for m in words.finditer(left):
            hear(kind, m)
        left = words.sub(lambda m: ' ' * len(m[0]), left)            # «падающие звёзды» это звездопад, а не ещё и звёзды
    for kind, words in KINDS.items():
        for m in words.finditer(left):
            if places or kind not in PLACE or not place(text, m.start()):
                hear(kind, m)
    if len(want) > 1:
        want.discard('sway')                           # «ветер несёт лепестки»: просят о лепестках, а ветер только причина
    return want, refuse - want


def others(text, mine, body=False):
    """Просят ли о ком-то или о чём-то, что двигает только чат. mine: есть ли в просьбе и наше. body: просят о движении, которое у
    человека на картинке есть. Тогда «девушка» в «девушка моргает» говорит только, чьё оно."""
    strangers = [*OTHERS.finditer(text), *(() if body else PEOPLE.finditer(text))]
    return any(not place(text, m.start()) for m in strangers) or not mine and bool(ALIVE.search(text))


@dataclass
class Plan:
    """Как исполнить просьбу своими силами."""
    effects: list                                      # что двигаем на самой картинке, с пометкой off у выключенного
    spares: list                                       # что ещё можно добавить
    new: list = field(default_factory=list)            # [(вещь, слова о ней)]: чего на картинке не было
    more: bool = False                                 # осталось то, что умеет только чат
    doubt: list = field(default_factory=list)          # [(слова, [похожие вещи])]: выберет человек
    steps: list = field(default_factory=list)          # что поменять в готовых обоях
    refused: list = field(default_factory=list)        # подписи того, от чего человек отказался сам
    later: list = field(default_factory=list)          # «помедленнее», «без музыки»: это уже о готовых обоях
    nowhere: list = field(default_factory=list)        # куски просьбы, которым на этой картинке нет места: дождь в комнате, звёзды днём


def possible(kind, text, effects):
    """Есть ли на этой картинке место для новой вещи."""
    try:
        things.where(kind, text, effects)
    except KeyError:
        return False
    return kind in things.NAMES


def guess(ear, text, able):
    """Чего хочет человек, если знакомых слов нет: (вещь, []), ('', [похожие]) или ('', []): это не к нам. ear(слова): что думает
    модель, [(вещь, уверенность)] по убыванию. able(вещь): можем ли мы её сделать на этой картинке."""
    heard = ear(text) if ear and re.search(r'\w{3}', text) else []
    if not heard or heard[0][0] == 'none':
        return '', []
    if heard[0][1] >= SURE:
        return (heard[0][0], []) if able(heard[0][0]) else ('', [])
    return '', [kind for kind, _ in heard[:5] if kind != 'none' and able(kind)][:3]


def understand(text, ear, able, types, plain=False):
    """Кусок просьбы: (хочет, не хочет, [похожие вещи, если модель не уверена], просят ли и о том, что умеет только чат). types: что
    двигается или может двигаться на этой картинке, словами из calls(). plain: в просьбе есть простое слово вроде «быстрее», модель
    спрашивать незачем."""
    def ours(kinds):                                   # «свет» это и лампа, и окна вдали: берём то, что здесь есть
        return {next((t for t in MEANS.get(kind, (kind,)) if t in types), kind) for kind in kinds}
    want, refuse = named(text)
    body = types & set(BODY)
    if not body and want - set(BODY):                  # «море дышит»: дышать здесь некому, это о море
        want -= set(BODY)
    more = others(text, (want | refuse) - (set() if body else set(BODY)), bool((want | refuse) & body))
    if body and more and not want and not refuse and LIVE.search(text) and PEOPLE.search(text) and not OTHERS.search(text) and not ALIVE.search(text):
        want, more = body, False                       # «оживи девушку»: всё, что у неё двигается
    if want or refuse or more or plain:
        return ours(want), ours(refuse), [], more
    kind, close = guess(ear, text, able)
    if close:
        return set(), set(), close, False
    want = {kind} if kind else named(text, places=True)[0]      # модели нет или это не к нам: «побольше ряби на воде»
    want, refuse = (set(), want) if NOT.search(f'{text.split()[0]} ') else (want, set())
    return ours(want), ours(refuse), [], not want and not refuse


def grant(text, effects, spares, room=12, ear=None):
    """Что из просьбы исполнить самим, пока картинку оживляем. effects: что на ней нашлось, spares: чего на ней нет, но программа
    добавит. Названное человеком место включаем, даже если модель в нём не уверена: ему виднее. От чего он отказался, выключаем."""
    plan, want, refuse, there = Plan([], []), set(), set(), [*effects, *spares]
    types = {word for e in there if not e.get('still') for word in calls(e)}

    def asked(e):
        """Просят об этом движении (1), отказываются от него (-1) или о нём не сказали (0). Точное слово важнее общего."""
        return next((1 if word in want else -1 for word in reversed(calls(e)) if word in want | refuse), 0)

    def able(kind):
        return bool(types & set(MEANS.get(kind, (kind,)))) or possible(kind, '', there)
    for part in split(text):
        if JUST.fullmatch(part):
            continue
        if simple(part) and not any(named(part, places=True)) and not others(part, set()):
            plan.later.append(part)
            continue
        yes, no, close, more = understand(part, ear, able, types)
        recolor = RECOLOR.search(part) and things.color(part) and yes & types - things.NAMES.keys()      # чужую краску меняет чат
        plan.more = plan.more or more or bool(recolor)
        if close:
            plan.doubt.append((part, close))
        for kind in yes - types:
            kind = instead(kind, part)
            if possible(kind, part, there):
                plan.new.append((kind, part))
            else:
                plan.more = True
        want |= yes & types
        refuse |= no
    refuse -= want
    plan.refused = [e['name'] for e in effects if asked(e) < 0]
    effects = [e | {'off': True} if asked(e) < 0 else {k: v for k, v in e.items() if k != 'off' or not asked(e)} for e in effects]
    given = []
    for e in spares:
        if e['type'] in want and not e.get('still') and len(effects) + len(given) < room and all(e['type'] != g['type'] for g in [*effects, *given]):
            given.append(e)
    plan.effects = [*(e for e in effects if not e.get('off')), *given, *(e for e in effects if e.get('off'))]
    plan.spares = [e for e in spares if e not in given]
    left = max(0, room - len(plan.effects))
    plan.more = plan.more or len(plan.new) > left or not want <= {word for e in plan.effects for word in calls(e)}
    plan.new = plan.new[:left]
    return plan


def instead(kind, text):
    """Чего на картинке не нашлось, иногда можно нарисовать: листья, которые нечему качать, пусть летят."""
    if kind == 'branch' and re.search(r'\bлист(?:ья|в)|\bleaves|\bbl[aä]tter', text, re.I):
        return 'leaf'
    if kind == 'glow' and re.search(r'\bпыл|\bdust|\bstaub', text, re.I):
        return 'dust'
    return kind


FAST = re.compile(r'\b(?:по)?быстр|\bуско|\bживее|\bfast|\bquick|\bspeed\W+up|\bschnell|\bbeschleunig|\blebhafter', re.I)
SLOW = re.compile(r'\b(?:по|за)?медл|\b(?:по)?спокойн|\b(?:по)?тише|\bслишком\W+быстр|\btoo\W+fast|\bslow|\bcalm|\blangsam|\bruhiger|\bzu\W+schnell', re.I)
MORE = re.compile(r'\b(?:по)?(?:больше|сильн|гуще|чаще|ярче|крепче)|\bусил|\bдобав|\badd\b|\bmore\b|\bstrong|\bbright|\bheav|\bdens|\bmehr\b|\bst[aä]rker|\bdichter|\bhinzuf[uü]g', re.I)
LESS = re.compile(r'\b(?:по)?(?:меньше|слаб|реже|тусклее|бледнее)|\bослаб|\bприглуш|\bless\b|\bfewer|\bweak|\bdim|\bsoft|\bweniger|\bschw[aä]cher|\bsanfter|\bdezenter', re.I)
JUICE = re.compile(r'\bсоч|\bкрасоч|\bцвет(?:\b|а\b|ов\b|н|аст)|\bнасыщ|\bярч|\bярк|\bтускл|\bбледн|\bcolou?r|\bvivid|\bjuic|\bbright|\bdim|\bfarbkraft|\bfarb(?:en|iger)?\b|\bs[aä]ttig|\bknalliger|\bblasser', re.I)
MUSIC = re.compile(r'\bмузык|\bmusic|\bmusik', re.I)
STEP = 1.4                                             # во сколько раз меняет одно «больше» или «быстрее»
PLACED = ('rain', 'snow', 'stars', 'fog', 'glow', *things.SKY)      # это бывает не везде


def simple(text):
    """Просят о скорости, музыке или сочности: о самих обоях, а не о том, что на них."""
    return any(words.search(text) for words in (SLOW, FAST, MUSIC, JUICE))


def change(text, saved, ear=None):
    """Что в этих обоях поменять по просьбе без чата: Plan, у которого в steps [('put', настройка, значение), ('grow', название),
    ('plant', вещь, слова) или ('tune', номер, {поля})]. saved: library.Saved с живой картинкой."""
    v, plan = saved.version(), Plan([], [])
    steps = plan.steps
    now = {s.name: v.value(s) for s in v.settings}
    limits = {s.name: s for s in v.settings}
    kinds, effects = {}, saved.effects()
    for i, e in enumerate(effects, 1):
        for word in calls(e):
            kinds.setdefault(word, []).append(f'fx{i}')
    found = saved.spares().get('effects', [])
    spares, there = {e['type']: e['name'] for e in found if not e.get('still')}, [*effects, *found]

    def able(kind):
        return any(t in kinds or t in spares for t in MEANS.get(kind, (kind,))) or possible(kind, '', there)

    def put(name, value):
        s = limits[name]
        now[name] = value if isinstance(value, bool) else round(round(min(max(value, s.min), s.max) / s.step) * s.step, 4)
        steps.append(('put', name, now[name]))

    def part(text):
        way = -1 if LESS.search(text) else 1 if MORE.search(text) else 0
        plain = simple(text)
        known = named(text)
        want, refuse, close, more = understand(text, ear, able, {*kinds, *spares}, plain)
        if close:
            plan.doubt.append((text, close))
        if not want and not refuse and (close or more):
            return bool(close)
        said, new = things.said(text, 'petal'), not (want | refuse).isdisjoint(things.NAMES)
        pace = 0 if 'speed' not in now or new else -1 if SLOW.search(text) else 1 if FAST.search(text) else 0
        way = way or int(bool(want) and not any(known) and not plain)      # «романтика» при готовых сердечках: пусть их будет больше
        plan.more = plan.more or more
        done = False
        if pace:
            put('speed', now['speed'] * STEP ** pace)
            done = True
        for kind in refuse & kinds.keys():
            for name in kinds[kind]:
                put(name, 0)
            done = True
        for kind in want:
            if kind in kinds:
                looks = {k: v for k, v in said.items() if k != 'amount'} if kind in things.NAMES else {}      # «лепестки крупнее и розовые»
                for name in kinds[kind]:
                    if way or not now[name]:           # выключенное просто включаем, для остального нужно «больше» или «меньше»
                        put(name, (now[name] or (1 if way >= 0 else 0)) * STEP ** (way if now[name] else 0))
                    if looks:
                        steps.append(('tune', int(name[2:]) - 1, things.closer(effects[int(name[2:]) - 1], text)))
                done = done or bool(way or looks) or any(s[1] in kinds[kind] for s in steps)
            elif kind in spares and way >= 0:
                steps.append(('grow', spares.pop(kind)))
                done = True
            elif way >= 0 and possible(instead(kind, text), text, there):
                steps.append(('plant', instead(kind, text), text))
                done = True
            elif not pace:
                if way >= 0 and instead(kind, text) in PLACED:
                    plan.nowhere.append(text)
                return False
        if not want and not refuse and MUSIC.search(text) and 'music' in now:
            put('music', not NOT.search(text[:MUSIC.search(text).start()]))
            done = True
        elif not want and not refuse and JUICE.search(text) and 'juice' in now:
            down = way < 0 or NOT.search(text[:JUICE.search(text).start()])
            put('juice', now['juice'] + (-0.2 if down else 0.2))
            done = True
        return done
    for piece in split(text):
        if not part(piece):
            plan.more = True
    return plan
