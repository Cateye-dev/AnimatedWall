"""Что человек попросил словами из того, что программа умеет сама, без чата: дождь, снег, звёзды, туман, светлячки, а в
готовых обоях ещё «быстрее», «ярче», «снега поменьше». Человек на картинке тоже её дело: дыхание, взгляд, волосы.

Понимаем только эти слова, по корням. Остальное умеет чат, поэтому здесь же видно, осталось ли в просьбе что-то ещё.
"""
import re

KINDS = {name: re.compile(words, re.I) for name, words in {
    'rain': r'\bдожд|\bлив(?:ень|н)|\bморос|\brain|\bdrizzl',
    'snow': r'\bснег(?!у\b|ов|ир)|\bснежин|\bметел|\bвьюг|\bпург|\bsnow(?!y|m[ae]n|-?cap)|\bblizzard',
    'stars': r'\bзв[её]зд|\bstar(?:s|ry|lit)?\b',
    'fog': r'\bтуман|\bдымк|\bfog|\bmist|\bhaze',
    'glow': r'\bсветляч|\bпылин|\bfirefl|\bdust\b',
    'water': r'\bвод[аеуыо]|\bмор[еяю]|\bозер|\bреч?к|\bрек[аеиу]|\bволн|\bприбо|\bруч(?:ей|ь)|\bводопад|\bwater|\bsea\b|\bocean|\blake|\briver|\bwave|\bstream',
    'clouds': r'\bнеб[аоеу]|\bоблак|\bтуч|\bsky|\bcloud',
    'fire': r'\bог(?:онь|ня|не)|\bкост[её]?р|\bкамин|\bплам|\bуг(?:ли|ли)|\bfire(?!f)|\bflame',
    'light': r'\bламп|\bсвеч|\bфонар|\bлун[аеуы]|\bсолнц|\bгирлянд|\blamp|\bcandle|\blantern|\bmoon|\bsun\b|\blight',
    'twinkle': r'\bок(?:на|нах|ошк)|\bгород|\bwindow|\bcity',
    'sway': r'\bвет(?:к|в|ер|р)|\bлист(?:ья|в)|\bтрав|\bдерев|\bфлаг|\bштор|\bзанавес|\bbranch|\bleaves|\bgrass|\btree|\bflag|\bcurtain|\bwind(?!ow)',
    'hair': r'\bволос|\bпряд[ьи]|\bприч[её]ск|\bкос(?:а|ы|ички)\b|\bhair|\bbraid',
    'cloth': r'\bодежд|\bплать|\bплащ|\bткан|\bюбк|\bнакидк|\bcloth|\bdress|\bcape|\bcloak|\bskirt',
    'breath': r'\bды[шх]|\bвздох|\bвдох|\bbreath',
    'blink': r'\bморг|\bblink',
    'gaze': r'\bвзгляд|\bсмотр|\bгля[дн]|\bследи|\bглаз|\bgaze|\blook(?:s|ing)?\s+at|\beyes?\b',
    'smoke': r'\bпар\b|\bпара\b|\bдым(?!к)|\bsteam|\bsmoke',
    'rays': r'\bлуч|\bray|\bbeam',
    'lightning': r'\bмолни|\bгроз[аеуы]|\blightning|\bthunder',
}.items()}
NOT = re.compile(r'(?:\b(?:без|не|нет|убери|убрать|no|not|without|remove)\W+(?:\w+\W+)?)$', re.I)      # «без дождя», «no more rain»


WHERE = re.compile(r'\b(?:над|в|во|на|под|среди|у|over|on|in|above|under|among)\W+(?:\w+\W+)?$', re.I)      # «светлячки над травой»: трава здесь только место
PARTS = re.compile(r'[,.;:!?\n]+|\s(?:и|а|но|and|but|with)\s', re.I)


def calls(e):
    """Какие слова относятся к этому движению: волосы и одежду качает тот же ветер, поэтому у них два имени."""
    return {e['type'], e['kind']} if e['type'] == 'sway' and e.get('kind') in ('hair', 'cloth') else {e['type']}


def named(text):
    """Какие движения названы в просьбе: (хочет, не хочет)."""
    want, refuse = set(), set()
    for kind, words in KINDS.items():
        for m in words.finditer(text):
            if kind == 'sway' and WHERE.search(text[:m.start()]):
                continue
            (refuse if NOT.search(text[:m.start()]) else want).add(kind)
    return want, refuse - want


