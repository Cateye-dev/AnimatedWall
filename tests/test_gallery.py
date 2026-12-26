"""«Взять готовую»: ответы служб здесь записаны заранее, сами службы не спрашиваем. Живую проверку делает tests/gallery_run.py."""
import io
import json
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from PIL import Image

from animated_wall import foreign, gallery, lang
from animated_wall.gallery import Ask, Found, Gallery, Pace, Silence


def picture(size=(640, 360), kind='JPEG'):
    out = io.BytesIO()
    Image.new('RGB', size, '#336699').save(out, kind)
    return out.getvalue()


COMMONS = {'batchcomplete': True, 'continue': {'gcmcontinue': 'file|next', 'continue': 'gcmcontinue||'}, 'query': {'pages': [
    {'pageid': 2, 'ns': 6, 'title': 'File:Lake_Bled from the mountain.jpg', 'index': 2, 'imageinfo': [{
        'width': 6000, 'height': 3375, 'mime': 'image/jpeg', 'url': 'https://upload.wikimedia.org/wikipedia/commons/a/ab/Lake_Bled.jpg',
        'thumburl': 'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Lake_Bled.jpg/500px-Lake_Bled.jpg', 'descriptionurl': 'https://commons.wikimedia.org/wiki/File:Lake_Bled.jpg',
        'extmetadata': {'LicenseShortName': {'value': 'CC BY-SA 4.0'}, 'LicenseUrl': {'value': 'https://creativecommons.org/licenses/by-sa/4.0'},
                        'Artist': {'value': '<a href="//commons.wikimedia.org/wiki/User:Ann">Ann&nbsp;Lee</a>'}}}]},
    {'pageid': 1, 'ns': 6, 'title': 'File:Tall tower.jpg', 'index': 1, 'imageinfo': [{
        'width': 3000, 'height': 5000, 'mime': 'image/jpeg', 'url': 'https://upload.wikimedia.org/t.jpg', 'thumburl': 'https://upload.wikimedia.org/500px-t.jpg',
        'descriptionurl': 'https://commons.wikimedia.org/wiki/File:Tall.jpg', 'extmetadata': {}}]},
    {'pageid': 3, 'ns': 6, 'title': 'File:Map.svg', 'index': 3, 'imageinfo': [{'width': 3000, 'height': 2000, 'mime': 'image/svg+xml', 'url': 'x', 'descriptionurl': 'x'}]}]}}
OPENVERSE = {'result_count': 60, 'page_count': 3, 'page_size': 20, 'page': 1, 'results': [
    {'id': 'a1', 'title': 'Foggy lake', 'url': 'http://cdn.stocksnap.io/lake.jpg', 'foreign_landing_url': 'https://stocksnap.io/photo/a1', 'creator': 'Joe', 'license': 'cc0', 'license_version': '1.0',
     'license_url': 'https://creativecommons.org/publicdomain/zero/1.0/', 'source': 'stocksnap', 'category': 'photograph', 'filetype': 'jpg', 'tags': [{'name': 'lake'}], 'mature': False,
     'height': 3000, 'width': 5000, 'thumbnail': 'https://api.openverse.org/v1/images/a1/thumb/', 'unstable__sensitivity': []},
    {'id': 'a2', 'title': 'Private lake', 'url': 'https://x.org/2.jpg', 'foreign_landing_url': 'https://x.org/2', 'creator': 'Kim', 'license': 'by-nc-nd', 'license_version': '2.0', 'license_url': 'https://creativecommons.org/licenses/by-nc-nd/2.0/',
     'mature': False, 'height': 1200, 'width': 2000, 'thumbnail': 'https://api.openverse.org/v1/images/a2/thumb/'},
    {'id': 'a3', 'title': 'Something', 'url': 'https://x.org/3.jpg', 'license': 'by', 'mature': True, 'height': 1200, 'width': 2000, 'thumbnail': 'https://x.org/3s.jpg'},
    {'id': 'a4', 'title': 'Nude by the lake', 'url': 'https://x.org/4.jpg', 'license': 'by', 'license_version': '2.0', 'mature': False, 'height': 1200, 'width': 2000, 'thumbnail': 'https://x.org/4s.jpg'}]}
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
            'commons.wikimedia.org': COMMONS, 'api.openverse.org': OPENVERSE, 'openaccess-api.clevelandart.org': CLEVELAND, 'api.artic.edu': CHICAGO,
            'wallhaven.cc': WALLHAVEN, 'pixabay.com': PIXABAY, 'collectionapi.metmuseum.org': self.met, **changed}

    def met(self, path):
        if '/search' in path:
            return {'total': 1, 'objectIDs': [436524]}
        return {'objectID': 436524, 'isPublicDomain': True, 'title': 'Sunflowers', 'artistDisplayName': 'Vincent van Gogh', 'objectURL': 'https://www.metmuseum.org/art/collection/search/436524',
                'primaryImage': 'https://images.metmuseum.org/big.jpg', 'primaryImageSmall': 'https://images.metmuseum.org/small.jpg'}

    def __call__(self, url, most=0, patience=0, going=lambda: True, **headers):
        gallery.proper(url)
        self.asked.append(url)
        host, path = urlsplit(url).hostname, urlsplit(url).path
        answer = self.answers.get(host)
        if answer is None or path.endswith(('.jpg', '.png', '/thumb/')):
            return picture()
        if isinstance(answer, Exception):
            raise answer
        return json.dumps(answer(path) if callable(answer) else answer).encode()

    def query(self, host):
        return [{k: v[0] for k, v in parse_qs(urlsplit(u).query).items()} for u in self.asked if urlsplit(u).hostname == host]


