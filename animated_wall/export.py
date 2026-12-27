"""Экспорт на этот компьютер: какие программы для обоев стоят, положить обои в их библиотеки и включить на рабочем столе.

Обои кладём во все отмеченные программы, а включаем в одной: две сразу рисуют друг поверх друга.
"""
import os
import shutil
from dataclasses import dataclass

from . import lively, wengine, workshop
from .job import Trouble
from .lang import tr

WAIT = 25                                              # секунд ждём, пока обои появятся на рабочем столе
STORE = 'ms-windows-store://pdp/?ProductId=9NTM2QC6QWS7'
STEAM = f'steam://store/{wengine.STEAM_ID}'
STEAM_PAGE = f'https://store.steampowered.com/app/{wengine.STEAM_ID}/'            # Steam на компьютере нет


@dataclass
class Place:
    """Программа для обоев, которая стоит на этом компьютере."""
    id: str                                            # lively или engine
    name: str
    program: object                                    # lively.Lively или wengine.Engine
    running: bool                                      # запущена прямо сейчас
    ready: bool = True                                 # False: поставлена, но ещё ни разу не открывалась и команд не знает


def get(id):
    """Открыть страницу, где эту программу берут. Ставит её человек сам."""
    os.startfile(STORE if id == 'lively' else STEAM if wengine.steam_libraries() else STEAM_PAGE)


def places():
    found = []
    app, engine = lively.find(), wengine.find()
    if engine:
        found.append(Place('engine', 'Wallpaper Engine', engine, wengine.running(), bool(engine.exe)))
    if app:
        found.append(Place('lively', 'Lively', app, bool(lively.running_path())))
    return found


def marked(found, remembered=()):
    """Куда класть обои, пока человек не решил сам: туда же, куда в прошлый раз, а в первый только в Wallpaper Engine."""
    ids = [p.id for p in found]
    return [i for i in ids if i in remembered] or [i for i in ids if i == 'engine'] or ids


def where(chosen, remembered=''):
    """Где включать обои: (программа или None, решил ли это человек). Обычно там, что уже запущена. Запущены обе или ни
    одной: спрашиваем человека один раз и помним ответ. None и True вместе: ответа ещё нет."""
    able = [p for p in chosen if p.ready]
    live = [p for p in able if p.running]
    if len(live) == 1 or len(able) < 2:
        return (live or able or [None])[0], False
    return next((p for p in able if p.id == remembered), None), True


def put(job, saved, chosen, on):
    """Положить обои в библиотеки chosen и включить в on. True: они на рабочем столе. False: файлы на месте, а включить не
    вышло, человек выберет их сам."""
    job.plan(*(p.id for p in chosen), *(['turn'] if on else []))
    wall, folders, old = saved.wall(), {}, set()
    for p in chosen:
        job.step(p.id)
        home = lively if p.id == 'lively' else wengine
        if home.folder(p.program, saved.id).exists():
            old.add(p.id)
        try:
            folders[p.id] = lively.make_folder(p.program, saved.id, wall, saved.cover()) if p.id == 'lively' else to_engine(job, p.program, saved, wall)
        except OSError as e:
            raise Trouble(tr('не могу записать обои в папку {}: {}', p.name, e.strerror or e)) from e
    if not on:
        return False
    job.step('turn')
    turn = turn_on_lively if on.id == 'lively' else turn_on_engine
    return turn(job, on.program, folders[on.id], wall, on.id in old)


def to_engine(job, engine, saved, wall):
    cover = workshop.cover(saved)
    try:
        return wengine.make_folder(engine, saved.id, wall, cover)
    except wengine.Broken as e:
        job.ask(tr('Запись об этих обоях в Wallpaper Engine испорчена. Если они уже в Мастерской, новая публикация создаст там второй предмет. Сделать запись заново?'))
        shutil.copyfile(e.args[0], saved.folder / 'project.broken.json')               # не рядом: ту папку Wallpaper Engine публикует целиком
        return wengine.make_folder(engine, saved.id, wall, cover, anew=True)


def turn_on_lively(job, app, folder, wall, again):
    """again: эти обои здесь уже были. Тогда Lively помнит прежние значения настроек, и их надо сбросить."""
    before = set(lively.player_windows())
    if not lively.turn_on(app, folder, job.sleep):
        return False
    shown = wait(job, lambda: folder.name in lively.current(app) and set(lively.player_windows()) - before)
    if shown and again:
        job.sleep(1)
        lively.reset(app)
    return shown


def turn_on_engine(job, engine, folder, wall, again):
    """again: значения, которые человек менял в самой Wallpaper Engine, она помнит. Отправляем ей нынешние."""
    wengine.turn_on(engine, folder)
    shown = wait(job, lambda: wengine.running() and folder.name in wengine.current(engine))
    if shown and again:
        job.sleep(2)
        wengine.apply(engine, wall)
    return shown


def wait(job, ready):
    for _ in range(WAIT * 4):
        if ready():
            return True
        job.sleep(0.25)
    return False
