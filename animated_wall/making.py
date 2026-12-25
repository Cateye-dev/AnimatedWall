"""Как описание, картинка или готовый файл становятся обоями. Каждая функция Maker это одна работа от начала до конца:
отправить просьбу в чат, дождаться ответа, проверить его, а если он сломан, попросить тот же чат исправить."""
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import cdp, check, prompts, scene, wall
from .chats import chosen, sends
from .job import Trouble, checker
from .lang import tr
from .live import STILL
from .talk import Talk, conversation

MAX_FILE = 8 * check.MAX_BYTES                         # больше даже не читаем
FIXES = 2                                              # сколько раз просим чат исправить
GIVE_UP = 'чат не справился и после двух исправлений. Опиши обои попроще или возьми другой чат'


@dataclass
class Draft:
    """Картинка уже есть, движения ещё нет: листы 2 и 3."""
    own: bool                                          # своя картинка человека, а не из чата
    folder: Path
    what: str = ''
    name: str = ''                                     # как назывался файл: подпись на картинке
    count: int = 0
    current: int = 0

    def place(self, n):
        return self.folder / f'{int(n)}.jpg'

    def add(self, path):
        """Ещё один вариант картинки. Сразу кладём к себе: файл в «Загрузках» человек может стереть."""
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            wall.save_background(path, self.place(self.count + 1))
        except (OSError, ValueError, SyntaxError) as e:
            raise Trouble(tr('эта картинка не открывается. Подойдут PNG, JPG и WebP')) from e
        self.count += 1
        self.current = self.count


@dataclass
class Made:
    """Проверенный ответ чата, готовый лечь новой версией."""
    number: str
    html: str
    settings: wall.Settings
    cover: object
    markup: dict | None = None                         # разметка чата, если это живая картинка


