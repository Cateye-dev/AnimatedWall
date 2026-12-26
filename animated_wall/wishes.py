"""Что человек попросил словами из того, что программа умеет сама, без чата: дождь, снег, звёзды, туман, светлячки.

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
    'sway': r'\bвет(?:к|в|ер|р)|\bлист(?:ья|в)|\bтрав|\bдерев|\bволос|\bфлаг|\bткан|\bштор|\bзанавес|\bплать|\bплащ|\bbranch|\bleaves|\bgrass|\btree|\bhair|\bflag|\bcurtain|\bdress',
    'smoke': r'\bпар\b|\bпара\b|\bдым(?!к)|\bsteam|\bsmoke',
    'rays': r'\bлуч|\bray|\bbeam',
    'lightning': r'\bмолни|\bгроз[аеуы]|\blightning|\bthunder',
}.items()}
NOT = re.compile(r'(?:\b(?:без|не|нет|убери|убрать|no|not|without|remove)\W+(?:\w+\W+)?)$', re.I)      # «без дождя», «no more rain»


WHERE = re.compile(r'\b(?:над|в|во|на|под|среди|у|over|on|in|above|under|among)\W+(?:\w+\W+)?$', re.I)      # «светлячки над травой»: трава здесь только место
PARTS = re.compile(r'[,.;:!?\n]+|\s(?:и|а|но|and|but|with)\s', re.I)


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
    effects = [e | {'off': True} if e['type'] in refuse else {k: v for k, v in e.items() if k != 'off' or e['type'] not in want} for e in effects]
    for e in spares:
        if e['type'] in want and len(effects) + len(given) < room and all(e['type'] != g['type'] for g in [*effects, *given]):
            given.append(e)
    sure = [e for e in effects if not e.get('off')]
    effects = [*sure, *given, *(e for e in effects if e.get('off'))]
    have = {e['type'] for e in [*sure, *given]}

    def done(part):                                    # эту часть просьбы исполнили целиком
        want, refuse = named(part)
        return bool(want or refuse) and want <= have
    more = any(part.strip() and not done(part) for part in PARTS.split(text))
    return effects, [e for e in spares if e not in given], more
