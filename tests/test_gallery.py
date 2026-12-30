"""«Взять готовую»: ответы служб здесь записаны заранее, сами службы не спрашиваем. Живую проверку делает tests/gallery_run.py."""
import email.utils
import gzip
import io
import json
import os
import socket
import threading
import time
import unittest
import urllib.error
import urllib.request
from collections import Counter
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import mock
from urllib.parse import parse_qs, quote, urlsplit

from PIL import Image

from animated_wall import foreign, gallery, lang
from animated_wall.gallery import Ask, Found, Gallery, Pace, Silence


def picture(size=(640, 360), kind='JPEG'):
    out = io.BytesIO()
    Image.new('RGB', size, '#336699').save(out, kind)
    return out.getvalue()


COMMONS = {'batchcomplete': True, 'continue': {'gsroffset': 24, 'continue': 'gsroffset||'}, 'query': {'pages': [
    {'pageid': 2, 'ns': 6, 'title': 'File:Lake_Bled from the mountain.jpg', 'index': 2, 'imageinfo': [{
        'width': 6000, 'height': 3375, 'mime': 'image/jpeg', 'url': 'https://upload.wikimedia.org/wikipedia/commons/a/ab/Lake_Bled.jpg',
        'thumburl': 'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Lake_Bled.jpg/500px-Lake_Bled.jpg', 'descriptionurl': 'https://commons.wikimedia.org/wiki/File:Lake_Bled.jpg',
        'extmetadata': {'LicenseShortName': {'value': 'CC BY-SA 4.0'}, 'LicenseUrl': {'value': 'https://creativecommons.org/licenses/by-sa/4.0'},
                        'Artist': {'value': '<a href="//commons.wikimedia.org/wiki/User:Ann">User:Ann&nbsp;Lee</a> This file was uploaded with Commonist .'}}}]},
    {'pageid': 1, 'ns': 6, 'title': 'File:Tall tower.jpg', 'index': 1, 'imageinfo': [{
        'width': 3000, 'height': 5000, 'mime': 'image/jpeg', 'url': 'https://upload.wikimedia.org/t.jpg', 'thumburl': 'https://upload.wikimedia.org/500px-t.jpg',
        'descriptionurl': 'https://commons.wikimedia.org/wiki/File:Tall.jpg', 'extmetadata': {}}]},
    {'pageid': 3, 'ns': 6, 'title': 'File:Map.svg', 'index': 3, 'imageinfo': [{'width': 3000, 'height': 2000, 'mime': 'image/svg+xml', 'url': 'x', 'descriptionurl': 'x'}]}]}}
SHELVES = {'lakes': ['File:Lake_Bled from the mountain.jpg', 'File:Tall tower.jpg'], 'mountains': ['File:Lake_Bled from the mountain.jpg', 'File:Map.svg'], 'fog': ['File:Map.svg']}


def photo(number, text, size=(4032, 3024), author='Joe'):
    sizes = {'medium': {'source_url': f'https://pd.w.org/{number}-300.jpg'}, 'medium_large': {'source_url': f'https://pd.w.org/{number}-768.jpg'}}
    return {'id': number, 'link': f'https://wordpress.org/photos/photo/{number}/', 'title': {'rendered': f'{text},&hellip;'}, 'content': {'rendered': f'<p>{text}, with more words. </p>\n'},
            '_embedded': {'author': [{'name': author}], 'wp:featuredmedia': [{'source_url': f'https://pd.w.org/{number}.jpg', 'media_details': {'width': size[0], 'height': size[1], 'sizes': sizes}}]}}


WORDPRESS = [photo(1, 'Foggy lake'), photo(2, 'Tall lake', (3024, 4032)), {'id': 3}, photo(4, 'Nude by the lake')]
CLEVELAND = {'info': {'total': 21}, 'data': [{'id': 135299, 'title': 'The Lake', 'share_license_status': 'CC0', 'url': 'https://clevelandart.org/art/1.1',
                                             'creators': [{'description': 'Jane Doe (American, 1850–1900)'}],
                                             'images': {'web': {'url': 'https://openaccess-cdn.clevelandart.org/1_web.jpg', 'width': '893', 'height': '700'},
                                                        'print': {'url': 'https://openaccess-cdn.clevelandart.org/1_print.jpg', 'width': '3400', 'height': '2665'}}}]}
CHICAGO = {'pagination': {'total_pages': 1}, 'config': {'iiif_url': 'https://www.artic.edu/iiif/2'}, 'data': [
    {'id': 7, 'title': 'Bay', 'artist_title': 'Bo', 'image_id': 'i-7', 'is_public_domain': True, 'artwork_type_title': 'Painting', 'thumbnail': {'width': 5000, 'height': 3500}},
    {'id': 8, 'title': 'Vase', 'artist_title': 'Bo', 'image_id': 'i-8', 'is_public_domain': True, 'artwork_type_title': 'Vessel', 'thumbnail': {'width': 5000, 'height': 3500}}]}
WALLHAVEN = {'data': [{'id': '94x38z', 'url': 'https://wallhaven.cc/w/94x38z', 'purity': 'sfw', 'category': 'anime', 'dimension_x': 3840, 'dimension_y': 2160, 'file_type': 'image/png',
                       'path': 'https://w.wallhaven.cc/full/94/wallhaven-94x38z.png', 'thumbs': {'large': 'https://th.wallhaven.cc/lg/94/94x38z.jpg'}}], 'meta': {'last_page': 2}}
