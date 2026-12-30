"""Собрать программу:  python tools/build.py [--check] [--install]

Получится папка dist/Animated Wall: её можно запускать и без установки. Если на компьютере есть Inno Setup, рядом появится
установщик. --check: ещё и проверить собранное на невидимом рабочем столе, на экране ничего не появится. --install: поставить программу
установщиком, проверить и удалить. Это для пустой Windows на GitHub.

Нужны библиотеки из requirements.txt и PyInstaller. Для раздачи программу собирает GitHub (.github/workflows/build.yml).
"""
import argparse
import ast
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from animated_wall import __version__, single                                                  # noqa: E402
from animated_wall.library import PORTABLE_DATA, PORTABLE_MARKER                               # noqa: E402

NAME = 'Animated Wall'
PORTABLE_NOTE = (
    'Animated Wall portable mode marker.\n'
    'While this file is next to "Animated Wall.exe", wallpapers, settings, and logs stay in the local "data" folder.\n'
    'Delete this file to use %LocalAppData%\\Animated Wall instead.\n'
)
# При распаковке скачанного ZIP встроенным Проводником Windows ставит Zone.Identifier на все файлы.
# Без этой настройки .NET Framework (pythonnet / WebView2) отказывается загружать Python.Runtime.dll.
DOTNET_CONFIG = (
    '<?xml version="1.0" encoding="utf-8"?>\n'
    '<configuration>\n'
    '  <runtime>\n'
    '    <loadFromRemoteSources enabled="true"/>\n'
    '  </runtime>\n'
    '</configuration>\n'
)
BUILD, DIST = ROOT / 'build', ROOT / 'dist'
SKIP = ['numpy', 'tkinter', 'PIL.ImageTk', 'PIL.ImageQt', 'PIL._avif', 'PIL.AvifImagePlugin', 'lxml', 'webview.platforms.android', 'webview.platforms.cocoa',
        'webview.platforms.gtk', 'webview.platforms.qt', 'webview.platforms.cef', 'webview.platforms.mshtml', 'unittest', 'pydoc', 'sqlite3', 'curses',
        'setuptools', '_distutils_hack', 'pkg_resources', 'packaging']                # их тянет cffi, но только чтобы собирать программы на C
EXTRA = ['webview/lib/pywebview-android.jar', 'webview/lib/WebBrowserInterop.x64.dll', 'webview/lib/WebBrowserInterop.x86.dll']      # для Android и старого движка
LIBRARIES = ('pywebview', 'pythonnet', 'clr_loader', 'cffi', 'pycparser', 'pillow', 'bottle', 'proxy_tools', 'typing_extensions', 'truststore', 'pyinstaller')
ISCC = [Path(os.environ[v]) / inside / name / 'ISCC.exe' for v, inside in (('ProgramFiles(x86)', ''), ('ProgramFiles', ''), ('LOCALAPPDATA', 'Programs')) if v in os.environ
        for name in ('Inno Setup 6', 'Inno Setup 7')]

ABOUT = '''VSVersionInfo(
  ffi=FixedFileInfo(filevers=({numbers}, 0), prodvers=({numbers}, 0), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0),
  kids=[StringFileInfo([StringTable('040904B0', [StringStruct('CompanyName', 'Cateye-dev'), StringStruct('FileDescription', 'Animated Wall'),
      StringStruct('FileVersion', '{version}'), StringStruct('InternalName', 'AnimatedWall'), StringStruct('LegalCopyright', 'Cateye-dev, open source'),
      StringStruct('OriginalFilename', 'Animated Wall.exe'), StringStruct('ProductName', 'Animated Wall'), StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
'''


def program():
    """Папка с программой."""
    import PyInstaller.__main__
    BUILD.mkdir(exist_ok=True)
    (BUILD / 'about.txt').write_text(ABOUT.format(numbers=__version__.replace('.', ', '), version=__version__), encoding='utf-8')
    (BUILD / 'start.py').write_text('from animated_wall.app import start\n\nstart()\n', encoding='utf-8')
    package = ROOT / 'animated_wall'
    PyInstaller.__main__.run([
        str(BUILD / 'start.py'), '--name', NAME, '--noconfirm', '--clean', '--windowed', '--noupx', '--log-level', 'WARN',
        '--paths', str(ROOT), '--icon', str(package / 'window' / 'icon.ico'), '--version-file', str(BUILD / 'about.txt'),
        '--add-data', f'{package / "*.js"}{os.pathsep}animated_wall',
        *(x for name in ('window', 'model', 'translations') for x in ('--add-data', f'{package / name}{os.pathsep}animated_wall/{name}')),
        '--distpath', str(DIST), '--workpath', str(BUILD), '--specpath', str(BUILD), *(x for name in SKIP for x in ('--exclude-module', name))])
    folder = DIST / NAME
    for name in EXTRA:
        path = folder / '_internal' / name
        shutil.rmtree(path) if path.is_dir() else path.unlink(missing_ok=True)
    (folder / f'{NAME}.exe.config').write_text(DOTNET_CONFIG, encoding='utf-8')
    known()
    licenses(folder / 'licenses')
    return folder


