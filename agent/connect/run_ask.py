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

되묻기 (m4, #170, --clarify): 질문 하나를 대화 하나로 묻는다 (connect/clarify.py). 봇이 조건을 되물으면
  clarifyWith를 주고 이어서 묻는다. 2주차 시험지는 --key로 열쇠 파일을 같이 주면 clarify.branches의 첫 가지를 주고,
  답 파일의 gold_* 칸에 그 가지의 정답을 적는다 (#287, 되묻지 않았으면 시험지 정답 그대로). 답 파일에 turns(대화 모든 줄) · clarifyCount · clarifyExhausted · sessionId가 붙고,
  answer는 마지막 봇 답이다. 되물었는지는 LLM(기본 gpt-5.4-mini low)이 판단하고, 그 판단은 캐시에 남겨 다시 돌려도 같다.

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

from judge.llm import LLMFatal, LLMUnavailable

from connect.clarify import branch_gold, converse, exam_branch
from connect.http_bot import BotBadResponseError, BotFatalError, BotGaveUpError, ask

REPO_ENV = (
    Path(__file__).resolve().parents[2] / ".env"
)  # agent/connect/run_ask.py → 레포 맨 위

MAX_CONSECUTIVE_FAILURES = 5
# 질문 파일에서 답 파일로 옮겨 적는 칸 (clarifyWith: 애매한 질문의 조건, 채점 프롬프트에도 씀)
PASS_THROUGH = ("type", "gold_answer", "gold_source", "gold_pages", "clarifyWith")
KEY_HELP = "2주차부터의 열쇠 jsonl (질문 종류 · 되물으면 줄 가지)"
CLARIFY_MODEL = (
    "gpt-5.4-mini"  # 되묻기 판단 LLM (12/13 심판 모델 비교에서 가장 정확했던 모델)
)


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


# 열쇠에서 가져오는 칸. 나머지(kind · note · premise …)는 사람이 보는 것 (server/question_file.py와 같은 약속)
KEY_FIELDS = ("type", "clarify")


def add_key(questions: list[dict], key: list[dict]) -> list[dict]:
    """시험지에 열쇠의 KEY_FIELDS를 id로 합친다. 짝이 안 맞거나 가지가 덜 적혔으면 봇에 묻기 전에 ValueError."""
    keys = {str(k["id"]): k for k in key}
    odd = sorted(keys.keys() ^ {str(q["id"]) for q in questions})
    if odd:
        raise ValueError(f"시험지와 열쇠의 id가 안 맞아요: {', '.join(odd[:5])}")
    for i, k in keys.items():
        if not k.get("clarify"):
            continue
        branch = exam_branch(k)
        if not branch:
            raise ValueError(f"열쇠 {i}: clarify.branches에 가지가 없어요")
        for f in ("userReply", "gold_answer"):
            if not (branch.get(f) or "").strip():
                raise ValueError(f"열쇠 {i}: 첫 번째 가지의 {f}가 비어 있어요")
    return [
        {**q, **{f: k[f] for f in KEY_FIELDS if f in k}}
        for q in questions
        for k in [keys[str(q["id"])]]
    ]


def load_questions(path: Path, key: Path | None = None) -> list[dict]:
    """질문 파일. key(2주차 열쇠 파일)를 주면 id로 합친다 (add_key)."""
    questions = _read_questions(path)
    if key is None:
        return questions
    if not key.exists():
        raise ValueError(f"열쇠 파일이 없어요: {key}")
    return add_key(questions, load_jsonl(key))


def _read_questions(path: Path) -> list[dict]:
    """jsonl은 그대로, csv(엑셀에서 저장한 표)는 첫 줄을 칸 이름으로 읽는다.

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
    classify=None,
    on_row=None,
) -> dict:
    """질문을 하나씩 묻고 out에 한 줄씩 덧붙인다. 요약 dict를 돌려준다.

    classify: 되묻기 판단 함수 (question, reply) -> (되묻기인가, 이유). 주면 대화로 묻는다 (m4). 없으면 한 번만 묻는다.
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
        # 되묻기 판단 LLM이 끊겨 이번엔 저장하지 않은 질문 (봇 잘못 아님 → 답 파일에 안 씀, 다시 돌리면 이어서 물음)
        "llmSkipped": [],
    }

    out.parent.mkdir(parents=True, exist_ok=True)
    streak = 0  # 연달아 실패한 질문 수
    llm_streak = 0  # 되묻기 판단 LLM이 연달아 끊긴 수 (run_m1과 같은 방식)
    with out.open("a", encoding="utf-8") as fp:
        for q in todo:
            text = q.get("text") or q.get("question")
            row = {"questionId": q["id"], "botName": name, "botVersion": version}
            try:
                if classify is None:
                    got = ask(bot, text, sleep=sleep)
                else:
                    got = converse(bot, q, classify=classify, sleep=sleep)
                    summary["clarified"] = summary.get("clarified", 0) + (
                        got["clarifyCount"] > 0
                    )
                    summary["clarifyExhausted"] = (
                        summary.get("clarifyExhausted", 0) + got["clarifyExhausted"]
                    )
                row.update(got)
                summary["ok"] += 1
                streak = llm_streak = 0
            except BotFatalError as e:
                summary["stopped"] = f"fatal: {e}"
                break
            except (
                LLMFatal
            ) as e:  # 키 · 크레딧 등: 다시 해도 안 됨 → 이유를 남기고 멈춤
                summary["stopped"] = f"되묻기 판단 LLM 멈춤: {e}"
                break
            except LLMUnavailable as e:  # 잠깐 끊김: 이 질문만 저장하지 않고 건너뜀
                summary["llmSkipped"].append({"id": q["id"], "error": str(e)[:200]})
                llm_streak += 1
                if llm_streak >= max_consecutive_failures:
                    summary["stopped"] = (
                        f"{llm_streak}문항 연달아 되묻기 판단 LLM 연결 실패 (서버가 멈췄을 수 있음)"
                    )
                    break
                continue
            except (BotGaveUpError, BotBadResponseError) as e:
                row.update(
                    {"answer": None, "llm": None, "sources": [], "error": str(e)[:300]}
                )
                if getattr(
                    e, "turns", None
                ):  # 대화 중간에 실패해도 거기까지의 대화는 남김 (#219)
                    row.update({"turns": e.turns, "sessionId": e.session_id})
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
            branch = exam_branch(q)
            if branch and row.get("clarifiedWith"):  # 가지를 줬으면 그 가지로 채점
                row.update(branch_gold(branch))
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


def make_classifier(model: str, out: Path):
    """되묻기 판단 LLM. 같은 봇 답이면 캐시(<답 파일>.clarify-cache.jsonl)에서 꺼내 다시 돌려도 판단이 같다."""
    from judge.llm import CachedChat, OpenAIChat

    from connect.clarify import LLMClassifier

    chat = OpenAIChat(model, temperature=None, reasoning_effort="low")
    return LLMClassifier(
        CachedChat(chat, out.with_name(out.stem + ".clarify-cache.jsonl"))
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="MARKER 봇 연결: 질문 파일 → 봇 → 답 파일")
    p.add_argument(
        "--bot", type=Path, required=True, help="봇 설정 JSON (connect/bots/)"
    )
    p.add_argument("--questions", type=Path, required=True, help="질문 jsonl")
    p.add_argument("--key", type=Path, help=KEY_HELP)
    p.add_argument(
        "--out", type=Path, required=True, help="답 jsonl (있으면 이어서 씀)"
    )
    p.add_argument("--limit", type=int, help="앞에서부터 몇 개만 (시험 삼아 돌릴 때)")
    p.add_argument(
        "--clarify",
        action="store_true",
        help="m4: 대화로 묻기 (봇이 되물으면 시험지 · 열쇠의 조건을 줌, LLM 키 필요)",
    )
    p.add_argument("--clarify-model", default=CLARIFY_MODEL, help="되묻기 판단 LLM")
    a = p.parse_args(argv)

    from dotenv import load_dotenv

    # 봇 설정의 ${이름}(외부 봇 키)을 레포 맨 위 .env에서 읽는다. 실행한 폴더와 상관없이 위치를 고정
    # (find_dotenv는 agent/.env가 있으면 그걸 먼저 읽음). 이미 있는 환경변수는 덮어쓰지 않는다
    load_dotenv(REPO_ENV)

    bot = load_bot(a.bot)
    questions = load_questions(a.questions, a.key)[: a.limit]
    print(
        f"{bot['name']} ({bot['url']}) · 질문 {len(questions)}개 → {a.out}"
        f"{' · 되묻기 판단 ' + a.clarify_model if a.clarify else ''}",
        flush=True,
    )
    summary = run(
        bot,
        questions,
        a.out,
        classify=make_classifier(a.clarify_model, a.out) if a.clarify else None,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