PIXABAY = {'totalHits': 1, 'hits': [{'id': 5, 'tags': 'lake, water', 'user': 'Max', 'pageURL': 'https://pixabay.com/photos/5/', 'webformatURL': 'https://pixabay.com/get/5_640.jpg',
                                     'largeImageURL': 'https://pixabay.com/get/5_1280.jpg', 'imageURL': 'https://pixabay.com/get/5.jpg', 'imageWidth': 4000, 'imageHeight': 2250}]}


class Net:
    """Интернет, который отвечает заранее записанным."""

    def __init__(self, **changed):
        self.asked, self.answers = [], {
            'commons.wikimedia.org': self.commons, 'wordpress.org': WORDPRESS, 'openaccess-api.clevelandart.org': CLEVELAND, 'api.artic.edu': CHICAGO,
            'wallhaven.cc': WALLHAVEN, 'pixabay.com': PIXABAY, 'collectionapi.metmuseum.org': self.met, 'ru.wikipedia.org': {}, **changed}

    def commons(self, url):
        """Полки лучших снимков и поиск."""
        ask = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        name = 'Category:Featured pictures of '
        if ask.get('list') == 'categorymembers':
            return {'query': {'categorymembers': [{'ns': 6, 'title': title} for title in SHELVES.get(ask['cmtitle'].removeprefix(name), [])]}}
        if ask['prop'] == 'categoryinfo':
            return {'query': {'pages': [{'ns': 14, 'title': title, **({'categoryinfo': {'files': len(SHELVES[title.removeprefix(name)])}} if title.removeprefix(name) in SHELVES else {'missing': True})}
                                        for title in ask['titles'].split('|')]}}
        return COMMONS

    def met(self, url):
        if '/search' in url:
            return {'total': 1, 'objectIDs': [436524]}
        return {'objectID': 436524, 'isPublicDomain': True, 'title': 'Sunflowers', 'artistDisplayName': 'Vincent van Gogh', 'objectURL': 'https://www.metmuseum.org/art/collection/search/436524',
                'primaryImage': 'https://images.metmuseum.org/big.jpg', 'primaryImageSmall': 'https://images.metmuseum.org/small.jpg'}

    def __call__(self, url, most=0, patience=0, going=lambda: True, wait=0):
        gallery.proper(url)
        self.asked.append(url)
        answer = self.answers.get(urlsplit(url).hostname)
        if answer is None or urlsplit(url).path.endswith(('.jpg', '.png')):
            return picture()
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer(url) if callable(answer) else answer).encode()

    def query(self, host):
        return [{k: v[0] for k, v in parse_qs(urlsplit(u).query).items()} for u in self.asked if urlsplit(u).hostname == host]


def rest(shop):
    """Дождаться, пока галерея всё спросит и докачает."""
    for pool in (shop.asks, shop.pool, shop.loads):
        pool.shutdown()


class Case(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(gallery.Wikimedia, 'pace', Pace((1000, 1))))       # здесь она не настоящая и не торопит. Темп проверяет Polite

    def search(self, net=None, key='', rounds=1, **ask):
        """Найти и дождаться конца: (галерея, все карточки, последняя новость)."""
        news, ready = [], threading.Event()

        def tell(name, value):
            news.append((name, value))
            if value.get('done'):
                ready.set()
        self.net = net or Net()
        with mock.patch.object(gallery, 'fetch', self.net), mock.patch.object(gallery, 'FIRST', 0.2), mock.patch.object(gallery.Wikimedia, 'AGAIN', (0.01, 0.01)):
            found = Gallery(tell, lambda: key)
            found.find(**ask)
            for n in range(rounds):
                self.assertTrue(ready.wait(10))
                ready.clear()
                if n < rounds - 1:
                    found.more()
            rest(found)
        self.previews = {v['key']: v['good'] for name, v in news if name == 'preview'}
        return found, [c for name, v in news if name == 'finds' for c in v['cards']], [v for name, v in news if name == 'finds'][-1]


