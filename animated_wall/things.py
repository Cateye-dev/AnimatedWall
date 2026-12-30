"""Чего на картинке не было: лепестки, листья, птицы, пузыри, северное сияние. Рисует их движок (engine.js, THINGS), а здесь
слова, по которым их узнают, и всё, что человек о них сказал: какого цвета, сколько, крупные ли и куда летят.

Место берём у того, что на картинке уже нашлось: птицы летят по небу, пузырьки поднимаются в воде, а в комнате с окном листья
падают на улице. Поэтому новую вещь добавляем сразу, края искать заново не нужно.
"""
import re

from .lang import tr

NAMES = {'petal': 'Лепестки', 'leaf': 'Листья', 'feather': 'Перья', 'confetti': 'Конфетти', 'heart': 'Сердечки', 'butterfly': 'Бабочки',
         'bird': 'Птицы', 'bubble': 'Пузыри', 'star': 'Блёстки', 'spark': 'Искры', 'dust': 'Пушинки', 'aurora': 'Северное сияние',
         'rainbow': 'Радуга', 'meteors': 'Звездопад'}
SKY = ('bird', 'aurora', 'rainbow', 'meteors')         # бывает только в небе
STREET = ('petal', 'leaf', 'butterfly', *SKY)          # в комнате с окном всё это на улице
WORDS = {name: re.compile(words, re.I) for name, words in {
    'petal': r'\bлепест|\bсакур\w*(?=\W*$|\W+(?:лет|пада|сып|осып|опад|круж|цвет))|\bpetal|\bblossoms?\W+(?:fall|fly|drift)'
             r'|\bblütenbl[aä]tt|\bkirschblüt',
    'leaf': r'\bлистопад|\bлист(?:ья|ьев|ьями|ва|ву|вы|вой|оч\w+|ик\w*)?\W+(?:\w+\W+)?(?:пада|лет|круж|сып|осып|опад)|\b(?:пада|лет|круж|сып|осып|опад|несёт|осенн|кленов|сух|жёлт|желт|красн|рыж|золот)\w*'
            r'\W+(?:\w+\W+)?лист|\b(?:fall|fly|autumn|maple|dry|drift)\w*\W+(?:\w+\W+)?lea(?:f|ves)\b|\blea(?:f|ves)\W+(?:\w+\W+)?(?:fall|fly|drift|blow)'
            r'|\bherbstbl[aä]tt|\bahornbl[aä]tt|\blaub(?:fall)?\b|\b(?:fallend|fliegend|trocken|bunt|gelb|rot|golden)\w*\W+(?:\w+\W+)?bl[aä]tt|\bbl[aä]tt\w*\W+(?:\w+\W+)?(?:fall|flieg|schweb|weh|treib)',
    'feather': r'\bпер(?:о\b|ья|ьев|ышк|ышек)|\bпёрыш|\bfeather|\bfedern?\b',
    'confetti': r'\bконфетти|\bсерпантин|\bconfetti|\bstreamers?\b|\bkonfetti|\bluftschlang',
    'heart': r'\bсерд(?:це|ца|ец|еч)|\bhearts?\b|\bherz(?:en|chen)?\b',
    'butterfly': r'\bбабоч|\bмотыл|\bbutterfl|\bmoths?\b|\bschmetterling|\bfalter\b',
    'bird': r'\bптиц|\bптич(?:к|ек)|\bптичь\w+ (?:ста|кли)|\bчай(?:ка|ки|ек|кам)|\bворон[аы]?\b|\bголуб(?:и|ей|ь|я)\b|\bласточ|\bжуравл|\bстрижи|\b(?:\w*лет|пар[яи]т|круж|по неб)\w*\W.*\b(?:лебед|ут(?:к|ок)|гус[иея]|ор(?:[её]л|л)|сокол|аист)\w*|\b(?:лебед|ут(?:к|ок)|гус[иея]|ор(?:[её]л|л)|сокол|аист)\w*(?=\W.*\b(?:\w*лет|пар[яи]т|круж|в неб))|\bbirds?\b|\b(?:sea)?gulls?\b|\bcrows?\b|\bdoves?\b|\bswallows?\b'
            r'|\bv[oö]gel|\bvogelschwarm|\bm[oö]wen?\b|\bkr[aä]hen?\b|\btauben?\b|\bschwalben?\b',
    'bubble': r'\bпузыр|\bbubble|\bseifenblas|\bblasen\b|\bbl[aä]schen',
    'star': r'\bзв[её]здоч|\bбл[её]ст(?:к|оч)|\bволшебн\w+ пыл|\bsparkl|\bglitter|\bfairy dust|\bpixie dust|\bstar ?dust'
            r'|\bglitzer|\bfeenstaub|\bsternenstaub|\bstern(?:chen|lein)',
    'spark': r'\bискр(?!ен|ит|ящ)|\bискор(?:к|ок)|\bогон(?:ьк|[её]к)|\bуголь(?:ки|ков|ками)|\bsparks?\b|\bembers?\b'
             r'|\bfunken?\b|\bglutfunken',
    'dust': r'\bпыльц|\bпух\b|\bпуха\b|\bпуш(?:ин|ок)|\bодуванч|\bпесчин|\bpollen|\bfluff|\bdandelion'
            r'|\bflaum|\bl[oö]wenzahn|\bblütenstaub',
    'aurora': r'\b(?:северн|полярн)\w*\W+сияни|(?<!лунное )(?<!лунного )(?<!солнечное )\bсияни\w*\b(?!\W+(?:лун|солн|свеч|ламп|фонар|зв|город))|\bаврор|\baurora|\bnorthern lights?\b|\bpolar lights?\b'
              r'|\bpolarlicht|\bnordlicht',
    'rainbow': r'\bрадуг|\brainbow|\bregenbogen',
    'meteors': r'\bметеор|\bзвездопад|\bпада\w+ зв[её]зд|\bзв[её]зд\w* (?:пада|сып)|\bкомет|\bmeteor|\bcomets?\b|\bshooting star|\bfalling star'
               r'|\bsternschnupp|\bkomet',
}.items()}

