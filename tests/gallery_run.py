"""Живы ли собрания картинок и так ли они отвечают, как ждёт gallery.py. Ходит в интернет, поэтому запускают руками:

    python -m tests.gallery_run <папка для снимков> [слова для поиска]

Служба поменяла вид ответа: здесь это видно сразу, по каждой отдельно. Что проверяет сама программа без интернета, лежит в
tests/test_gallery.py.
"""
import io
import logging
import sys
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

from animated_wall import foreign, gallery
from animated_wall.gallery import Ask

ASKS = {'best': [Ask(), Ask('mountain lake'), Ask('norway'), Ask(topic='winter', alive=('water',)), Ask(alive=('stars',)), Ask(alive=('fire',)), Ask(topic='space'), Ask(topic='city')],
        'commons': [Ask('mountain lake')], 'wordpress': [Ask('waterfall'), Ask(topic='winter'), Ask(alive=('fire',))],
        'cleveland': [Ask(topic='art')], 'met': [Ask(topic='art')], 'chicago': [Ask(topic='art'), Ask('sea', 'art')], 'wallhaven': [Ask(free=False), Ask(topic='anime', free=False)]}
WORDS = ['горное озеро', 'ночной город', 'маяк', 'старая мельница у реки', 'фьорд', 'северное сияние']      # мельницу и фьорд знает только Википедия


def ask(source, what):
    """Одна страница находок: что подошло, сколько не подошло, за сколько ответила."""
    start = time.monotonic()
    found, more = source.page(what, 0)
    good = [f for f in found if f.fits() and (f.free or not what.free)]
    print(f'  {source.id:10} {" ".join([what.words, what.topic, *what.alive]).strip() or "без слов":14} нашла {len(found):2}, подошло {len(good):2}, {time.monotonic() - start:.1f} с{", есть ещё" if more else ""}')
    for f in good[:1]:
        print(f'             {f.title[:50]} | {f.author or "автора нет"} | {f.licence} | {f.width}×{f.height} | {f.page}')
    return good


def download(found, folder):
    """Скачать одну картинку так же, как программа: маленькую и большую."""
    small, big = gallery.fetch(found.preview), gallery.fetch(found.full, gallery.BIG, 30)
    with Image.open(io.BytesIO(small)) as a, Image.open(io.BytesIO(big)) as b:
        said = f'{found.width}×{found.height}' if found.width else 'размер не сказан'
        print(f'             маленькая {a.width}×{a.height}, {len(small) // 1024} КБ; большая {b.width}×{b.height}, {len(big) / 1e6:.1f} МБ, обещали {said}')
        b.convert('RGB').resize((640, round(640 * b.height / b.width))).save(folder / f'{found.source.replace(" ", "-")}.jpg', quality=88)


def whole(words, folder):
    """Поиск целиком, как в окне: сколько карточек пришло и когда. Снимок первых двадцати четырёх."""
    start, news, done = time.monotonic(), [], threading.Event()

    def tell(what, value):
        news.append((time.monotonic() - start, what, value))
        if what == 'finds' and value.get('done'):
            done.set()
    g = gallery.Gallery(tell)
    g.find(words)
    done.wait(40)
    keys = [c['key'] for _, what, value in news if what == 'finds' for c in value['cards']]
    until = time.monotonic() + 30
    while time.monotonic() < until and sum(what == 'preview' for _, what, _ in news) < len(keys):
        time.sleep(0.1)
    first = next((at for at, what, value in news if what == 'finds' and value['cards']), 0)
    shown = [key for key in keys if key in g.shots]
    print(f'  «{words}» → {g.ask.words!r}: карточек {len(keys)}, первые через {first:.1f} с, картинки у {len(shown)} через {news[-1][0]:.1f} с', news[-1][2].get('trouble', ''))
    sheet = Image.new('RGB', (6 * 320, 4 * 200), '#1A1512')
    draw = ImageDraw.Draw(sheet)
    for n, key in enumerate(shown[:24]):
        with Image.open(io.BytesIO(g.shots[key])) as image:
            image.thumbnail((312, 176))
            sheet.paste(image, (n % 6 * 320 + 4, n // 6 * 200 + 4))
        draw.text((n % 6 * 320 + 6, n // 6 * 200 + 184), g.found[key].source, fill='#EBD9BC')
    sheet.save(folder / f'{"-".join(g.ask.words.split()) or "best"}.jpg', quality=88)


def main(folder, *words):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.WARNING, format='             %(message)s')
    broken = []
    print('Собрания по одному')
    for source in gallery.Gallery(lambda *_: None).sources:
        try:
            good = [found for what in ASKS[source.id] for found in ask(source, what)]
            if not good:
                raise gallery.Silence('ничего не подошло')
            download(good[0], folder)
        except (gallery.Silence, OSError, LookupError, TypeError, ValueError, AttributeError) as e:
            broken.append(source.id)
            print(f'  {source.id}: {e!r}')
    print('Перевод')
    for word in words or WORDS:
        found = foreign.english(word, gallery.wikipedia)
        print(f'  {word} → {found}')
        if foreign.RUSSIAN.search(found):
            broken.append('Википедия')
    print('Поиск целиком')
    for word in ['', *(words or WORDS[:3])]:
        whole(word, folder)
    print(f'Не ответили как надо: {", ".join(dict.fromkeys(broken))}' if broken else 'Все собрания отвечают')
    return bool(broken)


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
