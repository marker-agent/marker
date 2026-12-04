"""테스트용 가짜 봇 서버. 진짜 봇 · LLM 없이 어댑터를 검사한다."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class FakeBot:
    """POST가 올 때마다 replies에서 하나씩 꺼내 답한다. 마지막 하나는 계속 반복한다.

    replies: [(상태코드, 본문), ...]  본문이 dict면 JSON으로, str이면 그대로 보낸다.
    """

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []  # 봇이 받은 요청 본문 (테스트에서 확인용)
        bot = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                bot.requests.append(json.loads(self.rfile.read(length) or b"{}"))
                status, body = bot.replies.pop(0) if len(bot.replies) > 1 else bot.replies[0]
                data = body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(data.encode("utf-8"))

            def log_message(self, *args):  # 테스트 화면에 접속 기록을 찍지 않게
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)  # 0 = 빈 포트 아무거나
        self.url = f"http://127.0.0.1:{self.server.server_port}/chat"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake_bot():
    """테스트에서 fake_bot([(200, {...})])처럼 불러 가짜 봇을 띄운다. 테스트가 끝나면 자동으로 끈다."""
    started = []

    def start(replies):
        bot = FakeBot(replies)
        started.append(bot)
        return bot

    yield start
    for bot in started:
        bot.stop()
