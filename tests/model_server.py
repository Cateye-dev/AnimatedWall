"""Учебная модель: отвечает по словам, как LM Studio, Ollama и llama.cpp. Настоящая весит гигабайты, и на чужом компьютере
для проверок её нет."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Model:
    """brain(просьба) возвращает куски ответа или (код ошибки, что сказать)."""

    def __init__(self, brain, names=('nomic-embed-text', 'tiny-llama', 'qwen3-vl:8b'), port=0):
        self.brain, self.names, self.asked, self.cut = brain, names, [], 0
        model = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *_):
                pass

            def give(self, body, code=200):
                body = json.dumps(body, ensure_ascii=False).encode()
                self.send_response(code)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == '/v1/models':
                    self.give({'object': 'list', 'data': [{'id': name, 'object': 'model'} for name in model.names]})
                else:
                    self.give({'error': 'not found'}, 404)

            def do_POST(self):
                asked = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                model.asked.append(asked)
                time.sleep(0.4)                        # настоящая думает дольше, а проверка должна успеть увидеть, что работа идёт
                answer = model.brain(asked)
                if isinstance(answer, tuple):
                    self.give({'error': {'message': answer[1], 'code': answer[0]}}, answer[0])
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Transfer-Encoding', 'chunked')
                self.end_headers()
                try:
                    self.piece({'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': None}}]})
                    for text in answer:
                        self.piece({'choices': [{'index': 0, 'delta': {'content': text}, 'finish_reason': None}]})
                    self.piece({'choices': [], 'usage': {'total_tokens': 5}})
                    self.wfile.write(b'e\r\ndata: [DONE]\n\n\r\n0\r\n\r\n')
                except OSError:                        # программа не дослушала: человек нажал «Остановить»
                    model.cut += 1

            def piece(self, body):
                line = b'data: ' + json.dumps(body, ensure_ascii=False).encode() + b'\n\n'
                self.wfile.write(b'%x\r\n%s\r\n' % (len(line), line))
                self.wfile.flush()

        self.http = ThreadingHTTPServer(('127.0.0.1', port), Handler)
        self.port = self.http.server_address[1]
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()
