"""Собрать обложку и логотип для установщика Inno Setup:  python tools/installer_art.py"""
import base64
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image                                                                  # noqa: E402

from animated_wall import browser, cdp                                                 # noqa: E402
from animated_wall.pages import FOLDER                                                 # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'tools' / 'installer'
# Пропорция окна Inno Setup 6.7 (497:360) при масштабах 100%, 150% и 200%
BACK_SIZES = (('back-100.png', 596, 432), ('back-150.png', 895, 648), ('back-200.png', 1193, 864))
LOGO_SIZES = (('logo-100.png', 48), ('logo-150.png', 72), ('logo-200.png', 96))

BACK_HTML = '''<!doctype html>
<meta charset="utf-8">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  html, body { width: 100vw; height: 100vh; overflow: hidden; background: #0f0d0b; }
  .scene { position: relative; width: 100%; height: 100%; background: #0f0d0b; overflow: hidden; }
  .art {
    position: absolute; top: 0; right: 0; width: 69%; height: 100%;
    background: url("landscape.png") right center / cover no-repeat;
    filter: saturate(1.04) contrast(1.03) brightness(0.92);
  }
  /* Плавный переход в тёплый тёмный фон слева, чтобы текст на всех страницах читался идеально */
  .scrim-left {
    position: absolute; inset: 0;
    background: linear-gradient(96deg,
      #0f0d0b 0%,
      #0f0d0b 38%,
      rgba(15, 13, 11, 0.94) 47%,
      rgba(15, 13, 11, 0.72) 56%,
      rgba(15, 13, 11, 0.34) 68%,
      rgba(15, 13, 11, 0.14) 82%,
      rgba(15, 13, 11, 0.22) 100%);
  }
  /* Мягкое затемнение нижнего левого угла и полосы кнопок внизу */
  .scrim-corner {
    position: absolute; inset: 0;
    background:
      radial-gradient(ellipse 42% 38% at 34% 92%, #0f0d0b 0%, rgba(15, 13, 11, 0.96) 52%, transparent 100%),
      linear-gradient(180deg, rgba(11, 9, 8, 0.24) 0%, transparent 14%, transparent 78%, rgba(11, 9, 8, 0.78) 91%, #0b0908 100%);
  }
  /* Едва заметное тёплое свечение в духе Animated Wall */
  .warmth {
    position: absolute; inset: 0;
    background:
      radial-gradient(circle at 18% 22%, rgba(227, 200, 156, 0.085) 0%, rgba(232, 151, 74, 0.03) 34%, transparent 62%),
      radial-gradient(circle at 86% 24%, rgba(227, 200, 156, 0.06) 0%, transparent 45%);
  }
</style>
<div class="scene">
  <div class="art"></div>
  <div class="scrim-left"></div>
  <div class="scrim-corner"></div>
  <div class="warmth"></div>
</div>
'''

LOGO_HTML = '''<!doctype html>
<body style="margin:0;background:transparent">
<img src="icon.svg" style="display:block;width:100vw;height:100vh">
'''


def landscape_bytes():
    """Правая часть обложки docs/social-preview.png без рамки и текста."""
    im = Image.open(ROOT / 'docs' / 'social-preview.png').convert('RGB')
    # Внутри скруглённой рамки (34..606 по высоте, до 1242 справа) и правее заголовка (642..)
    crop = im.crop((642, 34, 1242, 606))
    buf = io.BytesIO()
    crop.save(buf, format='PNG')
    return buf.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    art = landscape_bytes()
    svg = (FOLDER / 'icon.svg').read_bytes()
    with cdp.Browser(browser.find(browser.choose())) as b:
        def draw(files, w, h, transparent=False):
            p = cdp.Page(b, files, w, h)
            if transparent:
                p.call('Emulation.setDefaultBackgroundColorOverride', color={'r': 0, 'g': 0, 'b': 0, 'a': 0})
            p.open()
            data = base64.b64decode(p.call('Page.captureScreenshot', format='png')['data'])
            p.close()
            return Image.open(io.BytesIO(data))

        back_files = {'/index.html': ('text/html', BACK_HTML.encode()), '/landscape.png': ('image/png', art)}
        for name, w, h in BACK_SIZES:
            img = draw(back_files, w, h).convert('RGB')
            img.save(OUT / name, optimize=True)

        logo_files = {'/index.html': ('text/html', LOGO_HTML.encode()), '/icon.svg': ('image/svg+xml', svg)}
        for name, size in LOGO_SIZES:
            img = draw(logo_files, size, size, transparent=True).convert('RGBA')
            img.save(OUT / name, optimize=True)

    total = sum(p.stat().st_size for p in OUT.glob('*.png'))
    print(f'готово: {OUT.relative_to(ROOT)}, {total // 1024} КБ')


if __name__ == '__main__':
    main()
