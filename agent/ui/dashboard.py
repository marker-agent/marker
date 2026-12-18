"""개발자 화면: 채점 결과 파일을 읽어 채점기 숫자를 보여 준다 (#213, docs/judging.md "③ 개발자 화면").

서버 · DB 없이 돈다. MARKER가 낸 파일만 읽는다.
- 판정 파일 (`run_m1` 결과 jsonl, docs/data-format.md 판정 모양). 여러 개 주면 첫 파일이 지금 실행, 나머지는 "Runs" 표에
- 답 파일 (`--answers`, 질문 · 봇 답 · 정답 · 봇이 본 조각)
- 사람 라벨 CSV (`--labels`, 선택). 있을 때만 혼동행렬 · 재현율 · 정밀도 카드가 나온다

지키는 것
- 키 값은 화면 데이터에 넣지 않는다. 키는 "있음 / 없음"만, 채점 설정은 정해 둔 칸(모델 · effort · 프롬프트 표시)만 옮긴다
- 부분은 재현율 · 정밀도에서 틀림 쪽 (judge.run_m0의 같은 표를 씀)
- 창은 127.0.0.1에서만 연다

    uv run --extra ui python -m ui.dashboard m2_run1.jsonl m2_run2.jsonl --answers answers_80.jsonl --labels labels_80.csv
    uv run python -m ui.dashboard m2_run1.jsonl --answers answers_80.jsonl --out dash.html   # 창 없이 파일만
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import threading
import webbrowser
from collections import Counter
from datetime import datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from judge.run_m0 import (
    VERDICT_TO_BINARY,
    answer_key,
    load_labels,
    pair_labels,
    recall_precision,
)

# 화면 틀: 디자인 시안(개발자 화면 ko.html, 12/17)을 실제 결과용으로 고친 것. 지금은 검사 목록 · 결과만 연결
TEMPLATE = Path(__file__).with_name("app.html")
PLACEHOLDER = "/*__MARKER_DATA__*/null"
# 화면에 옮기는 채점 설정 칸. base_url처럼 주소 · 키가 들어갈 수 있는 칸은 일부러 뺀다
SETUP_KEYS = ("model", "reasoning_effort", "temperature", "prompt", "grep")
KEY_ENV = ("OPENAI_API_KEY", "JEV_API_KEY")
FLOOR = {
    "recall": 0.95,
    "precision": 0.70,
}  # team-context.md "MARKER 채점기 지표" 바닥선


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as fp:
        return [json.loads(line) for line in fp if line.strip()]


def _parse(value, default):
    """답 파일에 문자열로 저장된 목록 칸(sources · gold_pages)을 되살린다."""
    if value is None or value == "":
        return default
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            try:
                return ast.literal_eval(value)
            except (ValueError, SyntaxError):
                return default
    return value


def _key(row: dict) -> tuple:
    return answer_key(row["questionId"], row.get("botName"), row["botVersion"])


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def item(v: dict, a: dict | None, human: str | None) -> dict:
    """판정 한 줄 + 답 한 줄 → 문항 목록 한 줄."""
    a = a or {}
    m = v.get("m1") or {}
    sources = [
        {
            "source": s.get("source"),
            "page": s.get("page"),
            "text": (s.get("text") or "")[:600],
        }
        for s in _parse(a.get("sources"), [])
        if isinstance(s, dict)
    ]
    verdict = v.get("verdict")
    return {
        "id": v["questionId"],
        "bot": v.get("botName") or v.get("botVersion"),
        "type": v.get("type") or a.get("type"),
        "question": a.get("question"),
        "answer": a.get("answer"),
        "gold": a.get("gold_answer"),
        "goldSource": a.get("gold_source"),
        "goldPages": _parse(a.get("gold_pages"), []),
        "sources": sources,
        "verdict": verdict,
        "binary": VERDICT_TO_BINARY.get(verdict),  # 부분 = 틀림
        "judge": v.get("judge"),
        "escalated": bool(v.get("escalated")),
        "reason": v.get("reason"),
        "missingPoints": v.get("missingPoints") or [],
        "flags": v.get("flags") or [],
        "flagNotes": (v.get("detail") or {}).get("flagNotes") or {},
        "refusal": bool((v.get("checks") or {}).get("refusal")),
        "seconds": m.get("seconds"),
        "costUsd": m.get("cost_usd"),
        "botLatencyMs": _num(a.get("latency_ms")),
        "human": human,
    }


def summarize(rows: list[dict]) -> dict:
    """답 하나당 채점 시간 · 비용 · LLM으로 넘긴 비율 · 판정 실패 수 (judging.md ③)."""
    n = len(rows)
    failed = [
        r
        for r in rows
        if r.get("verdict") is None or "judge_failed" in (r.get("flags") or [])
    ]
    llm = [r for r in rows if r.get("judge") == "llm"]
    m = [r.get("m1") or {} for r in rows]
    secs = [x["seconds"] for x in m if x.get("seconds") is not None]
    costs = [x["cost_usd"] for x in m if x.get("cost_usd") is not None]
    verdicts = Counter(r.get("verdict") for r in rows)
    return {
        "n": n,
        "verdicts": {str(k): c for k, c in verdicts.items()},
        "wrong": sum(verdicts[k] for k in ("contradiction", "hallucination", "missed")),
        "partial": verdicts["partial"],
        "correct": sum(verdicts[k] for k in ("grounded", "unknown_ok", "clarified")),
        "toLlm": len(llm),
        "toLlmRate": round(len(llm) / n, 3) if n else None,
        "judgeFailed": len(failed),
        "secondsPerAnswer": round(sum(secs) / len(secs), 2) if secs else None,
        "costTotalUsd": round(sum(costs), 6) if costs else None,
        "costPerAnswerUsd": round(sum(costs) / len(costs), 6) if costs else None,
        "costComplete": len(costs) == n,  # 비용을 모르는 줄이 있으면 False
        "cachedTries": sum(x.get("cached", 0) for x in m),
    }


def setup_of(rows: list[dict]) -> dict:
    """채점 설정에서 정해 둔 칸만. 실행 안에서 설정이 섞였으면 mixed=True."""
    seen = {
        json.dumps(
            {k: (r.get("m1") or {}).get("setup", {}).get(k) for k in SETUP_KEYS},
            sort_keys=True,
        )
        for r in rows
    }
    first = json.loads(sorted(seen)[0]) if seen else {}
    return {**first, "mixed": len(seen) > 1}


def label_card(rows: list[dict], labels: dict | None) -> dict | None:
    if not labels:
        return None
    paired = pair_labels(rows, labels)
    if not paired:
        return {"n": 0}
    out = recall_precision(paired)
    out["floor"] = FLOOR
    return out


def build_run(
    path: Path, answers: dict[tuple, dict], labels: dict | None, version: str
) -> dict:
    rows = read_jsonl(path)
    human = {}
    if labels:
        human = {_key(r): h for r, h in pair_labels(rows, labels)}
    return {
        "name": run_name(path),
        "file": path.name,
        "modified": datetime.fromtimestamp(path.stat().st_mtime).strftime(
            "%m/%d %H:%M"
        ),
        "markerVersion": version,
        "bots": sorted({str(r.get("botName") or r.get("botVersion")) for r in rows}),
        "setup": setup_of(rows),
        "summary": summarize(rows),
        "labels": label_card(rows, labels),
        "items": [item(r, answers.get(_key(r)), human.get(_key(r))) for r in rows],
    }


def in_run_folder(path: Path) -> bool:
    """한 줄 흐름(marker run)이 만든 결과 폴더의 판정 파일인가 (폴더/verdicts.jsonl)."""
    return path.name == "verdicts.jsonl"


def run_name(path: Path) -> str:
    """검사 목록에 보일 이름. 결과 폴더면 폴더 이름, 아니면 파일 이름."""
    return path.parent.name if in_run_folder(path) else path.stem


def guess_version(path: Path) -> str:
    """채점기 이름. 결과 폴더면 report.json의 markerVersion, 아니면 파일 이름 앞부분(m2_run1 → m2). 모르면 '?'"""
    report = path.with_name("report.json")
    if in_run_folder(path) and report.is_file():
        version = json.loads(report.read_text(encoding="utf-8")).get("markerVersion")
        if version:
            return version
    head = path.stem.split("_")[0]
    return head if head[:1] == "m" else "?"


AGENT_DIR = Path(__file__).resolve().parents[1]
BOTS_DIR = AGENT_DIR / "connect" / "bots"
JUDGE_LABELS = {
    "m0": "규칙만 (키 없이)",
    "m1": "LLM만",
    "m2": "LLM + 숫자 · 날짜 대조 경고",
}


def bot_options(bots_dir: Path = BOTS_DIR) -> list[dict]:
    """새 검사 화면의 봇 목록. 봇 설정 파일을 그대로 읽고(${이름}을 .env 값으로 바꾸지 않음),
    헤더는 이름만 옮긴다 (값에 키가 있을 수 있어서)."""
    bots = []
    for f in sorted(bots_dir.glob("*.json")):
        try:
            b = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        bots.append(
            {
                "file": f.name,
                "path": f.relative_to(AGENT_DIR.parent).as_posix()
                if f.is_relative_to(AGENT_DIR.parent)
                else str(f),
                "name": b.get("name", ""),
                "version": b.get("version", ""),
                "url": b.get("url", ""),
                "timeoutSec": b.get("timeout_sec"),
                "headers": sorted((b.get("headers") or {}).keys()),
            }
        )
    return bots


def setup_options(bots_dir: Path = BOTS_DIR) -> dict:
    """새 검사 화면(#235)에 넣는 값: 봇 목록 · 고를 수 있는 채점기 · 기본 모델 (marker run과 같은 값)."""
    from pipeline.run import (
        DEFAULT_EFFORT,
        DEFAULT_JUDGE,
        DEFAULT_MODEL,
        JUDGES,
        LLM_JUDGES,
    )

    return {
        "bots": bot_options(bots_dir),
        "judges": [{"name": n, "label": JUDGE_LABELS.get(n, n)} for n in JUDGES],
        "defaultJudge": DEFAULT_JUDGE,
        "llmJudges": sorted(LLM_JUDGES),
        "model": DEFAULT_MODEL,
        "effort": DEFAULT_EFFORT,
    }


def build(
    verdict_files: list[Path],
    answers_file: Path | list[Path] | None = None,
    labels_file: Path | None = None,
    env=None,
) -> dict:
    """answers_file은 여러 개여도 된다 (결과 폴더마다 하나, marker ui). (질문, 봇, 버전)으로 짝짓는다."""
    env = os.environ if env is None else env
    answer_files = answers_file if isinstance(answers_file, list) else [answers_file]
    answer_files = [f for f in answer_files if f]
    answers = {_key(a): a for f in answer_files for a in read_jsonl(f)}
    labels = load_labels(labels_file) if labels_file else None
    runs = [build_run(p, answers, labels, guess_version(p)) for p in verdict_files]
    return {
        "runs": runs,
        "answersFile": ", ".join(dict.fromkeys(f.name for f in answer_files)) or None,
        "labelsFile": labels_file.name if labels_file else None,
        "labelRows": len(labels) if labels else 0,
        "keys": {name: bool(env.get(name)) for name in KEY_ENV},  # 값은 넣지 않음
        "setup": setup_options(),
    }


def render(data: dict) -> str:
    html = TEMPLATE.read_text(encoding="utf-8")
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return html.replace(PLACEHOLDER, blob)


class WindowApi:
    """화면의 제목줄 버튼이 부르는 창 조작 (pywebview js_api). 밑줄로 시작하는 이름은 화면에 안 열림."""

    _window = None
    _maximized = False

    def minimize(self):
        self._window.minimize()

    def toggle_maximize(self):
        if self._maximized:
            self._window.restore()
        else:
            self._window.maximize()
        self._maximized = not self._maximized

    def close(self):
        self._window.destroy()

    def resize(self, width, height):
        self._window.resize(max(900, int(width)), max(600, int(height)))


def serve(html: str, *, window: bool = True, port: int = 0) -> None:
    """127.0.0.1에서만 연다. pywebview가 있으면 창으로, 없으면 브라우저로."""
    body = html.encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802 (http.server 이름 규칙)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):  # 터미널을 조용하게
            pass

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"marker ui: {url}")
    try:
        import webview  # 선택 설치: uv sync --extra ui
    except ImportError:
        webview = None
    if window and webview is not None:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        api = WindowApi()
        # 테두리 없는 창 + 화면 안의 제목줄 (윈도 기본 제목줄은 너무 얇아서, 12/17 조영동)
        api._window = webview.create_window(
            "MARKER ui",
            url,
            width=1320,
            height=900,
            min_size=(900, 600),
            frameless=True,
            easy_drag=False,
            background_color="#121312",
            js_api=api,
        )
        webview.start()
        server.shutdown()
        return
    if window:
        print("pywebview가 없어서 브라우저로 열어요 (창으로 보려면 uv sync --extra ui)")
        threading.Timer(0.3, partial(webbrowser.open, url)).start()
    print("끄려면 Ctrl+C")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="MARKER 개발자 화면 (결과 파일만 읽음)")
    p.add_argument(
        "verdicts", nargs="+", type=Path, help="판정 jsonl. 첫 파일이 지금 실행"
    )
    p.add_argument(
        "--answers",
        type=Path,
        nargs="+",
        help="답 jsonl (질문 · 봇 답 · 봇이 본 조각). 여러 개 가능",
    )
    p.add_argument("--labels", type=Path, help="사람 라벨 CSV (id, version, label)")
    p.add_argument("--out", type=Path, help="창을 열지 않고 HTML 파일로만 저장")
    p.add_argument(
        "--no-window", action="store_true", help="주소만 띄우고 창 · 브라우저는 안 엶"
    )
    p.add_argument("--port", type=int, default=0)
    a = p.parse_args(argv)
    from dotenv import load_dotenv

    load_dotenv(
        Path(__file__).resolve().parents[2] / ".env"
    )  # 키가 있는지만 보려고 (값은 화면에 안 넣음)
    html = render(build(a.verdicts, a.answers, a.labels))
    if a.out:
        a.out.write_text(html, encoding="utf-8")
        print(f"저장: {a.out}")
        return 0
    serve(html, window=not a.no_window, port=a.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
