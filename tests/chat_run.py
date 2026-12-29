"""Окно программы и учебный чат вместе. Запускает tests/test_chat.py на невидимом рабочем столе:

    python -m tests.chat_run <сценарий> <папка с обоями>

За человека нажимает chat_site.Person. В последней строке печатает JSON с тем, что увидел.
"""
import base64
import io
import json
import re
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from animated_wall import browser, chats, desktop, job, live, lively, making, talk, wengine
from animated_wall.talk import Talk
from animated_wall.winapi import user32

from .chat_site import Person, Site
from .model_server import Model
from .window_run import ROOT, Programs, main

DOTS = (ROOT / 'tests' / 'samples' / 'dots.html').read_text(encoding='utf-8')
WISH = 'Море из светящихся точек.'


class Quick:
    """Вместо проверки запуском: она идёт 20 секунд, а проверена отдельно, в test_live.py."""

    def __init__(self, *_):
        self.cover = Image.new('RGB', (960, 540), '#335577')

    def run(self):
        pass

    stop = run


def number(text):
    """Номер просьбы: в коде он в первой строке, в разметке его надо вписать вместо слова НОМЕР."""
    return (re.search(r'НОМЕР напиши (\w{4})', text) or re.search(r'Первая строка: <!-- animated-wall (\w{4}) -->', text))[1]


def code(text, html=DOTS):
    return {'text': re.sub(r'<!-- animated-wall \w{4} -->', f'<!-- animated-wall {number(text)} -->', html)}


def painted(color):
    image = Image.new('RGB', (1536, 864), color)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 520, 1536, 864), fill=(20, 60, 110))
    for i in range(400):                               # пятна: на гладкой картинке движения не видно
        x, y, r = i * 97 % 1536, i * 53 % 864, 3 + i % 9
        draw.ellipse((x - r, y - r, x + r, y + r), fill=(i * 7 % 200 + 40, i * 11 % 200 + 40, i * 13 % 200 + 40))
    out = io.BytesIO()
    image.save(out, 'PNG')
    return {'picture': 'data:image/png;base64,' + base64.b64encode(out.getvalue()).decode()}


def markup(text, snow='Снег'):
    return {'text': json.dumps({'animated-wall': number(text), 'title': 'Озеро', 'effects': [
        {'type': 'water', 'name': 'Вода', 'area': [[0, 60], [100, 60], [100, 100], [0, 100]]}, {'type': 'snow', 'name': snow}]}, ensure_ascii=False)}


def nothing_moves(browser, picture, fire=0):
    """Вместо look.see: на нарисованных здесь пятнах двигать нечего."""
    return {'effects': [], 'spares': [{'type': 'snow', 'name': 'Снег'}], 'seen': {}, 'ms': {}}


def begin(h, brain, chat='chatgpt', **choices):
    """Сайт, человек и программа, которая открывает чат на этом сайте."""
    home = h.program.library.home
    (home / 'Загрузки').mkdir(exist_ok=True)
    site, person = Site(brain), Person(home / 'chat', home / 'Загрузки')
    chats.CHATS.update({name: site.chat(name) for name in list(chats.CHATS)})
    choices.setdefault('auto_close_chat', False)
    h.program.library.choose(chat=chat, **choices)
    person.front = h.window.frame.hwnd
    h.told = []
    tell = h.program.tell
    h.program.tell = lambda news, value: (h.told.append((news, value)), tell(news, value))
    h.program.maker.library.choices['chat'] = chat
    return site, person


def write(h, field, text, button):
    """Написать и нажать кнопку. Ждём, пока появится лист 4 или станет ясно, что не вышло."""
    h.js(f'const f = $({json.dumps(field)}); f.value = {json.dumps(text)}; f.dispatchEvent(new Event("input")); $({json.dumps(button)}).click()')
    if text:
        h.wait('document.body.classList.contains("work") || $("hint").classList.contains("trouble")', 5)


def seen(h):
    # big: окна программы и чата заняли весь экран. Это проверяет together, здесь только листы
    return h.js('return { body: document.body.className.replace(/\\bbig\\b/, "").trim(), hint: $("hint").textContent, next: $("next").checkVisibility() && $("next").textContent, '
                'title: $("title").textContent, steps: [...document.querySelectorAll("#steps li")].map(li => [li.className, li.textContent]), '
                'text: $("what").value, wish: $("wish").value, chip: $("chip").checkVisibility() && $("chip").textContent }')


def done(h, seconds=60):
    """Дождаться, пока работа кончится, и посмотреть на лист."""
    h.wait('!document.body.classList.contains("work")', seconds)
    return seen(h)


def hints(h):
    """Какие подсказки и вопросы показывал лист 4, по порядку."""
    out = []
    for news, value in h.told:
        if news == 'work':
            name = value['question'] or value['hint']
            if not out or out[-1] != name:
                out.append(name)
    h.told.clear()
    return out


def told(scenario):
    """Сценарий сорвался: рассказать, что в эту минуту было на экране."""
    def run(h):
        try:
            return scenario(h)
        except Exception as e:
            talk = h.program.maker.talk
            e.add_note(json.dumps({'sheet': seen(h), 'told': [(n, isinstance(v, dict) and (v.get('question') or v.get('hint') or v.get('trouble'))) for n, v in h.told[-9:]], 'windows': browser.app_windows(browser.BROWSERS['edge']),
                                   'talk': isinstance(talk, Talk) and [talk.hwnd, talk.alive(), talk.look('has_input'), talk.look('page_url')]}, ensure_ascii=False))
            raise
    return run