def known():
    """Внутри лежат только те библиотеки, которые названы в LIBRARIES. Другая могла прийти следом за ними."""
    owners, inside = importlib.metadata.packages_distributions(), set()
    for name, path, _ in ast.literal_eval((BUILD / NAME / 'PYZ-00.toc').read_text(encoding='utf-8'))[1]:
        if 'site-packages' in path:
            inside.update(x.lower().replace('-', '_') for x in owners.get(name.split('.')[0], [name]))
    if extra := inside - set(LIBRARIES):
        raise SystemExit('В программу попало лишнее, и лицензии для него нет: ' + ', '.join(sorted(extra)))


def licenses(folder):
    """Тексты лицензий всего чужого, что лежит в папке программы: этого они и требуют. Какой текст к чему, сказано в THIRD-PARTY.md."""
    folder.mkdir()
    for name in ('LICENSE', 'THIRD-PARTY.md'):
        shutil.copy(ROOT / name, folder / f'{Path(name).stem}.txt')
    shutil.copy(Path(sys.base_prefix) / 'LICENSE.txt', folder / 'Python.txt')
    for path in (ROOT / 'animated_wall' / 'model').glob('LICENSE-*.txt'):
        shutil.copy(path, folder / path.name.removeprefix('LICENSE-'))
    for path in (ROOT / 'tools' / 'licenses').glob('*.txt'):                           # своего текста с собой не приносят
        shutil.copy(path, folder)
    for name in LIBRARIES:
        library = importlib.metadata.distribution(name)
        texts = [f for f in library.files or [] if 'licen' in str(f).lower() and Path(f).name.upper().startswith(('LICENSE', 'COPYING'))]
        if texts:
            (folder / f'{name}.txt').write_text('\n\n'.join(library.locate_file(f).read_text(encoding='utf-8', errors='replace') for f in texts), encoding='utf-8')
    promised = set(re.findall(r'`([\w-]+\.txt)`', (ROOT / 'THIRD-PARTY.md').read_text(encoding='utf-8')))
    if wrong := promised ^ {p.name for p in folder.iterdir()} - {'LICENSE.txt', 'THIRD-PARTY.txt'}:
        raise SystemExit('Тексты лицензий не сходятся с THIRD-PARTY.md: ' + ', '.join(sorted(wrong)))


def portable(folder):
    """Портативный архив ZIP: та же папка программы с файлом-маркером portable, чтобы данные лежали рядом в data/."""
    archive = DIST / f'AnimatedWall-{__version__}-portable.zip'
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for path in sorted(folder.rglob('*')):
            if path.is_file():
                out.write(path, (Path(NAME) / path.relative_to(folder)).as_posix())
        out.writestr(f'{NAME}/{PORTABLE_MARKER}', PORTABLE_NOTE)
    return archive


def installer():
    """Установщик. None: Inno Setup на этом компьютере нет."""
    iscc = next((p for p in ISCC if p.exists()), None) or shutil.which('iscc')
    if not iscc:
        return None
    subprocess.run([str(iscc), '/Qp', f'/DVersion={__version__}', str(ROOT / 'tools' / 'installer.iss')], check=True)
    return DIST / f'AnimatedWall-{__version__}-setup.exe'


def check(exe):
    """Собранная программа открывает окно, принимает готовые обои и картинки, находит на них море и персонажа, слышит просьбу и кладёт
    обои в свою папку. Открываем её с той же пометкой, какую Windows ставит при самом первом запуске: app.py, unmark()."""
    from tests import hidden
    os.environ['__COMPAT_LAYER'] = 'DetectorsAppHealth'
    for sample, alive in (('dots.html', ''), ('lake/background.jpg', 'water'), ('girl/background.jpg', 'blink')):
        home = Path(tempfile.mkdtemp(prefix='aw-build-'))
        try:
            code, _ = hidden.run([str(exe), '--home', str(home), '--smoke', str(ROOT / 'tests' / 'samples' / sample)], 150, home)
            walls, log = list((home / 'walls').glob('*/wall.json')), home / 'log.txt'
            found = not alive or any(f'"type": "{alive}"' in page.read_text(encoding='utf-8') for page in (home / 'walls').rglob('*.html'))
            if code or not walls or not found or log.exists():
                raise SystemExit(f'Собранная программа не работает: {sample}, код {code}, обоев {len(walls)}, движение нашлось: {found}\n' + (log.read_text(encoding='utf-8') if log.exists() else ''))
        finally:
            shutil.rmtree(home, ignore_errors=True)