class Search(Case):
    def shelves(self):
        """С каких полок взяли снимки."""
        return [q['cmtitle'].removeprefix('Category:Featured pictures of ') for q in self.net.query('commons.wikimedia.org') if q.get('list') == 'categorymembers']

    def test_first_look_is_the_best_of_wikimedia(self):
        found, cards, end = self.search()
        self.assertEqual([(c['title'], c['author'], c['licence'], c['source'], c['size']) for c in cards], [('Lake Bled from the mountain', 'Ann Lee', 'CC BY-SA 4.0', 'Wikimedia Commons', '6000×3375')])
        self.assertEqual({urlsplit(u).hostname for u in self.net.asked}, {'commons.wikimedia.org', 'upload.wikimedia.org'})
        self.assertEqual(sorted(self.shelves()), sorted(gallery.START))
        self.assertEqual((end['more'], end['trouble'], self.previews), (False, '', {'1': True}))
        lake = found.found['1']
        self.assertEqual(lake.full, 'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Lake_Bled.jpg/3840px-Lake_Bled.jpg')      # не 30 мегабайт, а сколько нужно экрану
        self.assertEqual(found.shots['1'][:2], b'\xff\xd8')

    def test_shelves_take_turns(self):
        """С полных полок не больше, чем с остальных, а порядок в течение дня один и тот же."""
        many = {'lakes': [f'File:Lake {n}.jpg' for n in range(300)], 'fog': ['File:Fog 1.jpg', 'File:Fog 2.jpg', 'File:Lake 7.jpg']}
        with mock.patch.dict(SHELVES, many, clear=True), mock.patch.object(gallery, 'fetch', Net()):
            titles = gallery.Best().titles(Ask())
            self.assertEqual(titles, gallery.Best().titles(Ask()))
        self.assertEqual((len(titles), len(set(titles))), (302, 302))
        self.assertLessEqual({'File:Fog 1.jpg', 'File:Fog 2.jpg', 'File:Lake 7.jpg'}, set(titles[:6]))
        self.assertNotEqual(titles, sorted(titles))

    def test_next_page_goes_on(self):
        many = {'lakes': [f'File:Lake {n}.jpg' for n in range(120)]}
        with mock.patch.dict(SHELVES, many, clear=True):
            _, cards, end = self.search(rounds=3)
        pages = [q['titles'].split('|') for q in self.net.query('commons.wikimedia.org') if q.get('prop') == 'imageinfo']
        self.assertEqual([len(page) for page in pages], [50, 50, 20])
        self.assertEqual(len({title for page in pages for title in page}), 120)
        self.assertEqual((len(cards), end['more']), (1, False))                       # та же картинка второй раз не нужна

    def test_same_question_is_asked_once(self):
        """Человек нажал тему, передумал и вернулся: собрания об этом не спрашивают ещё раз."""
        ready, net = threading.Event(), Net()
        with mock.patch.object(gallery, 'fetch', net):
            found = Gallery(lambda name, value: value.get('done') and ready.set())
            for topic in ('space', 'winter', 'space', 'winter', 'space'):
                found.find(topic=topic)
                self.assertTrue(ready.wait(10))
                ready.clear()
            rest(found)
        asked = [u for u in net.asked if not u.endswith('.jpg')]
        self.assertEqual(len(asked), len(set(asked)))
        self.assertEqual(len(net.query('wordpress.org')), 2)

    def test_spare_source_waits_for_its_turn(self):
        """Отборных хватило: фотографии WordPress приходят, когда человек листает дальше. Их ответ уже есть, второй раз не спрашиваем."""
        with mock.patch.object(gallery, 'ENOUGH', 1):
            _, cards, end = self.search(topic='nature')
            self.assertEqual(([c['source'] for c in cards], end['more']), (['Wikimedia Commons'], True))
            _, cards, _ = self.search(topic='nature', rounds=2)
        self.assertEqual([c['source'] for c in cards], ['Wikimedia Commons', 'WordPress'])
        self.assertEqual([q['page'] for q in self.net.query('wordpress.org')], ['1'])

    def test_words_are_translated_and_only_free_pictures_come(self):
        _, cards, _ = self.search(what='горное озеро')
        self.assertEqual([(c['title'], c['author'], c['licence']) for c in cards], [('Lake Bled from the mountain', 'Ann Lee', 'CC BY-SA 4.0'), ('Foggy lake', 'Joe', 'CC0')])
        self.assertEqual(sorted(self.shelves()), ['lakes', 'mountains'])
        ask, = self.net.query('wordpress.org')
        self.assertEqual((ask['search'], ask['photo-orientations'], ask['orderby']), ('mountain lake', '23', 'relevance'))
        found = next(q['gsrsearch'] for q in self.net.query('commons.wikimedia.org') if 'gsrsearch' in q)
        self.assertTrue(found.startswith('mountain lake filemime:image/jpeg filew:>1919'))
        self.assertTrue(all(c['free'] for c in cards))

    def test_shelves_by_words(self):
        """Чем больше слов совпало, тем выше снимок. Тема и то, что должно ожить, обязательны."""
        shelves = {'lakes': ['File:Bled.jpg', 'File:Old mill.jpg', 'File:Garda.jpg'], 'castles': ['File:Bled.jpg', 'File:Windsor.jpg'], 'the Milky Way': ['File:Arch.jpg'], 'snow': ['File:Garda.jpg', 'File:Road.jpg', 'File:Frozen river.jpg'],
                   'landscapes in Iceland': ['File:Geyser.jpg'], 'Iceland': ['File:Horse.jpg']}

        def titles(*ask, **more):
            return [t[5:-4] for t in gallery.Best().titles(Ask(*ask, **more))]
        with mock.patch.dict(SHELVES, shelves, clear=True), mock.patch.object(gallery, 'fetch', Net()):
            both = titles('castle lake')
            self.assertEqual((both[0], set(both)), ('Bled', {'Bled', 'Old mill', 'Garda', 'Windsor'}))
            self.assertEqual(titles('old mill lake')[0], 'Old mill')                    # слово нашлось в самом названии
            self.assertEqual(titles('milky way'), ['Arch'])
            self.assertEqual(titles('iceland'), ['Geyser', 'Horse'])                    # у страны сначала пейзажи
            self.assertEqual(titles('lake', 'winter'), ['Garda'])
            self.assertEqual(set(titles('', 'winter')), {'Garda', 'Road', 'Frozen river'})
            self.assertEqual(set(titles('', 'winter', alive=('water',))), {'Garda', 'Frozen river'})      # с двух полок сразу или по названию
            self.assertEqual([titles('dark'), titles('теремок')], [[], []])             # не знаем, что это: лучше ничего, чем что попало
        with mock.patch.dict(SHELVES, {'galaxies': ['File:Map of the sky.jpg', 'File:NGC 1300.jpg']}, clear=True), mock.patch.object(gallery, 'fetch', Net()):
            self.assertEqual([titles('', 'space'), set(titles('galaxy'))], [['NGC 1300'], {'NGC 1300', 'Map of the sky'}])      # карту даём, только когда искали словами
            self.assertEqual([{f.shape for f in gallery.Best().page(ask, 0)[0]} for ask in (Ask(topic='space'), Ask('galaxy'))], [{1}, {1.3}])      # туманности бывают и квадратные

    def test_fire_is_picked_by_hand(self):
        """Костры, свечи и лаву отбирал человек: сами полки свои, Викимедиа отвечает только за снимки. На листе они идут по очереди."""
        net, ours = Net(), gallery.OURS
        with mock.patch.object(gallery, 'fetch', net):
            fire = [title.removeprefix('File:') for title in gallery.Best().titles(Ask(alive=('fire',)))]
            self.assertEqual((sorted(fire), net.asked), (sorted(title for some in ours.values() for title in some), []))
            self.assertEqual({name for title in fire[:3] for name, some in ours.items() if title in some}, set(ours))
            self.assertEqual(len(gallery.Best().titles(Ask('candles'))), len(ours['candles']))
        shots = [SimpleNamespace(id=f'File:{ours[name][0]}') for name in ('fire', 'candles', 'lava')]
        with mock.patch.object(gallery, 'fetch', net), mock.patch.object(gallery.Best, 'pictures', return_value=(shots, False)):
            gallery.Best().page(Ask(alive=('fire',)), 0)
        self.assertEqual([f.fire for f in shots], ['fire', 'candles', 'lava'])

    def test_busy_search_is_asked_again(self):
        """Поиск Викимедиа занят через раз и говорит об этом внутри обычного ответа."""
        busy, tries = {'error': {'code': 'cirrussearch-too-busy-error', 'info': 'Search is currently too busy.'}}, []

        def commons(url):
            if 'gsrsearch' not in url:
                return Net().commons(url)
            tries.append(url)
            return busy if len(tries) < 3 else COMMONS
        _, cards, end = self.search(Net(**{'commons.wikimedia.org': commons, 'wordpress.org': []}), what='теремок')
        self.assertEqual((len(tries), len(cards), end['trouble']), (3, 1, ''))
        _, cards, end = self.search(Net(**{'commons.wikimedia.org': lambda url: busy if 'gsrsearch' in url else Net().commons(url), 'wordpress.org': []}), what='теремок')
        self.assertEqual((cards, end['trouble']), ([], 'busy'))                         # так и не ответил: это не то же самое, что «ничего нет»

    def test_nobody_waits_for_the_slow_one(self):
        """Поиск Викимедиа отвечает долго: фотографии WordPress уже на листе."""
        net = Net()

        def commons(url):
            if 'gsrsearch' in url:
                time.sleep(0.4)
            return net.commons(url)
        _, cards, _ = self.search(Net(**{'commons.wikimedia.org': commons}), what='mill')
        self.assertEqual([c['title'] for c in cards], ['Foggy lake', 'Lake Bled from the mountain'])

    def test_for_myself_only(self):
        """Фильтр прав снят: появляются Wallhaven и Pixabay со своим ключом."""
        found, cards, _ = self.search(what='lake', free=False, key='secret')
        self.assertEqual({(c['source'], c['free']) for c in cards}, {('Wikimedia Commons', True), ('WordPress', True), ('Wallhaven', False), ('Pixabay', False)})
        ask, = self.net.query('wallhaven.cc')
        self.assertEqual((ask['purity'], ask['categories'], ask['atleast'], ask['q']), ('100', '100', '1920x1080', 'lake'))
        self.assertEqual(self.net.query('pixabay.com')[0]['safesearch'], 'true')
        self.assertFalse(any('Nude' in c['title'] for c in cards))
        self.search(what='lake', free=False)
        self.assertEqual(self.net.query('pixabay.com'), [])                            # без ключа не спрашиваем

    def test_paintings_come_from_museums(self):
        found, cards, _ = self.search(topic='art')
        self.assertEqual({(c['source'], c['title'], c['author']) for c in cards},
                         {('Cleveland Museum of Art', 'The Lake', 'Jane Doe'), ('Art Institute of Chicago', 'Bay', 'Bo'), ('The Met', 'Sunflowers', 'Vincent van Gogh')})
        self.assertEqual(self.net.query('api.artic.edu')[0]['q'], 'landscape')
        self.assertEqual({f.full for f in found.found.values() if f.canvas}, {'https://openaccess-cdn.clevelandart.org/1_print.jpg', 'https://www.artic.edu/iiif/2/i-7/full/1686,/0/default.jpg',
                                                                             'https://images.metmuseum.org/big.jpg'})

    def test_anime_lives_only_on_wallhaven(self):
        self.search(topic='anime', free=False)
        self.assertEqual(self.net.query('wallhaven.cc')[0]['categories'], '010')
        self.assertEqual({urlsplit(u).hostname for u in self.net.asked}, {'wallhaven.cc', 'th.wallhaven.cc'})

    def test_strange_wikipedia_does_not_stop_the_search(self):
        """Она ответила не тем, чего ждали: ищем так, как написал человек."""
        with self.assertLogs('animated_wall.gallery', 'WARNING'):
            _, cards, last = self.search(Net(**{'ru.wikipedia.org': ['что-то новое']}), what='бармаглот')
        self.assertTrue(last['done'])
        self.assertIn('бармаглот', self.net.query('commons.wikimedia.org')[-1].get('gsrsearch', ''))

    def test_one_silent_service_does_not_spoil_the_rest(self):
        for answer in (Silence('429', busy=True), {'code': 'совсем другое'}, [{'id': 1}]):
            _, cards, end = self.search(Net(**{'wordpress.org': answer}), what='lake')
            self.assertEqual((len(cards), end['trouble']), (1, ''), answer)
        for silence, why in ((Silence('нет сети'), 'net'), (Silence('429', busy=True), 'busy')):
            _, cards, end = self.search(Net(**{'wordpress.org': silence, 'commons.wikimedia.org': silence}), what='lake')
            self.assertEqual((cards, end['trouble'], end['more']), ([], why, False))

    def test_narrow_picture_leaves_when_it_is_seen(self):
        """Музей размера не сказал: узкая картина уходит, когда её стало видно."""
        net = Net()
        whole = net.__call__
        with mock.patch.object(Net, '__call__', lambda self, url, *a, **k: picture((300, 600)) if 'images.metmuseum.org' in url else whole(url, *a, **k)):
            _, cards, _ = self.search(net, topic='art')
        met = next(c['key'] for c in cards if c['source'] == 'The Met')
        self.assertEqual([k for k, good in self.previews.items() if not good], [met])