@told
def create(h):
    """«С нуля», правка в том же разговоре, правка после перезапуска и правка, когда разговор удалили."""
    site, person = begin(h, lambda text, picture: [code(text)])
    out = {}
    write(h, 'what', '', 'next')
    out['empty'] = seen(h)
    write(h, 'what', WISH, 'next')
    h.wait('document.body.classList.contains("work") && $("hint").textContent.includes("Копировать")', 25)
    out['waiting'] = seen(h)
    talk = h.program.maker.talk
    out['places'] = [desktop.visible_rect(h.window.frame.hwnd), desktop.visible_rect(talk.hwnd), desktop.work_area(talk.hwnd)]
    out['clip'] = person.text()
    person.write([('text', 'человек скопировал что-то своё')])                 # чужое: молча ждём дальше
    time.sleep(0.6)
    out['still_waiting'] = seen(h)['hint']
    person.copy()
    out['made'] = done(h)
    h.wait('preview.ready')
    out['hints'] = hints(h)
    saved = h.program.saved
    out['saved'] = [saved.title, saved.chat, saved.talk.replace(site.url, ''), saved.description, len(saved.versions)]
    h.program.put('speed', 2)

    hwnd = talk.hwnd
    write(h, 'wish', 'Сделай точки крупнее.', 'send')
    person.copy(2)
    out['edited'] = done(h)
    out['same_window'] = h.program.maker.talk.hwnd == hwnd
    out['versions'] = [[v.asked, v.values] for v in h.program.saved.versions]

    job.LiveCheck = Quick
    h.program.maker.talk = None                        # программу закрыли и открыли снова
    write(h, 'wish', 'Медленнее', 'send')
    person.new_window()
    person.copy(1)
    out['after_restart'] = done(h)
    out['same_talk'] = h.program.saved.talk == saved.talk and len(site.talks) == 1
    site.talks.clear()                                 # разговор удалили на сайте
    h.program.maker.talk.close()
    h.program.maker.talk = None
    write(h, 'wish', 'Синее', 'send')
    person.new_window()
    person.copy(1)
    out['new_talk'] = done(h)
    out['hints_later'] = hints(h)
    out['asked'] = [[len(a['text']), a['text'][:60], '```html' in a['text']] for a in site.asked]
    out['keys'] = person.keys
    return out


@told
def repair(h):
    """Код сломан, потом пришёл не весь, потом хороший. А другой чат не справился вовсе."""
    broken = DOTS.replace('</body>', '<script>startNothing();</script></body>')
    answers = [lambda t: code(t, broken), lambda t: {'text': code(t)['text'][:1500]}, code]
    site, person = begin(h, lambda text, picture: [answers.pop(0)(text)])
    write(h, 'what', WISH, 'next')
    person.copy(1)
    h.wait('$("hint").textContent.includes("Прошу чат исправить")', 45)
    out = {'fixing': seen(h)}
    job.LiveCheck = Quick
    person.copy(2)
    person.copy(3)
    out['made'] = done(h)
    out['versions'] = len(h.program.saved.versions)
    out['asked'] = [a['text'] for a in site.asked[1:]]
    out['hints'] = hints(h)

    answers += [lambda t: code(t, DOTS.replace('</body>', '<script src="https://example.com/a.js"></script></body>'))] * 3
    h.js('$("again").click()')
    h.wait('document.body.classList.contains("start")')
    write(h, 'what', WISH, 'next')
    person.new_window()
    for i in (1, 2, 3):
        person.copy(i)
    out['gave_up'] = done(h)
    return out | {'windows': len(browser.app_windows(browser.BROWSERS['edge'])), 'walls': len(h.program.library.recent())}


@told
def back_to_chat(h):
    """Чат закрывается сам после ответа, как у нового человека. Его возвращают кнопкой и просят правку. Тем временем вверху выбрали другой чат."""
    job.LiveCheck = Quick
    site, person = begin(h, lambda text, picture: [code(text)], auto_close_chat=True)

    def now():
        return [len(browser.app_windows(browser.BROWSERS['edge'])), *h.js('return [$("reopen-chat").checkVisibility(), $("chat-dock").checkVisibility(), menu.name()]')]
    write(h, 'what', WISH, 'next')
    person.copy()
    done(h)
    h.wait('$("reopen-chat").checkVisibility()', 10)
    out = {'closed': now()}
    h.js('$("wish").value = "Крупнее"')
    h.js('ask("choose", "chat", "gemini").then(chats => { menu.take(chats); window.other = true; })')
    h.wait('window.other', 5)
    h.js('$("reopen-chat").click()')
    h.wait('document.body.classList.contains("work")', 5)
    sheet = seen(h)
    out['opening'] = [[text for _, text in sheet['steps']], sheet['next'], sheet['hint']]
    person.new_window()
    sheet = done(h)
    out |= {'back': now(), 'hint': sheet['hint'], 'wish': sheet['wish']}
    window = h.program.maker.talk.hwnd
    h.js('$("send").click()')
    h.wait('$("hint").textContent.includes("Копировать")', 25)
    out['same_window'] = h.program.maker.talk.hwnd == window
    person.copy()                                      # окно новое: ответы в нём считаются заново
    done(h)
    h.wait('$("reopen-chat").checkVisibility()', 10)
    return out | {'asked': len(site.asked), 'talks': len(site.talks), 'versions': len(h.program.saved.versions), 'end': now()}