def check_portable(archive):
    """Портативный ZIP распаковывается (в том числе с меткой скачивания Windows Zone.Identifier) и без --home сам
    складывает обои в соседнюю папку data/."""
    from tests import hidden
    os.environ['__COMPAT_LAYER'] = 'DetectorsAppHealth'
    box = Path(tempfile.mkdtemp(prefix='aw-portable-'))
    try:
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(box)
        app_folder = box / NAME
        for path in app_folder.rglob('*'):
            if path.is_file() and path.suffix.lower() in ('.exe', '.dll', '.pyd', '.config'):
                try:
                    Path(str(path) + ':Zone.Identifier').write_text('[ZoneTransfer]\r\nZoneId=3\r\n', encoding='ascii')
                except OSError:
                    pass
        exe, home = app_folder / f'{NAME}.exe', app_folder / PORTABLE_DATA
        code, _ = hidden.run([str(exe), '--smoke', str(ROOT / 'tests' / 'samples' / 'dots.html')], 150, app_folder)
        walls, log = list((home / 'walls').glob('*/wall.json')), home / 'log.txt'
        if code or not walls or log.exists():
            raise SystemExit(f'Портативная сборка не работает: код {code}, обоев {len(walls)}\n' + (log.read_text(encoding='utf-8') if log.exists() else ''))
    finally:
        shutil.rmtree(box, ignore_errors=True)


def installed(setup):
    """Установщик ставит программу, она работает, а после удаления не остаётся ни папки, ни ярлыка."""
    app = Path(os.environ['LOCALAPPDATA']) / 'Programs' / NAME
    left = [app, Path(os.environ['APPDATA']) / 'Microsoft/Windows/Start Menu/Programs' / f'{NAME}.lnk']
    if any(p.exists() for p in left):
        raise SystemExit('Animated Wall здесь уже стоит: чужую установку не трогаю, установщик не проверен')
    quiet = ['/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART']
    subprocess.run([str(setup), *quiet], check=True, timeout=300)
    if not all(p.exists() for p in left):
        raise SystemExit('После установки нет папки или ярлыка в меню «Пуск»')
    check(app / f'{NAME}.exe')
    held = single.kernel32.CreateMutexW(None, False, single.OPEN)                      # как будто программа ещё открыта: удалять рано
    if not subprocess.run([str(app / 'unins000.exe'), *quiet], timeout=300).returncode or not (app / f'{NAME}.exe').exists():
        raise SystemExit('Программа открыта, а удаление этого не заметило')
    single.kernel32.CloseHandle(held)
    subprocess.run([str(app / 'unins000.exe'), *quiet], check=True, timeout=300)
    end = time.monotonic() + 60                        # файлы стирает его копия, она заканчивает позже него самого
    while any(p.exists() for p in left) and time.monotonic() < end:
        time.sleep(1)
    if any(p.exists() for p in left):
        raise SystemExit('После удаления осталось: ' + ', '.join(str(f) for p in left if p.exists() for f in [p, *p.rglob('*')][:20]))


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--check', action='store_true', help='проверить собранное')
    p.add_argument('--install', action='store_true', help='поставить программу, проверить и удалить: только на пустой Windows')
    a = p.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    folder = program()
    size = sum(f.stat().st_size for f in folder.rglob('*') if f.is_file())
    print(f'программа: {folder.relative_to(ROOT)}, {size / 1e6:.0f} МБ')
    if a.check:
        check(folder / f'{NAME}.exe')
        print('проверено: окно открылось, готовые обои приняты, картинка ожила, персонаж моргает, просьбу слышно')
    archive = portable(folder)
    print(f'портативная: {archive.relative_to(ROOT)}, {archive.stat().st_size / 1e6:.0f} МБ')
    if a.check:
        check_portable(archive)
        print('проверено: портативный архив сам хранит данные рядом в data/')
    setup = installer()
    print(f'установщик: {setup.relative_to(ROOT)}, {setup.stat().st_size / 1e6:.0f} МБ' if setup else 'установщик не собран: нет Inno Setup')
    if a.install and setup:
        installed(setup)
        print('проверено: установщик поставил программу, она работает, после удаления ничего не осталось')


if __name__ == '__main__':
    main()
