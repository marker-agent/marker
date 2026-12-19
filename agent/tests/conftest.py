"""테스트용 가짜 봇 서버. 진짜 봇 · LLM 없이 어댑터를 검사한다."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


class _QuietServer(ThreadingHTTPServer):
    """시간 초과 테스트에서 어댑터가 먼저 끊고 나가도, 서버 쪽 에러를 화면에 찍지 않는다."""

    daemon_threads = True
    block_on_close = False

    def handle_error(self, request, client_address):
        pass


class FakeBot:
    """POST가 올 때마다 replies에서 하나씩 꺼내 답한다. 마지막 하나는 계속 반복한다.

    replies: [(상태코드, 본문), ...] 또는 [(상태코드, 본문, 옵션), ...]
      - 본문이 dict면 JSON으로, str이면 그대로 보낸다.
      - 옵션: {"delay": 초} 그만큼 늦게 답한다 (시간 초과 시험) · {"headers": {...}} 응답 헤더를 더한다
    """

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []  # 봇이 받은 요청 본문 (테스트에서 확인용)
        self.headers = []  # 봇이 받은 요청 헤더 (키 · 인증 확인용)
        bot = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                bot.headers.append(dict(self.headers))
                bot.requests.append(json.loads(self.rfile.read(length) or b"{}"))
                reply = bot.replies.pop(0) if len(bot.replies) > 1 else bot.replies[0]
                status, body, opts = (*reply, {}) if len(reply) == 2 else reply
                time.sleep(opts.get("delay", 0))
                data = (
                    body
                    if isinstance(body, str)
                    else json.dumps(body, ensure_ascii=False)
                )
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                for name, value in opts.get("headers", {}).items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(data.encode("utf-8"))

            def log_message(self, *args):  # 테스트 화면에 접속 기록을 찍지 않게
                pass

        self.server = _QuietServer(("127.0.0.1", 0), Handler)  # 0 = 빈 포트 아무거나
        self.url = f"http://127.0.0.1:{self.server.server_port}/chat"
        # poll_interval: 끌 때 이만큼마다 확인한다. 기본 0.5초면 테스트마다 끄는 데 0.5초씩 걸려서 줄임
        threading.Thread(
            target=self.server.serve_forever,
            kwargs={"poll_interval": 0.02},
            daemon=True,
        ).start()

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


@pytest.fixture(autouse=True)
def _ocr_off_by_default(monkeypatch):
    """OCR(선택 설치)이 깔린 PC와 CI에서 문서 읽기 결과가 같게, 테스트에서는 기본으로 끈다 (#221).
    OCR 테스트는 read_pdf(ocr=...)나 add_page_text로 직접 켠다."""
    monkeypatch.setenv("MARKER_OCR", "off")