def grant(text, effects, spares, room=8):
    """Исполнить просьбу своими силами: (движения, что ещё можно добавить, осталось ли то, что умеет только чат).
    effects: что нашлось на картинке, spares: чего на ней нет, но программа добавит. Названное человеком место включаем,
    даже если модель в нём не уверена: ему виднее. От чего он отказался, выключаем."""
    (want, refuse), given = named(text), []
    effects = [e | {'off': True} if calls(e) & refuse else {k: v for k, v in e.items() if k != 'off' or not calls(e) & want} for e in effects]
    for e in spares:
        if e['type'] in want and len(effects) + len(given) < room and all(e['type'] != g['type'] for g in [*effects, *given]):
            given.append(e)
    sure = [e for e in effects if not e.get('off')]
    effects = [*sure, *given, *(e for e in effects if e.get('off'))]
    have = {word for e in [*sure, *given] for word in calls(e)}

    def done(part):                                    # эту часть просьбы исполнили целиком
        want, refuse = named(part)
        return bool(want or refuse) and want <= have
    more = any(part.strip() and not done(part) for part in PARTS.split(text))
    return effects, [e for e in spares if e not in given], more


FAST = re.compile(r'\b(?:по)?быстр|\bуско|\bживее|\bfast|\bquick|\bspeed\W+up', re.I)
SLOW = re.compile(r'\b(?:по|за)?медл|\b(?:по)?спокойн|\b(?:по)?тише|\bслишком\W+быстр|\btoo\W+fast|\bslow|\bcalm', re.I)
MORE = re.compile(r'\b(?:по)?(?:больше|сильн|гуще|чаще|ярче|крепче)|\bусил|\bдобав|\badd\b|\bmore\b|\bstrong|\bbright|\bheav|\bdens', re.I)
LESS = re.compile(r'\b(?:по)?(?:меньше|слаб|реже|тусклее|бледнее)|\bослаб|\bприглуш|\bless\b|\bfewer|\bweak|\bdim|\bsoft', re.I)
JUICE = re.compile(r'\bсоч|\bкрасоч|\bцвет(?!оч|ок|ы|ков)|\bнасыщ|\bярч|\bярк|\bтускл|\bбледн|\bcolou?r|\bvivid|\bjuic|\bbright|\bdim', re.I)
MUSIC = re.compile(r'\bмузык|\bmusic', re.I)
STEP = 1.4                                             # во сколько раз меняет одно «больше» или «быстрее»


def change(text, saved):
    """Что в этих обоях поменять по просьбе без чата: ([('put', настройка, значение) или ('grow', название)], осталось ли
    то, чего мы не поняли). saved: library.Saved с живой картинкой."""
    v, steps, more = saved.version(), [], False
    now = {s.name: v.value(s) for s in v.settings}
    limits = {s.name: s for s in v.settings}
    kinds = {}
    for i, e in enumerate(saved.effects(), 1):
        for word in calls(e):
            kinds.setdefault(word, []).append(f'fx{i}')
    spares = {e['type']: e['name'] for e in saved.spares().get('effects', [])}

    def put(name, value):
        s = limits[name]
        now[name] = value if isinstance(value, bool) else round(round(min(max(value, s.min), s.max) / s.step) * s.step, 4)
        steps.append(('put', name, now[name]))

    def part(text):
        want, refuse = named(text)
        way = -1 if LESS.search(text) else 1 if MORE.search(text) else 0
        pace = 0 if 'speed' not in now else -1 if SLOW.search(text) else 1 if FAST.search(text) else 0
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
                for name in kinds[kind]:
                    if way or not now[name]:           # выключенное просто включаем, для остального нужно «больше» или «меньше»
                        put(name, (now[name] or (1 if way >= 0 else 0)) * STEP ** (way if now[name] else 0))
                done = done or bool(way) or any(s[1] in kinds[kind] for s in steps)
            elif kind in spares and way >= 0:
                steps.append(('grow', spares.pop(kind)))
                done = True
            elif not pace:
                return False
        if not want and not refuse and MUSIC.search(text) and 'music' in now:
            put('music', not NOT.search(text[:MUSIC.search(text).start()]))
            done = True
        elif not want and not refuse and JUICE.search(text) and 'juice' in now:
            down = way < 0 or NOT.search(text[:JUICE.search(text).start()])
            put('juice', now['juice'] + (-0.2 if down else 0.2))
            done = True
        return done
    for piece in PARTS.split(text):
        if piece.strip() and not part(piece):
            more = True
    return steps, more
