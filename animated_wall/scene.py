"""Живая картинка: где что находится, размечает сама программа (look.py) или чат, а двигает её наш движок engine.js.

Чужого кода в таких обоях нет совсем: из ответа чата берём только числа, названия и виды движения из своего списка.
"""
import base64
import io
import json
import math
import re
from pathlib import Path

from . import things
from .lang import tr
from .wall import JSON, line

ENGINE = Path(__file__).with_name('engine.js')
MASKS = [Path(__file__).with_name(name) for name in ('grid.js', 'sky.js', 'masks.js')]
KEY = 'animated-wall'                                  # в ответе: {"animated-wall": "7K2M", "title": …, "effects": […]}
MAX_EFFECTS = 12

# что можно двигать: подпись по умолчанию и какие места обязательны
KINDS = {
    'water': ('Вода', 'area'), 'clouds': ('Облака', 'area'), 'stars': ('Звёзды', 'area'), 'rain': ('Дождь', ''),
    'snow': ('Снег', ''), 'fire': ('Огонь', 'area'), 'light': ('Свет', 'at'), 'smoke': ('Пар', 'at'),
    'fog': ('Туман', 'area'), 'sway': ('Ветки', 'area'), 'rays': ('Лучи', 'area'), 'lightning': ('Молнии', 'area'),
    'glow': ('Огоньки', 'area'), 'twinkle': ('Огни', 'area'),
    'breath': ('Дыхание', ''), 'gaze': ('Взгляд за мышкой', ''), 'blink': ('Моргание', ''),
    **{kind: (name, 'area' if kind in things.SKY else '') for kind, name in things.NAMES.items()}}
WORN = ('hair', 'cloth')                               # sway с таким kind: волосы и одежда человека
# как masks.js ищет край места. sky: бывает только в небе, до гор и крыш. soft: своего края нет, место просто сходит на нет
EDGES = {**{kind: 'sky' if kind in things.SKY else 'soft' for kind in things.NAMES}, 'clouds': 'sky', 'stars': 'sky', 'glow': 'soft', 'twinkle': 'soft', 'rays': 'soft'}
WORDS = {'kind': ('candle', 'lamp', 'moon', 'sun', 'fireflies', 'dust', 'garland', 'foliage', 'boat', 'fabric', 'sign', *WORN), 'anchor': ('top', 'bottom', 'left', 'right')}
NUMBERS = {'waves': (0, 1), 'speed': (0.2, 3), 'slant': (-0.6, 0.6), 'wind': (-1, 1), 'strength': (0.2, 2),
           'amount': (0.2, 2.4), 'scale': (0.4, 2.5)}


# --- картинка с сеткой: по ней чат называет места точнее ---

def grid(source, target, width=1536):
    """Копия картинки с линиями через 10% и числами на них. Кладём её в просьбу вместо самой картинки."""
    from PIL import Image, ImageDraw, ImageFont
    with Image.open(source) as img:
        img = img.convert('RGB')
        img = img.resize((width, round(width * img.height / img.width)), Image.LANCZOS)
    w, h = img.size
    layer = Image.new('RGBA', img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = ImageFont.load_default(size=17)
    for i in range(1, 10):
        x, y = round(w * i / 10), round(h * i / 10)
        for line in (((x, 0), (x, h)), ((0, y), (w, y))):
            d.line(line, fill=(0, 0, 0, 120), width=3)
            d.line(line, fill=(255, 255, 255, 170), width=1)

    def label(text, x, y, anchor):
        box = d.textbbox((x, y), text, font=font, anchor=anchor)
        d.rectangle((box[0] - 3, box[1] - 2, box[2] + 3, box[3] + 2), fill=(0, 0, 0, 200))
        d.text((x, y), text, font=font, fill=(255, 230, 0, 255), anchor=anchor)

    for i in range(1, 10):
        for j in range(1, 10):
            if (i + j) % 2 == 0:
                label(f'{i * 10},{j * 10}', w * i / 10, h * j / 10, 'mm')
    for i in range(0, 11):
        label(f'x{i * 10}', min(max(w * i / 10, 18), w - 22), 11, 'mm')
        label(f'x{i * 10}', min(max(w * i / 10, 18), w - 22), h - 11, 'mm')
        if 0 < i < 10:
            label(f'y{i * 10}', 20, h * i / 10, 'mm')
            label(f'y{i * 10}', w - 22, h * i / 10, 'mm')
    Image.alpha_composite(img.convert('RGBA'), layer).convert('RGB').save(target)
    return target


# --- ответ чата ---

def find(text, number):
    """Разметка с этим номером из текста или None. В самой просьбе номера в таком виде нет, поэтому её не спутать."""
    text = text.replace('\u200b', '').replace('\ufeff', '').replace('\u00a0', ' ')
    m = re.search(r'"animated-wall"\s*:\s*"' + re.escape(number) + '"', text)
    if not m:
        return None
    start = text.rfind('{', 0, m.start())
    if start < 0:
        return None
    body = re.sub(r'(?m)^\s*//.*$|(?<=[\s,])//[^"\n]*$', '', text[start:])
    body = re.sub(r',(\s*[}\]])', r'\1', body)           # лишняя запятая в конце списка
    try:
        return JSON.raw_decode(body)[0]
    except (ValueError, RecursionError):
        return {}                                       # наше, но оборвано или испорчено


def is_point(p):
    return isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(v, (int, float)) and v == v for v in p)