class Case(unittest.TestCase):
    def search(self, net=None, key='', rounds=1, **ask):
        """Найти и дождаться конца: (галерея, все карточки, последняя новость)."""
        news, ready = [], threading.Event()

        def tell(name, value):
            news.append((name, value))
            if value.get('done'):
                ready.set()
        self.net = net or Net()
        with mock.patch.object(gallery, 'fetch', self.net), mock.patch.object(gallery, 'FIRST', 0.2), mock.patch.object(gallery.Commons, 'pace', Pace((100, 1))):
            found = Gallery(tell, lambda: key)
            found.find(**ask)
            for n in range(rounds):
                self.assertTrue(ready.wait(10))
                ready.clear()
                if n < rounds - 1:
                    found.more()
            found.pool.shutdown()
        self.previews = {v['key']: v['good'] for name, v in news if name == 'preview'}
        return found, [c for name, v in news if name == 'finds' for c in v['cards']], [v for name, v in news if name == 'finds'][-1]


class Search(Case):
    def test_first_look_is_the_best_of_wikimedia(self):
        found, cards, end = self.search()
        self.assertEqual([(c['title'], c['author'], c['licence'], c['source'], c['size']) for c in cards], [('Lake Bled from the mountain', 'Ann Lee', 'CC BY-SA 4.0', 'Wikimedia Commons', '6000×3375')])
        self.assertEqual({urlsplit(u).hostname for u in self.net.asked}, {'commons.wikimedia.org', 'upload.wikimedia.org'})
        self.assertEqual(self.net.query('commons.wikimedia.org')[0]['gcmtitle'], 'Category:Commons featured widescreen desktop backgrounds')
        self.assertEqual((end['more'], end['trouble'], self.previews), (True, '', {'1': True}))
        lake = found.found['1']
        self.assertEqual(lake.full, 'https://upload.wikimedia.org/wikipedia/commons/thumb/a/ab/Lake_Bled.jpg/3840px-Lake_Bled.jpg')      # не 30 мегабайт, а сколько нужно экрану
        self.assertEqual(found.shots['1'][:2], b'\xff\xd8')

    def test_next_page_goes_on(self):
        _, cards, _ = self.search(rounds=2)
        first, second = self.net.query('commons.wikimedia.org')
        self.assertNotIn('gcmcontinue', first)
        self.assertEqual(second['gcmcontinue'], 'file|next')
        self.assertEqual(len(cards), 1)                                                # та же картинка второй раз не нужна

    def test_same_question_is_asked_once(self):
        """Человек нажал тему, передумал и вернулся: собрания об этом не спрашивают ещё раз."""
        ready, net = threading.Event(), Net()
        with mock.patch.object(gallery, 'fetch', net), mock.patch.object(gallery.Commons, 'pace', Pace((2, 60))):
            found = Gallery(lambda name, value: value.get('done') and ready.set())
            for topic in ('art', 'space', 'art', 'space', 'art'):
                found.find(topic=topic)
                self.assertTrue(ready.wait(10))
                ready.clear()
            found.pool.shutdown()
        asked = [u for u in net.asked if not u.endswith(('.jpg', '/thumb/'))]
        self.assertEqual(len(asked), len(set(asked)))
        self.assertEqual(len(net.query('commons.wikimedia.org')), 2)

    def test_words_are_translated_and_only_free_pictures_come(self):
        _, cards, _ = self.search(what='озеро в тумане')
        self.assertEqual({c['title'] for c in cards}, {'Lake Bled from the mountain', 'Foggy lake'})
        ask = self.net.query('api.openverse.org')[0]
        self.assertEqual((ask['q'], ask['license_type'], ask['aspect_ratio'], ask['size'], ask['excluded_source']), ('lake fog', 'commercial,modification', 'wide', 'large', 'wikimedia'))
        self.assertTrue(self.net.query('commons.wikimedia.org')[0]['gsrsearch'].startswith('lake fog filemime:image/jpeg filew:>1919'))
        self.assertTrue(all(c['free'] for c in cards))

    def test_for_myself_only(self):
        """Фильтр прав снят: появляются Wallhaven, Pixabay со своим ключом и картинки, которые нельзя выкладывать."""
        found, cards, _ = self.search(what='lake', free=False, key='secret')
        self.assertEqual({(c['source'], c['free']) for c in cards}, {('Wikimedia Commons', True), ('Openverse', True), ('Openverse', False), ('Wallhaven', False), ('Pixabay', False)})
        ask, = self.net.query('wallhaven.cc')
        self.assertEqual((ask['purity'], ask['atleast'], ask['q']), ('100', '1920x1080', 'lake'))
        self.assertNotIn('license_type', self.net.query('api.openverse.org')[0])
        self.assertEqual(self.net.query('pixabay.com')[0]['safesearch'], 'true')
        self.assertFalse(any('Nude' in c['title'] or c['title'] == 'Something' for c in cards))
        self.search(what='lake', free=False)
        self.assertEqual(self.net.query('pixabay.com'), [])                            # без ключа не спрашиваем

    def test_paintings_come_from_museums(self):
        found, cards, _ = self.search(topic='art')
        self.assertEqual({(c['source'], c['title'], c['author']) for c in cards} - {('Openverse', 'Foggy lake', 'Joe'), ('Wikimedia Commons', 'Lake Bled from the mountain', 'Ann Lee')},
                         {('Cleveland Museum of Art', 'The Lake', 'Jane Doe'), ('Art Institute of Chicago', 'Bay', 'Bo'), ('The Met', 'Sunflowers', 'Vincent van Gogh')})
        self.assertEqual(self.net.query('api.artic.edu')[0]['q'], 'landscape')
        self.assertEqual({f.full for f in found.found.values() if f.canvas}, {'https://openaccess-cdn.clevelandart.org/1_print.jpg', 'https://www.artic.edu/iiif/2/i-7/full/1686,/0/default.jpg',
                                                                             'https://images.metmuseum.org/big.jpg'})

    def test_anime_lives_only_on_wallhaven(self):
        self.search(topic='anime', free=False)
        self.assertEqual(self.net.query('wallhaven.cc')[0]['categories'], '010')
        self.assertEqual(self.net.query('api.openverse.org'), [])

    def test_one_silent_service_does_not_spoil_the_rest(self):
        _, cards, end = self.search(Net(**{'api.openverse.org': Silence('429', busy=True), 'commons.wikimedia.org': COMMONS}), what='lake')
        self.assertEqual((len(cards), end['trouble']), (1, ''))
        _, cards, end = self.search(Net(**{'api.openverse.org': {'results': [{'id': 1}, OPENVERSE['results'][0]], 'page_count': 1}}), what='lake')
        self.assertEqual((len(cards), end['trouble']), (2, ''))                       # непонятную запись пропустили
        _, cards, end = self.search(Net(**{'api.openverse.org': ['совсем другое']}), what='lake')
        self.assertEqual((len(cards), end['trouble']), (1, ''))
        for silence, why in ((Silence('нет сети'), 'net'), (Silence('429', busy=True), 'busy')):
            _, cards, end = self.search(Net(**{'api.openverse.org': silence, 'commons.wikimedia.org': silence}), what='lake')
            self.assertEqual((cards, end['trouble'], end['more']), ([], why, False))

    def test_narrow_picture_leaves_when_it_is_seen(self):
        """Музей размера не сказал: узкая картина уходит, когда её стало видно."""
        net = Net()
        whole = net.__call__
        with mock.patch.object(Net, '__call__', lambda self, url, *a, **k: picture((300, 600)) if 'images.metmuseum.org' in url else whole(url, *a, **k)):
            _, cards, _ = self.search(net, topic='art')
        met = next(c['key'] for c in cards if c['source'] == 'The Met')
        self.assertEqual([k for k, good in self.previews.items() if not good], [met])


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
        for size, good in (((1920, 1080), True), ((1600, 900), False), ((3000, 5000), False), ((3000, 2400), False), ((9000, 1500), False), ((0, 0), True)):
            self.assertEqual(fits(*size), good, size)
        self.assertTrue(fits(1686, 1300, canvas=True))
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
            with mock.patch.object(gallery, 'fetch', lambda *a, **k: b'<html>not found</html>'), self.assertRaises(Silence):
                shop.take('1', home / '2')
            shop.pool.shutdown()

    def test_credit(self):
        lake = {'title': 'Lake', 'author': 'Ann', 'licence': 'CC BY-SA 4.0', 'terms': 'https://by-sa', 'page': 'https://x.org/lake'}
        self.assertEqual(gallery.credit(lake), 'Картинка: «Lake», Ann, https://x.org/lake\nЛицензия: CC BY-SA 4.0, https://by-sa\nДвижение добавлено в Animated Wall. Обои под той же лицензией.')
        self.addCleanup(lang.use, 'ru')
        lang.use('en')
        self.assertEqual(gallery.credit(lake | {'author': '', 'licence': 'CC0', 'terms': 'https://cc0'}), 'Picture: “Lake”, https://x.org/lake\nLicence: CC0, https://cc0\nMotion added in Animated Wall.')