def broken(how):
    """Сайт на этом же компьютере, который обрывает ответ на середине. Возвращает его адрес."""
    head = b'HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n'
    said = {'length': head + b'Content-Length: 4096\r\n\r\n{"data": ', 'chunks': head + b'Transfer-Encoding: chunked\r\n\r\n1000\r\n{"data": ',
            'junk': b'\x00\x01 nonsense\r\n\r\n', 'nothing': b''}[how]
    place = socket.create_server(('127.0.0.1', 0))

    def run():
        while True:
            try:
                line, _ = place.accept()
            except OSError:                            # проверка кончилась
                return
            with line:
                line.recv(4000)
                line.sendall(said)
                line.shutdown(socket.SHUT_WR)
    threading.Thread(target=run, daemon=True).start()
    return place, f'http://127.0.0.1:{place.getsockname()[1]}/api'


class Line(unittest.TestCase):
    """Связь оборвалась на середине ответа."""

    def setUp(self):
        self.enterContext(mock.patch.object(gallery, 'proper', lambda url: None))
        self.enterContext(mock.patch.object(gallery, 'opener', lambda: urllib.request.build_opener()))

    def test_half_an_answer_is_no_answer(self):
        for how in ('length', 'chunks', 'junk', 'nothing'):
            place, url = broken(how)
            with self.subTest(how), place, self.assertRaises(Silence):
                gallery.fetch(url)

    def test_the_rest_of_the_sheet_is_alive(self):
        """Одно собрание оборвалось, другое ответило так, как никто не ждал: карточки остальных на месте, и листать можно дальше."""
        class Half(gallery.Source):
            id = 'half'

            def page(self, ask, n):
                return self.all(self.json(url)), False

        class Strange(gallery.Source):
            id = 'strange'

            def page(self, ask, n):
                raise RuntimeError('такого никто не ждал')

        class Good(gallery.Source):
            id = name = 'good'

            def page(self, ask, n):
                return [Found('good', '1', f'Lake {n}', 'Ann', 'CC0', 'https://cc0', 'https://x.org/1', f'https://x.org/{n}s.jpg', f'https://x.org/{n}.jpg', 4000, 2000)], True
        place, url = broken('chunks')
        news, over = [], threading.Event()
        shop = Gallery(lambda name, value: (news.append((name, value)), value.get('done') and over.set()))
        shop.sources = [Half(), Strange(), Good()]
        with place, mock.patch.object(shop, 'shoot', lambda *a: None):
            for n in (1, 2):
                over.clear()
                shop.more() if n > 1 else shop.find('lake', turn=1)
                self.assertTrue(over.wait(10), 'лист ждёт вечно')
                self.assertEqual((sum(len(v['cards']) for name, v in news if name == 'finds'), shop.busy), (n, False))
        shop.pool.shutdown()

    def test_card_with_half_a_picture_leaves(self):
        place, url = broken('length')
        news = []
        shop = Gallery(lambda name, value: news.append((name, value)))
        shop.found['1'] = Found('x', '1', 'Lake', '', 'CC0', '', '', url, url)
        with place:
            shop.shoot('1', shop.turn)
        self.assertEqual(news, [('preview', {'key': '1', 'good': False})])
        shop.pool.shutdown()


