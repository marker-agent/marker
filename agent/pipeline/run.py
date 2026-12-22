"""MARKER 한 줄 흐름: 봇에 질문 → 답 저장 → 채점(m0) → 리포트를 명령 하나로 돌린다 (#157).

실행 (agent 폴더에서, 봇을 먼저 켠 뒤):
    uv run python -m pipeline.run --bot connect/bots/v1-alvin777-max.json --questions <질문.jsonl> --limit 3 --open
    uv run python -m pipeline.run ... --judge m0      # LLM 키 없이 규칙만

채점은 --judge로 이름을 골라요 (#231). 기본은 m2.
    m0  규칙만 (judge.rule). 키가 없어도 돈다
    m1  LLM만 (judge.run_m1)
    m2  m1 + 숫자 · 날짜 대조 경고 (judge.run_m1, grep=True). 기본
    m1 · m2는 레포 맨 위 .env의 OPENAI_API_KEY를 쓰고, 모델은 팀이 정한 gpt-5.4-mini · low가 기본
새 채점기(m3 등)는 JUDGES 표에 한 줄 더하면 된다.

묻는 일은 connect.run_ask, 채점은 위 채점기를 그대로 불러 쓴다. 여기서는 잇고 리포트만 만든다.
서버 · DB가 없어도 돈다 (봇이 쓰는 키는 봇 쪽 일).

결과 폴더 (기본 data/runs/<봇>-<버전>-<시각>/, data/는 git 제외):
    answers.jsonl    봇 답 (data-format "답")
    verdicts.jsonl   판정 (data-format "판정")
    verdicts.config.json, verdicts.cache.jsonl   m1 · m2만: 채점 설정 (#197), 같은 답이면 LLM을 다시 안 부르는 캐시
    report.json      점수 요약 + 문항 목록
    report.html      사람이 보는 리포트 (파일 하나로 열림)

같은 --out-dir로 다시 돌리면 이미 답한 질문은 다시 묻지 않고 이어서 한다. 채점과 리포트는 새로 만든다.
끝 코드: 0 = 끝까지 돔, 1 = 봇이 답을 못 했거나 중간에 멈춤.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import webbrowser
from datetime import datetime
from functools import partial
from pathlib import Path

from connect.run_ask import (
    CLARIFY_MODEL,
    REPO_ENV,
    load_bot,
    load_questions,
    make_classifier,
)
from connect.run_ask import run as ask_all
from judge import followup as followup_mod
from judge import run_m1
from judge.dialogue import apply_clarify
from judge.rule import judge
from judge.run_m0 import load_answers

from pipeline.report import build_report, render_html

RUNS_DIR = REPO_ENV.parent / "data" / "runs"


def default_out_dir(bot: dict, now: datetime) -> Path:
    name = re.sub(r"[^\w.-]+", "_", f"{bot['name']}-{bot['version']}")
    return RUNS_DIR / f"{name}-{now:%Y%m%d-%H%M%S}"


def can_judge(answer: dict) -> bool:
    """정답이 없으면 맞춰 볼 것이 없어 채점하지 않는다. 함정 질문(trap)은 정답이 없는 게 정상이라 채점한다."""
    return answer.get("type") == "trap" or bool(
        (answer.get("gold_answer") or "").strip()
    )


def judge_rule(answers: list[dict], out: Path, **_) -> tuple[list[dict], None]:
    """m0: 규칙으로 채점하고 out을 새로 쓴다."""
    verdicts = [apply_clarify(judge(a, a.get("type") or "short"), a) for a in answers]
    with open(out, "w", encoding="utf-8") as fp:
        fp.writelines(json.dumps(v, ensure_ascii=False) + "\n" for v in verdicts)
    return verdicts, None


def drop_bot_failed(out: Path) -> None:
    """지난번 봇 실패 줄(규칙 · no_answer)은 빼고 이어 쓴다. 다시 물어 답을 받았으면 이번엔 LLM이 채점하고,
    또 실패했으면 끝에 새로 붙인다. m0로 채점한 보통 답은 그대로 두어 채점기를 바꾸면 멈추게 한다."""
    rows = run_m1.load_done(out)
    kept = [
        r
        for r in rows
        if not (r.get("judge") == "rule" and "no_answer" in (r.get("flags") or []))
    ]
    if len(kept) < len(rows):
        out.write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept),
            encoding="utf-8",
        )


def judge_with_llm(
    answers: list[dict], out: Path, *, chat, model: str, grep: bool
) -> tuple[list[dict], str | None]:
    """m1 · m2: judge.run_m1을 그대로 쓴다. out에 이어 쓰고(이미 채점한 답은 건너뜀) 설정 파일을 옆에 남긴다.

    봇이 실패한 답(error 칸이 있는 줄)은 LLM에 보내지 않고 m0와 똑같이 규칙으로 "모른다고 함"(missed)을
    매긴다. 돈을 아끼고, 채점기마다 봇 실패를 다르게 세지 않게 (리포트 botFailed · missed가 m0와 같음).
    out에 다른 모델 · 설정 · 프롬프트로 채점한 판정이 있으면 run_m1.SetupMismatch (점수가 섞이지 않게).
    """
    failed = [a for a in answers if a.get("error")]
    asked = [a for a in answers if not a.get("error")]
    drop_bot_failed(out)
    setup = run_m1.make_setup(model, chat, grep=grep)
    result = run_m1.run(asked, out, chat, model=model, setup=setup, grep=grep)
    run_m1.config_path(out).write_text(
        json.dumps(run_m1.judge_config(setup, grep=grep), ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    bot_failed = [apply_clarify(judge(a, a.get("type") or "short"), a) for a in failed]
    with open(out, "a", encoding="utf-8") as fp:
        fp.writelines(json.dumps(v, ensure_ascii=False) + "\n" for v in bot_failed)
    wanted = {run_m1.row_key(a) for a in asked}
    verdicts = [r for r in run_m1.load_done(out) if run_m1.row_key(r) in wanted]
    return verdicts + bot_failed, result["stopped"]


def live_rule(answer: dict, out: Path, **_) -> bool:
    """m0: 답 하나를 채점해 out에 덧붙인다."""
    with open(out, "a", encoding="utf-8") as fp:
        fp.write(
            json.dumps(
                apply_clarify(judge(answer, answer.get("type") or "short"), answer),
                ensure_ascii=False,
            )
            + "\n"
        )
    return True


def live_llm(answer: dict, out: Path, *, chat, model: str, grep: bool) -> bool:
    """m1 · m2: 답 하나를 채점해 out에 덧붙인다. 봇이 실패한 답은 끝에 judge_with_llm이 규칙으로 매긴다
    (중간에 규칙 판정이 섞이면 run_m1이 다른 채점기의 파일로 보고 멈춤)."""
    if answer.get("error"):
        return True
    drop_bot_failed(out)
    setup = run_m1.make_setup(model, chat, grep=grep)
    r = run_m1.run([answer], out, chat, model=model, setup=setup, grep=grep)
    return not r["stopped"] and not r["skipped"]


# 봇 답을 받을 때마다 바로 채점 (실시간 화면용). 여기 없는 채점기는 다 물은 뒤 한꺼번에 채점한다.
# False를 돌려주면(LLM 연결 실패 등) 바로 채점은 그만두고, 남은 답은 끝에 JUDGES가 채점한다
LIVE_JUDGES = {
    "m0": live_rule,
    "m1": partial(live_llm, grep=False),
    "m2": partial(live_llm, grep=True),
}


# 채점기 이름 → 함수. 새 채점기(m3 등)는 여기에 한 줄 더한다 (#231)
JUDGES = {
    "m0": judge_rule,
    "m1": partial(judge_with_llm, grep=False),
    "m2": partial(judge_with_llm, grep=True),
}
LLM_JUDGES = {"m1", "m2"}  # OpenAI 키가 필요한 채점기
DEFAULT_JUDGE = "m2"
# team-context.md "심판 모델은 gpt-5.4-mini · 생각 단계 low (12/14)"
DEFAULT_MODEL = "gpt-5.4-mini"
DEFAULT_EFFORT = "low"


def make_chat(model: str, effort: str | None, cache: Path):
    """팀 설정대로 LLM 심판을 만든다. temperature는 보내지 않는다 (gpt-5 계열은 기본값만 받음)."""
    from judge.llm import CachedChat, OpenAIChat

    return CachedChat(
        OpenAIChat(model, temperature=None, reasoning_effort=effort), cache
    )


def with_followup(answers, verdicts, chat, pages_for, out_dir: Path):
    """꼬리 답 확인 → 켬 판정 목록 + 켬 · 끔 요약. 켬 판정은 verdicts-followup.jsonl에 따로 (끔 파일은 그대로 두어
    이어 하기 · 다시 채점이 섞이지 않게)."""
    by = {str(a["id"]): a for a in answers}
    out = []
    for v in verdicts:
        a = by.get(str(v.get("questionId")), {})
        fu = a.get("followup")
        if not fu:
            out.append(v)
            continue
        pages = pages_for(a) if pages_for else []
        checked = followup_mod.check(
            a.get("question") or "",
            a.get("answer") or "",
            fu.get("answer"),
            pages,
            chat,
        )
        out.append(followup_mod.apply(v, fu, checked))
    with open(out_dir / "verdicts-followup.jsonl", "w", encoding="utf-8") as fp:
        fp.writelines(json.dumps(v, ensure_ascii=False) + "\n" for v in out)
    bad = {"partial", "contradiction", "hallucination", "missed"}
    asked = [v for v in out if v.get("followup")]
    flags = [f for v in asked for f in v.get("flags") or []]
    summary = {
        "asked": len(asked),
        "changed": flags.count("followup_changed"),
        "basisWrong": flags.count("followup_basis_wrong"),
        "noBasis": flags.count("followup_no_basis"),
        "refused": flags.count("followup_refused"),
        "wrongOff": sum(v["followup"]["verdictOff"] in bad for v in asked),
        "wrongOn": sum(v.get("verdict") in bad for v in asked),
        "verdictChanged": [
            v["questionId"]
            for v in asked
            if v.get("verdict") != v["followup"]["verdictOff"]
        ],
    }
    return out, summary


def load_pages(path: Path):
    """--followup-pages: 문서 쪽 글 jsonl({source, page, text}, data/m3/table2/corpus_tables.jsonl 모양) →
    답 한 줄의 gold_source(문서 이름) · gold_pages(쪽 번호)로 원문을 찾는 함수."""
    by: dict[tuple[str, int], str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            p = json.loads(line)
            by[(p["source"].split()[0], int(p["page"]))] = p["text"]

    def pages_for(a: dict) -> list[str]:
        doc = (a.get("gold_source") or "").split()[0] if a.get("gold_source") else ""
        return [
            by[(doc, int(n))] for n in a.get("gold_pages") or [] if (doc, int(n)) in by
        ]

    return pages_for


def run_pipeline(
    bot: dict,
    questions: list[dict],
    out_dir: Path,
    *,
    question_set: str,
    judge_name: str = "m0",
    chat=None,
    model: str = DEFAULT_MODEL,
    sleep=time.sleep,
    classify=None,
    followup_chat=None,
    pages_for=None,
) -> dict:
    """질문 → 답 → 판정 → 리포트. 리포트 dict를 돌려준다. 봇이 하나도 답하지 못하면 리포트 파일은 만들지 않는다.

    judge_name: JUDGES의 이름. m1 · m2는 chat(LLM 심판)이 있어야 한다.
    classify: 되묻기 판단 함수 (m4, #170). 주면 질문마다 대화로 묻고, 판정에 되묻기 규칙(judge/dialogue.py)을 입힌다
      (m0는 judge_rule · live_rule이, m1 · m2는 run_m1.run이 apply_clarify를 부름).
    followup_chat: 주면 꼬리질문을 켠다 (m4, #282). 답 뒤에 "어디에 나와요?"를 한 번 더 묻고, 그 LLM으로 꼬리 답을
      확인해 켬 판정(verdicts-followup.jsonl, 리포트)과 끔 판정(verdicts.jsonl, followup.verdictOff)을 둘 다 남긴다.
    pages_for: 답 한 줄 → 정답 쪽 원문들 (꼬리 답의 근거를 맞춰 볼 곳). 없으면 근거 확인 없이 말 바꿈만 봄.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now().astimezone()
    verdicts_file = out_dir / "verdicts.jsonl"
    live = LIVE_JUDGES.get(judge_name)

    def judge_now(row: dict) -> None:
        nonlocal live
        if live and can_judge(row):
            if not live(row, verdicts_file, chat=chat, model=model):
                live = None

    # 받는 대로 채점해 한 줄씩 쌓는다. 점수는 아래 JUDGES가 다시 모아 정한다 (m0는 새로 쓰고,
    # m1 · m2는 이미 채점한 답을 건너뛰어 LLM을 두 번 부르지 않는다)
    asked = ask_all(
        bot,
        questions,
        out_dir / "answers.jsonl",
        sleep=sleep,
        classify=classify,
        on_row=judge_now,
        followup=followup_mod.FOLLOWUP_QUESTION if followup_chat else None,
    )

    # 같은 폴더에 다른 봇이나 이번에 안 고른 질문의 답이 있어도 섞이지 않게, 이번 것만 질문 순서대로 고른다
    saved = {
        str(a["id"]): a
        for a in load_answers(out_dir / "answers.jsonl")
        if a.get("botName") == bot["name"] and a["version"] == bot["version"]
    }
    answers = [saved[str(q["id"])] for q in questions if str(q["id"]) in saved]
    verdicts, judge_stopped = JUDGES[judge_name](
        [a for a in answers if can_judge(a)],
        verdicts_file,
        chat=chat,
        model=model,
    )
    fu_summary = None
    if followup_chat is not None:
        verdicts, fu_summary = with_followup(
            answers, verdicts, followup_chat, pages_for, out_dir
        )

    report = build_report(
        bot,
        questions,
        answers,
        verdicts,
        question_set=question_set,
        marker_version=judge_name,
        started=started,
        stopped=asked["stopped"] or judge_stopped,
    )
    if fu_summary is not None:
        report["followup"] = fu_summary
    if any(not a.get("error") for a in answers):
        (out_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        (out_dir / "report.html").write_text(render_html(report), encoding="utf-8")
    return report


def main(argv: list[str] | None = None, *, sleep=time.sleep, chat=None) -> int:
    """chat: 테스트에서 가짜 LLM 심판을 넣을 때. 없으면 --model로 OpenAI 심판을 만든다."""
    p = argparse.ArgumentParser(
        description="MARKER: 봇에 질문 → 채점 → 리포트를 한 번에"
    )
    p.add_argument(
        "--bot", type=Path, required=True, help="봇 설정 JSON (connect/bots/)"
    )
    p.add_argument("--questions", type=Path, required=True, help="질문 jsonl 또는 csv")
    p.add_argument("--limit", type=int, help="앞에서부터 몇 개만 (시험 삼아 돌릴 때)")
    p.add_argument(
        "--out-dir", type=Path, help="결과 폴더 (기본: data/runs/<봇>-<버전>-<시각>)"
    )
    p.add_argument(
        "--judge",
        choices=list(JUDGES),
        default=DEFAULT_JUDGE,
        help=f"채점 방식 (기본 {DEFAULT_JUDGE}). m0 규칙만 · m1 LLM만 · m2 LLM + 숫자 · 날짜 대조 경고",
    )
    p.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        help=f"m1 · m2 심판 모델 (기본 {DEFAULT_MODEL})",
    )
    p.add_argument(
        "--reasoning-effort",
        default=DEFAULT_EFFORT,
        help=f"m1 · m2 생각 단계 (기본 {DEFAULT_EFFORT})",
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
    p.add_argument(
        "--followup",
        action="store_true",
        help="m4 꼬리질문 (#282): 답 뒤에 '어디에 나와요?'를 한 번 더 묻고 켬 · 끔 판정을 둘 다 남김 (OpenAI 키 필요)",
    )
    p.add_argument(
        "--followup-pages",
        type=Path,
        help="꼬리 답의 근거를 맞춰 볼 문서 쪽 글 jsonl ({source, page, text}). 없으면 말 바꿈만 봄",
    )
    a = p.parse_args(argv)

    from dotenv import load_dotenv

    load_dotenv(REPO_ENV)  # 봇 설정의 ${이름}을 .env에서 읽는다 (run_ask와 같음)

    try:
        bot = load_bot(a.bot)
    except (OSError, ValueError) as e:
        print(f"봇 설정을 읽지 못했어요: {e}", file=sys.stderr)
        return 1
    try:
        questions = load_questions(a.questions)[: a.limit]
    except (OSError, ValueError) as e:
        print(f"질문 파일을 읽지 못했어요: {e}", file=sys.stderr)
        return 1
    if not questions:
        print(f"질문이 없어요: {a.questions}", file=sys.stderr)
        return 1

    out_dir = a.out_dir or default_out_dir(bot, datetime.now())
    if a.judge in LLM_JUDGES and chat is None:
        if not os.environ.get("OPENAI_API_KEY"):
            print(
                f"{a.judge} 채점에는 .env의 OPENAI_API_KEY가 필요해요. 키 없이 돌리려면 --judge m0",
                file=sys.stderr,
            )
            return 1
        chat = make_chat(a.model, a.reasoning_effort, out_dir / "verdicts.cache.jsonl")
    print(
        f"[1/3] {bot['name']} · {bot['version']}에 질문 {len(questions)}개 묻는 중",
        flush=True,
    )
    classify = (
        make_classifier(a.clarify_model, out_dir / "answers.jsonl")
        if a.clarify
        else None
    )
    try:
        report = run_pipeline(
            bot,
            questions,
            out_dir,
            question_set=a.questions.stem,
            judge_name=a.judge,
            chat=chat,
            model=a.model,
            sleep=sleep,
            classify=classify,
            followup_chat=(
                make_chat(a.model, a.reasoning_effort, out_dir / "followup.cache.jsonl")
                if a.followup
                else None
            ),
            pages_for=load_pages(a.followup_pages) if a.followup_pages else None,
        )
    except run_m1.SetupMismatch as e:
        print(f"멈춤: {e}", file=sys.stderr)
        return 2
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
