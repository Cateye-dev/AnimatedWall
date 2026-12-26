"""Собрать из рисунка icon.svg значок программы icon.ico и логотип docs/logo:  python tools/icon.py"""
import base64
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image                                                                  # noqa: E402

from animated_wall import browser, cdp                                                 # noqa: E402
from animated_wall.pages import FOLDER                                                 # noqa: E402

SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
LOGO = Path(__file__).resolve().parent.parent / 'docs' / 'logo'


def main():
    svg = (FOLDER / 'icon.svg').read_bytes()
    page = '<!doctype html><body style="margin:0"><img src="icon.svg" style="display:block;width:100vw;height:100vh">'
    with cdp.Browser(browser.find(browser.choose())) as b:
        def draw(size):                                # каждый размер рисуем заново: уменьшенный из большого был бы мутным
            p = cdp.Page(b, {'/index.html': ('text/html', page.encode()), '/icon.svg': ('image/svg+xml', svg)}, size, size)
            p.call('Emulation.setDefaultBackgroundColorOverride', color={'r': 0, 'g': 0, 'b': 0, 'a': 0})
            p.open()
            image = Image.open(io.BytesIO(base64.b64decode(p.call('Page.captureScreenshot', format='png')['data'])))
            p.close()
            return image.convert('RGBA')
        images, big = [draw(size) for size in SIZES], draw(1024)
    images[-1].save(FOLDER / 'icon.ico', sizes=[(s, s) for s in SIZES], append_images=images[:-1])
    LOGO.mkdir(exist_ok=True)
    big.save(LOGO / 'logo.png', optimize=True)
    (LOGO / 'logo.svg').write_bytes(svg)
    print('готово:', (FOLDER / 'icon.ico').stat().st_size // 1024, 'КБ')


if __name__ == '__main__':
    main()
