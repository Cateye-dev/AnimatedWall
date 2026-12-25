"""Проверка запрета на сеть внутри Lively и Wallpaper Engine.

    python tools/leak.py lively            обои с нашим запретом: сервер не должен увидеть ничего
    python tools/leak.py we
    python tools/leak.py lively --bare     те же обои без запрета, для сравнения

Проверочные обои tests/samples/leak.html всеми способами стучатся на сервер, который эта же программа поднимает на
компьютере. Наружу ничего не уходит. В конце папка с проверочными обоями удаляется.
"""
import argparse
import shutil
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image                                                                  # noqa: E402

from animated_wall import desktop, files, lively, wall, wengine                        # noqa: E402
from animated_wall.walls import Wall                                                   # noqa: E402

FOLDER = 'animated-wall-leak-test'


class Server:
    """Принимает любые подключения на одном порту и запоминает, кто стучался."""

    def __init__(self):
        self.seen = []
        self.tcp = socket.create_server(('127.0.0.1', 0))
        self.port = self.tcp.getsockname()[1]
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind(('127.0.0.1', self.port))
        threading.Thread(target=self.listen, daemon=True).start()
        threading.Thread(target=self.listen_udp, daemon=True).start()

    def listen(self):
        while True:
            conn, _ = self.tcp.accept()
            threading.Thread(target=self.answer, args=(conn,), daemon=True).start()

    def answer(self, conn):
        conn.settimeout(3)
        try:
            line = conn.recv(2000).split(b'\r\n')[0].decode('latin-1')
            self.seen.append(line.split(' ')[1].strip('/') if ' ' in line else 'подключение без запроса')
            conn.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')
        except OSError:
            self.seen.append('подключение без запроса')
        finally:
            conn.close()

    def listen_udp(self):
        while True:
            self.udp.recvfrom(2000)
            self.seen.append('webrtc')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('program', choices=('lively', 'we'))
    p.add_argument('--bare', action='store_true')
    args = p.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    desktop.make_dpi_aware()
    server = Server()
    html = (ROOT / 'tests' / 'samples' / 'leak.html').read_text(encoding='utf-8').replace('PORT', str(server.port))
    s = wall.read_settings(html)
    w = Wall('LEAK', s.title, html, s.items)
    if args.program == 'lively':
        app = lively.find()
        before = lively.current(app)
        folder = lively.make_folder(app, FOLDER, w, Image.new('RGB', (1920, 1080)))
        if args.bare:
            files.write_text(folder / 'index.html', html)
        lively.turn_on(app, folder)
    else:
        engine = wengine.find()
        folder = wengine.make_folder(engine, FOLDER, w)
        if args.bare:
            page = (folder / 'index.html').read_text(encoding='utf-8')
            files.write_text(folder / 'index.html', page.replace(wall.CSP, "default-src * 'unsafe-inline' 'unsafe-eval' data: blob:"))
        wengine.in_window(engine, folder, 'aw-leak')
    time.sleep(10)
    seen = sorted(set(server.seen))
    print(f"{args.program}, {'без запрета' if args.bare else 'с запретом'}: дошло {len(seen)}: {', '.join(seen) or 'ничего'}")
    if args.program == 'lively':
        if before and before[0] != FOLDER:
            lively.turn_on(app, app.library / 'wallpapers' / before[0])
            time.sleep(4)
    else:
        wengine.close_window(engine, 'aw-leak')
        time.sleep(2)
    shutil.rmtree(folder, ignore_errors=True)
    if args.program == 'lively':
        shutil.rmtree(app.library / 'SaveData' / 'wpdata' / FOLDER, ignore_errors=True)
    print('папка проверочных обоев удалена:', not folder.exists())


if __name__ == '__main__':
    main()