COLORS = [(re.compile(words, re.I), color) for words, color in (
    (r'\bбел(?:ы|ая|ое|ую|ого)|\bбелоснеж|\bwhite|\bwei[ßs]', '#FFFFFF'), (r'\bч[её]рн|\bblack|\bschwarz', '#14161C'), (r'\bсер(?:ы|ая|ое|ую|ого|ебр)|\bgr[ae]y|\bsilver|\bgrau|\bsilber', '#C3CBD6'),
    (r'\bкрасн|\bал(?:ы|ая|ое)|\bбагр|\bred\b|\bcrimson|\bscarlet|\brot(?:e|en|es|er)?\b|\bpurpur', '#E5383B'), (r'\bоранж|\bрыж|\borange', '#FF8C2B'), (r'\bж[её]лт|\byellow|\bgelb', '#FFE066'),
    (r'\bзолот|\bgold', '#FFC845'), (r'\bзел[её]н|\bизумруд|\bgreen|\bemerald|\bgr[uü]n|\bsmaragd', '#7BE495'), (r'\bбирюз|\bголуб(?:о|ы|ая|ую)|\bcyan|\bteal|\bturquoise|\bsky.?blue|\bt[uü]rkis|\bhellblau', '#6FE3F5'),
    (r'\bсин(?:и|я|е|ю)|\bblue|\bblau', '#4C86FF'), (r'\bфиолет|\bсирен|\bлилов|\bpurple|\bviolet|\blilac|\blila|\bviolett', '#A98BFF'), (r'\bрозов|\bpink|\brosa', '#FFA9C6'),
    (r'\bкоричн|\bбур(?:ы|ая)|\bbrown|\bbraun', '#8A5A34'))]
LEAVES = {'#7BE495': '#7DA93F', '#FFE066': '#E8B83C', '#FFC845': '#D99A2B', '#E5383B': '#C23A28', '#FF8C2B': '#DE7A28'}      # настоящие листья так не светятся
SAID = [(re.compile(words, re.I), field) for words, field in (
    (r'\bнемно[гж]|\bчуть|\bпар[уа]\b|\bнескольк|\b(?:по)?ре(?:дк|же)|\bмало\b|\b(?:по)?меньше|\bfew|\bcouple|\bsparse|\bless\b|\bwenig|\bpaar\b|\bselten|\bvereinzel', {'amount': 0.5}),
    (r'\bмного|\b(?:по)?больше|\bгуст|\b(?:по)?гуще|\bобильн|\bполно\b|\bста[яи]\b|\bстаям|\blots?\b|\bmany|\bmore\b|\bdense|\bflocks?\b|\bviel|\bmehr\b|\bdicht|\bschwarm|\bschw[aä]rm', {'amount': 1.7}),
    (r'\b(?:по)?крупн|\bбольши[ехм]|\bбольш(?:ая|ое|ую)|\bогромн|\bгигантск|\bbig|\blarge|\bhuge|\bgro[ßs]|\bgr[oö][ßs]er|\briesig', {'scale': 1.6}),
    (r'\b(?:по)?мел(?:к|ьч)|\bмал(?:ень|ы)|\bкрош|\bкрохот|\bsmall|\btiny|\blittle|\bklein|\bwinzig', {'scale': 0.6}),
    (r'\b(?:по)?быстр|\bстремит|\bпорыв|\bсильн\w+ ветр?|\bfast|\bquick|\bstrong wind|\bschnell|\bstark\w*\W+wind', {'speed': 1.8}),
    (r'\b(?:по)?медлен|\bплавн|\bлениво|\bспокойн|\bтихо\b|\bslow|\bgentl|\bcalm|\blangsam|\bsanft|\bruhig', {'speed': 0.45}),
    (r'\bсправа налево|\b(?:в|на)лево|\bleftwards?|\bto the left|\bright to left|\bnach links|\blinks\b|\bvon rechts nach links', {'dir': [-1, 0]}),
    (r'\bслева направо|\b(?:в|на)право|\brightwards?|\bto the right|\bleft to right|\bnach rechts|\brechts\b|\bvon links nach rechts', {'dir': [1, 0]}),
    (r'\bвверх|\bподнима|\bвзлета|\bвсплыва|\bupwards?\b|\brising|\brise\b|\bfloat up|\bnach oben|\baufw[aä]rts|\bsteig|\bhoch\b', {'dir': [0, -1]}),
    (r'\bвниз|\bпада|\bсып|\bосып|\bопуска|\bопада|\bоседа|\bdown\b|\bfall|\bnach unten|\babw[aä]rts|\bherab|\brunterschweb', {'dir': [0, 1]}))]