class Maker:
    def __init__(self, library, place):
        """place(): поставить окно программы слева и вернуть место для чата справа."""
        self.library, self.place, self.talk = library, place, None

    # --- разговоры ---

    @property
    def chat(self):
        return chosen(self.library.choices)

    def plan(self, job, *steps):
        """Шаги работы с чатом. Где Enter нажимает сам человек, так и пишем."""
        job.plan('paste', 'enter' if self.sends else 'press', *steps)

    @property
    def sends(self):
        return sends(self.chat, ('claude',) if self.library.choices['claude_sends'] else ())

    def begin(self, job, url=''):
        """Окно чата для новых обоев или для прежнего разговора по адресу. Прошлое окно закрываем: иначе они копятся. Если
        в нём ещё ни о чём не просили, берём его же: например, то, в котором человек вошёл в чат при знакомстве."""
        old = self.talk
        if old and old.new and not url and old.chat == self.chat and old.alive():
            return self.ready_for(old)
        self.talk = talk = self.ready_for(Talk(self.chat, self.place))
        talk.open(job, url)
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
        saved = self.library.new(settings.title or path.stem, number)
        if background:
            wall.save_background(background, saved.folder / wall.BACKGROUND)
        saved.add(answer.html, settings.items, cover)
        return saved

    def picture(self, job, path):
        """Своя картинка: кладём её к себе, дальше человек пишет, что должно двигаться."""
        draft = Draft(True, self.sketch('own'), name=Path(path).name)
        draft.add(path)
        return draft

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
        return self.keep(talk, made, what)

    def another(self, job, draft):
        """«Нарисовать другую»: ещё один вариант картинки в том же разговоре."""
        self.plan(job, 'picture', 'see')
        talk = self.same(draft.folder) or self.begin(job)
        got = talk.get(job, lambda number, new: (prompts.another(draft.what), None), wall.find_answer, 'picture')
        draft.add(got.picture)
        talk.about = draft.folder
        return draft

    def animate(self, job, draft, what):
        """«Оживить»: чат показывает на копии картинки с сеткой, где что находится, двигает её наш движок."""
        self.plan(job, 'copy', 'fit', 'try', 'show')
        draft.what = what
        talk = self.same(draft.folder) or self.begin(job)
        picture = draft.place(draft.current)
        grid = scene.grid(picture, draft.folder / 'grid.png')

        def first(number, new):
            return prompts.markup(what, number), grid
        made = self.good_markup(job, talk, talk.get(job, first, scene.find), first, picture)
        saved = self.keep(talk, made, what, picture)
        shutil.rmtree(draft.folder, ignore_errors=True)
        return saved

    def edit(self, job, saved, what):
        """«Что изменить?»: правка в том же разговоре. Его уже нет: рассказываем новому чату, что у нас есть."""
        own, html, draws = saved.version().own, saved.html(), self.chat.draws
        wait = 'both' if own and draws else 'copy'
        self.plan(job, wait, *(['fit', 'try'] if own else ['check']), 'show')
        talk = self.same(saved.id) or self.begin(job, saved.talk if saved.chat == self.chat.id else '')
        talk.about = saved.id
        if own:
            was = saved.markup()
            grid = scene.grid(saved.background, saved.folder / 'grid.png')

            def ask(number, new):
                if new:
                    return prompts.markup_edit_new(what, saved.description, was, number, draws), grid
                return prompts.markup_edit(what, number, draws), None
            got = talk.get(job, ask, scene.find, wait)
            if got.picture:                            # для такой правки чат перерисовал саму картинку: это уже новые обои
                before = saved.description.strip()
                before += '' if not before or before[-1] in '.!?' else '.'
                return self.drawn(talk, got.picture, f'{before} {what}'.strip())
            self.plan(job, 'copy', 'fit', 'try', 'show')
            made = self.good_markup(job, talk, got, ask, saved.background)
            grid.unlink(missing_ok=True)
        else:
            def ask(number, new):
                return (prompts.edit_new(what, html, saved.number, number) if new else prompts.edit(what, number)), None
            made = self.good_code(job, talk, talk.get(job, ask, wall.find_answer), ask, saved.background)
        saved.add(made.html, made.settings.items, made.cover, own, what, made.markup)
        self.remember(saved, talk)
        return saved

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
                raise Trouble(tr(GIVE_UP))
            problem = '; '.join(report.block)[:600] or tr(STILL)
            fix = prompts.cut if answer.cut else lambda number: prompts.fix(problem, number)
            got = talk.get(job, lambda number, new: first(number, new) if new else (fix(number), None), wall.find_answer,
                           problem=problem)

    def good_markup(self, job, talk, got, first, background):
        """Собрать живую картинку из разметки. Разметка не подошла: сказать об этом чату."""
        for left in range(FIXES, -1, -1):
            title, effects, _ = scene.clean(got.answer)
            if not effects:
                problem = tr('в ответе нет ни одного движения из списка') if got.answer else tr('ответ оборван или это не JSON')
            else:
                job.step('fit')
                try:
                    baked = scene.bake(checker(), effects, background, lambda b: job.hold(b.proc.kill))
                except (cdp.CdpError, OSError) as e:
                    job.go_on()
                    raise Trouble(tr('движение не подогналось под картинку: {}', e)) from e
                answer = wall.Answer(scene.page(title or tr('Живая картинка'), *baked), own=True)
                job.step('try')
                report, settings, cover = job.check(answer, background)
                if report.ok:
                    return Made(got.number, answer.html, settings, cover, got.answer)
                problem = '; '.join(report.block)[:600]
            if not left:
                raise Trouble(tr(GIVE_UP))
            got = talk.get(job, lambda number, new: first(number, new) if new else (prompts.markup_again(problem, number), None),
                           scene.find, problem=problem)

    # --- на диск ---

    def drawn(self, talk, picture, what):
        """Чат нарисовал картинку: лист 2."""
        draft = Draft(False, self.sketch('chat'), what)
        draft.add(picture)
        talk.about = draft.folder
        return draft

    def keep(self, talk, made, what, picture=None):
        title = made.settings.title or what[:40] or tr('Живые обои')
        saved = self.library.new(title, made.number, picture, description=' '.join(what.split()))
        saved.add(made.html, made.settings.items, made.cover, made.markup is not None, markup=made.markup)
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