def polygons(area):
    """Один или несколько многоугольников приводим к списку. Прямоугольник из двух углов тоже понимаем."""
    if not isinstance(area, (list, tuple)) or not area:
        return []
    if len(area) == 4 and all(isinstance(v, (int, float)) for v in area):
        x0, y0, x1, y1 = area
        return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]
    if is_point(area[0]):
        area = [area]
    out = []
    for poly in area:
        points = [list(p) for p in poly if is_point(p)] if isinstance(poly, (list, tuple)) else []
        if len(points) == 2:
            (x0, y0), (x1, y1) = points
            points = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
        if len(points) >= 3:
            out.append(points[:60])
    return out


def biggest(value):
    if isinstance(value, (list, tuple)):
        return max((biggest(v) for v in value), default=0)
    return abs(value) if isinstance(value, (int, float)) else 0


def shares(value, by):
    if isinstance(value, (list, tuple)):
        return [shares(v, by) for v in value]
    return round(min(max(value / by, 0), 1), 4)


def fan(e):
    """Лучи расходятся веером, как солнце сквозь облака. Узкий луч, как у маяка, на картинке уже есть, а веер рисуем сами."""
    x0, y0 = e.get('from') or e['area'][0][0]
    far = [((x - x0) * 16 / 9, y - y0) for poly in e['area'] for x, y in poly]
    most = max(math.hypot(*p) for p in far)
    turns = sorted(math.atan2(y, x) for x, y in far if math.hypot(x, y) > most * 0.3)
    if not turns:                                      # все углы в одной точке
        return False
    gap = max([b - a for a, b in zip(turns, turns[1:])] + [turns[0] + 2 * math.pi - turns[-1]])
    return 2 * math.pi - gap > 0.4


def sensible(effects):
    """Чего в жизни не бывает, поправляем сами: под дождём не летают пылинки, а в комнате с закрытым окном нет ветра."""
    if any(e['type'] == 'rain' for e in effects):
        for e in effects:
            if e['type'] == 'glow':
                e['type'] = 'twinkle'                    # огни города за окном дрожат сами
    if any(e['type'] == 'rain' and e.get('glass') for e in effects):
        for e in effects:
            if e['type'] == 'sway':
                e['strength'] = round(0.3 * e.get('strength', 1), 3)