WATER = re.compile(r'\b(?:в|во|на|под) (?:\w+ )?(?:вод|рек|озер|мор)|\b(?:in|on|under) (?:the )?(?:water|river|lake|sea)'
                   r'|\b(?:im|unter|auf dem) (?:wasser|fluss|see|meer)', re.I)
INDOORS = re.compile(r'\bв комнат|\bвнутри|\bпо комнат|\binside|\bin the room|\bindoor|\bdrinnen|\bim zimmer|\bim raum|\binnen\b', re.I)


def color(text):
    """Какой цвет назван в просьбе. Пусто: никакой."""
    found = sorted((m.start(), value) for words, value in COLORS if (m := words.search(text)))
    return found[0][1] if found else ''


def said(text, kind):
    """Что человек сказал об этой вещи: {color, amount, scale, speed, dir}, только названное."""
    out = {}
    for words, field in SAID:
        if words.search(text) and not out.keys() & field.keys():
            out |= field
    if kind == 'bird' and out.get('dir', [1])[0] == 0 or kind in ('aurora', 'rainbow'):
        out.pop('dir', None)                           # птицы летят вбок, даже когда поднимаются
    if (value := color(text)) and kind not in ('rainbow', 'meteors'):
        out['color'] = LEAVES.get(value, value) if kind == 'leaf' else value
    return out


def closer(e, text):
    """Что поменять в вещи, которая на обоях уже есть: «крупнее» и «медленнее» считаем от того, какая она сейчас."""
    out = said(text, e['type'])
    out.pop('amount', None)                            # сколько их, решает ползунок
    for field, (low, high) in (('scale', (0.4, 2.5)), ('speed', (0.2, 3))):
        if field in out:
            out[field] = round(min(max(e.get(field, 1) * out[field], low), high), 3)
    return out


def make(kind, text='', taken=()):
    """Новое движение по словам человека. taken: какие подписи уже заняты."""
    name = tr(NAMES[kind])
    n = next(n for n in range(1, 99) if (name if n == 1 else f'{name} {n}') not in taken)
    return {'type': kind, 'name': name if n == 1 else f'{name} {n}', **said(text, kind)}


def offers(effects):
    """Что ещё можно добавить кнопкой на эту картинку, по порядку. effects: всё, что нашлось, вместе с тем, что можно добавить."""
    out = []
    for kind in NAMES:
        try:
            where(kind, '', effects)
        except KeyError:
            continue
        if all(e['type'] != kind for e in effects):
            out.append(kind)
    return out


def where(kind, text, effects):
    """Чьё место на картинке взять этой вещи: номер в effects или None, если она летает по всей картинке. effects: всё, что нашлось,
    вместе с тем, что можно добавить. KeyError: такого места здесь нет, например неба для птиц."""
    def one(*types):
        return next((i for t in types for i, e in enumerate(effects) if e['type'] == t), None)
    sky, window = one('clouds', 'stars'), next((i for i, e in enumerate(effects) if e.get('glass')), None)
    if kind in SKY:
        found = sky if sky is not None else window
        if found is None:
            raise KeyError(f'нет неба: {kind}')
        return found
    if kind in STREET and window is not None and not INDOORS.search(text):
        return window
    if kind in ('bubble', 'star', 'spark', 'dust') and WATER.search(text):
        return one('water')
    return None


def fire(effects):
    """Откуда летят искры: середина огня, если он на картинке есть."""
    box = next((e['box'] for e in effects if e['type'] == 'fire' and e.get('box')), None)
    return {'at': [round((box[0] + box[2]) / 2, 4), round((box[1] + box[3]) / 2, 4)]} if box else {}