class Street:
    """Интернет под самой программой: ответ идёт не сразу, а мы считаем, сколько их идёт разом. Может попросить подождать или сжать ответ."""

    def __init__(self, net, busy=None, packed=False):
        """busy: {сервер: (код, заголовки, сколько раз)}."""
        self.net, self.busy, self.packed, self.lock = net, dict(busy or {}), packed, threading.Lock()
        self.now, self.most, self.log = Counter(), Counter(), []

    def times(self, host):
        """Когда спрашивали этот сервер."""
        return [at for name, at in self.log if name == host]

    @contextmanager
    def open(self, request, timeout=0):
        host = urlsplit(request.full_url).hostname
        with self.lock:
            self.now[host] += 1
            self.most[host] = max(self.most[host], self.now[host])
            self.log.append((host, time.monotonic()))
            code, headers, left = self.busy.get(host, (0, {}, 0))
            self.busy[host] = code, headers, left - 1
        try:
            time.sleep(0.03)
            if left > 0:
                raise urllib.error.HTTPError(request.full_url, code, 'busy', headers, None)
            data = self.net(request.full_url)
            yield SimpleNamespace(read=io.BytesIO(gzip.compress(data) if self.packed else data).read, length=None, headers={'Content-Encoding': 'gzip'} if self.packed else {})
        finally:
            with self.lock:
                self.now[host] -= 1