@told
def trouble(h):
    """Всё, что мешает: вход, окошко сайта, чужое окно поверх, Esc, глухой Enter, закрытое окно, «Остановить»."""
    job.LiveCheck = Quick
    site, person = begin(h, lambda text, picture: [code(text)])
    site.login = True
    write(h, 'what', WISH, 'next')
    h.wait('$("hint").textContent.includes("Войди в чат")', 20)
    out = {'login': seen(h), 'nothing_pressed': person.keys[:]}
    person.js('$("login").click()')
    person.copy()
    out['logged_in'] = done(h)

    person.js('const o = document.createElement("div"); o.id = "over"; box.hidden = true; document.body.append(o)')
    write(h, 'wish', 'С окошком', 'send')
    person.copy(2)
    out['popup'] = [done(h)['hint'], person.keys[-3:]]

    person.covered = True
    write(h, 'wish', 'Перекрыто', 'send')
    h.wait('document.body.classList.contains("asks")', 20)
    out['covered'], pressed = seen(h), len(person.keys)
    person.covered = False
    h.js('$("next").click()')
    person.copy(3)
    out['uncovered'] = [done(h)['hint'], pressed]

    person.stuck = True
    write(h, 'wish', 'Буфер занят', 'send')
    h.wait('$("hint").textContent.includes("Копировать")', 20)
    out['stuck'], person.stuck = seen(h), False
    person.copy(4)
    out['unstuck'] = done(h)['hint']
    person.write([('text', 'моё, не трогать')])

    person.js('window.deaf = true')
    write(h, 'wish', 'Глухой', 'send')
    h.wait('$("hint").textContent.includes("Нажми Enter")', 20)
    out['deaf'] = seen(h)
    person.js('window.deaf = false; box.focus()')
    person.press('enter')
    h.wait('$("hint").textContent.includes("Копировать")', 20)
    person.close_chat()                                # закрыл окно, не дождавшись ответа
    h.wait('document.body.classList.contains("asks")', 20)
    out['closed'] = seen(h)
    h.js('$("next").click()')
    person.new_window()
    person.copy(1)
    out['reopened'] = [done(h)['hint'], len(h.program.saved.versions), '```html' in site.asked[-1]['text']]

    write(h, 'wish', 'Передумал', 'send')
    h.wait('$("hint").textContent.includes("Копировать")', 20)
    h.js('$("stop").click()')
    out['stopped'] = done(h)

    bring = desktop.bring_to_front
    def refused(hwnd):                                 # чат перекрыт, а в паузе перед новой попыткой человек коротко нажал Esc
        desktop.bring_to_front, person.covered = bring, False
        threading.Timer(0.1, setattr, (person, 'tapped', True)).start()
        return ''
    desktop.bring_to_front, pressed = refused, len(person.keys)
    write(h, 'wish', 'Esc в паузе', 'send')
    out['esc_later'] = done(h) | {'pressed': person.keys[pressed:]}
    person.esc = True
    write(h, 'wish', 'Esc', 'send')
    out['esc'] = done(h)
    person.esc = False
    return out | {'clip': person.text()[:40], 'hints': hints(h)}


@told
def draft(h):
    """В поле чата уже есть текст человека. А подсказка сайта в пустом поле это не текст."""
    job.LiveCheck = Quick
    site, person = begin(h, lambda text, picture: [code(text)])
    write(h, 'what', WISH, 'next')
    person.copy()
    done(h)
    mine, pressed = 'Мой личный черновик, никому не показывать.', len(person.keys)
    person.js('box.textContent = ARGS[0]', mine)
    write(h, 'wish', 'Быстрее', 'send')
    h.wait('document.body.classList.contains("asks")', 20)
    out = {'asks': seen(h), 'left': person.js('return box.textContent'), 'keys': person.keys[pressed:], 'asked': len(site.asked)}
    person.js('box.textContent = ""')
    h.js('$("next").click()')
    person.copy(2)
    out['sent'] = [done(h)['hint'], mine in site.asked[-1]['text']]

    person.js('box.dataset.hint = "Спросите чат"; blank()')
    out['hint'] = h.program.maker.talk.look('has_input') and h.program.maker.talk.look('field_length')
    pressed = len(person.keys)
    write(h, 'wish', 'Медленнее', 'send')
    person.copy(3)
    out['with_hint'] = [done(h)['hint'], person.keys[pressed:], site.asked[-1]['text'][:1] != 'v']
    person.js('box.textContent = ARGS[0]; blank()', mine)
    write(h, 'wish', 'Ярче', 'send')
    h.wait('document.body.classList.contains("asks")', 20)
    out['asks_again'] = [seen(h)['hint'], person.js('return box.textContent')]
    h.js('$("stop").click()')
    done(h)

    # Gemini: пустое поле он помечает сам, а подсказка в нём каждый раз другая
    person.js('box.className = box.textContent = ""; box.dataset.sign = "ql-blank"; box.dataset.hint = "Спросите Gemini"; blank()')
    pressed = len(person.keys)
    write(h, 'wish', 'Синее', 'send')
    person.copy(4)
    out['marked'] = [done(h)['hint'], person.keys[pressed:]]
    person.js('box.dataset.hint = "Попросите нарисовать картинку или написать письмо"')
    h.js('$("again").click()')
    h.wait('document.body.classList.contains("start")')
    write(h, 'what', WISH, 'next')
    person.new_window()
    person.copy(1)
    done(h)
    return out | {'windows': len(browser.app_windows(browser.BROWSERS['edge']))}


@told
def claude(h):
    """Enter нажимает человек, пока сам не включит галочку."""
    job.LiveCheck = Quick
    site, person = begin(h, lambda text, picture: [code(text)], 'claude')
    h.js('$("chat").click()')
    out = {'menu': h.js('return [document.querySelector("#chats .claude").checked, $("chats").innerText]')}
    write(h, 'what', WISH, 'next')
    h.wait('$("hint").textContent.includes("Нажми Enter")', 20)
    out['press'] = [seen(h), person.keys[:]]
    person.js('redraw()')                              # просьба в поле та же, но само поле для Windows новое
    time.sleep(2)
    out['waits'] = [seen(h)['hint'], len(site.asked)]
    person.press('enter')
    h.wait('$("hint").textContent.includes("Копировать")', 20)
    person.copy()
    out['made'] = done(h)
    out['prompt'] = site.asked[0]['text'][:120]
    h.js('document.querySelector("#chats .claude").click()')
    time.sleep(0.3)
    out['chosen'] = json.loads((h.program.library.home / 'settings.json').read_text(encoding='utf-8'))['claude_sends']
    pressed = len(person.keys)
    write(h, 'wish', 'Быстрее', 'send')
    person.copy(2)
    done(h)
    return out | {'sent_itself': person.keys[pressed:]}


