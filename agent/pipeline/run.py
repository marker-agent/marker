"""MARKER 한 줄 흐름: 봇에 질문 → 답 저장 → 채점(m0) → 리포트를 명령 하나로 돌린다 (#157).

실행 (agent 폴더에서, 봇을 먼저 켠 뒤):
    uv run python -m pipeline.run --bot connect/bots/v1-alvin777-max.json --questions <질문.jsonl> --limit 3 --open

묻는 일은 connect.run_ask, 채점은 judge.rule을 그대로 불러 쓴다. 여기서는 잇고 리포트만 만든다.
서버 · DB · LLM 키가 없어도 돈다 (봇이 쓰는 키는 봇 쪽 일).

결과 폴더 (기본 data/runs/<봇>-<버전>-<시각>/, data/는 git 제외):
    answers.jsonl    봇 답 (data-format "답")
    verdicts.jsonl   판정 (data-format "판정")
    report.json      점수 요약 + 문항 목록
    report.html      사람이 보는 리포트 (파일 하나로 열림)

같은 --out-dir로 다시 돌리면 이미 답한 질문은 다시 묻지 않고 이어서 한다. 채점과 리포트는 새로 만든다.
끝 코드: 0 = 끝까지 돔, 1 = 봇이 답을 못 했거나 중간에 멈춤.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from connect.run_ask import (
    CLARIFY_MODEL,
    REPO_ENV,
    load_bot,
    load_jsonl,
    make_classifier,
)
from connect.run_ask import run as ask_all
from judge.dialogue import apply_clarify
from judge.rule import judge
from judge.run_m0 import load_answers

from pipeline.report import build_report, render_html

MARKER_VERSION = "m0"
RUNS_DIR = REPO_ENV.parent / "data" / "runs"


def default_out_dir(bot: dict, now: datetime) -> Path:
    name = re.sub(r"[^\w.-]+", "_", f"{bot['name']}-{bot['version']}")
    return RUNS_DIR / f"{name}-{now:%Y%m%d-%H%M%S}"


def can_judge(answer: dict) -> bool:
    """정답이 없으면 맞춰 볼 것이 없어 채점하지 않는다. 함정 질문(trap)은 정답이 없는 게 정상이라 채점한다."""
    return answer.get("type") == "trap" or bool(
        (answer.get("gold_answer") or "").strip()
    )


def run_pipeline(
    bot: dict,
    questions: list[dict],
    out_dir: Path,
    *,
    question_set: str,
    sleep=time.sleep,
    classify=None,
) -> dict:
    """질문 → 답 → 판정 → 리포트. 리포트 dict를 돌려준다. 봇이 하나도 답하지 못하면 리포트 파일은 만들지 않는다.

    classify: 되묻기 판단 함수 (m4, #170). 주면 질문마다 대화로 묻고, 판정에 되묻기 규칙(judge/dialogue.py)을 입힌다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now().astimezone()
    asked = ask_all(
        bot, questions, out_dir / "answers.jsonl", sleep=sleep, classify=classify
    )

    # 같은 폴더에 다른 봇이나 이번에 안 고른 질문의 답이 있어도 섞이지 않게, 이번 것만 질문 순서대로 고른다
    saved = {
        str(a["id"]): a
        for a in load_answers(out_dir / "answers.jsonl")
        if a.get("botName") == bot["name"] and a["version"] == bot["version"]
    }
    answers = [saved[str(q["id"])] for q in questions if str(q["id"]) in saved]
    verdicts = [
        apply_clarify(judge(a, a.get("type") or "short"), a)
        for a in answers
        if can_judge(a)
    ]
    with open(out_dir / "verdicts.jsonl", "w", encoding="utf-8") as fp:
        fp.writelines(json.dumps(v, ensure_ascii=False) + "\n" for v in verdicts)

    report = build_report(
        bot,
        questions,
        answers,
        verdicts,
        question_set=question_set,
        marker_version=MARKER_VERSION,
        started=started,
        stopped=asked["stopped"],
    )
    if any(not a.get("error") for a in answers):
        (out_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out_dir / "report.html").write_text(render_html(report), encoding="utf-8")
    return report


def main(argv: list[str] | None = None, *, sleep=time.sleep) -> int:
    p = argparse.ArgumentParser(
        description="MARKER: 봇에 질문 → 채점 → 리포트를 한 번에"
    )
    p.add_argument(
        "--bot", type=Path, required=True, help="봇 설정 JSON (connect/bots/)"
    )
    p.add_argument("--questions", type=Path, required=True, help="질문 jsonl")
    p.add_argument("--limit", type=int, help="앞에서부터 몇 개만 (시험 삼아 돌릴 때)")
    p.add_argument(
        "--out-dir", type=Path, help="결과 폴더 (기본: data/runs/<봇>-<버전>-<시각>)"
    )
    p.add_argument(
        "--open", action="store_true", help="끝나면 리포트를 브라우저로 열기"
    )
    p.add_argument(
        "--clarify",
        action="store_true",
        help="m4 되묻기: 대화로 묻고 봇이 되물으면 clarifyWith를 줌 (되묻기 판단에 OpenAI 키 필요)",
    )
    p.add_argument("--clarify-model", default=CLARIFY_MODEL, help="되묻기 판단 LLM")
    a = p.parse_args(argv)

    from dotenv import load_dotenv

    load_dotenv(REPO_ENV)  # 봇 설정의 ${이름}을 .env에서 읽는다 (run_ask와 같음)

    try:
        bot = load_bot(a.bot)
    except (OSError, ValueError) as e:
        print(f"봇 설정을 읽지 못했어요: {e}", file=sys.stderr)
        return 1
    questions = load_jsonl(a.questions)[: a.limit]
    if not questions:
        print(f"질문이 없어요: {a.questions}", file=sys.stderr)
        return 1

    out_dir = a.out_dir or default_out_dir(bot, datetime.now())
    print(
        f"[1/3] {bot['name']} · {bot['version']}에 질문 {len(questions)}개 묻는 중",
        flush=True,
    )
    classify = (
        make_classifier(a.clarify_model, out_dir / "answers.jsonl")
        if a.clarify
        else None
    )
    report = run_pipeline(
        bot,
        questions,
        out_dir,
        question_set=a.questions.stem,
        sleep=sleep,
        classify=classify,
    )
    s = report["summary"]

    if report["stopped"]:
        print(f"⚠️ 중간에 멈췄어요: {report['stopped']}", file=sys.stderr)
    html = out_dir / "report.html"
    if s["answered"] == 0:
        print(
            f"봇이 한 번도 답하지 못해서 리포트를 만들지 않았어요. 봇이 켜져 있는지 확인해 주세요: {bot['url']}",
            file=sys.stderr,
        )
        return 1
    rate = "-" if s["correctRate"] is None else f"{s['correctRate']:.0%}"
    print(
        f"[2/3] 채점({report['markerVersion']}) {s['judged']}개: 맞음 {s['correct']} · 부분 {s['partial']} · "
        f"틀림 {s['wrong']} · 모른다고 함 {s['missed']} (정답률 {rate})"
    )
    print(f"[3/3] 리포트: {html}")
    if a.open:
        webbrowser.open(html.resolve().as_uri())
    return 1 if report["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
