"""Разговор с чатом: что уходит в чат, что считаем ответом, и вся работа целиком в окне программы.

Чат учебный (tests/chat_site.py): настоящее окно Edge со своим сайтом, но на невидимом рабочем столе.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from animated_wall import job, making, paste, prompts, scene, server, talk, wall
from animated_wall.chats import CHATS, address, chosen, other
from animated_wall.job import Stopped, Trouble
from animated_wall.library import CHOICES, Library
from animated_wall.loop import Loop
from animated_wall.receive import DownloadsWatch
from animated_wall.talk import conversation, is_page_of
from tests import hidden, test_window as window
from tests.model_server import Model

READY = 'Нравится? Забирай на рабочий стол.'
COPY = 'Чат допишет, нажми в нём «Копировать». Возвращаться сюда не нужно.'


class Address(unittest.TestCase):
    def test_conversation(self):
        for chat, url in (('chatgpt', 'https://chatgpt.com/c/676d2f3a-1111-8000-a1b2-0123456789ab'), ('claude', 'https://claude.ai/chat/0b1c2d3e-1111-4222'),
                          ('gemini', 'https://gemini.google.com/app/0f1e2d3c4b5a6978'), ('chatgpt', 'https://chatgpt.com/g/g-1234/c/676d2f3a-1111')):
            self.assertEqual(conversation(CHATS[chat], url + '?model=auto#x'), url)
            self.assertTrue(is_page_of(CHATS[chat], url))

    def test_not_a_conversation(self):
        for chat, url in (('chatgpt', 'https://chatgpt.com/'), ('chatgpt', 'https://chatgpt.com/?model=auto'), ('claude', 'https://claude.ai/new'),
                          ('gemini', 'https://gemini.google.com/app'), ('chatgpt', 'https://evil.example/c/676d2f3a-1111-8000'), ('chatgpt', ''),
                          ('chatgpt', 'http://chatgpt.com/c/676d2f3a-1111-8000'), ('claude', 'https://claude.ai/login?returnTo=/chat/0b1c2d3e')):
            self.assertEqual(conversation(CHATS[chat], url), '', url)

    def test_sign_in_is_not_a_chat(self):
        """На странице входа тоже есть поле для текста, а просьбе там не место."""
        for chat, url in (('claude', 'https://claude.ai/login'), ('chatgpt', 'https://auth.openai.com/log-in'), ('chatgpt', 'https://chatgpt.com/auth/login'),
                          ('gemini', 'https://accounts.google.com/v3/signin/identifier')):
            self.assertFalse(is_page_of(CHATS[chat], url), url)


    def test_own_chat(self):
        """Адрес, который человек вписал сам."""
        for text, url in (('chat.example.com', 'https://chat.example.com'), (' https://example.com/chat?a=1 ', 'https://example.com/chat?a=1'), ('localhost:8080', 'http://localhost:8080'),
                          ('http://localhost:8080/', 'http://localhost:8080/'), ('http://127.0.0.1:3000', 'http://127.0.0.1:3000')):
            self.assertEqual(address(text), url)
        for text in ('', 'просто слова', 'chat', 'http://chat.example.com', 'file:///C:/a.html', 'javascript:alert(1)', 'https://me:secret@example.com', 'https://a.b:99999',
                     'https://example.com/" --flag', 'https://' + 'a' * 600 + '.com', 'edge://settings', 'https://.', 'https://[bad'):
            self.assertEqual(address(text), '', text)

    def test_known_and_unknown_chats(self):
        for url, name in (('https://chatgpt.com/g/1', 'chatgpt'), ('https://www.claude.ai', 'claude'), ('https://chat.openai.com/', 'chatgpt'), ('https://chat.example.com/x', 'other')):
            self.assertEqual(other(url).id, name)
        chat = other('https://www.example.com/chat')
        self.assertEqual((chat.name, chat.word, chat.send, chat.draws), ('example.com', 'example', False, False))        # чужих правил не знаем: Enter нажимает человек
        for url, ours in (('https://www.example.com/chat', True), ('https://chat.example.com/c/1', True), ('https://example.com/', True), ('https://example.com.evil.org/', False),
                          ('https://evilexample.com/', False), ('https://auth.example.com/login', False), ('https://chat.example.com/a/sign-in', False)):
            self.assertEqual(is_page_of(chat, url), ours, url)
        self.assertFalse(is_page_of(CHATS['chatgpt'], 'https://auth.chatgpt.com/'))                                       # у знакомых чатов адрес точный
        for url, word, ours, other_site in (('https://chat.site.co.uk/', 'site', 'https://www.site.co.uk/c/1', 'https://bank.co.uk/'), ('https://ai.site.com.br/', 'site', 'https://site.com.br/', 'https://loja.com.br/'),
                                            ('https://t3.chat/', 't3', 'https://t3.chat/chat/1', 'https://other.chat/'), ('https://co.uk/', 'co', 'https://co.uk/', 'https://bank.uk/')):
            chat = other(url)
            self.assertEqual((chat.word, is_page_of(chat, ours), is_page_of(chat, other_site)), (word, True, False), url)
        self.assertEqual(chosen({'chat': 'other', 'other': 'https://chat.example.com/'}).id, 'other')
        self.assertEqual(chosen({'chat': 'other', 'other': ''}).id, 'chatgpt')


class Windows(unittest.TestCase):
    def talk(self):
        """Разговор без настоящего окна: что в нём видно, решает проверка."""
        with mock.patch.object(talk, 'UiaWorker'):
            return talk.Talk(CHATS['claude'], mock.Mock())

    def test_previous_window_closes_even_when_the_new_one_failed(self):
        """Новое окно чата не открылось, или человек остановил работу: прежнее не остаётся висеть, о нём программа уже не помнит."""
        maker = making.Maker(mock.Mock(choices=dict(CHOICES), **{'recent.return_value': []}), lambda: None)
        for why in (Trouble('нет браузера'), Stopped()):
            old = maker.talk = mock.Mock(new=False)
            with mock.patch.object(making, 'Talk', return_value=mock.Mock(**{'open.side_effect': why})), self.assertRaises(type(why)):
                maker.begin(None)
            old.close.assert_called_once_with()

    def test_auto_close_chat_after_check(self):
        """После успешной проверки чат закрывается, если включено автозакрытие и не нажато «Не закрывать»."""
        lib = mock.Mock(choices=dict(CHOICES), **{'recent.return_value': []})
        maker = making.Maker(lib, lambda: None)
        # По умолчанию auto_close_chat=True: закрываем окно и сбрасываем ссылку
        t1 = maker.talk = mock.Mock(chat=CHATS['chatgpt'])
        maker.finish_chat()
        t1.close.assert_called_once_with()
        self.assertIsNone(maker.talk)
        # Если человек нажал «Не закрывать чат», окно остаётся
        t2 = maker.talk = mock.Mock(chat=CHATS['chatgpt'])
        maker.keep_chat = True
        maker.finish_chat()
        t2.close.assert_not_called()
        self.assertIs(maker.talk, t2)
        # Если настройка выключена, окно остаётся
        lib.choices['auto_close_chat'] = False
        maker.keep_chat = False
        maker.finish_chat()
        t2.close.assert_not_called()
        # Но ручная кнопка «Закрыть чат» закрывает принудительно
        maker.close_chat()
        t2.close.assert_called_once_with(force=True)
        self.assertIsNone(maker.talk)

    def test_reopened_chat_goes_on_about_the_same_wallpaper(self):
        """«Вернуть чат»: прежний разговор открывается без новой просьбы, и следующая правка идёт в него же."""
        url, told, seen = 'https://claude.ai/chat/0a1b2c3d-1111', [], {'has_input': ('ok', '')}
        seen['page_url'] = url
        maker = making.Maker(mock.Mock(choices=CHOICES | {'chat': 'claude'}, **{'recent.return_value': []}), mock.Mock())
        with (mock.patch.object(talk, 'UiaWorker'), mock.patch.object(talk.browser, 'choose', return_value='edge'), mock.patch.object(talk.browser, 'open_chat', return_value=1) as opened,
              mock.patch.object(talk.Talk, 'look', lambda self, name, seconds=8: seen[name]), mock.patch.object(talk.desktop, 'window_alive', return_value=True)):
            kept = maker.reopen(job.Job(lambda news: told.append((news['steps'], news['hint']))), mock.Mock(id='ozero'), url)
            self.assertIs(maker.same('ozero'), maker.talk)
        self.assertEqual((kept, told, maker.talk.new, opened.call_args.args[3]), ({}, [(['chat'], 'open')], False, url))

    def test_address_that_is_not_there_yet(self):
        """Прежний разговор открыли снова, а компьютер слабый, и адрес прочитался не сразу. Это не значит, что разговор удалили."""
        url = 'https://claude.ai/chat/0a1b2c3d-1111'
        for seen, new in (([url], False), (['', None, '', url + '?model=x'], False), (['', 'https://claude.ai/new'], True), ([''], True)):
            chat, answers = self.talk(), iter(seen)
            with (mock.patch.object(talk.browser, 'choose', return_value='edge'), mock.patch.object(talk.browser, 'open_chat', return_value=1),
                  mock.patch.object(chat, 'ready', return_value=True), mock.patch.object(chat, 'look', lambda name: next(answers, seen[-1]))):
                chat.open(mock.Mock(steps=()), url)
            self.assertEqual((chat.new, chat.url), (new, '' if new else url), seen)

    def test_sign_in_page_whose_address_is_late(self):
        """Поле для почты уже видно, а адрес страницы ещё не прочитался. Просьбу в такое поле не вставляем."""
        for seen, blind in ((['', '', '', 'https://claude.ai/login', 'https://claude.ai/new', 'https://claude.ai/new'], 9), (['', ''], -1)):      # второй: адреса так и нет, но заголовок наш
            chat, urls = self.talk(), iter(seen)
            chat.hwnd = 1
            with (mock.patch.object(talk.desktop, 'window_alive', return_value=True),
                  mock.patch.object(talk.desktop, 'window_title', return_value='Claude'), mock.patch.object(talk, 'BLIND', blind),
                  mock.patch.object(chat, 'look', lambda name: ('ok', '') if name == 'has_input' else next(urls))):
                self.assertTrue(chat.ready(mock.Mock()))
            self.assertEqual(list(urls), [], seen)

    def test_field_that_is_gone_after_enter(self):
        """Человек нажал Enter, и сайт убрал поле, пока отвечает. Просьба ушла: ждём ответ, а не поле."""
        for lengths, fields in (([3000, None], [('none', 0)]), ([None, 3000, None, None, 3000, None, 2], [('ok', ''), ('none', 0), ('ok', '')])):
            chat, sizes, finds = self.talk(), iter(lengths), iter(fields)
            chat.hwnd = 1
            with (mock.patch.object(talk.desktop, 'window_alive', return_value=True),
                  mock.patch.object(chat, 'look', lambda name: next(finds, fields[-1]) if name == 'has_input' else next(sizes, None))):
                self.assertTrue(chat.entered(mock.Mock(steps=(), **{'sleep.side_effect': [None] * 20}), mock.Mock(as_file=False, full=3000)))
            self.assertEqual(list(sizes), [], lengths)

    def test_draft_in_a_field_the_site_has_just_redrawn(self):
        """Сайт перерисовал поле сразу после того, как мы его нашли. Черновик человека в нём всё равно замечаем. А если он перерисовал
        его после пробной буквы, от черновика ничего не убудет и лишнего в нём не останется, сохранил сайт эту букву или потерял."""
        for letter, why in (('', 'draft'), ('потерял', 'slow'), ('сохранил', 'draft')):
            field = mock.Mock(text='Мой черновик', cursor=0, found=0, ready=1 if letter else 2)       # ready: какое по счёту поле уже не исчезнет

            def find(hwnd):
                field.found, field.cursor = field.found + 1, 0
                return 'ok', ''

            def length(hwnd):
                if field.found < field.ready:
                    raise OSError('поля больше нет')
                return len(field.text)

            def press(combo):
                before, after = field.text[:field.cursor], field.text[field.cursor:]
                if combo == 'v' and letter:
                    field.ready = field.found + 1
                if combo == 'ctrl+end':
                    before, after = field.text, ''
                elif combo == 'backspace':
                    before = before[:-1]
                elif combo == 'ctrl+v' or letter != 'потерял':
                    before += {'v': 'v', 'ctrl+v': 'просьба'}.get(combo, '')
                field.text, field.cursor = before + after, len(before)
                return True
            field.focus_input, field.field_length, field.field_focused = find, length, lambda hwnd: True
            loop, done = Loop(), []
            fake = {'window_alive': lambda hwnd: True, 'bring_to_front': lambda hwnd: 'сразу', 'foreground_window': lambda: 1, 'key_pressed': lambda name: False, 'send_keys': press,
                    'clipboard_seq': lambda: 1, 'clipboard_save': list, 'clipboard_set_text': lambda *_, **more: 1, 'clipboard_restore': lambda *_, **more: 1}
            with (mock.patch.multiple(paste.desktop, **fake), mock.patch.object(paste.PasteRun, 'scale', 0.05),
                  mock.patch.object(paste.PasteRun, 'new_field', lambda self: field)):
                paste.PasteRun(loop, 1, 'просьба', on_done=lambda *how: done.append(how)).start()
                loop.run(lambda: done, 20)
            self.assertEqual((done, field.text), ([(None, why)], 'Мой черновик'), letter)


class Requests(unittest.TestCase):
    def test_our_own_request_is_never_an_answer(self):
        """Человек скопировал не ответ, а саму просьбу."""
        n = 'AB12'
        was = {'animated-wall': 'ZZ99', 'title': 'Дождь', 'effects': [{'type': 'rain'}]}
        for text in (prompts.from_scratch('Снег', n), prompts.from_scratch('Снег', n, False), prompts.edit('крупнее', n), prompts.fix('ошибка', n), prompts.cut(n),
                     prompts.edit_new('крупнее', window.DOTS, '7K2M', n), prompts.edit_new('крупнее', window.DOTS.split('\n', 1)[1], '7K2M', n)):
            self.assertIsNone(wall.find_answer(text, n), text[:60])
            self.assertIn(n, text)
        for text in (prompts.markup('Дождь', n), prompts.markup_again('оборвано', n), prompts.markup_edit('сильнее', n), prompts.markup_edit_new('сильнее', 'Дождь', was, n)):
            self.assertIsNone(scene.find(text, n), text[:60])
            self.assertIn(n, text)
            self.assertNotIn('ZZ99', text)

    def test_new_conversation_knows_what_we_have(self):
        text = prompts.edit_new('Сделай крупнее.', window.DOTS, '7K2M', 'AB12')
        self.assertIn(window.DOTS.strip(), text)
        self.assertIn('Измени в них: Сделай крупнее. Всё остальное', text)
        text = prompts.markup_edit_new('сильнее', 'Дождь за окном', {'title': 'Дождь', 'effects': [{'type': 'rain'}]}, 'AB12')
        self.assertIn('Должно двигаться: Дождь за окном', text)
        self.assertIn('{"title": "Дождь", "effects": [{"type": "rain"}]}', text)
        self.assertIn('Должно двигаться: Дождь за окном. сильнее', prompts.markup_edit_new('сильнее', 'Дождь за окном', {}, 'AB12'))

    def test_only_a_drawing_chat_is_asked_to_redraw(self):
        self.assertIn('нарисуй её заново', prompts.markup_edit('кот', 'AB12', True))
        self.assertNotIn('нарисуй', prompts.markup_edit('кот', 'AB12', False))


class OwnModel(unittest.TestCase):
    """Своя модель на этом компьютере: узнать её по адресу и понять ответ."""

    def test_recognized_by_its_address(self):
        model = Model(None)
        self.addCleanup(model.close)
        url = f'http://localhost:{model.port}'
        self.assertEqual(server.recognize(url), url + '/v1#qwen3-vl:8b')                       # из всех берём ту, что видит картинки
        self.assertEqual(server.recognize(url + '/v1/chat/completions#tiny-llama'), url + '/v1#tiny-llama')        # или ту, которую назвали
        chat = other(server.recognize(url))
        self.assertEqual((chat.id, chat.name, chat.model, chat.send, chat.draws), ('other', 'Своя модель', True, True, False))
        self.assertFalse(other(url).model)
        self.assertFalse(other('https://example.com/v1#name').model)                           # чужой компьютер это всегда сайт
        model.names = ()
        self.assertEqual(server.recognize(url), url)
        self.assertEqual(server.recognize('http://localhost:1'), '')

    def test_number_is_ours_whatever_the_model_wrote(self):
        body = '"title": "Озеро", "effects": [{"type": "rain"}]'
        for text in (f'{{{body}}}', f'{{"animated-wall": "НОМЕР", {body}}}', f'<think>{{"animated-wall": "AAAA"}}</think>\n```json\n{{ {body} }}\n```'):
            self.assertEqual(scene.find(server.ours(text, 'AB12'), 'AB12').get('title'), 'Озеро', text)
        for text in (window.DOTS, window.DOTS.split('\n', 2)[2], '<!DOCTYPE html>\n' + window.DOTS.split('\n', 2)[2], f'Вот код:\n```html\n{window.DOTS}\n```'):
            answer = wall.find_answer(server.ours(text, 'AB12'), 'AB12')
            self.assertTrue(answer.marked and not answer.cut and answer.html.count('animated-wall AB12') == 1, text[:80])


class Downloads(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def save(self, name, mark=''):
        Image.new('RGB', (64, 36), '#335577').save(self.folder / name)
        if mark:
            with open(f'{self.folder / name}:Zone.Identifier', 'w', encoding='utf-8') as f:
                f.write('[ZoneTransfer]\nZoneId=3\n' + mark)

    def taken(self, watch):
        watch.poll()                                   # первый раз только запоминает размер: вдруг файл ещё пишется
        found = watch.poll()
        return found and found.name

    def test_takes_only_a_new_picture_of_this_chat(self):
        self.save('старая.png')
        watch = DownloadsWatch(self.folder, 'chatgpt.com')
        self.save('чужая.png', 'ReferrerUrl=https://www.example.com/\nHostUrl=https://img.example.com/1.png')
        (self.folder / 'половина.png').write_bytes((self.folder / 'старая.png').read_bytes()[:60])
        (self.folder / 'документ.pdf').write_bytes(b'%PDF')
        self.assertIsNone(self.taken(watch))
        self.save('ChatGPT Image.png', 'ReferrerUrl=https://chatgpt.com/\nHostUrl=https://files.example/1')
        self.assertEqual(self.taken(watch), 'ChatGPT Image.png')

    def test_picture_without_a_mark(self):
        """Так сохраняет Gemini: откуда картинка, не сказано."""
        watch = DownloadsWatch(self.folder, 'gemini.google.com')
        self.save('Gemini_Generated_Image.png', 'HostUrl=about:internet')
        self.assertEqual(self.taken(watch), 'Gemini_Generated_Image.png')


@unittest.skipUnless(window.EDGE and window.HAS_WINDOW, 'нужны Edge и pywebview')
class Clipboard(unittest.TestCase):
    """Буфер обмена здесь настоящий, но на своей оконной станции: у человека ничего не меняется."""

    def test_person_gets_the_clipboard_back(self):
        code, text = hidden.run([window.PYTHON, '-W', 'ignore', '-m', 'tests.clip_run'], 40, window.ROOT)
        self.assertEqual(code, 0, text[-3000:])
        out = json.loads(text.strip().splitlines()[-1])
        if out == 'заблокирован':
            self.skipTest('на экране блокировка: Windows не даёт буфер обмена никому')
        for name, about in out.items():
            self.assertEqual(about['ours'], ['просьба', True, True, True], name)
        self.assertEqual(out['password']['back'], ['пароль', True, True, True])                    # не попадёт ни в историю Win+V, ни в облако
        self.assertEqual(out['usual']['back'], ['моё', False, False, False])
        self.assertEqual((out['busy']['back'][0], out['busy']['lost']), ('моё', False), out)         # другая программа держала буфер полторы секунды
        self.assertEqual((out['stuck']['back'][0], out['stuck']['lost']), ('просьба', True), out)    # так и не отпустила: скажем об этом
        self.assertLess(out['stuck']['took'], 2.4)
        self.assertEqual([about['same'] for about in out.values()], [True] * 4)


class Play(window.Home):
    """Окно программы и учебный чат вместе, каждый сценарий в своём процессе: tests/chat_run.py."""

    def play(self, scenario, seconds=100):
        code, text = hidden.run([window.PYTHON, '-W', 'ignore', '-m', 'tests.chat_run', scenario, self.home], seconds, window.ROOT)
        self.assertEqual(code, 0, text[-3000:])
        out = json.loads(text.strip().splitlines()[-1])
        self.assertNotIn('error', out, out.get('error'))
        return out

    def now(self, sheet):
        """Какой шаг идёт на листе 4."""
        return next(text for how, text in sheet['steps'] if how == 'now')


class Together(Play):
    """От описания до обоев и всё, что бывает по дороге."""

    def test_from_words_to_a_wallpaper_and_edits(self):
        out = self.play('create')
        self.assertEqual((out['empty']['hint'], out['empty']['body']), ('Сначала напиши, какие обои хочешь.', 'start first'))      # лист Г: своих обоев ещё нет
        waiting = out['waiting']
        self.assertEqual([text for _, text in waiting['steps']], ['Вставила просьбу в чат', 'Нажала Enter', 'Жду код или картинку',
                                                                 'Заберу ответ и проверю код', 'Покажу обои'])
        self.assertEqual((waiting['next'], waiting['text']), (False, 'Море из светящихся точек.'))
        ours, chat, area = out['places']                                               # окна встали рядом и заняли весь экран
        self.assertEqual((ours[0], ours[2], chat[2]), (area[0], chat[0], area[2]))
        self.assertAlmostEqual((ours[2] - ours[0]) / (area[2] - area[0]), 0.6, delta=0.16)
        self.assertEqual(out['clip'], 'моё, не трогать')                               # буфер вернулся человеку
        self.assertEqual(out['still_waiting'], waiting['hint'])                        # скопировал не то: молча ждём
        self.assertEqual((out['made']['body'], out['made']['title'], out['made']['hint']), ('tune', 'Море точек', READY))
        title, chat, talk, description, versions = out['saved']
        self.assertEqual((title, chat, description, versions), ('Море точек', 'chatgpt', 'Море из светящихся точек.', 1))
        self.assertRegex(talk, r'^c/\w{24}$')
        self.assertTrue(out['same_window'])                                            # правка ушла в то же окно
        self.assertEqual(out['versions'], [['', {'speed': 2}], ['Сделай точки крупнее.', {'speed': 2}]])
        self.assertEqual(out['edited']['wish'], '')
        self.assertTrue(out['same_talk'])                                              # после перезапуска вернулись к тому же разговору
        short, whole = [code for _, _, code in out['asked'][1:3]], out['asked'][3]
        self.assertEqual((short, whole[2]), ([False, False], True))                    # код целиком нужен, только когда разговора больше нет
        self.assertEqual(out['keys'], ['ctrl+v', 'enter'] * 4)
        self.assertEqual(Library(self.home).choices['window'], [])                     # меньше окно стало из-за чата: это не выбор человека

    def test_closed_chat_comes_back(self):
        """Чат закрылся сам после ответа. «Вернуть чат» открывает тот же разговор, и правка идёт в то же окно."""
        out = self.play('back_to_chat')
        self.assertEqual(out['closed'], [0, True, False, 'ChatGPT'])                   # окон чата нет, кнопка на месте
        self.assertEqual((out['opening'][0], out['opening'][2]), (['Открываю чат'], 'Открываю чат справа.'))
        self.assertEqual((out['back'], out['hint'], out['wish']), ([1, False, True, 'ChatGPT'], READY, 'Крупнее'))      # недописанная просьба не пропала
        self.assertEqual((out['same_window'], out['asked'], out['talks'], out['versions']), (True, 2, 1, 2))
        self.assertEqual(out['end'], [0, True, False, 'ChatGPT'])                      # и снова закрылся сам

    def test_both_windows_are_one(self):
        """Окна программы и чата: одна высота, общий стык, двигаются, сворачиваются и разворачиваются вместе."""
        out = self.play('together')
        left, top, right, bottom = out['area']
        self.assertEqual(out['filled_alone'], [True, False, True, True])               # одна, с чатом, чат закрыли у свёрнутых, вернули
        for name in ('start', 'small', 'moved', 'joint', 'chat_moved', 'chat_sized', 'chat_keys', 'filled', 'returned', 'right', 'again'):
            ours, chat = out[name]
            self.assertEqual((ours[1], ours[3], ours[2]), (chat[1], chat[3], chat[0]), name)          # верх, низ и стык общие
        for name in ('start', 'filled', 'again'):                                      # весь экран на двоих
            ours, chat = out[name]
            self.assertEqual([ours[0], ours[1], chat[2], chat[3]], [left, top, right, bottom], name)
        self.assertEqual(out['big'], [True, False, True])                              # значок «развернуть» знает о паре

        def box(name):
            return [out[name][0][0], out[name][0][1], out[name][1][2], out[name][1][3]]
        a, b = box('small'), box('moved')
        self.assertEqual([y - x for x, y in zip(a, b)], [40, 20, 40, 20])              # подвинули наше окно: чат рядом, размеры те же
        self.assertEqual(out['small'][0][2] - a[0], out['moved'][0][2] - b[0])
        c = box('joint')
        self.assertEqual((c[0], c[2], c[3] - b[3]), (b[0], b[2], 60))                  # тянули стык: внешние края на месте, низ общий
        self.assertEqual(out['joint'][0][2] - out['moved'][0][2], -60)
        d = box('chat_moved')
        self.assertEqual([y - x for x, y in zip(c, d)], [-30, -30, -30, -30])          # подвинули чат: идём следом мы
        e = box('chat_sized')
        self.assertEqual((e[0], e[2] - d[2], e[3] - d[3], out['chat_sized'][0][2] - out['chat_moved'][0][2]), (d[0], 40, 40, 40))
        self.assertEqual(out['chat_keys'][0][2] - out['chat_sized'][0][2], -30)        # и без мыши
        self.assertEqual((out['folded'], out['chat_folded']), ([True, True], [True, True]))
        self.assertEqual((out['back'], out['chat_back']), ([out['before'], [False, False]],) * 2)
        self.assertEqual(out['order'], [True, True])                                   # второе окно всегда сразу за первым
        self.assertEqual((out['returned'], out['windows_filled']), (out['before'], [out['filled'], False]))
        self.assertEqual(out['right'][1][2], right)                                    # чат не остался за краем экрана
        self.assertEqual((out['alone'], out['gone']), ([False, None, True, True], True))                   # чат закрыли: программа во весь экран
        self.assertEqual(*out['home'])                                                 # и уменьшится она туда же, где была до чата
        self.assertEqual(Library(self.home).choices['window'], [])                     # такой же откроется и в следующий раз

    def test_chat_repairs_its_code(self):
        out = self.play('repair')
        self.assertEqual(out['fixing']['hint'], 'Обои не заработали. Прошу чат исправить.')
        self.assertEqual((out['made']['hint'], out['versions']), (READY, 1))           # сломанный код человек не видит
        self.assertIn('startNothing is not defined', out['asked'][0])
        self.assertIn('Файл пришёл не до конца', out['asked'][1])
        self.assertIn('после двух исправлений', out['gave_up']['hint'])
        self.assertEqual((out['gave_up']['body'], out['gave_up']['text']), ('start', 'Море из светящихся точек.'))       # описание на месте
        self.assertEqual((out['windows'], out['walls']), (1, 1))                       # окна чата не копятся

    def test_everything_that_gets_in_the_way(self):
        out = self.play('trouble')
        self.assertEqual((out['login']['hint'], out['nothing_pressed']), ('Войди в чат справа, я подожду.', []))
        self.assertEqual(out['logged_in']['hint'], READY)
        self.assertEqual(out['popup'], [READY, ['esc', 'ctrl+v', 'enter']])            # окошко сайта закрыла сама
        self.assertEqual((out['covered']['hint'], out['covered']['next']), ('Не получилось вывести окно чата вперёд. Попробовать ещё раз?', 'Да'))
        self.assertEqual(out['uncovered'], [READY, 5])                                 # пока чат перекрыт, ни одной клавиши
        self.assertEqual(out['stuck']['hint'], COPY + ' Прежний буфер обмена вернуть не вышло: его держит другая программа.')
        self.assertEqual(out['unstuck'], READY)
        self.assertEqual((out['deaf']['hint'], self.now(out['deaf'])), ('Просьба уже в чате. Нажми Enter.', 'Жду, когда нажмёшь Enter'))
        self.assertEqual((out['closed']['hint'], out['closed']['next']), ('Окно чата закрыто. Открыть снова?', 'Да'))
        self.assertEqual(out['reopened'], [READY, 5, False])                           # вернулись в тот же разговор
        self.assertEqual((out['stopped']['hint'], out['stopped']['wish']), (READY, 'Передумал'))
        self.assertIn('остановлено клавишей Esc', out['esc']['hint'])
        self.assertIn('остановлено клавишей Esc', out['esc_later']['hint'])            # короткий Esc в паузе между попытками тоже
        self.assertEqual((out['esc_later']['pressed'], out['esc_later']['wish']), ([], 'Esc в паузе'))

    def test_what_the_person_wrote_stays_theirs(self):
        """Недописанное сообщение человека не уходит вместе с просьбой."""
        out = self.play('draft')
        asks = 'В чате уже есть твой текст. Отправь или сотри его. Попробовать ещё раз?'
        self.assertEqual((out['asks']['hint'], out['asks']['next'], out['left'], out['asked']), (asks, 'Да', 'Мой личный черновик, никому не показывать.', 1))
        self.assertNotIn('ctrl+v', out['keys'])
        self.assertEqual(out['sent'], [READY, False])
        self.assertEqual(out['hint'], len('Спросите чат'))                             # Windows и правда видит подсказку как текст
        self.assertEqual(out['with_hint'], [READY, ['ctrl+end', 'v', 'backspace', 'ctrl+v', 'enter'], True])
        self.assertEqual(out['asks_again'], [asks, 'Мой личный черновик, никому не показывать.'])
        self.assertEqual(out['marked'], [READY, ['ctrl+v', 'enter']])                  # пустое поле Gemini видно и без пробной буквы
        self.assertEqual(out['windows'], 1)                                            # и прежнее окно закрылось, хотя подсказка в нём сменилась

    def test_claude_enter_is_pressed_by_the_person(self):
        out = self.play('claude')
        checked, menu = out['menu']
        self.assertFalse(checked)
        self.assertIn('аккаунт могут закрыть', menu)
        sheet, keys = out['press']
        self.assertEqual((sheet['hint'], self.now(sheet), keys), ('Просьба уже в чате. Нажми Enter.', 'Жду, когда нажмёшь Enter', ['ctrl+v']))
        self.assertEqual(out['waits'], ['Просьба уже в чате. Нажми Enter.', 0])        # и когда сайт перерисовал поле
        self.assertEqual(out['made']['hint'], READY)
        self.assertIn('Картинок не будет', out['prompt'])                              # Claude не рисует: сразу просим код
        self.assertEqual((out['chosen'], out['sent_itself']), (True, ['ctrl+v', 'enter']))

    def test_pictures(self):
        out = self.play('pictures')
        sheet = out['sheet2']
        self.assertEqual((sheet['hint'], sheet['next'], sheet['chip'], sheet['variants']),
                         ('Нравится картинка? Теперь её можно оживить.', 'Оживить', 'взяла из «Загрузок»', 1))
        self.assertEqual(self.now(out['drawing']), 'Жду, когда нажмёшь «Скачать»')
        self.assertEqual(out['variants'], [['1', None], ['2', 'true']])
        self.assertEqual((out['living']['title'], out['living']['hint']), ('Озеро', READY))
        self.assertEqual(out['background'][0], [1536, 864])
        self.assertLess(abs(out['background'][1][2] - 0x77), 6)                        # взяли первый вариант, а не последний
        self.assertEqual(out['markup'], ['Озеро', True, ['Скорость', 'Вода', 'Снег', 'Сочность', 'Под музыку'], 'Снег над озером'])
        self.assertEqual(out['edited'], ['Озеро', ['Скорость', 'Вода', 'Метель', 'Сочность', 'Под музыку'], 2])
        self.assertEqual((out['redrawn']['chip'], out['redrawn']['text']), ('взяла из «Загрузок»', 'Снег над озером. Добавь кота'))
        self.assertEqual([picture for _, picture in out['asked']], [False, False, True, False, False, False])         # картинку с сеткой шлём один раз

    def test_own_picture_and_the_chat(self):
        out = self.play('own')
        self.assertEqual((out['choose']['next'], out['choose']['hint']), ('Выбрать картинку', 'Выбери картинку. Она оживёт сама, прямо на этом компьютере.'))
        self.assertEqual(out['choose']['chat'], 'Без интернета')
        self.assertEqual((out['own']['body'], out['own']['title'], out['own']['spares'][0], out['own']['mark']),
                         ('tune', 'моя картинка', 'Снег', 'Нашла не всё? Спросить у чата'))
        self.assertTrue('Лепестки' in out['own']['spares'] and 'Птицы' not in out['own']['spares'])              # неба здесь нет, и летать птицам негде
        self.assertEqual(out['own']['hint'], 'Сама не нашла, что здесь двигать. Нажми «Добавить» или спроси у чата.')
        asked, rows, spares, versions = out['own_marked']
        self.assertEqual((out['own_living']['hint'], asked, rows, versions), (READY, True, ['Скорость', 'Вода', 'Снег', 'Сочность', 'Под музыку'], 2))
        self.assertNotIn('Снег', spares)                                               # он уже идёт
        self.assertEqual((out['sheet3']['chip'], out['sheet3']['hint']),
                         ('моя картинка.jpg', 'Сама эту картинку оживить не смогла. Напиши, что должно двигаться, и я покажу её чату.'))
        self.assertEqual((out['blind']['hint'], out['blind_asked'], out['drafts']), (READY, [False, True, True], []))
        self.assertEqual((out['web']['tab'], out['web']['chat'], out['web']['next']), ('web', 'Чат: ChatGPT', 'Выбрать картинку'))
        self.assertEqual(out['web']['hint'], 'Выбери картинку и напиши, что на ней должно двигаться. ChatGPT найдёт, где это.')
        put = out['attached']                                                          # картинка ждёт, пока человек сам нажмёт «Оживить»
        self.assertEqual((put['tab'], put['asked'], put['text'], put['chip'], put['next']), ('web', 2, 'Пусть вода блестит', 'моя картинка.jpg', 'Оживить'))
        self.assertEqual((out['web_made']['hint'], out['web_made']['asked'], out['web_made']['chat']), (READY, True, 'Чат: ChatGPT'))

    def test_own_picture_comes_alive_without_a_chat(self):
        out = self.play('alive')
        working, made = out['working'], out['made']
        self.assertEqual((working['steps'][0][1], working['hint']), ('Смотрю, что на картинке', 'Ищу людей, небо, воду, огонь и свет. Всё происходит на этом компьютере.'))
        self.assertIn('/draft/own/1.jpg', working['cover'])                            # картинку видно за шагами
        self.assertEqual((made['body'], made['hint'], made['wish']),
                         ('tune', 'Ожило вот что: звёзды, луна, море, снег. Остальное умеет только чат: выбери его вверху и нажми «Отправить».', 'Пусть идёт снег, а кот спит'))
        calm = [['Луна', True, '25%'], ['Море', True, '30%'], *[[name, True, '25%'] for name in ('Снег', 'Туман', 'Дымка')]]         # ночь: всё начинается спокойно
        self.assertEqual((out['rows'], out['chat_opened']), ([['Звёзды', True, '40%'], *calm[:3]], 0))
        new, size, shown = out['snapped']
        self.assertEqual((new, shown), (True, True))
        self.assertLessEqual(max(abs(size[0] - 960), abs(size[1] - 540)), 2, size)      # просмотр бывает на точку шире или уже
        self.assertLess(out['shown'][1], 0.85 * out['shown'][0])                       # показываем море: остальное темнеет
        self.assertEqual((out['off'][0], out['off'][1].get('fx2')), (['Луна', False, '0%'], 0))
        self.assertEqual((out['on'][0], out['on'][1].get('fx2', 0.25)), (['Луна', True, '25%'], 0.25))
        rows, spares, versions, wish = out['added']
        self.assertEqual((out['spares'][:3], out['spares'][-1]), (['Дождь', 'Туман', 'Светлячки'], 'Звездопад'))
        self.assertEqual((rows, spares, versions), ([['Звёзды', False, '0%'], *calm[:4]], [s for s in out['spares'] if s != 'Туман'], 1))
        self.assertEqual(wish, 'Пусть идёт снег, а кот спит')                          # добавила туман, а непрошенное слово не стёрла
        self.assertEqual((out['sent'], out['library']), ([True, False, 0], ['preview.jpg', True]))          # картинка в обеих программах нынешняя
        self.assertEqual(out['edited']['hint'], READY)
        self.assertEqual([kind for kind, _ in out['given']], ['stars', 'light', 'water', 'snow', 'fog'])
        self.assertLessEqual(max(points for _, points in out['given']), 24)            # чату места называем коротко
        self.assertTrue(out['outline'][1], out['outline'])                             # а обводка в обоях осталась прежней, точной
        self.assertGreater(out['outline'][0][0], 24)
        rows, looked, versions = out['chat_rows']
        self.assertEqual((rows, looked, versions), ([['Звёзды', False, '0%'], *calm], False, 2))

    def test_offline(self):
        """Без чата: простые слова, удалить и вернуть."""
        out = self.play('offline')
        self.assertEqual(out['opens'], [['chat', 1, 'Чат: ChatGPT', False], ['web', 3, 'Чат: ChatGPT', True], ['own', 5, 'Без интернета', True]])      # щелчок по панели, а где нужна картинка, ещё и скрепка
        self.assertEqual((out['draft']['opened'], out['draft']['tab']), (6, 'web'))
        gone, back = out['cleared'], out['picture_back']
        self.assertEqual((gone['body'], gone['hint'], gone['undo']), ('start', 'Убрала картинку.', True))
        self.assertEqual((back['body'], back['undo']), ('start draft', False))
        made = out['made']
        self.assertEqual((made['chat'], made['versions'], made['wipe'], made['rows']['Скорость']), ('Без интернета', [[1, '', True]], False, 0.35))
        self.assertEqual((out['unknown']['versions'], out['unknown']['wish']), (made['versions'], 'пусть кот бежит'))             # не поняла: ничего не трогаем
        self.assertIn('Такого сама не умею', out['unknown']['hint'])
        self.assertIn('Для «добавь звёзды» на этой картинке нет места', out['nowhere']['hint'])
        self.assertEqual(out['nowhere']['versions'], made['versions'])
        slow, fog = out['slower'], out['fog']
        self.assertEqual((slow['rows']['Скорость'], slow['rows']['Снег'], slow['wish'], slow['hint']), (0.25, 0.25, '', 'Готово. Прежняя версия осталась рядом.'))
        self.assertEqual((fog['rows']['Туман'], fog['rows']['Снег'], fog['hint']), (0.3, 0.25, 'Сделала, что поняла. Остальное умеет только чат: выбери его вверху.'))
        all_three = [[1, '', False], [2, 'медленнее, снега поменьше', False], [3, 'добавь туман, пусть кот бежит', True]]
        self.assertEqual(fog['versions'], all_three)
        self.assertEqual((out['one_less']['versions'], out['one_less']['hint']), ([[1, '', False], [2, 'медленнее, снега поменьше', True]], 'Удалила версию 3.'))
        self.assertEqual((out['one_back']['versions'], out['one_back']['rows']), (all_three, fog['rows']))
        self.assertEqual((out['wiped']['versions'], out['wiped']['wipe']), ([all_three[2]], False))
        self.assertEqual((out['wiped_back']['versions'], out['folders']), (all_three, ['3']))
        self.assertEqual((out['last']['body'], out['last']['recent']), ('start first' if out['last']['tab'] == 'chat' else 'start', 0))         # последняя версия: удалили и сами обои
        self.assertEqual((out['last_back']['body'], out['last_back']['versions']), ('tune', [all_three[2]]))
        self.assertEqual((out['again']['tab'], out['again']['recent'], out['again']['wipe']), ('own', 1, True))         # начинаем с того же, чем пользовались
        self.assertEqual((out['wall']['recent'], out['wall']['undo'], out['wall_back']['recent']), (0, True, 1))
        held = out['wall_held']
        self.assertEqual((held['recent'], held['undo'], held['hint']), (0, True, 'Пока не могу вернуть: папку держит другая программа. Попробуй ещё раз.'))
        self.assertFalse(out['wall_back']['undo'])
        self.assertEqual((out['all']['recent'], out['all']['hint']), (0, 'Удалила из программы все обои.'))
        self.assertEqual((out['asked'], out['windows']), (0, 0))
        left = [p.name for p in (Path(self.home) / 'walls').iterdir()]
        self.assertEqual((left, (Path(self.home) / 'trash').exists()), ([], False))     # программу закрыли: удалённое стёрто

    def test_own_model(self):
        out = self.play('model')
        self.assertEqual(out['silent'], ['Чат: ChatGPT', 'По этому адресу никто не отвечает'])
        self.assertEqual((out['site'], out['saved']), (['Чат: Своя модель', True], 'http://localhost:PORT/v1#qwen3-vl:8b'))
        made = out['made']
        self.assertEqual((made['body'], made['hint'], made['versions'], made['hints']), ('tune', READY, 1, ['ask', 'check', 'asked', 'check']))
        first, second = made['asked']
        self.assertEqual((first[:2], [m[0] for m in first[2]], [m[0] for m in second[2]]), (['qwen3-vl:8b', True], ['user'], ['user', 'assistant', 'user']))
        edited = out['edited']
        self.assertEqual((edited['hint'], edited['versions'], edited['talk'], [m[0] for m in edited['asked'][2]], edited['asked'][2][0][2]),
                         (READY, 2, ['other', ''], ['user'], True))                    # правка: весь прежний код и ни слова из старой переписки
        self.assertLess(out['stopped']['took'], 3)
        self.assertEqual((out['stopped']['body'], out['stopped']['versions']), ('tune', 2))
        self.assertEqual((out['silence']['hint'], out['back']['versions'], out['back']['cut']), ('Модель не отвечает. Попробовать ещё раз?', 3, 1))
        marked = out['marked']
        self.assertEqual((marked['asked'][2][0][3], marked['names'][:3]), ('data:image/jpeg;base64,', ['Скорость', 'Вода', 'Снег']))
        self.assertIn('эта модель не видит картинок', out['blind']['hint'])
        self.assertIn('модель ответила ошибкой: model "x" not found', out['refused']['hint'])
        self.assertEqual((out['windows'], out['left']), (0, 0))


class First(Play):
    """Человек видит программу впервые."""

    def test_without_a_chat(self):
        (self.home / 'settings.json').write_text('{"language": "ru"}', encoding='utf-8')
        out = self.play('alone')
        self.assertEqual(out['b'], ['b', True, 'Чата нет? Выбери «Без интернета», его можно подключить и потом.'])
        self.assertEqual(out['chosen'], [False, 'Чат не нужен', ''])
        start, made = out['start'], out['made']
        self.assertEqual((start['tab'], start['next'], start['dots']), ('own', 'Выбрать картинку', 3))
        self.assertEqual((made['body'], made['hint']), ('tune', 'Ожило вот что: звёзды, луна, море. Лишнее выключи галочкой.'))
        self.assertEqual((out['windows'], out['asked'], out['met'], out['mark']), (0, 0, True, True))

    def test_from_the_first_start_to_a_wallpaper(self):
        (self.home / 'settings.json').write_text('{"language": "en"}', encoding='utf-8')
        out = self.play('first')
        self.assertEqual((out['a']['page'], out['a']['title'], out['a']['next'], out['a']['back']),
                         ('a', 'Describe a wallpaper in words, and it comes alive on your desktop', ['Start', False], False))
        self.assertEqual((out['a_ru']['title'], out['a_ru']['next'][0], out['a_ru']['dots']), ('Опиши обои словами, и они оживут на рабочем столе', 'Начать', 0))
        b = out['b']
        self.assertEqual((b['page'], b['title'], b['next'], b['dots'], b['wait'], b['enters'], b['risk']),
                         ('b', 'Каким чатом пользуешься?', ['Дальше', True], 1, 'Нажми на свой чат, он откроется справа', True, False))
        self.assertEqual((out['login']['wait'], out['login']['next'][1], out['login']['keys']), ('Войди в чат справа, как обычно', True, []))
        self.assertEqual((out['login']['enters'], out['login']['risk']), (False, True))                                  # в Claude Enter нажимает человек
        self.assertEqual((out['ready']['wait'], out['ready']['next'][1]), ('Чат готов', False))
        self.assertTrue(out['whole'])                                                                                    # окно занимало весь экран и уступило место чату
        self.assertEqual(out['ready']['moved'][2], out['ready']['chat'][0])
        self.assertEqual((out['wrong']['wait'], out['wrong']['next'][1], out['wrong']['field']), ('Это не похоже на адрес сайта', True, ['просто слова', True, True]))
        self.assertEqual((out['own']['wait'], out['own']['chat'], out['own']['enters'], out['own']['windows']), ('Чат готов', 'other', False, 1))
        self.assertEqual((out['chatgpt']['enters'], out['chatgpt']['windows']), (True, 1))
        self.assertEqual((out['one']['title'], out['one']['homes'], out['one']['both']), ('Нашла, куда ставить обои', ['Lively установлена'], 'Новые обои будут добавляться в Lively.'))
        self.assertEqual((out['none']['title'], out['none']['homes'], out['none']['next'][0]),
                         ('Нужна программа для обоев', ['Lively бесплатная, из Microsoft Store Установить', 'Wallpaper Engine платная, из Steam Открыть Steam'], 'Пропустить'))
        self.assertEqual((out['two']['homes'], out['two']['both'], out['two']['next']),
                         (['Wallpaper Engine установлена', 'Lively установлена'], 'Новые обои будут добавляться в Wallpaper Engine. Lively можно отметить при экспорте.', ['Дальше', False]))
        g = out['g']
        self.assertEqual((g['text'], g['tip'], g['hint'], g['dots']), ('Снегопад ночью, под музыку сильнее.', True, 'Возьми пример или напиши своё.', 3))
        self.assertEqual(g['examples'], [['Снегопад', 'true'], ['Звёздное небо', 'false'], ['Волны под музыку', 'false']])
        self.assertIn('Звёздное небо:', out['g_second']['text'])
        self.assertEqual((out['g_empty']['tip'], [on for _, on in out['g_empty']['examples']]), (False, ['false'] * 3))
        count, step, text, seen, above, box, chat, page = out['tip']
        self.assertEqual((count, step, text, seen, above), (1, '2 из 2.', 'Чат ответил? Нажми «Копировать»', True, True))
        self.assertTrue(chat[0] <= box[0] < box[2] <= chat[2] - 138 and chat[1] <= box[1] < box[3] <= page[1], (box, chat, page))        # на заголовке окна: ни кнопки сайта, ни кнопки браузера не закрыты
        made = out['made']
        self.assertEqual((made['hint'], made['tip'], made['same']), (READY, False, True))                                # чат тот же, в который человек вошёл
        self.assertIn('Картинок не будет', made['asked'])                                                                # для примера картинка не нужна
        self.assertEqual((out['later']['fresh'], out['later']['text'], out['windows']), ([True, True, False], '', 1))    # подсказок больше нет
        self.assertEqual((out['settings']['met'], out['settings']['language'], out['settings']['chat']), (True, 'ru', 'chatgpt'))


if __name__ == '__main__':
    unittest.main()
