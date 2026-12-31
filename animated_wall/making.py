"""Как описание, картинка или готовый файл становятся обоями. Каждая функция Maker это одна работа от начала до конца.

Картинку программа оживляет сама (alive), без чата и без сети. Через чат: отправить просьбу, дождаться ответа, проверить
его, а если он сломан, попросить тот же чат исправить."""
import logging
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import cdp, check, glossary, hear, look, prompts, scene, things, wall, wishes
from .chats import chosen, sends
from .gallery import Silence
from .job import Trouble, checker
from .lang import tr
from .live import STILL
from .server import Server
from .talk import Talk, conversation

log = logging.getLogger(__name__)

MAX_FILE = 8 * check.MAX_BYTES                         # больше даже не читаем
FIXES = 2                                              # сколько раз просим чат исправить
GIVE_UP = 'чат не справился и после двух исправлений. Опиши обои попроще или возьми другой чат'
GIVE_UP_MODEL = 'модель не справилась и после двух исправлений. Опиши обои попроще или возьми модель посильнее'
NO_NAME = re.compile(r'(?:(?:whatsapp |generated |chatgpt |gemini )*(?:img|image|dsc|dscn|dcim|pxl|photo|picture|screenshot|wallpaper|download|untitled|'
                     r'background|безымянный|снимок экрана|снимок|скриншот|изображение|картинка|фото|обои|без имени|'
                     r'bild|foto|hintergrund|bildschirmfoto|unbenannt|imagen|imagem|captura de (?:pantalla|tela)|capture d.écran|obraz|zrzut ekranu|obrázek|snímek obrazovky|'
                     r'resim|ekran görüntüsü|gambar|tangkapan layar|ảnh|ảnh chụp màn hình|画像|スクリーンショット|이미지|사진|스크린샷|图片|圖片|屏幕截图|螢幕擷取畫面))?[\W\d_a-fx]*', re.I)      # ничего не говорит


@dataclass
class Draft:
    """Картинка уже есть, движения ещё нет: листы 2 и 3."""
    own: bool                                          # своя картинка человека, а не из чата
    folder: Path
    what: str = ''
    name: str = ''                                     # как назывался файл: подпись на картинке
    numbers: list = field(default_factory=list)        # какие варианты есть. Номер удалённого никому не достаётся
    count: int = 0
    current: int = 0
    blind: bool = False                                # сама программа эту картинку оживить не смогла, остался чат
    source: dict = field(default_factory=dict)         # из чужого собрания: gallery.Found.about()

    def place(self, n):
        return self.folder / f'{int(n)}.jpg'

    def add(self, path):
        """Ещё один вариант картинки. Сразу кладём к себе: файл в «Загрузках» человек может стереть."""
        from PIL import Image
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            wall.save_background(path, self.place(self.count + 1))
        except Image.DecompressionBombError as e:
            raise Trouble(tr('эта картинка слишком большая. Уменьши её до 12000 точек в ширину')) from e
        except (OSError, ValueError, SyntaxError) as e:
            raise Trouble(tr('эта картинка не открывается. Подойдут PNG, JPG и WebP')) from e
        self.count += 1
        self.current = self.count
        self.numbers = [*self.numbers, self.count]


@dataclass
class Made:
    """Проверенный ответ чата, готовый лечь новой версией."""
    number: str
    html: str
    settings: wall.Settings
    cover: object
    markup: dict | None = None                         # разметка чата, если это живая картинка