def clean(data):
    """Проверенная разметка: (название, эффекты, замечания). Всё, чего нет в нашем списке, отбрасываем."""
    notes, raw = [], data.get('effects') if isinstance(data, dict) else None
    title = line((data or {}).get('title'), 128)
    if not isinstance(raw, list):
        return title, [], ['в разметке нет списка effects']
    raw = [e for e in raw if isinstance(e, dict)]
    top = max((biggest([e.get(k) for k in ('area', 'except', 'at', 'from')]) for e in raw), default=0)
    by = 1 if top <= 1.001 else 100 if top <= 101 else 1000 if top <= 1001 else top       # доли, проценты или тысячные
    effects = []
    for e in raw:
        kind = str(e.get('type', '')).lower().strip()
        if kind not in KINDS:
            notes.append(f'незнакомое движение «{kind[:20]}»')
            continue
        name, need = KINDS[kind]
        if kind == 'sway' and e.get('kind') in WORN:      # место человека программа находит сама, а от чата хватит и примерного
            name, need = {'hair': 'Волосы', 'cloth': 'Одежда'}[e['kind']], ''
        out = {'type': kind, 'name': ' '.join(str(e.get('name') or tr(name)).split())[:40]}
        for k in ('area', 'except'):
            found = shares(polygons(e.get(k)), by)
            if found:
                out[k] = found
        for k in ('at', 'from'):
            if is_point(e.get(k)):
                out[k] = shares(e[k], by)
        if need == 'at' and 'at' not in out and 'area' not in out or need == 'area' and 'area' not in out:
            notes.append(f'не указано место: {out["name"]}')
            continue
        size = e.get('size')
        if isinstance(size, (int, float)) and size > 0:
            out['size'] = round(min(max(size / by, 0.004), 0.5), 4)
        for k, words in WORDS.items():
            if e.get(k) in words:
                out[k] = e[k]
        for k, (lo, hi) in NUMBERS.items():
            if isinstance(e.get(k), (int, float)) and not isinstance(e[k], bool):
                out[k] = round(min(max(e[k], lo), hi), 3)
        for k in ('glass', 'falling', 'fresh', 'off', 'still', 'exact'):
            if isinstance(e.get(k), bool):
                out[k] = e[k]
        d = e.get('dir')
        if is_point(d) and any(d):
            length = max(abs(d[0]), abs(d[1]))
            out['dir'] = [round(d[0] / length, 3), round(d[1] / length, 3)]
        if re.fullmatch(r'#[0-9A-Fa-f]{6}', str(e.get('color', ''))):
            out['color'] = e['color'].upper()
        if kind == 'rays':
            out['fan'] = fan(out)
        effects.append(out)
    sensible(effects)
    if len(effects) > MAX_EFFECTS:
        notes.append(f'движений {len(effects)}, взяли первые {MAX_EFFECTS}')
    return title, effects[:MAX_EFFECTS], notes


# --- короткая разметка: её показываем чату, когда он правит то, что нашла сама программа ---

def corners(points, most=12):
    """Главные углы обводки, целыми процентами: чату точнее не нужно, а длинная просьба мешает ему думать."""
    def far(a, b, p):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        return abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / length if length else math.hypot(p[0] - a[0], p[1] - a[1])

    def straight(line, gap):
        if len(line) < 3:
            return line
        n = max(range(1, len(line) - 1), key=lambda i: far(line[0], line[-1], line[i]))
        return straight(line[:n + 1], gap)[:-1] + straight(line[n:], gap) if far(line[0], line[-1], line[n]) > gap else [line[0], line[-1]]
    gap = 0.6
    half = max(range(len(points)), key=lambda i: math.hypot(points[i][0] - points[0][0], points[i][1] - points[0][1]))
    while True:
        out = straight(points[:half + 1], gap)[:-1] + straight([*points[half:], points[0]], gap)[:-1]
        if len(out) <= most or gap > 20:
            return [[round(x), round(y)] for x, y in out]
        gap *= 1.4


def brief(markup):
    """Та же разметка в процентах, но короткая. Выключенного в ней нет: про него чат не спрашиваем."""
    def size(polygon):
        return (max(p[0] for p in polygon) - min(p[0] for p in polygon)) * (max(p[1] for p in polygon) - min(p[1] for p in polygon))
    out = []
    for e in markup.get('effects', []):
        if e.get('off'):
            continue
        e = dict(e)
        for k, most in (('area', 3), ('except', 4)):
            shapes = [corners(p) for p in sorted(polygons(e.get(k)), key=size, reverse=True)[:most]]
            if shapes := [p for p in shapes if len(p) > 2]:
                e[k] = shapes
            else:
                e.pop(k, None)
        out.append({k: [round(v, 1) for v in x] if k == 'at' else round(x, 1) if k == 'size' else x for k, x in e.items()})
    return {**markup, 'effects': out}


