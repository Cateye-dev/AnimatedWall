"""Лист 7: всё, что нужно для публикации обоев в Steam Workshop.

Публикует человек в самой Wallpaper Engine: загружать в обход её правила запрещают, а команды, которая открыла бы окно
публикации, у неё нет. Поэтому заполняем проект и подсказываем кнопки теми словами, какими она называет их сама.
"""
import json
import re
import time

from . import lang, wengine
from .lang import tr
from .tip import Tip

LONGEST = {'title': 128, 'story': 8000}                # больше Steam не берёт
SIDE, WEIGHT = 1024, 1_000_000                         # обложка квадратная, до 1024 точек и до 1 МБ
LEAD, AWAY = 600, 20                                   # столько секунд висят подсказки и столько ждём следующее окно
LABELS = {                                             # подпись: (ключ в словаре Wallpaper Engine, как она звучит по-английски)
    'editor': ('ui_browse_details_btn_open_in_editor', 'Open in Editor'),
    'menu': ('ui_editor_filemenu_provider', 'Workshop'),
    'item': ('ui_editor_filemenu_prepare_for_publishing', 'Share Wallpaper on Workshop'),
    'publish': ('ui_editor_publish_modal_button_publish', 'Publish')}

# Жанр по словам описания, берём первый подошедший. Сверху те, что говорят о самом стиле, снизу самые общие
ABOUT = {genre: re.compile(rf'\b(?:{words})\b', re.I) for genre, words in {
    'Pixel art': r'пиксел\w*|pixel\w*|8[- ]?(?:бит\w*|bit)',
    'Anime': r'аниме\w*|манг[аеиуо]\w{0,2}|anime|manga|chibi',
    'Cyberpunk': r'киберпанк\w*|cyberpunk|неон\w* (?:город|улиц|вывеск)\w*|neon (?:city|streets?|signs?)|neon(?:stadt|straßen?|schilder)',
    'Retro': r'ретро\w*|винтаж\w*|синтвейв\w*|retro\w*|vintage|synthwave|vaporwave|outrun',
    'Sci-Fi': r'космос\w*|космич\w*|галакти\w*|планет\w*|туманност\w*|звездол[её]т\w*|робот\w*|инопланет\w*|'
              r'space(?:ships?|craft)?|galax\w+|planets?|nebula\w*|robots?|aliens?|'
              r'weltraum|raumschiff\w*|planeten?|roboter\w*|außerirdisch\w*',
    'Fantasy': r'дракон\w*|эльф\w*|волшеб\w*|маги(?:я|и|ч\w*)|ф[эе]нтези|dragons?|el(?:f|ves)|wizards?|magic\w*|fantasy|'
               r'drachen?|elfen?|zauber\w*|magi\w*',
    'Medieval': r'зам(?:ок|к(?:а|и|ом|ов|е|у))|рыцар\w*|средневеков\w*|castles?|knights?|medieval|'
                r'burg(?:en)?|schloss|ritter\w*|mittelalter\w*',
    'Music': r'эквалайзер\w*|визуализ\w*|спектр\w*|equali[sz]ers?|visuali[sz]ers?|spectrum|musikvisualis\w*',
    'Vehicle': r'автомоб\w*|машин(?:а|ы|у|е|ой)|поезд\w*|мотоцикл\w*|самол[её]т\w*|корабл\w*|cars?|trains?|motorcycles?|(?:air)?planes?|ships?|'
               r'autos?|züge?|zug|motorr[aä]d\w*|flugzeug\w*|schiff\w*',
    'Sports': r'футбол\w*|баскетбол\w*|спорт\w*|football|soccer|basketball|sports?|fußball',
    'Technology': r'матриц\w*|компьютер\w*|микросхем\w*|хакер\w*|matrix|computers?|circuits?|hackers?|schaltkreis\w*',
    'Animal': r'кот(?:а|ы|у|ом|ик\w*|ята|[её]нок)?|кош(?:к\w*|ек)|собак\w*|щен\w*|волк(?:а|и|ов)?|птиц\w*|рыб(?:а|ы|к\w*)?|медуз\w*|'
              r'лис(?:а|ы|[её]нок|ичк\w*)|животн\w*|бабоч\w*|cats?|kittens?|dogs?|pupp(?:y|ies)|wol(?:f|ves)|birds?|fish(?:es)?|'
              r'jellyfish|fox(?:es)?|animals?|butterfl\w+|'
              r'katzen?|k[aä]tzchen|hunde?|welpen?|w[oö]lf\w*|v[oö]gel\w*|fische?|quallen?|f[uü]chs\w*|tiere?|schmetterling\w*',
    'Girls': r'девуш\w*|девочк\w*|girls?|mädchen',
    'Guys': r'пар(?:ень|ня|ни)|guys?|jungen?',
    'Landscape': r'оз[её]р\w*|гор(?:а|ы|ах|ам|н\w+)|мор(?:е(?! (?:из|точек|огней|света|частиц|зв[её]зд))|я|ск\w+)|океан\w*|лес(?:а|у|ом|н\w+)?|пляж\w*|закат\w*|рассвет\w*|'
                 r'водопад\w*|рек(?:а|и|е|у|ой)|пейзаж\w*|маяк\w*|остров\w*|пустын\w*|долин\w*|lakes?|mountains?|seas?(?! of)|oceans?|'
                 r'forests?|beach(?:es)?|sun(?:set|rise)s?|waterfalls?|rivers?|landscapes?|lighthouses?|islands?|deserts?|valleys?|'
                 r'(?:bergsee\w*|(?-i:Seen?))|berg(?:e|en)?|meer(?:es)?|ozean\w*|w[aä]lder?|wald|str[aä]nd\w*|sonnen(?:unter|auf)gang\w*|wasserf[aä]ll\w*|fl[uü]ss\w*|landschaft\w*|leuchtt[uü]rm\w*|inseln?|w[uü]sten?|t[aä]ler?',
    'Relaxing': r'уют\w*|камин\w*|кафе|кофе\w*|комнат\w*|спокойн\w*|co[sz]y|fireplaces?|caf[eé]|coffee|rooms?|relax\w*|calm|'
                r'gem[uü]tlich\w*|kamin\w*|kaffee|zimmer\w*|entspann\w*|ruhig\w*',
    'Nature': r'снег\w*|снеж\w*|снегопад\w*|метел\w*|дожд\w*|цвет(?:ы|ок|ков|ами|ущ\w+)|дерев\w*|лист(?:ья|ьев|опад\w*)|трав\w*|неб(?:о|а|е)|'
              r'облак\w*|зв[её]зд\w*|сакур\w*|snow\w*|rain\w*|flowers?|trees?|lea(?:f|ves)|grass|sk(?:y|ies)|clouds?|stars?|starry|sakura|'
              r'schnee\w*|regen\w*|blumen?|b[aä]ume?|bl[aä]tter?|gras|himmel\w*|wolken?|stern(?:e|en\w*)?',
    'Abstract': r'узор\w*|частиц\w*|точ(?:ки|ек|ками)|волн\w*|лини(?:и|й|ями)|абстрак[тц]\w*|фрактал\w*|геометр\w*|градиент\w*|пузыр\w*|'
                r'patterns?|particles?|dots?|waves?|lines?|abstract\w*|fractals?|geometr\w+|gradients?|bubbles?|'
                r'muster\w*|partikel\w*|punkte?|wellen?|linien?|abstrakt\w*|fraktal\w*|farbverl[aä]uf\w*|blasen?'}.items()}