def plenty(url):
    """Викимедиа, у которой на каждой полке по шесть снимков."""
    ask = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
    if ask.get('list') == 'categorymembers':
        return {'query': {'categorymembers': [{'title': f'File:{ask["cmtitle"].split(" of ")[1]} {n}.jpg'} for n in range(6)]}}
    lake = COMMONS['query']['pages'][0]
    shot = lake['imageinfo'][0]
    return {'query': {'pages': [lake | {'title': title, 'imageinfo': [shot | {name: shot[name].replace('Lake_Bled.jpg', quote(title[5:])) for name in ('url', 'thumburl')} | {
        'extmetadata': shot['extmetadata'] | {'Artist': {'value': title}}}]} for title in ask.get('titles', '').split('|')]}}


class Polite(unittest.TestCase):
    """Как просят обращаться к себе сами собрания."""

    def setUp(self):
        for name, many in (('PICTURES', 2), ('QUESTIONS', 1)):                         # просьба подождать из одной проверки не должна дойти до другой
            self.enterContext(mock.patch.object(gallery, name, gallery.Host(many)))
        self.enterContext(mock.patch.object(gallery.Wikimedia, 'pace', Pace(*gallery.Wikimedia.pace.limits)))

    def look(self, street, seconds=15, before=lambda shop: None, **ask):
        """Искать и дождаться всех картинок: (галерея, карточки, последняя новость, у каких карточек есть картинка)."""
        news, over = [], threading.Event()
        shop = Gallery(lambda name, value: (news.append((name, value)), value.get('done') and over.set()))
        with mock.patch.object(gallery, 'opener', lambda: street):
            before(shop)
            shop.find(**ask)
            self.assertTrue(over.wait(seconds))
            cards, end = [c['key'] for name, v in news if name == 'finds' for c in v['cards']], time.monotonic() + seconds
            while sum(name == 'preview' for name, _ in news) < len(cards) and time.monotonic() < end:
                time.sleep(0.02)
            shop.watch([])
        return shop, cards, next(v for name, v in reversed(news) if name == 'finds'), [v['key'] for name, v in news if name == 'preview' and v['good']]

    def test_wikimedia_gets_one_question_and_two_pictures(self):
        """https://wikitech.wikimedia.org/wiki/Robot_policy: вопросы по одному и меньше пяти в секунду, картинок не больше двух сразу."""
        street = Street(Net(**{'commons.wikimedia.org': plenty}))
        _, cards, _, good = self.look(street)
        self.assertEqual((len(cards), len(good)), (50, 50))
        self.assertEqual((street.most['commons.wikimedia.org'], street.most['upload.wikimedia.org']), (1, 2))
        asked = street.times('commons.wikimedia.org')
        self.assertEqual(len(asked), len(gallery.START) + 1)
        self.assertGreater(min(late - early for early, late in zip(asked, asked[4:])), 0.95)

    def test_told_to_wait(self):
        """Сервер картинок просит подождать секунду: ждём, и ни одна карточка не пропадает."""
        street = Street(Net(**{'commons.wikimedia.org': plenty}), {'upload.wikimedia.org': (429, {'Retry-After': '1'}, 1)})
        _, cards, _, good = self.look(street)
        self.assertEqual(sorted(good), sorted(cards))
        first, *rest = street.times('upload.wikimedia.org')
        self.assertLessEqual(sum(at - first < 1 for at in rest), 1)                     # вторая картинка в эту секунду уже шла

    def test_how_long_to_wait(self):
        """Просят подождать кто как: сколько секунд, до какого часа или до какой секунды с 1970 года. Не сказали: пять."""
        now, stamp = time.time(), email.utils.formatdate
        for headers, seconds in (({'Retry-After': '11'}, 11), ({'Retry-After': stamp(now + 20, usegmt=True)}, 20), ({'X-RateLimit-Reset': '3'}, 3), ({'X-RateLimit-Reset': str(int(now + 30))}, 30),
                                 ({}, 5), ({'Retry-After': 'скоро'}, 5), ({'Retry-After': '0'}, 1), ({'Retry-After': stamp(now - 9, usegmt=True)}, 1), ({'Retry-After': '99999'}, 3600)):
            self.assertAlmostEqual(gallery.pause(headers), seconds, delta=2 if seconds in (20, 30) else 0, msg=headers)

    def test_told_to_wait_for_long(self):
        """Викимедиа просит подождать две минуты: больше её не трогаем, а человеку говорим, что собрания заняты."""
        street = Street(Net(), {'commons.wikimedia.org': (429, {'Retry-After': '120'}, 99)})
        with self.assertLogs('animated_wall.gallery', 'WARNING'):
            _, cards, end, _ = self.look(street, what='lake castle', topic='anime', free=True)
            self.assertEqual((cards, end['trouble'], len(street.times('commons.wikimedia.org'))), ([], 'busy', 1))
            self.look(street, what='lake')
        self.assertEqual(len(street.times('commons.wikimedia.org')), 1)

    def test_old_search_gives_way(self):
        """Человек уже ищет другое: на полки прежнего поиска новый не ждёт."""
        street = Street(Net(**{'commons.wikimedia.org': plenty}))

        def before(shop):
            shop.find()
            while len(street.times('commons.wikimedia.org')) < 2:
                time.sleep(0.01)
        self.look(street, before=before, topic='winter')
        self.assertLess(len(street.times('commons.wikimedia.org')), 9)

    def test_packed_answer(self):
        """Ответ просим сжатым. Распаковываем не больше, чем разрешено."""
        street = Street(Net(**{'commons.wikimedia.org': plenty}), packed=True)
        _, cards, _, good = self.look(street, topic='winter')
        self.assertEqual((sorted(good), len(cards)), (sorted(cards), 19))
        with mock.patch.object(gallery, 'opener', lambda: Street(lambda url: b' ' * 5_000_000, packed=True)), self.assertRaises(Silence):
            gallery.fetch('https://x.org/a', most=1_000_000)

    def test_pixabay_is_asked_once_a_day(self):
        """https://pixabay.com/api/docs/: ответы помним сутки, даже если программу закрывали. Ключа в этих файлах нет."""
        with TemporaryDirectory() as folder:
            net, home = Net(), Path(folder) / 'find'

            def search():
                over = threading.Event()
                shop = Gallery(lambda name, value: value.get('done') and over.set(), lambda: 'secret', home)
                shop.sources = []
                shop.find('lake', free=False)
                self.assertTrue(over.wait(10))
                rest(shop)
                return sum('q' in q for q in net.query('pixabay.com')), len(shop.found)
            with mock.patch.object(gallery, 'fetch', net):
                self.assertEqual([search(), search()], [(1, 1), (1, 1)])
                kept, = home.iterdir()
                self.assertNotIn('secret', kept.name + kept.read_text(encoding='utf-8'))
                os.utime(kept, (time.time() - 90000,) * 2)                              # вчерашний ответ: ссылки на картинки в нём уже не работают
                (home / 'old.json').write_text('{}', encoding='utf-8')
                os.utime(home / 'old.json', (time.time() - 90000,) * 2)
                self.assertEqual(search(), (2, 1))
                self.assertEqual([p.name for p in home.iterdir()], [kept.name])