@told
def pictures(h):
    """Лист 2: картинка от чата, ещё вариант, «Оживить», правка, перерисовать."""
    job.LiveCheck, making.look.see = Quick, nothing_moves
    answers = [lambda t: painted('#335577'), lambda t: painted('#775533'), lambda t: {'text': '{"animated-wall": "%s", "eff' % number(t)}, markup,
               lambda t: markup(t, 'Метель'), lambda t: painted('#557733')]
    site, person = begin(h, lambda text, picture: [answers.pop(0)(text)])
    write(h, 'what', 'Снег над озером', 'next')
    person.download(1)
    out = {'sheet2': done(h) | {'variants': h.js('return document.querySelectorAll("#slots .pick").length')}}
    h.js('$("another").click()')
    h.wait('$("hint").textContent.includes("Скачать")', 20)
    out['drawing'] = seen(h)
    person.download(2, 'ChatGPT Image (1).png')
    done(h)
    out['variants'] = h.js('return [...document.querySelectorAll("#slots .pick")].map(b => [b.textContent, b.getAttribute("aria-current")])')
    h.js('document.querySelectorAll("#slots .pick")[0].click()')
    h.wait('now.drafts.chat.pictures[0].current')
    write(h, 'what', 'Оживи её!', 'next')              # это не о самой картинке: в разметке и в названии остаётся озеро
    person.copy(3)
    person.copy(4)
    out['living'] = done(h)
    saved = h.program.saved
    with Image.open(saved.background) as picture:
        out['background'] = [picture.size, picture.getpixel((1500, 5))]
    out['markup'] = [saved.markup().get('title'), saved.version().own, [s.text for s in saved.version().settings], saved.description]
    write(h, 'wish', 'Сделай метель', 'send')
    person.copy(5)
    out['edited'] = [done(h)['title'], [s.text for s in h.program.saved.version().settings], len(h.program.saved.versions)]
    write(h, 'wish', 'Добавь кота', 'send')
    person.download(6, 'ChatGPT Image (2).png')
    out['redrawn'] = done(h)
    out['asked'] = [[a['text'][:90], bool(a['picture'])] for a in site.asked]
    return out | {'hints': hints(h)}


@told
def own(h):
    """Своя картинка, на которой программа ничего не нашла, и «Спросить у чата». Потом та, на которую не хватило памяти."""
    job.LiveCheck, making.look.see = Quick, nothing_moves
    site, person = begin(h, lambda text, picture: [markup(text)])
    mine = h.program.library.home / 'моя картинка.jpg'
    Image.new('RGB', (1600, 900), '#884422').save(mine)
    h.js('$("local").click()')
    out = {'choose': seen(h) | {'chat': h.js('return $("chat").textContent.trim()')}}
    h.drop(mine)
    h.wait('now.wall && preview.wall', 30)
    out['own'] = seen(h) | {'spares': h.js('return now.wall.spares'), 'mark': h.js('return $("mark").checkVisibility() && $("mark").textContent')}
    h.js('$("mark").click()')
    person.copy(1)
    out['own_living'] = done(h)
    out['own_marked'] = [bool(site.asked[-1]['picture']), [s.text for s in h.program.saved.version().settings], h.js('return now.wall.spares'), len(h.program.saved.versions)]

    def broken(browser, picture, fire=0):
        raise making.cdp.CdpError('мало памяти')
    making.look.see = broken                           # посмотреть самой не вышло: всё делает чат, как в версии 1.0
    h.js('$("again").click()')
    h.wait('on("start")')
    h.drop(mine)
    h.wait('document.body.classList.contains("draft")', 30)
    out['sheet3'] = seen(h)
    write(h, 'what', 'Пусть идёт снег', 'next')
    person.new_window()
    person.copy(1)
    out['blind'] = done(h)
    out['blind_asked'] = [WISH in site.asked[-1]['text'], 'Пусть идёт снег' in site.asked[-1]['text'], bool(site.asked[-1]['picture'])]

    making.look.see = lambda *_: 1 / 0                 # из картинки через чат: сама программа на неё и не смотрит
    h.js('$("again").click()')
    h.wait('on("start")')
    out['web'] = seen(h) | {'tab': h.js('return tab'), 'chat': h.js('return $("chat").textContent.trim()')}
    h.js('$("scratch").click(); $("what").value = "Пусть вода блестит"; $("what").dispatchEvent(new Event("input"))')
    h.drop(mine)                                       # слова уже были написаны на первой вкладке: они о картинке
    h.wait('document.body.classList.contains("draft")', 30)
    out['attached'] = seen(h) | {'tab': h.js('return tab'), 'asked': len(site.asked)}
    h.js('now.old = true; $("next").click()')
    h.wait('on("work")', 5)
    person.new_window()
    person.copy(1)
    out['web_made'] = done(h) | {'asked': 'Пусть вода блестит' in site.asked[-1]['text'], 'chat': h.js('return $("chat").textContent.trim()')}
    return out | {'drafts': [p.name for p in (h.program.library.home / 'draft').iterdir()]}