class Words(unittest.TestCase):
    def test_translation(self):
        def silent(url):
            raise AssertionError(f'эти слова известны: {url}')
        for russian, words in (('озеро ночью', 'lake night'), ('красивые обои с закатом на море', 'sunset sea'), ('северное сияние', 'aurora borealis'), ('деревня в горах', 'village mountains'),
                               ('старый замок в тумане', 'old castle fog'), ('ночной город в неоне', 'city night neon'), ('маяк во время шторма', 'lighthouse storm'), ('lake at night', 'lake at night'), ('', '')):
            self.assertEqual(foreign.english(russian, silent), words, russian)

    def test_unknown_word_comes_from_wikipedia(self):
        asked = []

        def ask(url):
            asked.append(parse_qs(urlsplit(url).query)['gsrsearch'][0])
            return {'query': {'pages': [{'langlinks': [{'lang': 'en', 'title': 'Neuschwanstein Castle (Bavaria)'}]}]}}
        self.assertEqual(foreign.english('Нойшванштайн зимой', ask), 'neuschwanstein castle winter')
        self.assertEqual(asked, ['нойшванштайн'])
        self.assertEqual(foreign.english('Нойшванштайн зимой', lambda url: {}), 'winter')
        self.assertEqual(foreign.english('Нойшванштайн', lambda url: {}), 'нойшванштайн')      # не знает никто: ищем как есть

    def test_silent_wikipedia_is_no_trouble(self):
        """Доступ закрыли или пришла страница вместо ответа: ищем по остальным словам."""
        for answer in ({'side_effect': Silence('ru.wikipedia.org: 403')}, {'return_value': b'<html>sorry</html>'}):
            with mock.patch.object(gallery, 'fetch', **answer), self.assertLogs(gallery.log, 'WARNING'):
                self.assertEqual(foreign.english('Нойшванштайн зимой', gallery.wikipedia), 'winter')


if __name__ == '__main__':
    unittest.main()