class Closed(unittest.TestCase):
    def test_closed_sheet_loads_nothing(self):
        """Лист закрыли: маленькие картинки больше не качаем. Вернулись: докачиваем остальные, и ни одна карточка не пропала."""
        came, halfway = [], threading.Event()

        def slow(url, most=0, patience=0, going=lambda: True, wait=0):
            for _ in range(20):                        # картинка приходит по кусочкам
                time.sleep(0.01)
                if not going():
                    raise gallery.Dropped('уже не нужно')
            came.append(url)
            if len(came) == 8:
                halfway.set()
            return picture()
        news = []
        shop = Gallery(lambda name, value: news.append((name, value)))
        with mock.patch.object(gallery, 'fetch', slow):
            for n in range(1, 41):
                shop.found[str(n)] = Found('x', str(n), 'Lake', '', 'CC0', '', '', f'https://x.org/{n}.jpg', '')
                shop.pool.submit(shop.shoot, str(n), shop.turn)
            self.assertTrue(halfway.wait(10))
            shop.watch([])
            time.sleep(0.3)
            before = len(came)
            time.sleep(0.5)
            self.assertEqual(len(came), before)
            self.assertLess(before, 20)
            shop.watch(['1'])
            end = time.monotonic() + 10
            while len(news) < 40 and time.monotonic() < end:
                time.sleep(0.05)
            shop.watch([])
            shop.pool.shutdown()
        self.assertEqual((len(came), len(set(came))), (40, 40))
        self.assertEqual(sum(value['good'] for name, value in news if name == 'preview'), 40)


