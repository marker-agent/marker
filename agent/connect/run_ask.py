"""질문 파일의 질문을 봇에 하나씩 묻고, 답을 jsonl로 저장한다. 멈춘 데서 이어 한다.

실행 (agent 폴더에서):
    uv run python -m connect.run_ask --bot connect/bots/korag-v1.json --questions <질문.jsonl> --out <답.jsonl>

질문 파일 한 줄: {"id", "type"(선택), "text", "gold_answer", "gold_source", "gold_pages"}
  - text 대신 question 칸이어도 된다. gold_*는 m0 채점용으로 답 파일에 그대로 옮겨 적는다.
답 파일 한 줄: data-format "답" 모양(questionId · botName · botVersion · llm · answer · sources)
  + latency_ms · attempts + m0가 읽는 칸(id · version · question · gold_*)
  - 실패한 질문은 error 칸이 붙는다. 성공한 줄에는 error 칸이 없다 (judge/run_m0.py와 같은 약속).
  - 이 파일을 그대로 `python -m judge.run_m0 --answers <답.jsonl>`에 넣으면 채점된다.
  - 봇은 (봇 이름, 버전)으로 나눈다. 같은 장르의 v1 봇 여러 개가 모두 v1-finance여도 한 답 파일에 같이 쌓을 수 있다 (#68).

멈추는 경우:
  - BotFatalError (키 · 주소 문제): 바로 멈춤. 계속해 봐야 다 실패한다.
  - 연달아 max_consecutive_failures개 질문이 실패: 봇이 아예 고장 난 것으로 보고 멈춤.
    (키 오류를 500으로 돌려주는 봇도 있어서, 이게 없으면 모든 질문을 3번씩 헛되이 묻는다)
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from connect.http_bot import BotBadResponseError, BotFatalError, BotGaveUpError, ask

REPO_ENV = (
    Path(__file__).resolve().parents[2] / ".env"
)  # agent/connect/run_ask.py → 레포 맨 위

MAX_CONSECUTIVE_FAILURES = 5
PASS_THROUGH = (
    "type",
    "gold_answer",
    "gold_source",
    "gold_pages",
)  # 질문 파일에서 답 파일로 옮겨 적는 칸


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_questions(path: Path) -> list[dict]:
    """질문 파일. jsonl은 그대로, csv(엑셀에서 저장한 표)는 첫 줄을 칸 이름으로 읽는다.

    csv 칸: text(또는 question)는 꼭, id · type · gold_answer · gold_source · gold_pages는 선택.
    id가 없으면 q1, q2 … 순서로 붙인다. gold_pages는 "3, 4"처럼 적는다.
    """
    if path.suffix.lower() != ".csv":
        return load_jsonl(path)
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp949")  # 한국어 엑셀의 "CSV(쉼표로 분리)"
    reader = csv.DictReader(io.StringIO(text, newline=""))
    names = [(n or "").strip() for n in reader.fieldnames or []]
    if not {"text", "question"} & set(names):
        raise ValueError(
            f"{path.name}: 첫 줄에 text(또는 question) 칸이 없어요. "
            "칸 이름: id, type, text, gold_answer, gold_source, gold_pages"
        )
    reader.fieldnames = names
    rows = []
    for i, r in enumerate(reader, 1):
        row = {k: v.strip() for k, v in r.items() if k and isinstance(v, str)}
        if not (row.get("text") or row.get("question")):
            continue
        row["id"] = row.get("id") or f"q{i}"
        if "gold_pages" in row:
            row["gold_pages"] = [int(n) for n in re.findall(r"\d+", row["gold_pages"])]
        if not row.get("type"):
            row.pop("type", None)
        rows.append(row)
    return rows


def load_bot(path: Path) -> dict:
    bot = json.loads(path.read_text(encoding="utf-8"))
    missing = [k for k in ("name", "version", "url") if not bot.get(k)]
    if missing:
        raise ValueError(f"{path}: 봇 설정에 {', '.join(missing)}가 없어요")
    return bot


def run(
    bot: dict,
    questions: list[dict],
    out: Path,
    *,
    sleep=time.sleep,
    max_consecutive_failures: int = MAX_CONSECUTIVE_FAILURES,
    on_row=None,
) -> dict:
    """질문을 하나씩 묻고 out에 한 줄씩 덧붙인다. 요약 dict를 돌려준다.

    on_row: 답 한 줄을 저장할 때마다 그 줄로 부른다 (받는 대로 채점할 때, pipeline.run).
    """
    name, version = bot["name"], bot["version"]
    # 이어 하기: 이 봇(이름 + 버전)이 이미 답한 질문만 건너뛴다. 버전만 보면 같은 버전의 다른 봇 답을 제 것으로 착각한다
    done = {
        str(r["questionId"])
        for r in load_jsonl(out)
        if r.get("botName") == name
        and r.get("botVersion") == version
        and not r.get("error")
    }
    todo = [q for q in questions if str(q["id"]) not in done]
    summary = {
        "bot": name,
        "version": version,
        "total": len(questions),
        "skipped": len(questions) - len(todo),
        "ok": 0,
        "failed": 0,
        "stopped": None,
    }

    out.parent.mkdir(parents=True, exist_ok=True)
    streak = 0  # 연달아 실패한 질문 수
    with out.open("a", encoding="utf-8") as fp:
        for q in todo:
            text = q.get("text") or q.get("question")
            row = {"questionId": q["id"], "botName": name, "botVersion": version}
            try:
                got = ask(bot, text, sleep=sleep)
                row.update(got)
                summary["ok"] += 1
                streak = 0
            except BotFatalError as e:
                summary["stopped"] = f"fatal: {e}"
                break
            except (BotGaveUpError, BotBadResponseError) as e:
                row.update(
                    {"answer": None, "llm": None, "sources": [], "error": str(e)[:300]}
                )
                summary["failed"] += 1
                streak += 1
            # m0(judge/run_m0.py)가 읽는 칸
            row.update(
                {
                    "id": q["id"],
                    "version": version,
                    "question": text,
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                }
            )
            row.update({k: q[k] for k in PASS_THROUGH if k in q})
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
            fp.flush()  # 중간에 꺼져도 여기까지는 남게
            if on_row:
                on_row(row)

            if streak >= max_consecutive_failures:
                summary["stopped"] = (
                    f"{streak}개 질문이 연달아 실패해서 멈춤 (봇이 꺼졌거나 고장 났을 수 있음)"
                )
                break
    return summary


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="MARKER 봇 연결: 질문 파일 → 봇 → 답 파일")
    p.add_argument(
        "--bot", type=Path, required=True, help="봇 설정 JSON (connect/bots/)"
    )
    p.add_argument("--questions", type=Path, required=True, help="질문 jsonl")
    p.add_argument(
        "--out", type=Path, required=True, help="답 jsonl (있으면 이어서 씀)"
    )
    p.add_argument("--limit", type=int, help="앞에서부터 몇 개만 (시험 삼아 돌릴 때)")
    a = p.parse_args(argv)

    from dotenv import load_dotenv

    # 봇 설정의 ${이름}(외부 봇 키)을 레포 맨 위 .env에서 읽는다. 실행한 폴더와 상관없이 위치를 고정
    # (find_dotenv는 agent/.env가 있으면 그걸 먼저 읽음). 이미 있는 환경변수는 덮어쓰지 않는다
    load_dotenv(REPO_ENV)

    bot = load_bot(a.bot)
    questions = load_questions(a.questions)[: a.limit]
    print(
        f"{bot['name']} ({bot['url']}) · 질문 {len(questions)}개 → {a.out}", flush=True
    )
    summary = run(bot, questions, a.out)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