class Maker:
    def __init__(self, library, window):
        """window(): окно программы, рядом с ним открывается чат."""
        self.library, self.window, self.talk, self.keep_chat = library, window, None, False

    def finish_chat(self):
        """После успешной проверки ответа можно закрыть окно чата: ветка разговора уже сохранена в saved.talk."""
        if not self.library.choices.get('auto_close_chat', True) or self.keep_chat:
            return
        if self.talk and not self.talk.chat.model:
            self.talk.close()
            self.talk = None

    def close_chat(self):
        """Человек сам нажал «Закрыть чат» в шапке программы."""
        if self.talk and not self.talk.chat.model:
            self.talk.close(force=True)
            self.talk = None

    # --- разговоры ---

    @property
    def chat(self):
        return chosen(self.library.choices)

    def plan(self, job, *steps):
        """Шаги работы с чатом. Где Enter нажимает сам человек, так и пишем. Своя модель отвечает прямо нам."""
        if self.chat.model:
            job.plan('ask', *(s for s in steps if s not in ('copy', 'both', 'picture')))
        else:
            job.plan('paste', 'enter' if self.sends else 'press', *steps)

    @property
    def sends(self):
        return sends(self.chat, ('claude',) if self.library.choices['claude_sends'] else ())

    def begin(self, job, url=''):
        """Окно чата для новых обоев или для прежнего разговора по адресу. Прошлое окно закрываем: иначе они копятся. Если
        в нём ещё ни о чём не просили, берём его же: например, то, в котором человек вошёл в чат при знакомстве."""
        url = conversation(self.chat, url) if url else ''
        old = self.talk
        if old and old.new and not url and old.chat == self.chat and old.alive():
            return self.ready_for(old)
        self.talk = talk = self.ready_for(Server(self.chat) if self.chat.model else Talk(self.chat, self.window()))
        try:
            talk.open(job, url)
        finally:                                       # и когда новое не открылось: прежнее программа уже забыла, оно так и висело бы
            if old:
                old.close()
        return talk

    def same(self, about):
        """Разговор об этих обоях ещё открыт, и чат в шапке не поменяли."""
        talk = self.talk
        if talk and talk.about == about and talk.chat == self.chat and talk.alive():
            return self.ready_for(talk)

    def ready_for(self, talk):
        """Галочку могли нажать только что, а подсказки над чатом нужны, пока у человека нет своих обоев."""
        talk.sends, talk.guide = self.sends, not self.library.recent(1)
        return talk

    # --- работы ---

    def enter(self, job):
        """Лист Б: открыть чат и дождаться, пока человек в него войдёт. False: он закрыл окно."""
        job.plan('paste')
        return self.begin(job).ready(job)

    def reopen(self, job, saved, url):
        """«Вернуть чат»: прежний разговор об этих обоях, и следующая правка пойдёт в него же. Обои остались прежними."""
        job.plan('chat')
        self.begin(job, url).about = saved.id
        return {}

    def file(self, job, path):
        """Готовый HTML с диска: проверить так же, как ответ чата, и положить в библиотеку. Возвращает library.Saved."""
        job.plan('open', 'check', 'show')
        job.step('check')
        path = Path(path)
        if path.stat().st_size > MAX_FILE:
            raise Trouble(tr('файл больше 1 МБ'))
        answer, number = wall.ready_file(path.read_bytes().decode('utf-8', 'replace'))
        background = path.with_name(wall.BACKGROUND)
        background = background if wall.BACKGROUND in answer.html and background.is_file() else None
        report, settings, cover = job.check(answer, background)
        if not report.ok:
            raise Trouble(report.block[0])
        with self.library.fresh(settings.title or path.stem, number) as saved:
            if background:
                wall.save_background(background, saved.folder / wall.BACKGROUND)
            saved.add(answer.html, settings.items, cover, about=settings.about)
        return saved

    def attach(self, path, what=''):
        """Своя картинка для чата: кладём к себе и ждём, пока человек напишет, что на ней должно двигаться."""
        draft = Draft(True, self.sketch('own'), what, Path(path).name)
        draft.add(path)
        return draft

    def picture(self, job, path, what='', placed=lambda draft: None):
        """Своя картинка без интернета: сразу смотрим, что на ней движется, и оживляем. what: что человек успел о ней написать. placed:
        картинку уже можно показать. Вернёт (Saved, новости для листа) или Draft, если смотреть не вышло: тогда где что
        двигать, покажет чат."""
        draft = self.attach(path, what)
        placed(draft)
        return self.alive(job, draft, always=True) or draft

    def take(self, job, gallery, key, placed=lambda draft: None):
        """Картинка из чужого собрания: скачать и оживить, как свою. Автор и лицензия остаются с обоями."""
        job.plan('load', 'look', 'fit', 'show')
        job.step('load')
        draft = Draft(True, self.sketch('own'))
        raw = draft.folder / 'raw'
        try:
            found = gallery.take(key, raw, lambda: not job.stopped)
        except Silence as e:
            job.go_on()
            log.warning('картинка не скачалась: %s', e)
            raise Trouble(tr('картинка не скачалась. Попробуй ещё раз или возьми другую')) from e
        draft.name, draft.source = found.title, found.about()
        draft.add(raw)
        raw.unlink()
        placed(draft)
        return self.alive(job, draft, always=True, before=('load',), fire={'fire': 2, 'lava': 2, 'candles': 3}.get(found.fire, 0)) or draft

    def alive(self, job, draft, always=False, before=(), fire=0):
        """Оживить картинку самой, без чата. always: и когда двигать нечего, покажем её и что в неё можно добавить. before: какие шаги
        уже позади. fire: что известно об огне, как в look.see. None: на ней самой ничего не нашлось или посмотреть не вышло, и это
        сделает чат."""
        job.plan(*before, 'look', 'fit', 'show')
        job.step('look')
        picture, what = draft.place(draft.current), draft.what
        try:
            with job.retry(lambda: cdp.Browser(checker())) as browser:
                job.hold(browser.kill)
                found = look.see(browser, picture, fire or 'fire' in wishes.named(glossary.wish(what).text, places=True)[0])
                log.info('на картинке: %s', found['seen'] | found['ms'])
                with hear.Ear(browser) as ear:
                    plan = wishes.grant(what, found['effects'], found['spares'], scene.MAX_EFFECTS, ear)
                marks, spares = plan.effects, plan.spares
                if not always and all(e.get('off') or e in found['spares'] for e in marks) and not plan.new:
                    return None
                job.step('fit')
                pairs = [(m, e) for m in [*marks[:scene.MAX_EFFECTS], *spares] for e in scene.clean({'effects': [m]})[1]]
                meta = {}
                baked, masks = scene.fit(browser, [e for _, e in pairs], picture, found.get('who'), depth=found.get('depth'), meta=meta) if pairs else ([], '')
        except (cdp.CdpError, OSError) as e:           # мало памяти или браузер упал: чат справится и без нас
            job.go_on()
            log.warning('сама не посмотрела: %s', e)
            draft.blind = True
            return None
        finally:
            job.cut = None
        job.go_on()
        rest = scene.found({'effects': baked, 'marks': [m for m, _ in pairs], 'masks': masks})
        baked, marks = rest.get('effects', []), rest.get('marks', [])
        n = sum(m not in spares for m in marks)
        title = self.title(draft, [m['name'] for m in marks[:n] if not m.get('off')] + [tr(things.NAMES[kind]) for kind, _ in plan.new])
        now, left = scene.only(rest, range(n)), scene.only(rest, range(n, len(marks)))
        from PIL import Image
        with (self.library.fresh(title, wall.new_number(), picture, description=' '.join(what.split()), source=draft.source) as saved,
              Image.open(picture) as cover):
            effects, own, masks = now.get('effects', []), now.get('marks', []), now.get('masks', '')
            for kind, text in plan.new:                # чего на картинке не было: место берём у того, что на ней нашлось
                e = things.make(kind, text, {x['name'] for x in baked})
                effects, own, masks = scene.plant([(e, things.where(kind, text, [*effects, *left.get('effects', [])]))], effects, own, masks, cover.size,
                                                  (left.get('effects', []), left.get('marks', []), left.get('masks', '')))
            mute = [f'fx{i}' for i, e in enumerate(effects, 1) if e['name'] in plan.refused]
            for e in (*effects, *own):
                if e['name'] in plan.refused:          # не «не уверена», а выключено по просьбе, как галочкой
                    e.pop('off', None)
            answer = wall.Answer(scene.page(title, effects, masks, depth=meta.get('depth')), own=True)
            _, settings = check.check_text(answer)
            saved.add(answer.html, settings.items, cover, True, markup={'title': title, 'effects': own}, spares=left, looked=True, raw=True)
        for name in mute:
            saved.put(name, 0)
        if plan.later and draft.own:                   # у картинки, которую нарисовал чат, это слова о самом рисунке
            for do, *about in wishes.change(', '.join(plan.later), saved).steps:
                getattr(saved, do)(*about)
        shutil.rmtree(draft.folder, ignore_errors=True)
        return saved, {'left': what if plan.more and draft.own else '', 'doubt': plan.doubt[:1]}

    @staticmethod
    def title(draft, names):
        """Как назвать обои, которые сделала сама программа: по описанию, по имени файла или по тому, что нашлось."""
        def short(text, longest):                      # не посреди слова
            return text if len(text) <= longest else text[:longest + 1].rsplit(None, 1)[0].rstrip(' ,')
        first = short(re.split(r'(?<=\w)[.!?:;\n]', draft.what.strip(), maxsplit=1)[0], 40)
        name = draft.name if draft.source else re.sub(r'[_\-+.]+', ' ', Path(draft.name).stem)      # у готовой картинки это название, а не файл
        name = short(' '.join(name.split()), 60)
        found = ', '.join(names[:3])
        return (first if not draft.own else '') or ('' if NO_NAME.fullmatch(name) else name) or found.capitalize() or tr('Живая картинка')

    def create(self, job, what, code=False):
        """С нуля. Чат сам решает: для узора сразу пишет код, для сцены сначала рисует картинку. code: картинка точно не
        нужна, это наш готовый пример. Вернёт Saved или Draft."""
        draws = self.chat.draws and not code
        self.plan(job, 'both' if draws else 'copy', 'check', 'show')
        talk = self.begin(job)

        def first(number, new):
            return prompts.from_scratch(what, number, draws), None
        got = talk.get(job, first, wall.find_answer, 'both' if draws else 'copy')
        if got.picture:
            return self.drawn(talk, got.picture, what)
        self.plan(job, 'copy', 'check', 'show')
        made = self.good_code(job, talk, got, first)
        saved = self.keep(talk, made, what)
        self.finish_chat()
        return saved

    def another(self, job, draft):
        """«Нарисовать другую»: ещё один вариант картинки в том же разговоре."""
        if not self.chat.draws:                        # чат в шапке успели поменять
            raise Trouble(tr('{} не рисует картинки. Выбери ChatGPT или Gemini', self.chat.name))
        self.plan(job, 'picture', 'see')
        talk = self.same(draft.folder) or self.begin(job)
        got = talk.get(job, lambda number, new: (prompts.another(draft.what), None), wall.find_answer, 'picture')
        draft.add(got.picture)
        talk.about = draft.folder
        return draft

    def animate(self, job, draft, what, way='chat'):
        """«Оживить». own: только сама, без интернета. web: место каждого движения показывает чат на копии с сеткой. chat (эту
        картинку он и нарисовал): сначала сама, а если на ней ничего не нашлось, то чат. Двигает всегда наш движок."""
        if draft.own or not wishes.just(what):       # «оживи её» о картинке ничего не говорит: помним, какую просили нарисовать
            draft.what = what
        if way == 'own':
            return self.alive(job, draft, always=True) or draft
        made = None if draft.blind or way == 'web' else self.alive(job, draft)
        if made:
            talk = self.same(draft.folder)
            if talk:                                   # правка потом уйдёт в разговор, где эту картинку рисовали
                talk.about = made[0].id
                self.remember(made[0], talk)
            return made
        self.plan(job, 'copy', 'fit', 'try', 'show')
        talk = self.same(draft.folder) or self.begin(job)
        picture = draft.place(draft.current)
        grid = scene.grid(picture, draft.folder / 'grid.png')

        def first(number, new):
            return prompts.markup(draft.what, number), grid
        made = self.good_markup(job, talk, talk.get(job, first, scene.find), first, picture)
        saved = self.keep(talk, made, draft.what, picture, draft.source)
        shutil.rmtree(draft.folder, ignore_errors=True)
        self.finish_chat()
        return saved

    def edit(self, job, saved, what):
        """«Что изменить?»: правка в том же разговоре. Его уже нет: рассказываем новому чату, что у нас есть."""
        own, looked, html, draws = saved.version().own, saved.version().looked, saved.html(), self.chat.draws
        wait = 'both' if own and draws else 'copy'
        self.plan(job, wait, *(['fit', 'try'] if own else ['check']), 'show')
        talk = self.same(saved.id) or self.begin(job, conversation(self.chat, saved.talk) if saved.chat == self.chat.id else '')
        talk.about = saved.id
        if own:
            full = saved.markup()
            was = scene.brief(full) if looked else full
            grid = scene.grid(saved.background, saved.folder / 'grid.png')

            def ask(number, new):
                if new or looked:                      # looked: места нашла сама программа, чат их ещё не видел
                    return prompts.markup_edit_new(what, saved.description, was, number, draws), grid
                return prompts.markup_edit(what, number, draws), None
            def find(text, number):
                return scene.sharper(scene.find(text, number), full if looked else {})
            got = talk.get(job, ask, find, wait)
            if got.picture:                            # для такой правки чат перерисовал саму картинку: это уже новые обои
                before = saved.description.strip()
                before += '' if not before or before[-1] in '.!?' else '.'
                return self.drawn(talk, got.picture, f'{before} {what}'.strip(), saved.source)
            self.plan(job, 'copy', 'fit', 'try', 'show')
            made = self.good_markup(job, talk, got, ask, saved.background, find)
            grid.unlink(missing_ok=True)
        else:
            def ask(number, new):
                return (prompts.edit_new(what, html, saved.number, number) if new else prompts.edit(what, number)), None
            made = self.good_code(job, talk, talk.get(job, ask, wall.find_answer), ask, saved.background)
        saved.add(made.html, made.settings.items, made.cover, own, what, made.markup, self.left(saved, made), about=made.settings.about)
        self.remember(saved, talk)
        self.finish_chat()
        return saved

    def mark(self, job, saved):
        """«Спросить у чата»: он смотрит на картинку вместо программы и показывает всё, что на ней двигалось бы."""
        self.plan(job, 'copy', 'fit', 'try', 'show')
        talk = self.same(saved.id) or self.begin(job, conversation(self.chat, saved.talk) if saved.chat == self.chat.id else '')
        talk.about = saved.id
        grid = scene.grid(saved.background, saved.folder / 'grid.png')

        def ask(number, new):
            return prompts.markup(saved.description, number), grid
        made = self.good_markup(job, talk, talk.get(job, ask, scene.find), ask, saved.background)
        grid.unlink(missing_ok=True)
        saved.add(made.html, made.settings.items, made.cover, True, tr('Спросить у чата'), made.markup, self.left(saved, made), about=made.settings.about)
        self.remember(saved, talk)
        self.finish_chat()
        return saved

    @staticmethod
    def left(saved, made):
        """Что ещё можно добавить в новую версию: то же, что и в прежнюю, кроме того, что в ней уже есть."""
        spares, there = saved.spares(), {e.get('type') for e in (made.markup or {}).get('effects', []) if isinstance(e, dict)}
        return scene.only(spares, [i for i, e in enumerate(spares['marks']) if e['type'] not in there]) if spares and made.markup else None

    # --- проверка и починка ---

    def good_code(self, job, talk, got, first, background=None):
        """Проверить код. Сломан: отправить ошибку в тот же чат. first: просьба целиком, если разговор пропал."""
        for left in range(FIXES, -1, -1):
            answer = got.answer
            if background:
                answer.html = wall.with_background(answer.html)
            job.step('check')
            report, settings, cover = job.check(answer, background)
            still = report.ok and tr(STILL) in report.warn             # живые обои должны двигаться: просим исправить и это
            if report.ok and not (still and left):
                return Made(got.number, answer.html, settings, cover)
            if not left:
                raise Trouble(tr(GIVE_UP_MODEL if talk.chat.model else GIVE_UP))
            problem = '; '.join(report.block)[:600] or tr(STILL)
            fix = prompts.cut if answer.cut else lambda number: prompts.fix(problem, number)
            got = talk.get(job, lambda number, new: first(number, new) if new else (fix(number), None), wall.find_answer,
                           problem=problem)

    def good_markup(self, job, talk, got, first, background, find=scene.find):
        """Собрать живую картинку из разметки. Разметка не подошла: сказать об этом чату."""
        for left in range(FIXES, -1, -1):
            title, effects, _ = scene.clean(got.answer)
            if not effects:
                problem = tr('в ответе нет ни одного движения из списка') if got.answer else tr('ответ оборван или это не JSON')
            else:
                job.step('fit')
                meta = {}
                try:
                    baked = job.retry(lambda: scene.bake(checker(), effects, background, lambda b: job.hold(b.kill), with_depth=True, meta=meta))
                except (cdp.CdpError, OSError) as e:
                    job.go_on()
                    raise Trouble(tr('движение не подогналось под картинку: {}', e)) from e
                about = wall.line(got.answer.get('about'), wall.ABOUT)
                answer = wall.Answer(scene.page(title or tr('Живая картинка'), *baked, about=about, depth=meta.get('depth')), own=True)
                job.step('try')
                report, settings, cover = job.check(answer, background)
                if report.ok:
                    return Made(got.number, answer.html, settings, cover, got.answer)
                problem = '; '.join(report.block)[:600]
            if not left:
                raise Trouble(tr(GIVE_UP_MODEL if talk.chat.model else GIVE_UP))
            got = talk.get(job, lambda number, new: first(number, new) if new else (prompts.markup_again(problem, number), None),
                           find, problem=problem)

    # --- на диск ---

    def drawn(self, talk, picture, what, source=None):
        """Чат нарисовал картинку: лист 2. source: он перерисовал чужую, автора помним и дальше."""
        draft = Draft(False, self.sketch('chat'), what, source=source or {})
        draft.add(picture)
        talk.about = draft.folder
        return draft

    def keep(self, talk, made, what, picture=None, source=None):
        title = made.settings.title or what[:40] or tr('Живые обои')
        with self.library.fresh(title, made.number, picture, description=' '.join(what.split()), source=source or {}) as saved:
            saved.add(made.html, made.settings.items, made.cover, made.markup is not None, markup=made.markup, about=made.settings.about)
        talk.about = saved.id
        self.remember(saved, talk)
        return saved

    def remember(self, saved, talk):
        """Чтобы правка завтра ушла в тот же разговор."""
        saved.chat, saved.talk = talk.chat.id, conversation(talk.chat, talk.url)
        saved.save()

    def sketch(self, name):
        """Пустая папка под картинку, из которой ещё не сделали обои."""
        folder = self.library.home / 'draft' / name
        shutil.rmtree(folder, ignore_errors=True)
        return folder

