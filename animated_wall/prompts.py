"""Просьбы в чат: подставляем в готовый текст слова человека и номер. Сами тексты в prompts_ru.py, prompts_en.py и prompts_de.py.

На остальных языках просьба английская: чат понимает её точнее всего, а подписи к ползункам пишет на языке человека.
"""
import json
from functools import lru_cache
from types import SimpleNamespace

from . import lang, prompts_de, prompts_en, prompts_ru
from .wall import mark


def words():
    """Тексты на языке программы."""
    return {'ru': prompts_ru, 'en': prompts_en, 'de': prompts_de}.get(lang.now) or english(lang.ENGLISH[lang.now])


@lru_cache(maxsize=1)
def english(language):
    """Английские просьбы, в которых сказано, на каком языке подписать обои."""
    return SimpleNamespace(**{name: text.replace('the language of the description', language) for name, text in vars(prompts_en).items() if name.isupper()})


def rules(number):
    return words().RULES.format(mark=mark(number))


def from_scratch(what, number, draws=True):
    return (words().FROM_SCRATCH if draws else words().FROM_SCRATCH_CODE).format(what=what.strip(), rules=rules(number))


def markup(what, number):
    return words().MARKUP.format(what=what.strip() or words().ANYTHING, number=number)


def markup_again(what, number):
    return words().MARKUP_AGAIN.format(what=phrase(what), number=number)


def edit(what, number):
    return words().AGAIN.format(what=words().EDIT.format(what=phrase(what)), mark=mark(number))


def fix(what, number):
    return words().AGAIN.format(what=words().FIX.format(what=phrase(what)), mark=mark(number))


def cut(number):
    return words().AGAIN.format(what=words().CUT, mark=mark(number))


def another(what):
    return words().ANOTHER.format(what=what.strip())


def phrase(what):
    """Просьба человека внутри нашей фразы: без точки на конце."""
    return what.strip().rstrip('.')


def edit_new(what, html, old, number):
    """old: прежний номер обоев. Он стоит в первой строке файла, поэтому сама просьба не похожа на ответ."""
    html = html if html.lstrip().startswith('<!-- animated-wall') else mark(old) + '\n' + html
    return words().EDIT_NEW.format(what=phrase(what), html=html.strip(), rules=rules(number))


def markup_edit(what, number, draws=True):
    return words().MARKUP_EDIT.format(what=phrase(what), number=number, redraw=words().REDRAW + '\n' if draws else '')


def markup_edit_new(what, before, was, number, draws=True):
    """before: описание обоев. was: прежняя разметка чата, {}: её не сохранили."""
    was = {k: v for k, v in was.items() if k != 'animated-wall'}
    if not was:
        return markup(f'{before or words().ANYTHING}. {what}', number)
    return markup(before, number) + words().MARKUP_WAS.format(
        was=json.dumps(was, ensure_ascii=False), what=phrase(what), redraw='\n' + words().REDRAW if draws else '')