class Rules(unittest.TestCase):
    def test_pace(self):
        pace = Pace((2, 0.3), (5, 60))
        start = time.monotonic()
        for _ in range(5):
            pace.turn()
        self.assertGreater(time.monotonic() - start, 0.55)                              # по две за раз
        with self.assertRaises(Silence) as trouble:
            pace.turn()
        self.assertTrue(trouble.exception.busy)

    def test_only_ordinary_addresses(self):
        for url in ('http://example.org/a.jpg', 'https://localhost/a.jpg', 'https://192.168.0.1/a.jpg', 'https://[::1]/a.jpg', 'file:///c:/a.jpg', 'https://router.local/a.jpg', 'https://intranet/a'):
            with self.assertRaises(Silence, msg=url):
                gallery.proper(url)
        gallery.proper('https://upload.wikimedia.org/a.jpg')

    def test_what_fits_the_screen(self):
        def fits(w, h, title='Lake', **more):
            return Found('x', '1', title, '', 'CC0', 'https://terms', 'https://page', '', '', w, h, **more).fits()
        for size, good in (((1920, 1080), True), ((1600, 900), False), ((3000, 5000), False), ((3000, 2400), False), ((9000, 1500), False), ((4032, 3024), True), ((0, 0), True)):
            self.assertEqual(fits(*size), good, size)
        self.assertTrue(fits(1686, 1300, canvas=True))
        self.assertTrue(fits(3000, 3000, shape=1))
        self.assertTrue(fits(1280, 853, least=gallery.SOFT))                           # Pixabay крупнее не даёт, а подключил его сам человек
        self.assertFalse(Found('x', '1', 'Lake', 'Ann', 'CC BY 4.0', 'https://terms', '', '', '', 1920, 1080).fits())      # автора без ссылки не назвать
        self.assertFalse(fits(1920, 1080, 'Naked truth'))

    def test_words_take_turns(self):
        ask = Ask('castle', alive=('water',))
        self.assertEqual([ask.turn(n) for n in (0, 1, 4)], [('castle lake', 0), ('castle river', 0), ('castle lake', 1)])
        self.assertEqual((Ask().turn(2), Ask('lake').turn(2)), (('', 2), ('lake', 2)))

    def test_download(self):
        """Берём только картинку: вместо неё могли прислать страницу."""
        with TemporaryDirectory() as folder:
            home, shop = Path(folder), Gallery(lambda *_: None)
            shop.found['1'] = Found('x', '1', 'Lake', '', 'CC0', '', '', '', 'https://x.org/1.jpg')
            with mock.patch.object(gallery, 'fetch', lambda *a, **k: picture()):
                self.assertEqual(shop.take('1', home / 'new' / '1').title, 'Lake')
            self.assertTrue((home / 'new' / '1').exists())
            whole = picture((2400, 1350))
            for wrong in (b'<html>not found</html>', whole[:len(whole) // 2]):         # половина картинки тоже не картинка
                with mock.patch.object(gallery, 'fetch', lambda *a, **k: wrong), self.assertRaises(Silence):
                    shop.take('1', home / '2')
            shop.pool.shutdown()

    def test_credit(self):
        lake = {'title': 'Lake', 'author': 'Ann', 'licence': 'CC BY-SA 4.0', 'terms': 'https://by-sa', 'page': 'https://x.org/lake'}
        self.assertEqual(gallery.credit(lake), 'Картинка: «Lake», Ann, https://x.org/lake\nЛицензия: CC BY-SA 4.0, https://by-sa\nДвижение добавлено в Animated Wall. Обои под той же лицензией.')
        self.addCleanup(lang.use, 'ru')
        lang.use('en')
        self.assertEqual(gallery.credit(lake | {'author': '', 'licence': 'CC0', 'terms': 'https://cc0'}), 'Picture: “Lake”, https://x.org/lake\nLicence: CC0, https://cc0\nMotion added in Animated Wall.')
        lang.use('de')
        self.assertEqual(gallery.credit(lake), 'Bild: „Lake“, Ann, https://x.org/lake\nLizenz: CC BY-SA 4.0, https://by-sa\nBewegung hinzugefügt mit Animated Wall. Der Hintergrund steht unter derselben Lizenz.')


class Words(unittest.TestCase):
    def test_translation(self):
        def silent(url):
            raise AssertionError(f'эти слова известны: {url}')
        for russian, words in (('озеро ночью', 'lake night'), ('красивые обои с закатом на море', 'sunset sea'), ('северное сияние', 'aurora borealis'), ('деревня в горах', 'village mountains'),
                               ('старый замок в тумане', 'old castle fog'), ('ночной город в неоне', 'city night neon'), ('маяк во время шторма', 'lighthouse storm'), ('lake at night', 'lake at night'), ('', '')):
            self.assertEqual(foreign.english(russian, silent), words, russian)
        self.addCleanup(lang.use, 'ru')
        lang.use('de')
        for german, words in (('See bei Sonnenaufgang, Burg in den Bergen', 'lake sunrise castle mountains'),
                              ('Polarlicht über einem Winterwald', 'aurora borealis winter forest')):
            self.assertEqual(foreign.english(german, silent), words, german)

    def test_unknown_word_comes_from_wikipedia(self):
        asked = []

        def ask(url):
            how = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
            asked.append(how.get('titles') or 'поиск ' + how['gsrsearch'])
            known = {'нойшванштайн': 'Neuschwanstein Castle (Bavaria)', 'поиск мельницы': 'Mill'}.get(asked[-1])
            return {'query': {'pages': [{'langlinks': [{'lang': 'en', 'title': known}]} if known else {'missing': True}]}}
        self.assertEqual(foreign.english('Нойшванштайн зимой', ask), 'neuschwanstein castle winter')
        self.assertEqual(foreign.english('мельницы зимой', ask), 'mill winter')         # статья зовётся «Мельница»: её находит поиск
        self.assertEqual(asked, ['нойшванштайн', 'мельницы', 'поиск мельницы'])
        self.assertEqual(foreign.english('Нойшванштайн зимой', lambda url: {}), 'winter')
        self.assertEqual(foreign.english('Нойшванштайн', lambda url: {}), 'нойшванштайн')      # не знает никто: ищем как есть

    def test_silent_wikipedia_is_no_trouble(self):
        """Доступ закрыли или пришла страница вместо ответа: ищем по остальным словам."""
        for answer in ({'side_effect': Silence('ru.wikipedia.org: 403')}, {'return_value': b'<html>sorry</html>'}):
            with mock.patch.object(gallery, 'fetch', **answer), self.assertLogs(gallery.log, 'WARNING'):
                self.assertEqual(foreign.english('Нойшванштайн зимой', gallery.wikipedia), 'winter')


if __name__ == '__main__':
    unittest.main()