def guess(text):
    return next((genre for genre, words in ABOUT.items() if words.search(text)), 'Unspecified')


def story(about):
    """Описание для всех, если человек не написал своё: что на обоях, словами чата. Просьбе человека там не место, а без слов
    чата остаётся одна подпись: Wallpaper Engine описания не требует."""
    text = about.strip()
    return text + ('' if text[-1:] in '.!?…' else '.') + (' ' if text else '') + tr('Сделано в Animated Wall.')


def language(engine):
    """Какой язык человек выбрал в самой Wallpaper Engine."""
    try:
        config = json.loads((engine.folder / 'config.json').read_text(encoding='utf-8-sig'))
        found = [user['general']['user']['language'] for user in config.values() if isinstance(user, dict) and 'user' in user.get('general', {})]
        return str(found[0])
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError):
        return ''


def speech(engine, name):
    """Словарь Wallpaper Engine на этом языке. {}: такого у неё нет."""
    if not re.fullmatch(r'[a-z]{2,3}-[a-z]{2,4}', name):
        return {}
    try:
        found = json.loads((engine.folder / 'locale' / f'ui_{name}.json').read_text(encoding='utf-8-sig'))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def labels(engine):
    """Подписи кнопок, которые человек увидит в Wallpaper Engine."""
    own = speech(engine, language(engine))
    return {name: str(own.get(key) or usual) for name, (key, usual) in LABELS.items()}


def genres(engine):
    """[(жанр, как он называется на языке нашей программы)] по алфавиту, «неопределённый» последним."""
    own = speech(engine, {'ru': 'ru-ru', 'de': 'de-de'}.get(lang.now, 'en-us'))
    named = [(g, str(own.get('ui_workshop_tags_' + re.sub(r'\W', '_', g.lower())) or g)) for g in wengine.GENRES]
    return sorted(named, key=lambda x: (x[0] == 'Unspecified', x[1].lower()))


def cover(saved):
    """Квадратная обложка нынешней версии. Из неё и картинка обоев в библиотеке Wallpaper Engine."""
    image, path = saved.cover(), saved.folder / 'cover.jpg'
    side = min(image.size)
    left, top = (image.width - side) // 2, (image.height - side) // 2
    image = image.crop((left, top, left + side, top + side))
    image.thumbnail((SIDE, SIDE))
    for quality in (92, 84, 72, 50):
        image.save(path, 'JPEG', quality=quality, comment=wengine.OURS)
        if path.stat().st_size < WEIGHT:
            break
    return path


def lead(engine, going):
    """Подсказки над самой Wallpaper Engine: что нажать в библиотеке, а потом в редакторе. Наше окно с шагами она закрывает собой.
    going() вернёт False, когда подсказки уже не нужны."""
    names, tip, over = labels(engine), None, 0
    seen = start = time.monotonic()
    first = tr('1 из 2.'), tr('Нажми «{}»', names['editor'])
    second = tr('2 из 2.'), tr('Меню «{}», «{}», потом «{}»', names['menu'], names['item'], names['publish'])
    try:
        while going() and time.monotonic() - start < LEAD:
            now, editor = wengine.window()
            if editor:
                wengine.Calm.over(now)
            if now != over:
                if tip:
                    tip.close()
                tip, over = now and Tip(now, *(second if editor else first), where='menu' if editor else 'low'), now
            if now:
                seen = time.monotonic()
            elif time.monotonic() - seen > AWAY:
                break
            time.sleep(0.3)
    finally:
        if tip:
            tip.close()