def sharper(answer, was):
    """Чат вернул место таким, каким мы его назвали: значит, оно прежнее, и наша точная обводка лучше его короткой."""
    if not isinstance(answer, dict) or not isinstance(answer.get('effects'), list):
        return answer
    pairs = list(zip(brief(was)['effects'], (e for e in was.get('effects', []) if not e.get('off'))))
    effects = []
    for e in answer['effects']:
        mine = next((full for short_, full in pairs if isinstance(e, dict) and short_.get('area') and e.get('type') == full['type']
                     and polygons(e.get('area')) == short_['area']), None)
        effects.append({**{k: v for k, v in e.items() if k != 'except'}, **{k: mine[k] for k in ('area', 'except') if k in mine}} if mine else e)
    return {**answer, 'effects': effects}


# --- страница обоев ---

def in_page(value):
    """JSON внутри <script>: чужая строка не сможет закрыть скрипт."""
    return json.dumps(value, ensure_ascii=False).replace('<', '\\u003c').replace('\u2028', '').replace('\u2029', '')


def short(v):
    return ([short(x) for x in v] if isinstance(v, list) else {k: short(x) for k, x in v.items()} if isinstance(v, dict) else
            round(v, 4) if isinstance(v, float) else v)


def alive(e):
    """Движение человека: где у него глаза, плечи и пряди, видят только модели (look.py)."""
    return e['type'] in ('breath', 'gaze', 'blink') or e['type'] == 'sway' and e.get('kind') in WORN


def bake(exe, effects, background, watch=lambda browser: None, with_depth=False, meta=None):
    """Подогнать разметку под настоящие края на картинке, один раз, в невидимом браузере. Возвращает уточнённые движения и
    маски для page(). watch(браузер): кто захочет, сможет его прервать."""
    from . import cdp, look
    with cdp.Browser(exe) as browser:
        watch(browser)
        who = look.people(browser, background, [box for e in effects if alive(e) for box in boxes(e)]) if any(map(alive, effects)) else None
        if not who:                                       # никого не нашли: волосы качнём там, где их показал чат, а остальное убираем
            effects = [e for e in effects if not alive(e) or e['type'] == 'sway' and e.get('area')]
        depth_url = look.depth(browser, background) if with_depth else None
        better, masks = fit(browser, effects, background, who, depth=depth_url, meta=meta)
        rest = found({'effects': better, 'marks': better, 'masks': masks})
        return rest.get('effects', []), rest.get('masks', '')


def boxes(e):
    """Рамки мест движения в долях картинки: x0, y0, x1, y1."""
    return [[f(p[k] for p in shape) for f, k in ((min, 0), (min, 1), (max, 0), (max, 1))] for shape in e.get('area', [])]


def found(rest):
    """Без движений, которым на картинке не нашлось места: волос у лысого, моргания у того, кто отвернулся."""
    keep = [i for i, e in enumerate(rest['effects']) if not e.get('lost')]
    return rest if len(keep) == len(rest['effects']) else only(rest, keep)