@told
def alive(h):
    """Своя картинка оживает сама, без чата: что нашлось, выключить лишнее, добавить своё, снимок. Потом правка через чат."""
    job.LiveCheck = Quick
    lake = ROOT / 'tests' / 'samples' / 'lake' / 'background.jpg'
    given = []

    def brain(text, picture):
        given.append(json.loads(text.split('возьми прежнюю разметку за основу:')[1].strip().splitlines()[0]))
        return [{'text': json.dumps({'animated-wall': number(text), 'title': 'Озеро', 'effects': given[-1]['effects'] + [{'type': 'fog', 'name': 'Дымка', 'area': [[0, 50], [100, 50], [100, 80], [0, 80]]}]}, ensure_ascii=False)}]
    site, person = begin(h, brain)
    rows = 'return [...document.querySelectorAll(".spot")].map(r => [r.querySelector("label").textContent, r.querySelector("[type=checkbox]").checked, r.querySelector("[type=text]").value])'
    h.js('$("local").click()')
    h.js('$("what").value = "Пусть идёт снег, а кот спит"; $("what").dispatchEvent(new Event("input"))')
    h.drop(lake)
    h.wait('on("work") && $("steps").children.length')
    out = {'working': seen(h) | {'cover': h.js('return $("cover").checkVisibility() && $("cover").src')}}
    out['made'] = done(h)
    h.wait('preview.ready', 20)
    out['rows'], out['chat_opened'] = h.js(rows), len(site.asked) + len(browser.app_windows(browser.BROWSERS['edge']))
    cover = h.program.saved.place(1) / 'cover.jpg'
    first = cover.read_bytes()
    h.wait('!preview.wall.raw', 10)
    out['snapped'] = [cover.read_bytes() != first, Image.open(cover).size, h.js('return document.querySelector("#slots img").src === preview.wall.cover')]
    a = h.picture()
    h.js('preview.send("show", 2)')
    time.sleep(0.7)
    b = h.picture()
    h.js('preview.send("show", -1)')
    out['shown'] = [sum(p.resize((1, 1)).getpixel((0, 0))) for p in (a, b)]
    h.js('document.querySelectorAll(".spot [type=checkbox]")[1].click()')
    time.sleep(0.5)
    out['off'] = [h.js(rows)[1], dict(h.program.saved.version().values)]
    h.js('document.querySelectorAll(".spot [type=checkbox]")[1].click()')
    time.sleep(0.5)
    out['on'] = [h.js(rows)[1], dict(h.program.saved.version().values)]
    h.js('document.querySelectorAll(".spot [type=checkbox]")[0].click(); $("spares").firstElementChild.click()')
    out['spares'] = h.js('return [...$("spares").querySelectorAll("[role=menuitem]")].map(b => b.textContent)')
    h.js('[...$("spares").querySelectorAll("[role=menuitem]")].find(b => b.textContent === "Туман").click()')
    h.wait('preview.wall.settings.some(s => s.text === "Туман") && preview.ready', 20)
    out['added'] = [h.js(rows), h.js('return preview.wall.spares'), len(h.program.saved.versions), h.js('return $("wish").value')]
    programs = Programs(h.program.library.home)        # обложка в программе для обоев: снимок нынешнего вида, а не сама картинка
    h.js('$("next").click()')
    h.wait('on("export") && share.found && !$("next").disabled')
    h.js('$("place-lively").click()')                  # сначала отмечена только Wallpaper Engine
    h.wait('share.chosen().length === 2 && !$("next").disabled')
    h.js('now.old = true; $("next").click()')          # после работы страница получит новый now
    h.wait('!now.old && !on("work") && share.result', 30)
    sent = lively.folder(programs.app, h.program.saved.id)
    small = lambda data: Image.open(data).convert('RGB').resize((96, 54))
    ours, now, picture = (small(x) for x in (sent / 'preview.jpg', cover, io.BytesIO(first)))
    out['sent'] = [live.difference(ours, now) < 0.01 < live.difference(ours, picture), h.program.saved.version().raw,
                   json.loads((sent / 'LivelyProperties.json').read_text(encoding='utf-8'))['fx1']['value']]
    square = lambda path: ImageOps.fit(Image.open(path).convert('RGB'), (96, 96))
    library = wengine.folder(programs.engine, h.program.saved.id)
    out['library'] = [json.loads((library / 'project.json').read_text(encoding='utf-8'))['preview'], live.difference(square(library / 'preview.jpg'), square(cover)) < 0.01]
    h.js('$("back").click()')
    h.wait('!on("export") && preview.ready')
    h.js('$("chat").click(); $("chats").querySelector("button").click()')              # сделали без чата, а поправить просим его
    h.wait('!menu.local')
    write(h, 'wish', 'Пусть вода мерцает сильнее', 'send')
    person.copy(1)
    out['edited'] = done(h)
    out['given'] = [[e['type'], max(map(len, e.get('area', [[]])))] for e in given[0]['effects']]
    out['chat_rows'] = [h.js(rows), h.js('return preview.wall.looked'), len(h.program.saved.versions)]
    old, new = (h.program.saved.place(n) / 'markup.json' for n in (1, 2))
    old, new = (json.loads(p.read_text(encoding='utf-8'))['effects'] for p in (old, new))
    out['outline'] = [[len(e['area'][0]) for e in (old[2], new[2])], old[2]['area'] == new[2]['area']]
    return out


@told
def alone(h):
    """Первый запуск, а чата у человека нет: «Без интернета», своя картинка и обои."""
    Programs(h.program.library.home)
    site, person = begin(h, lambda text, picture: [])
    h.wait('meet.page')
    h.js('$("next").click()')
    out = {'b': h.js('return [meet.page, $("next").disabled, $("hint").textContent]')}
    h.js('$("cards").lastElementChild.click()')
    out['chosen'] = h.js('return [$("next").disabled, $("wait").textContent, $("hint").textContent]')
    h.js('$("next").click()')
    h.wait('meet.page === "c" && !$("next").disabled')
    h.js('$("next").click()')
    h.wait('on("start")')
    out['start'] = seen(h) | {'tab': h.js('return tab'), 'dots': h.js('return [...$("dots").children].findIndex(i => i.className === "on")')}
    h.drop(ROOT / 'tests' / 'samples' / 'lake' / 'background.jpg')
    h.wait('on("work")', 10)
    out['made'] = done(h)
    return out | {'windows': len(browser.app_windows(browser.BROWSERS['edge'])), 'asked': len(site.asked), 'met': h.program.library.choices['met'],
                  'mark': h.js('return $("mark").checkVisibility()')}


