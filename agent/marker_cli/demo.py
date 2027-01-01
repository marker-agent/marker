"""`marker demo`: 처음 깐 사람이 따라 해 볼 연습봇과 질문 파일. LLM도 키도 쓰지 않는다.

지금 폴더에 bots/practice-v1.json · practice-v2.json과 data/practice.jsonl · data/연습 안내문.pdf를 만들고 (이미 있으면 그대로 둠),
연습봇을 이 PC 안(127.0.0.1)에서만 띄운다. 내용은 모두 지어낸 것이다.
v1은 일부러 틀리고 v2는 더 맞혀서, 두 번 검사하면 비교 화면까지 볼 수 있다.
"""

from __future__ import annotations

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 18880
PDF = Path(__file__).with_name("practice.pdf")
NO_IDEA = "자료에서 찾을 수 없습니다."
# (id, 종류, 질문, 정답, v1 답, v2 답)
QA = [
    (
        "P-01",
        "short",
        "행사 신고는 며칠 전까지 해야 하나요?",
        "행사 14일 전까지 신고한다.",
        "행사 7일 전까지 신고하면 됩니다.",
        "행사 14일 전까지 신고해야 합니다.",
    ),
    (
        "P-02",
        "short",
        "주차장 이용 요금은 하루 얼마인가요?",
        "하루 10,000원",
        "하루 10,000원입니다.",
        "하루 10,000원입니다.",
    ),
    (
        "P-03",
        "short",
        "환불은 며칠 안에 되나요?",
        "신청 후 3일 안에 환불",
        "신청 후 3일 안에 환불됩니다.",
        "신청 후 3일 안에 환불됩니다.",
    ),
    (
        "P-04",
        "short",
        "회원증 재발급 수수료는 얼마인가요?",
        "재발급 수수료 2,000원",
        "재발급 수수료는 5,000원입니다.",
        "재발급 수수료는 2,000원입니다.",
    ),
    (
        "P-05",
        "short",
        "동아리방은 몇 명까지 쓸 수 있나요?",
        "최대 12명",
        NO_IDEA,
        "최대 12명까지 쓸 수 있습니다.",
    ),
    (
        "P-06",
        "short",
        "도서는 최대 몇 권 빌릴 수 있나요?",
        "최대 3권",
        "최대 5권까지 빌릴 수 있습니다.",
        "최대 5권까지 빌릴 수 있습니다.",
    ),
]


def answer(path: str, question: str) -> str:
    for _, _, q, _, v1, v2 in QA:
        if q == question.strip():
            return v2 if path.rstrip("/") == "/v2" else v1
    return NO_IDEA


def make_files(base: Path) -> list[tuple[Path, bool]]:
    """연습 파일을 만든다. (경로, 새로 만들었나) 목록. 이미 있는 파일은 건드리지 않는다."""
    files = {
        base / "bots" / f"practice-{v}.json": json.dumps(
            {
                "name": "연습봇",
                "version": v,
                "url": f"http://127.0.0.1:{PORT}/{v}",
                "request": {"question_field": "message"},
                "timeout_sec": 10,
                "profile": {"topic": "시설 이용 안내 (지어낸 내용)"},
            },
            ensure_ascii=False,
            indent=2,
        )
        for v in ("v1", "v2")
    }
    files[base / "data" / "practice.jsonl"] = "\n".join(
        json.dumps(
            {
                "id": i,
                "type": t,
                "text": q,
                "gold_answer": gold,
                "gold_source": "연습 안내문",
                "gold_pages": [1],
            },
            ensure_ascii=False,
        )
        for i, t, q, gold, _, _ in QA
    )
    out = []
    for f, text in files.items():
        new = not f.exists()
        if new:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text + "\n", encoding="utf-8")
        out.append((f, new))
    pdf = (
        base / "data" / "연습 안내문.pdf"
    )  # gold_source와 같은 이름이라 원문 칸에 뜬다
    new = not pdf.exists()
    if new:
        pdf.write_bytes(PDF.read_bytes())
    return [*out, (pdf, new)]


class _Bot(BaseHTTPRequestHandler):
    delay = 0.7  # 실시간 화면이 움직이는 게 보이게

    def do_POST(self):  # noqa: N802 (http.server 이름 규칙)
        try:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            question = str(json.loads(body)["message"])
        except (ValueError, KeyError, TypeError):
            self.send_error(400)
            return
        time.sleep(self.delay)
        out = {"answer": answer(self.path, question), "llm": "practice"}
        data = json.dumps(out, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):  # 터미널을 조용하게
        pass


class _Server(ThreadingHTTPServer):
    allow_reuse_address = False  # 윈도에서는 켜져 있으면 같은 포트를 두 번 열 수 있다


def make_server(port: int = PORT) -> ThreadingHTTPServer:
    return _Server(("127.0.0.1", port), _Bot)


def main(base: Path, command: str = "marker") -> int:
    for f, new in make_files(base):
        mark = "만듦" if new else "이미 있음"
        print(f"{mark}: {f.relative_to(base).as_posix()}")
    try:
        server = make_server()
    except OSError:
        print(
            f"연습봇을 못 켰어요: {PORT} 포트를 이미 쓰고 있어요. 다른 터미널에 연습봇이 켜져 있으면 그대로 쓰면 돼요",
            file=sys.stderr,
        )
        return 1
    print(
        f"연습봇이 켜졌어요 (끄려면 Ctrl+C). 새 터미널을 같은 폴더에서 열고: {command} ui",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