def fit(browser, effects, background, who=None, depth=None, meta=None):
    """То же самое в уже открытом браузере. who: люди на картинке, от look.py. depth: карта глубины (data URL) или None.
    meta: необязательный dict, куда складывается запечённая глубина (meta['depth'])."""
    from . import cdp
    html = f'''<!doctype html><meta charset="utf-8"><script>{''.join(path.read_text(encoding='utf-8') for path in MASKS)}</script>
<script>(async function () {{
  var i = new Image(), m = new Image(), dm = new Image(), who = {in_page(who and {'people': who['people'], 'maps': who['maps']})}, dep = {in_page(depth or '')};
  i.src = 'background.jpg'; await i.decode(); if (who) {{ m.src = who.maps; await m.decode(); who.maps = m; }}
  if (dep) {{ dm.src = dep; await dm.decode(); }} else {{ dm = null; }}
  window.done = awFindMasks(i, {in_page([e | {'edge': EDGES.get(e['type'])} for e in effects])}, who, dm);
}})();</script>'''
    with open(background, 'rb') as f:
        files = {'/index.html': ('text/html; charset=utf-8', html.encode('utf-8')), '/background.jpg': ('image/jpeg', f.read())}
    p = cdp.Page(browser, files, 640, 360)
    p.open()
    p.pump(180, lambda: p.errors or p.js('!!window.done', 180))          # обычно 3-5 секунд, на старом ноутбуке намного дольше
    if p.errors:
        raise cdp.CdpError(p.errors[0]['text'])
    found_data = p.js('done')
    if meta is not None and found_data.get('depth'):
        d = found_data['depth']
        meta['depth'] = {k: short(v) if k == 'bcut' else v for k, v in d.items() if v}
    better = []
    for e, box, light in zip(effects, found_data['boxes'], found_data['lights']):
        e = e | (light or {}) | ({'box': box} if box else {})
        better.append({k: short(v) if k in ('at', 'box', 'size', 'calm', 'people', 'much', 'bcut') else v for k, v in e.items()})
    return better, found_data['masks']


PHYS_SLIDERS = (('chest', 'Грудь'), ('arms', 'Руки'), ('hips', 'Бёдра'), ('legs', 'Ноги'))
# Умные стартовые значения по категориям сцены (портрет / полный рост / пейзаж / ночь):
# спокойные по умолчанию, при этом пейзажи и ночной уют сразу получают свой оптимальный ритм.
DEFAULT_SPEED = 0.35
DEFAULT_FX = {'breath': 0.20, 'gaze': 0.70, 'blink': 0.50, 'sway': 0.20, 'lightning': 1.0, 'twinkle': 0.50, 'light': 0.35}
DEFAULT_PHYS = {'chest': 0.25, 'arms': 0.20, 'hips': 0.20, 'legs': 0.15}


def body_parts(effects):
    """Какие части тела реально видны у людей/животных в сцене — для вывода только нужных ползунков физики."""
    seen = {k: False for k, _ in PHYS_SLIDERS}
    for e in effects:
        if e.get('type') != 'breath':
            continue
        for h in e.get('people') or ():
            parts = h.get('parts')
            if isinstance(parts, dict):
                for k in seen:
                    if k == 'hips' and h.get('animal'):
                        continue
                    if parts.get(k):
                        seen[k] = True
            else:
                seen['chest'] = True
                if h.get('pose'):
                    seen['arms'] = True
    return seen


def scene_profile(effects):
    """Авто-категория картинки: подбирает уместные стартовые скорость и силы (портрет / животное / пейзаж / ночь)."""
    types = {e.get('type') for e in effects}
    kinds = {e.get('kind') for e in effects if e.get('kind')}
    people = [h for e in effects if e.get('type') == 'breath' for h in (e.get('people') or ())]
    has_animal = any(h.get('animal') for h in people)
    has_landscape = bool(types & {'water', 'clouds', 'rain', 'snow', 'aurora', 'fog', 'rays'} or kinds & {'foliage', 'boat', 'fabric'})
    has_night = bool(types & {'stars', 'twinkle', 'fire', 'lightning'} or kinds & {'candle', 'lamp', 'moon', 'sign'})
    fx = dict(DEFAULT_FX)
    phys = dict(DEFAULT_PHYS)
    speed = DEFAULT_SPEED
    if has_animal:
        phys['legs'] = 0.20
    if not people and has_landscape and not has_night:
        speed = 0.50
        fx.update(water=0.35, clouds=0.35, sway=0.30, rain=0.35, snow=0.35, fog=0.30, rays=0.30, aurora=0.30)
    elif not people and has_night:
        speed = 0.35
        fx.update(fire=0.35, light=0.35, smoke=0.30, stars=0.40, twinkle=0.55, glow=0.30, water=0.30, clouds=0.30)
    elif has_landscape:
        fx.update(water=0.30, clouds=0.30, rain=0.30, snow=0.30)
    return speed, fx, phys