@told
def model(h):
    """Своя модель на этом компьютере вместо чата. Окна у неё нет, и нажимать ничего не нужно."""
    job.LiveCheck, making.look.see = Quick, nothing_moves
    begin(h, lambda text, picture: [])
    endless = (time.sleep(0.05) or 'и ещё ' for _ in range(2000))
    answers = ['Не знаю, как это сделать.', ['<think>Первая строка: <!-- animated-wall ZZZZ --></think>Вот:\n```html\n', *re.findall(r'(?s).{1,400}', DOTS), '\n```\nГотово.'],
               DOTS.replace('7K2M', '0000'), endless, DOTS,
               re.sub(r'"animated-wall": *"\w+", *', '', markup('НОМЕР напиши AAAA')['text']), (400, 'image input is not supported - hint: provide the mmproj'), (404, 'model "x" not found')]
    server = Model(lambda asked: (lambda a: [a] if isinstance(a, str) else a)(answers.pop(0)))

    def asked(n=-1):
        messages, texts = server.asked[n]['messages'], []
        for m in messages:
            parts = m['content'] if isinstance(m['content'], list) else [{'text': m['content']}]
            texts.append([m['role'], parts[0]['text'][:60], '```html' in parts[0]['text'], parts[1]['image_url']['url'][:23] if len(parts) > 1 else ''])
        return [server.asked[n]['model'], server.asked[n]['stream'], texts]

    def site(text):
        """Вписать адрес в список чатов в шапке."""
        h.js('menu.open(false); $("chat").click(); $("other").click()')
        h.js(f'const f = $("chats").querySelector("input"); f.value = {json.dumps(text)}; f.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter" }}))')
        h.wait('$("chats").hidden || $("chats").querySelector("input").title', 12)
        return h.js('return [$("chat").textContent.trim(), $("chats").hidden || $("chats").querySelector("input").title]')
    out = {'silent': site('localhost:1'), 'site': site(f'localhost:{server.port}'), 'saved': h.program.library.choices['other'].replace(str(server.port), 'PORT')}

    write(h, 'what', WISH, 'next')
    out['made'] = done(h) | {'hints': hints(h), 'asked': [asked(0), asked(1)], 'versions': len(h.program.saved.versions)}
    write(h, 'wish', 'Медленнее', 'send')
    out['edited'] = done(h) | {'asked': asked(), 'versions': len(h.program.saved.versions), 'talk': [h.program.saved.chat, h.program.saved.talk]}

    write(h, 'wish', 'Ещё медленнее', 'send')
    h.wait('$("hint").textContent.startsWith("Модель отвечает")')
    time.sleep(1)
    t = time.monotonic()
    h.js('$("stop").click()')
    out['stopped'] = done(h) | {'took': time.monotonic() - t, 'versions': len(h.program.saved.versions)}
    server.close()
    write(h, 'wish', 'Ещё медленнее', 'send')
    h.wait('document.body.classList.contains("asks")', 12)
    out['silence'] = seen(h)
    brain = server.brain
    cut, server = server.cut, Model(brain, port=server.port)
    h.js('$("next").click()')
    out['back'] = done(h) | {'cut': cut, 'versions': len(h.program.saved.versions)}

    h.js('$("again").click()')
    h.wait('on("start")')
    h.js('$("local").click()')
    h.drop(ROOT / 'tests' / 'samples' / 'lake' / 'background.jpg')
    h.wait('on("work")', 10)
    done(h)
    h.js('$("mark").click()')
    h.wait('on("work")', 10)
    out['marked'] = done(h) | {'asked': asked(), 'names': [s.text for s in h.program.saved.version().settings]}
    for name in ('blind', 'refused'):
        h.js('hint("")')                               # прошлая беда ушла с листа, иначе приняли бы её за новую
        write(h, 'wish', 'Сильнее', 'send')
        out[name] = done(h)
    return out | {'windows': len(browser.app_windows(browser.BROWSERS['edge'])), 'left': len(answers)}


@told
def first(h):
    """Первый запуск: листы А, Б, В и Г, вход в чат, свой чат по адресу и первые обои из примера."""
    job.LiveCheck = Quick
    programs = Programs(h.program.library.home)
    site, person = begin(h, lambda text, picture: [code(text)])
    chat_windows = lambda: len(browser.app_windows(browser.BROWSERS['edge']))

    def sheet():
        return h.js('return { page: meet.page, title: [...document.querySelectorAll("#meet h1")].filter(x => x.checkVisibility()).map(x => x.textContent)[0], '
                    'next: [$("next").textContent, $("next").disabled], wait: $("wait").checkVisibility() && $("wait").textContent, '
                    'dots: [...$("dots").children].findIndex(i => i.className === "on"), hint: $("hint").textContent, '
                    'enters: $("enters").checkVisibility(), risk: $("risk").checkVisibility(), homes: [...$("homes").children].map(x => x.innerText.replace(/\\s+/g, " ").trim()), '
                    'both: $("both").checkVisibility() && $("both").textContent, back: $("back").checkVisibility() }')
    out = {'a': sheet(), 'whole': bool(user32.IsZoomed(h.window.frame.hwnd))}
    h.js('$("tongue").firstElementChild.click(); [...$("tongue").querySelectorAll("[role=menuitemradio]")].find(b => b.textContent === "Русский").click()')
    h.wait('menu.language === "ru"')
    out['a_ru'] = sheet()
    h.js('$("next").click()')
    out['b'] = sheet()

    pick = lambda i: h.js(f'$("cards").children[{i}].click()')
    site.login = True
    pick(2)                                            # Claude, в который ещё не вошли
    h.wait('meet.is === "login"', 20)
    out['login'] = sheet() | {'keys': person.keys[:]}
    person.js('$("login").click()')
    h.wait('meet.is === "ready"', 20)
    out['ready'] = sheet() | {'moved': desktop.visible_rect(h.window.frame.hwnd), 'chat': desktop.visible_rect(h.program.maker.talk.hwnd)}
    pick(3)
    h.js('const f = $("cards").querySelector("input"); f.value = "просто слова"; f.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }))')
    h.wait('meet.is === "wrong"')
    out['wrong'] = sheet() | {'field': h.js('const f = $("cards").querySelector("input"); return [f.value, f.classList.contains("wrong"), document.activeElement === f]')}
    h.js(f'const f = $("cards").querySelector("input"); f.value = {json.dumps(site.url.replace('127.0.0.1', 'localhost'))}; f.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter" }}))')
    h.wait('meet.is === "ready"', 25)
    out['own'] = sheet() | {'chat': h.program.maker.chat.id, 'windows': chat_windows()}
    pick(0)
    h.wait('meet.is === "ready"', 25)
    out['chatgpt'] = sheet() | {'windows': chat_windows()}

    programs.stands.update(engine=False)
    h.js('$("next").click()')
    h.wait('meet.found')
    out['one'] = sheet()
    programs.stands.update(lively=False)
    h.wait('!meet.found.length')
    out['none'] = sheet()
    programs.stands.update(lively=True, engine=True)
    h.wait('meet.found.length === 2')
    out['two'] = sheet()
    h.js('$("next").click()')
    h.wait('on("first")')

    first = lambda: h.js('return { body: document.body.className, text: $("what").value, tip: $("tip").checkVisibility(), hint: $("hint").textContent, '
                         'dots: [...$("dots").children].findIndex(i => i.className === "on"), examples: [...$("slots").children].map(b => [b.textContent, b.getAttribute("aria-pressed")]) }')
    out['g'] = first()
    h.js('$("slots").children[1].click()')
    out['g_second'] = first()
    h.js('$("what").value = ""; $("what").dispatchEvent(new Event("input"))')
    out['g_empty'] = first()
    h.js('$("slots").children[0].click()')
    tips, opened = [], h.program.maker.talk.hwnd

    class Tip(talk.Tip):
        def __init__(self, *args):
            tips.append(self)
            super().__init__(*args)
    talk.Tip = Tip
    h.js('$("next").click()')
    h.wait('$("hint").textContent.includes("Копировать")', 25)
    time.sleep(0.5)
    box = desktop.window_rect(tips[0].hwnd) if tips and tips[0].hwnd else None
    page = user32.FindWindowExW(opened, None, 'Chrome_RenderWidgetHostHWND', None)
    out['tip'] = [len(tips), tips[0].count, tips[0].text, bool(user32.IsWindowVisible(tips[0].hwnd)), user32.GetWindow(opened, 3) == tips[0].hwnd, box, desktop.visible_rect(opened), desktop.window_rect(page)]
    person.copy()
    out['made'] = done(h) | {'tip': bool(tips[0].hwnd and desktop.window_alive(tips[0].hwnd)), 'same': h.program.maker.talk.hwnd == opened, 'asked': site.asked[0]['text']}
    h.js('$("again").click()')
    h.wait('on("start") && now.recent.length')
    out['later'] = first() | {'fresh': h.js('return [$("dots").hidden, $("tip").hidden, on("first")]')}
    out['settings'] = {k: v for k, v in h.program.library.choices.items()}
    return out | {'windows': chat_windows()}