def default_value(e, fx=None):
    """Мягкое стартовое значение эффекта (0 если выключен по умолчанию)."""
    if e.get('off'):
        return 0
    table = fx or DEFAULT_FX
    if e.get('type') == 'sway' and e.get('kind') in ('foliage', 'boat', 'fabric') and 'sway' in table:
        return max(table['sway'], 0.25)
    if e.get('type') == 'twinkle' and e.get('kind') == 'garland':
        return max(table.get('twinkle', 0.50), 0.55)
    return table.get(e.get('type'), 0.25)


def page(title, effects, masks, picture='background.jpg', about='', depth=None):
    """Готовый HTML-файл обоев. effects и masks: то, что вернула bake(). about: что на обоях, словами чата. depth: запечённая карта глубины."""
    speed, fx_def, phys_def = scene_profile(effects)
    props = {'speed': {'type': 'slider', 'text': tr('Скорость'), 'value': speed, 'min': 0.1, 'max': 3, 'step': 0.05}}
    parts = body_parts(effects)
    added_parts = False
    for i, e in enumerate(effects, 1):
        props[f'fx{i}'] = {'type': 'slider', 'text': e['name'], 'value': default_value(e, fx_def), 'min': 0, 'max': 2, 'step': 0.05}
        if e.get('type') == 'breath' and not added_parts:
            added_parts = True
            for key, label in PHYS_SLIDERS:
                if parts[key]:
                    val = 0 if e.get('off') else phys_def[key]
                    props[key] = {'type': 'slider', 'text': tr(label), 'value': val, 'min': 0, 'max': 2, 'step': 0.05}
    if depth and depth.get('map'):
        props['depth'] = {'type': 'slider', 'text': tr('Глубина'), 'value': 0, 'min': 0, 'max': 1, 'step': 0.05}
    props['juice'] = {'type': 'slider', 'text': tr('Сочность'), 'value': 0.55, 'min': 0, 'max': 1, 'step': 0.05}
    props['music'] = {'type': 'checkbox', 'text': tr('Под музыку'), 'value': False}
    hidden = ('name', 'area', 'except', 'off', 'exact')  # обводка дальше не нужна, вместо неё маски
    scene = {'effects': [{k: v for k, v in e.items() if k not in hidden} for e in effects], 'masks': masks}
    if depth and depth.get('map'):
        scene['depth'] = depth['map']
        if depth.get('back'):
            scene['depthBack'] = depth['back']
        if depth.get('bcut'):
            scene['depthCut'] = depth['bcut']
    return f'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<script type="application/json" id="aw-settings">
{in_page({'title': title, **({'about': about} if about else {}), 'properties': props})}
</script>
<style>
html, body {{ margin: 0; height: 100%; overflow: hidden; background: #000 url("{picture}") center / cover no-repeat; }}
canvas {{ display: block; width: 100vw; height: 100vh; }}
</style>
</head>
<body>
<canvas id="c"></canvas>
<script>
var PICTURE = {in_page(picture)}, SCENE = {in_page(scene)};
{ENGINE.read_text(encoding='utf-8')}</script>
</body>
</html>
'''


def read(html):
    """Готовая живая картинка обратно по частям: (название, движения с подписями, маски)."""
    about = json.loads(re.search(r'id="aw-settings">(.*?)</script>', html, re.S)[1])
    scene = json.JSONDecoder().raw_decode(html, html.index('SCENE = ') + len('SCENE = '))[0]
    for i, e in enumerate(scene['effects'], 1):
        setting = about['properties'][f'fx{i}']
        e['name'] = setting['text']
        if not setting['value']:
            e['off'] = True
    return about['title'], scene['effects'], scene['masks']


def read_depth(html):
    """Карта глубины из готовой живой картинки или None."""
    scene = json.JSONDecoder().raw_decode(html, html.index('SCENE = ') + len('SCENE = '))[0]
    if not scene.get('depth'):
        return None
    return {k: v for k, v in (('map', scene.get('depth')), ('back', scene.get('depthBack')), ('bcut', scene.get('depthCut'))) if v}


def rows(masks, count):
    """Полоса масок по одной: картинка на каждое движение."""
    from PIL import Image
    if not count:
        return []
    with Image.open(io.BytesIO(base64.b64decode(masks.split(',', 1)[1]))) as image:
        image = image.convert('RGB')
    high = image.height // count
    return [image.crop((0, n * high, image.width, (n + 1) * high)) for n in range(count)]


def strip(*parts):
    """Полоса масок из строк других полос, строка на движение. parts: (полоса, сколько в ней движений, какие взять)."""
    return glue([found[n] for masks, count, take in parts if (found := rows(masks, count)) for n in take])


def glue(rows):
    from PIL import Image
    out = Image.new('RGB', (rows[0].width, sum(r.height for r in rows)))
    for n, row in enumerate(rows):
        out.paste(row, (0, n * row.height))
    data = io.BytesIO()
    out.save(data, 'PNG')
    return 'data:image/png;base64,' + base64.b64encode(data.getvalue()).decode('ascii')


def only(spares, take):
    """Запасные движения, из которых оставили только эти. {}: ничего не осталось."""
    take = list(take)
    return {'effects': [spares['effects'][i] for i in take], 'marks': [spares['marks'][i] for i in take],
            'masks': strip((spares['masks'], len(spares['effects']), take))} if take else {}


def whole(row, effects):
    """Маска неба без дыр: луну из неё вырезали, чтобы её не уносило вместе с облаками, а птицы пролетают и перед ней."""
    from PIL import Image, ImageChops, ImageDraw
    w, h = row.size
    for e in effects:
        if e['type'] == 'light' and e.get('kind') in ('moon', 'sun') and e.get('at'):
            x, y, r = e['at'][0] * w, e['at'][1] * h, e.get('size', 0.05) * h * 1.3
            around = [row.getpixel((round(x + dx * r * 1.6), round(y + dy * r * 1.6)))[0] for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (.7, .7), (-.7, .7), (.7, -.7), (-.7, -.7))
                      if 0 <= round(x + dx * r * 1.6) < w and 0 <= round(y + dy * r * 1.6) < h]
            if around and min(around) > 180:           # луна за горой: дорисовали бы и гору, поэтому оставляем как есть
                disc = Image.new('RGB', row.size)
                ImageDraw.Draw(disc).ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255))
                row = ImageChops.lighter(row, disc)
    return row


def plant(new, effects, marks, masks, size, spares=()):
    """Добавить вещи, которых на картинке не было. new: [(вещь, номер места или None)], номер в effects и сразу за ними в
    spares: (движения, разметка, маски). size: ширина и высота картинки. Возвращает (движения, разметка, маски)."""
    from PIL import Image
    more, more_marks, more_masks = spares or ([], [], '')
    mine, all_effects, all_marks = rows(masks, len(effects)), [*effects, *more], [*marks, *more_marks]
    known = [*mine, *rows(more_masks, len(more))]
    width = known[0].width if known else 640
    high = known[0].height if known else round(640 * size[1] / size[0])
    effects, marks = list(effects), list(marks)
    for e, i in new:
        mine.append(Image.new('RGB', (width, high), (255, 255, 255)) if i is None else whole(known[i], all_effects))
        if e['type'] == 'spark' and i is None:
            e = e | things.fire(all_effects)
        effects.append(e | ({'box': all_effects[i]['box']} if i is not None and all_effects[i].get('box') else {}))
        marks.append(e | ({'at': [100 * v for v in e['at']]} if 'at' in e else {}) | {k: v for k, v in (all_marks[i] if i is not None else {}).items() if k in ('area', 'except')})
    return effects, marks, glue(mine)


def fresh(html):
    """Та же живая картинка с нынешним движком: обои, собранные прошлой версией программы, тоже получают починки. Первая
    строка движка заодно говорит, какую разметку он понимает: если она другая, оставляем прежний."""
    engine = ENGINE.read_text(encoding='utf-8')
    start = html.find(engine.split('\n', 1)[0] + '\n')
    end = html.find('</script>', start)
    return html[:start] + engine + html[end:] if 0 <= start < end else html