@told
def offline(h):
    """Без интернета и без чата: картинка, просьбы простыми словами, удалить и вернуть. Мышь настоящая."""
    making.look.see = lambda *_: {'effects': [{'type': 'snow', 'name': 'Снег'}], 'seen': {}, 'ms': {}, 'spares': [
        {'type': 'rain', 'name': 'Дождь'}, {'type': 'fog', 'name': 'Туман', 'area': [[0, 40], [100, 40], [100, 80], [0, 80]]}]}
    site, person = begin(h, lambda text, picture: [])
    look = lambda: h.js('return { body: document.body.className.replace(/\\bbig\\b/, "").trim(), tab, hint: $("hint").textContent, chat: $("chat").textContent.trim(), wish: $("wish").value, undo: $("undo").checkVisibility(), '
                        'wipe: $("wipe").checkVisibility(), recent: now.recent.length, versions: now.wall && now.wall.versions.map(v => [v.n, v.title, v.current]), '
                        'rows: now.wall && Object.fromEntries(now.wall.settings.map(s => [s.text, s.now])) }')

    def press(which, renew=True):
        h.js('now.old = true' if renew else '')
        h.click(which)
        if renew:
            h.wait('!now.old && !on("work")')
        return look()
    h.js('window.opened = 0; $("file").onclick = e => { e.preventDefault(); window.opened++; }')           # само окно выбора файла здесь никто не закроет
    out = {'opens': []}
    for tab in ('scratch', 'picture', 'local'):
        h.click('#' + tab)
        clip = h.js('return $("clip").checkVisibility()')
        for place in ('#empty', '#clip')[:1 + clip]:
            h.click(place)
        out['opens'].append(h.js('return [tab, window.opened, $("chat").textContent.trim()]') + [clip])
    lake = ROOT / 'tests' / 'samples' / 'lake' / 'background.jpg'
    h.js('$("picture").click()')
    h.drop(lake)
    h.wait('on("draft")')
    h.click('#cover')                                  # выбрать другую вместо этой
    out['draft'] = look() | {'opened': h.js('return window.opened')}
    out['cleared'] = press('#clear')
    out['picture_back'] = press('#undo')
    h.click('#local')                                  # та же картинка, но без чата
    write(h, 'what', 'всё чуть медленнее', 'next')
    h.wait('now.wall && preview.ready', 30)
    out['made'] = look()

    def ask(text):
        h.js(f'$("wish").value = {json.dumps(text)}; now.old = true; $("send").click()')
        time.sleep(0.8)
        h.wait('!$("hint").textContent.startsWith("Думаю") && !on("work")', 20)          # компьютер занят: слова разбираются дольше
        return look()
    out['unknown'] = ask('пусть кот бежит')
    out['nowhere'] = ask('добавь звёзды')
    out['slower'] = ask('медленнее, снега поменьше')
    out['fog'] = ask('добавь туман, пусть кот бежит')
    h.wait('preview.ready')
    out['one_less'] = press('#slots .slot:nth-child(3) .cross')
    out['one_back'] = press('#undo')
    out['wiped'] = press('#wipe')
    out['wiped_back'] = press('#undo')
    press('#wipe')
    out['folders'] = [p.name for p in (h.program.saved.folder / 'versions').iterdir()]
    out['last'] = press('#slots .slot:nth-child(1) .cross')
    out['last_back'] = press('#undo')
    h.js('$("again").click()')
    h.wait('on("start")')
    out['again'] = look()
    out['wall'] = press('#slots .slot:nth-child(1) .cross')
    with open(h.program.library.home / 'trash' / '0' / 'wall.json', encoding='utf-8'):                 # удалённое держит другая программа
        out['wall_held'] = press('#undo')
    out['wall_back'] = press('#undo')
    out['all'] = press('#wipe')
    out['asked'], out['windows'] = len(site.asked), len(browser.app_windows(browser.BROWSERS['edge']))
    return out


@told
def together(h):
    """Окно программы и окно чата как одно: двигаются, тянутся, сворачиваются, разворачиваются и закрываются вместе."""
    begin(h, lambda text, picture: [code(text)])
    ours, pair = h.window.frame.hwnd, h.window.pair
    asked = 'document.body.classList.contains("work") && $("hint").textContent.includes("Копировать")'
    zoomed = lambda: bool(user32.IsZoomed(ours))
    filled, home = [zoomed()], h.window.frame.place()
    write(h, 'what', WISH, 'next')
    h.wait(asked, 25)
    filled.append(zoomed())
    h.js('$("minimize").click()')
    time.sleep(0.7)
    desktop.close_window(h.program.maker.talk.hwnd)    # чат закрыли, пока оба свёрнуты: программа вернётся уже во весь экран
    h.wait('!$("next").disabled && $("hint").textContent.includes("закрыто")', 10)
    filled.append(bool(user32.IsIconic(ours)))
    user32.ShowWindow(ours, 9)
    time.sleep(0.5)
    filled.append(zoomed())
    h.js('$("next").click()')                          # «Открыть снова?»
    h.wait(asked, 25)
    chat = h.program.maker.talk.hwnd
    send = user32.SendMessageW

    def rects():
        return [list(desktop.visible_rect(w)) for w in (ours, chat)]

    def calm(seconds=6):
        """Дождаться, пока окна перестанут двигаться."""
        last, since, end = None, 0, time.monotonic() + seconds
        while time.monotonic() < end:
            now = rects() + [[user32.IsIconic(w), user32.IsZoomed(w)] for w in (ours, chat)]
            if now != last:
                last, since = now, time.monotonic()
            elif time.monotonic() - since > 0.7:
                break
            time.sleep(0.05)
        return rects()

    def drag(hwnd, *steps):
        """Как мышью: взялись, подвинули по шагам, отпустили. Чужому окну начало и конец сообщаем сами."""
        def mark(on):
            if hwnd == ours:
                send(ours, 0x0231 if on else 0x0232, 0, 0)
            else:
                h.window.ui(lambda: pair.answer(0x000A if on else 0x000B))
        mark(True)
        for step in steps:
            desktop.place(hwnd, step)
            time.sleep(0.03)
        time.sleep(0.4)
        mark(False)
        return calm()

    def big():
        return h.js('return document.body.classList.contains("big")')
    out = {'area': desktop.work_area(ours), 'start': calm(), 'big': [big()], 'filled_alone': filled}
    h.js('$("maximize").click()')                      # пара уже на весь экран: кнопка возвращает её в обычный вид
    out['small'] = calm()
    out['big'].append(big())
    (l, t, m, b), (_, _, r, _) = out['small']
    out['moved'] = drag(ours, *[(l + d, t + d // 2, m + d, b + d // 2) for d in (10, 20, 30, 40)])
    (l, t, m, b), (_, _, r, _) = out['moved']
    out['joint'] = drag(ours, *[(l, t, m + d, b - d) for d in (-10, -30, -60)])                      # тянут стык и низ
    (l, t, m, b), (_, _, r, _) = out['joint']
    out['chat_moved'] = drag(chat, *[(m - d, t - d, r - d, b - d) for d in (10, 20, 30)])
    (l, t, m, b), (_, _, r, _) = out['chat_moved']
    out['chat_sized'] = drag(chat, *[(m + d, t, r + d, b + d) for d in (10, 20, 40)])
    (l, t, m, b), (_, _, r, _) = out['chat_sized']
    time.sleep(0.6)
    desktop.place(chat, (m - 30, t, r, b))             # без мыши, например клавишами
    out['chat_keys'] = calm()
    out['before'] = calm()

    def down():
        return [bool(user32.IsIconic(w)) for w in (ours, chat)]
    h.js('$("minimize").click()')
    calm()
    out['folded'] = down()
    user32.ShowWindow(ours, 9)
    out['back'] = [calm(), down()]
    user32.ShowWindow(chat, 7)
    calm()
    out['chat_folded'] = down()
    user32.ShowWindow(chat, 4)
    out['chat_back'] = [calm(), down()]
    out['order'] = []
    for lead, follow in ((chat, ours), (ours, chat)):  # кто бы ни вышел вперёд, второй сразу за ним
        if lead == chat:
            h.window.ui(lambda: pair.answer(0x0003))
        else:
            send(ours, 0x0006, 1, 0)
        time.sleep(0.4)
        after = user32.GetWindow(lead, 2)              # GW_HWNDNEXT. Между окнами бывает только подсказка: она лежит прямо над чатом
        while after and after not in (ours, chat):
            after = user32.GetWindow(after, 2)
        out['order'].append(after == follow)
    h.js('$("maximize").click()')
    out['filled'] = calm()
    out['big'].append(big())
    h.js('$("maximize").click()')
    out['returned'] = calm()
    user32.ShowWindow(ours, 3)                         # Win+↑: разворачивает сама Windows
    out['windows_filled'] = [calm(), bool(user32.IsZoomed(ours))]
    (l, t, m, b), (_, _, r, _) = out['returned']
    h.js('$("maximize").click()')
    calm()
    area = out['area']
    out['right'] = drag(ours, ((area[0] + area[2]) // 2, area[1], area[2], area[3]))                # прижали к правому краю
    desktop.close_window(chat)
    end = time.monotonic() + 5
    while (pair.chat or not zoomed() or h.window.frame.place() != home) and time.monotonic() < end:       # окна уже нет, а весть об этом может ещё идти
        time.sleep(0.05)
    out['alone'] = [pair.together(), pair.chat, desktop.window_alive(ours), zoomed()]
    out['home'] = [home, h.window.frame.place()]
    h.wait('!$("next").disabled && $("hint").textContent.includes("закрыто")', 10)
    h.js('$("next").click()')                          # «Открыть снова?»: новое окно встаёт на то же место
    end = time.monotonic() + 20
    while not (pair.together() and pair.chat != chat) and time.monotonic() < end:
        time.sleep(0.05)
    chat = pair.chat
    out['again'] = calm()
    h.program.maker.talk.close()                       # закрыли программу: окно чата уходит вместе с ней
    end = time.monotonic() + 5
    while desktop.window_alive(chat) and time.monotonic() < end:
        time.sleep(0.05)
    out['gone'] = not desktop.window_alive(chat)
    return out


if __name__ == '__main__':
    main(globals())
