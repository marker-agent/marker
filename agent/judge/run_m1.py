"""m1: 저장된 챗봇 답을 LLM으로만 채점하고 요약한다 (문서 검색 없음, #94).
m2 (--grep, #114): m1 심판에 grep 경고(정답 · 봇 답 숫자 · 날짜 대조)를 붙이고, 규칙(m0) 판정도 detail에 남긴다.
  최종 판정은 여전히 LLM. 경고가 없는 답은 m1과 프롬프트가 똑같다 (캐시를 같이 씀, 차이는 경고 효과뿐).

실행 (agent 폴더에서, 키는 레포 맨 위 .env의 OPENAI_API_KEY):
    uv run python -m judge.run_m1 --answers <답.jsonl> --out <m1.jsonl> --model <모델> [--labels <labels.csv>]
    uv run python -m judge.run_m1 ... --dry-run          # LLM 안 부르고 첫 프롬프트 · 글자 수만 보기
    uv run python -m judge.run_m1 ... --price-in 0.1 --price-out 0.4   # 단가(USD / 100만 토큰)를 주면 금액도 적음

- 판정은 한 줄씩 바로 저장한다. 멈춰도 앞 결과는 남고, 다시 돌리면 이미 채점한 답은 건너뛴다 (이어 하기)
- 판정마다 모델 · 설정 · 프롬프트 표시(m1.setup)를 남긴다. 같은 --out에 이 중 하나라도 바꿔 돌리면
  예전 점수를 그대로 쓰지 않도록 아무것도 안 하고 멈춘다 → 새 --out으로 돌리기 (#100 리뷰)
- 실행마다 <out 이름>.config.json에 실행 설정(= DB judge_run.config)을 남긴다: setup + 쓴 프롬프트 이름 · 버전
  ("prompts", agent/prompts/ 레지스트리, #197). 버전은 판정 줄마다가 아니라 여기 한 번만
- 정답 칸이 비어 있으면 LLM에 묻지 않고 채점 못 함으로 센다. 함정 질문(trap)은 정답이 없는 게 정상이라 채점
- 연결 실패(타임아웃 · 429 · 5xx)는 판정으로 적지 않고 건너뛴다 → 요약에 "채점 못 함 N개"
  연달아 max_consecutive_failures문항 실패하면 서버가 멈춘 걸로 보고 멈춘다
- 판정 검사에 두 번 걸리면 판정 실패(verdict null, judge_failed)로 적는다 → 재현율 · 정밀도에서 빠지고 개수가 남음
- 답마다 m1 칸에 모델 · 시도 수 · 토큰 · 시간 · 금액을 남긴다 (m3 Jev 때 비용 비교 기준)
답 · 결과 · 라벨 파일은 data/ 아래에 두고 커밋하지 않는다.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from judge import rule
from judge.dialogue import apply_clarify
from judge.grep_warn import PROMPTS as GREP_PROMPTS
from judge.grep_warn import format_for_prompt, grep_id, grep_warnings
from judge.llm import PROMPTS as JUDGE_PROMPTS
from judge.llm import (
    CachedChat,
    LLMFatal,
    LLMUnavailable,
    OpenAIChat,
    build_messages,
    judge_llm,
    prompt_id,
)
from judge.run_m0 import (
    answer_key,
    load_answers,
    load_labels,
    pair_labels,
    recall_precision,
    summarize,
)

MAX_CONSECUTIVE_FAILURES = 5
# 요약의 일치율 · 사람 점수용 3단계 (data-format.md "verdict 종류와 사람 라벨 대응")
VERDICT_TO_GRADE = {
    "grounded": "정답",
    "unknown_ok": "정답",
    "clarified": "정답",
    "partial": "부분",
    "contradiction": "오답",
    "hallucination": "오답",
    "missed": "오답",
}


class SetupMismatch(Exception):
    """--out에 다른 모델 · 설정 · 프롬프트로 채점한 판정이 있음. 이어 쓰면 예전 점수가 섞여서 멈춘다."""


SETUP_NAMES = {
    "model": "모델",
    "prompt": "프롬프트",
    "grep": "grep 경고(m2)",
}  # 나머지 칸은 "설정(칸 이름)"


def make_setup(model: str, chat=None, *, grep: bool = False, **extra) -> dict:
    """판정에 남길 표시: 모델 · LLM 설정(temperature · reasoning_effort 등) · 프롬프트 표시 · m2면 grep 경고 표시."""
    inner = getattr(chat, "chat", chat)  # CachedChat이면 안쪽
    settings = inner.settings() if hasattr(inner, "settings") else {}
    setup = {
        "model": model,
        **{k: v for k, v in settings.items() if k != "model"},
        **extra,
        "prompt": prompt_id(),
    }
    if (
        grep
    ):  # m1 표시는 그대로 두려고 m2일 때만 칸을 넣는다 (m1 결과 파일에 이어 쓸 수 있게)
        setup["grep"] = grep_id()
    return setup


def judge_config(setup: dict, *, grep: bool = False) -> dict:
    """채점 실행 하나의 설정 = DB judge_run.config (#197, docs/api.md judgeConfig).

    판정 줄의 setup(모델 · LLM 설정 · 프롬프트 해시)에 쓴 프롬프트 이름 · 버전을 더한다.
    버전은 판정마다가 아니라 실행마다 한 번만 남긴다 (12/17 팀 결정). m2면 grep 경고 머리말 버전도.
    """
    prompts = dict(JUDGE_PROMPTS)
    if grep:
        prompts.update(GREP_PROMPTS)
    return {**setup, "prompts": prompts}


def config_path(out: Path) -> Path:
    """판정 파일 옆에 두는 실행 설정 파일 (예: m2.jsonl → m2.config.json)."""
    return out.with_name(out.stem + ".config.json")


def check_setup(rows: list[dict], setup: dict, out: Path) -> None:
    """이미 있는 판정이 지금과 같은 표시로 채점됐는지. 다르면 SetupMismatch."""
    for r in rows:
        old = (r.get("m1") or {}).get("setup")
        if old is None:
            raise SetupMismatch(
                f"{out}에 모델 · 설정 · 프롬프트 표시가 없는 예전 판정이 있어요. 새 --out 파일로 돌려 주세요"
            )
        if old != setup:
            keys = sorted(
                set(old) | set(setup), key=lambda k: (k != "model", k != "prompt", k)
            )
            diff = [k for k in keys if old.get(k) != setup.get(k)]
            what = " · ".join(SETUP_NAMES.get(k, f"설정({k})") for k in diff)
            detail = ", ".join(f"{k}: {old.get(k)!r} → {setup.get(k)!r}" for k in diff)
            raise SetupMismatch(
                f"{out}에 다른 {what}(으)로 채점한 판정이 있어요 ({detail}). "
                "예전 점수가 섞이지 않게 멈춰요. 새 --out 파일로 돌려 주세요"
            )


def clarified_with(a: dict) -> str | None:
    """대화로 물었고 봇이 되물었으면, MARKER가 준 조건(마지막 되묻기 다음 MARKER 말). 아니면 None (m4, #170)."""
    turns = a.get("turns") or []
    if not a.get("clarifyCount") or a.get("clarifyExhausted"):
        return None
    given = [
        t["text"] for t in turns if t.get("role") == "marker" and t.get("seq", 0) > 1
    ]
    return given[-1] if given else None


def no_gold(a: dict) -> bool:
    """정답 칸이 비었나. 함정 질문(trap)은 정답이 없는 게 정상이라 제외."""
    return not (a.get("gold_answer") or "").strip() and a.get("type") != "trap"


def ids(r: dict) -> tuple:
    """답 줄에서 (질문 번호, 봇 이름, 버전). 예전 korag 답(id · version)과 지금 답(questionId · botVersion) 둘 다."""
    return (
        r.get("questionId", r.get("id")),
        r.get("botName"),
        r.get("botVersion", r.get("version")),
    )


def to_row(
    answer: dict, verdict: dict, usage, *, model: str, price_in, price_out, setup=None
) -> dict:
    qid, bot, version = ids(answer)
    v = verdict["verdict"]
    return {
        **verdict,
        "botName": bot,
        "botVersion": version,
        "id": qid,
        "version": version,
        "type": answer.get("type"),  # 라벨 짝짓기 · m0 요약과 같은 칸
        "grade": VERDICT_TO_GRADE.get(v),  # 판정 실패면 None
        "checks": {"page_hit": None, "refusal": v in ("missed", "unknown_ok")},
        "m1": {
            "model": model,
            "tries": usage.tries,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "seconds": usage.seconds,
            "cost_usd": usage.cost(price_in, price_out),
            "check_history": usage.history,
            "cached": usage.cached,
            "cleared_missing_points": usage.cleared_missing_points,
            "setup": setup,
        },
    }


def load_done(out: Path) -> list[dict]:
    if not out.exists():
        return []
    return [
        json.loads(line)
        for line in out.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def row_key(r: dict) -> tuple:
    qid, bot, version = ids(r)
    return answer_key(qid, bot, version)


def rule_detail(a: dict) -> dict:
    """규칙(m0 rule.py) 판정을 detail에 남길 모양으로. 최종 판정에는 안 씀 (m4 [규칙 → LLM] 비교용)."""
    r = rule.judge(a, a.get("type") or "short")
    return {
        "judge": "rule",
        "verdict": r["verdict"],
        "grade": r.get("grade"),
        "reason": r.get("reason"),
        "facts_missing": (r.get("checks") or {}).get("facts_missing"),
    }


def run(
    answers: list[dict],
    out: Path,
    chat,
    *,
    model: str,
    price_in=None,
    price_out=None,
    max_consecutive_failures: int = MAX_CONSECUTIVE_FAILURES,
    setup: dict | None = None,
    grep: bool = False,
    mark=None,
) -> dict:
    """채점하고 out에 한 줄씩 덧붙인다. 이번 실행 요약(dict)을 돌려준다.

    setup: 판정에 남길 모델 · 설정 · 프롬프트 표시 (없으면 model · chat.settings() · 지금 프롬프트로 만든다).
    out에 다른 표시로 채점한 판정이 있으면 아무것도 하지 않고 SetupMismatch.
    mark: 형광펜 함수 (judge/highlight.py, #300). 주면 판정이 정해진 뒤 불러서 detail에 칸만 더한다.
      채점기 실험에서는 안 줘서 LLM을 더 부르지 않는다.
    """
    setup = setup or make_setup(model, chat, grep=grep)
    rows = load_done(out)
    check_setup(rows, setup, out)
    done = {row_key(r) for r in rows}
    todo = [a for a in answers if row_key(a) not in done]
    report = {
        "total": len(answers),
        "already": len(answers) - len(todo),
        "judged": 0,
        "judge_failed": 0,
        "skipped": [],
        "no_gold": [],
        "stopped": None,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    streak = 0
    with out.open("a", encoding="utf-8") as fp:
        for a in todo:
            qid, _, _ = ids(a)
            if no_gold(
                a
            ):  # 정답이 없으면 비교할 기준이 없음 → LLM에 묻지 않고 채점 못 함
                report["no_gold"].append(qid)
                continue
            question = a.get("question") or a.get("text") or ""
            warnings = (
                grep_warnings(a.get("gold_answer") or "", a.get("answer"), question)
                if grep
                else []
            )
            try:
                verdict, usage = judge_llm(
                    question_id=qid,
                    question=question,
                    gold=a.get("gold_answer") or "",
                    answer=a.get("answer"),
                    question_type=a.get("type"),
                    chat=chat,
                    warnings=format_for_prompt(warnings),
                    clarified_with=clarified_with(a),
                )
            except LLMFatal as e:
                report["stopped"] = f"멈춤: {e}"
                break
            except LLMUnavailable as e:
                report["skipped"].append({"id": qid, "error": str(e)[:200]})
                streak += 1
                if streak >= max_consecutive_failures:
                    report["stopped"] = (
                        f"{streak}문항 연달아 LLM 연결 실패 (서버가 멈췄을 수 있음)"
                    )
                    break
                continue
            streak = 0
            row = to_row(
                a,
                verdict,
                usage,
                model=model,
                price_in=price_in,
                price_out=price_out,
                setup=setup,
            )
            if grep:  # m2: 중간 결과는 detail에 (DB verdict.detail JSONB, data-format "DB 저장")
                row["detail"] = {
                    "grep": [w.to_dict() for w in warnings],
                    "rule": rule_detail(a),
                }
            row = apply_clarify(
                row, a
            )  # m4 되묻기 (#170): 대화로 받은 답이면 clarifyCount · clarified · missed 규칙
            if mark:
                row["detail"] = {**(row.get("detail") or {}), **mark(row, a, chat)}
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
            fp.flush()  # 중간에 멈춰도 여기까지는 남게
            report["judged"] += 1
            report["judge_failed"] += row["verdict"] is None
    return report


def summarize_m1(
    answers: list[dict],
    rows: list[dict],
    labels=None,
    slice_by: str | None = "context_type",
) -> dict:
    """m0와 같은 요약 + 판정 실패 · 채점 못 함 · 비용 · 시간.

    slice_by: 답 파일의 이 칸(예: context_type = 문단 · 표 · 이미지) 값마다 재현율 · 정밀도를 따로 낸다.
    쉬운 문항(예: 봇이 못 읽어 다 틀린 이미지 질문)이 전체 숫자를 부풀리는지 보려고. 칸이 없으면 안 냄.
    """
    keys = {row_key(a) for a in answers}
    rows = [r for r in rows if row_key(r) in keys]  # 이번 답 파일에 있는 것만
    ok = [r for r in rows if r["verdict"] is not None]
    out = summarize(ok, labels) if ok else {"n": 0}
    out["judge_failed"] = len(rows) - len(ok)
    out["not_judged"] = len(answers) - len(
        rows
    )  # 채점 못 함 (연결 실패로 건너뜀 + 정답 칸이 빔)
    judged_keys = {row_key(r) for r in rows}
    out["not_judged_no_gold"] = sum(
        1 for a in answers if row_key(a) not in judged_keys and no_gold(a)
    )
    setups = {
        json.dumps(r["m1"].get("setup"), sort_keys=True, ensure_ascii=False)
        for r in rows
    }
    out["setup"] = (
        json.loads(setups.pop()) if len(setups) == 1 else sorted(setups)
    )  # 하나여야 정상
    if labels:
        # 재현율 · 정밀도는 판정 실패까지 넣어서 다시 센다 → excluded에 "판정 실패(null)" 개수가 남음
        paired = pair_labels(rows, labels)
        out.setdefault("labels", {})["binary"] = recall_precision(paired)
        value = {row_key(a): a.get(slice_by) for a in answers} if slice_by else {}
        if any(v is not None for v in value.values()):
            groups = sorted({value.get(row_key(r)) for r, _ in paired}, key=str)
            out["labels"]["by_" + slice_by] = {
                str(g): recall_precision(
                    [(r, h) for r, h in paired if value.get(row_key(r)) == g]
                )
                for g in groups
            }
    m = [r["m1"] for r in rows]
    costs = [x["cost_usd"] for x in m if x["cost_usd"] is not None]
    out["cost"] = {
        "answers": len(m),
        "tries": sum(x["tries"] for x in m),
        "input_tokens": sum(x["input_tokens"] for x in m),
        "output_tokens": sum(x["output_tokens"] for x in m),
        "seconds_per_answer": round(sum(x["seconds"] for x in m) / len(m), 3)
        if m
        else None,
        "usd_total": round(sum(costs), 6) if costs and len(costs) == len(m) else None,
        "usd_per_answer": round(sum(costs) / len(costs), 6)
        if costs and len(costs) == len(m)
        else None,
        "models": dict(Counter(x["model"] for x in m)),
        "cached_tries": sum(x.get("cached", 0) for x in m),  # 캐시에서 꺼냄 (돈 안 씀)
    }
    details = [r["detail"] for r in rows if "detail" in r]
    if details:  # m2: grep 경고가 붙은 답 수
        kinds = [w["kind"] for d in details for w in d["grep"]]
        out["grep"] = {
            "answers": len(details),
            "with_warning": sum(1 for d in details if d["grep"]),
            "missing": kinds.count("missing"),
            "extra": kinds.count("extra"),
        }
    # (b)안: partial이 아닌데 missingPoints를 채워서 코드가 비운 답 수 (LLM 버릇이 얼마나 나오는지)
    out["cleared_missing_points"] = sum(1 for x in m if x.get("cleared_missing_points"))
    return out


def metrics_line(summary: dict) -> str | None:
    """마지막에 찍는 한 줄: 재현율 · 정밀도 [Wilson 95% 구간] · 찍기 기준선 · 라벨 출처."""
    b = summary.get("labels", {}).get("binary")
    if not b or not b.get("n"):
        return None
    ci = lambda c: f" [{c[0]:.3f}~{c[1]:.3f}]" if c else ""
    # 틀린 답이 많은 데이터는 "전부 틀림"으로 찍기만 해도 정밀도가 높게 나와서, 기준선을 옆에 같이 보여 줌
    line = (
        f"재현율 {b['recall']}{ci(b.get('recall_ci'))} ({b['recall_of']})"
        f" · 정밀도 {b['precision']}{ci(b.get('precision_ci'))} ({b['precision_of']})"
        f" · 전부 틀림으로 찍었을 때 정밀도 {b['all_wrong_precision']}"
    )
    source = summary.get("labels_source")
    if source and source != "사람 라벨":
        line += f" · ⚠️ 라벨: {source}"
    return line


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="MARKER m1 (LLM 채점만)")
    p.add_argument("--answers", type=Path, required=True)
    p.add_argument(
        "--out", type=Path, required=True, help="판정 jsonl (있으면 이어서 씀)"
    )
    p.add_argument(
        "--model", required=True, help="OpenAI 모델 이름 (팀이 정한 싼 모델)"
    )
    p.add_argument(
        "--labels", type=Path, help="사람 라벨 CSV (id, [bot,] version, label)"
    )
    p.add_argument(
        "--labels-note",
        help='라벨 출처 (예: "Claude 재판정 (임시)"). 요약과 마지막 줄에 같이 적어서 '
        "사람 라벨이 아닌 숫자를 공식 숫자로 오해하지 않게",
    )
    p.add_argument("--limit", type=int, help="앞에서부터 몇 개만")
    p.add_argument("--temperature", default="0", help="기본 0. 못 받는 모델이면 none")
    p.add_argument(
        "--price-in", type=float, help="입력 단가 USD / 100만 토큰 (주면 금액 기록)"
    )
    p.add_argument("--price-out", type=float, help="출력 단가 USD / 100만 토큰")
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="LLM 안 부르고 첫 프롬프트와 글자 수만 출력",
    )
    p.add_argument(
        "--base-url",
        help="OpenAI 호환 서버 주소 (예: 로컬 Ollama http://<주소>:11434/v1)",
    )
    p.add_argument(
        "--timeout",
        type=float,
        default=60.0,
        help="LLM 한 번 기다리는 초 (로컬 모델은 길게)",
    )
    p.add_argument(
        "--reasoning-effort",
        help="생각 단계 (예: gpt-5.4-mini는 low). temperature를 못 받는 모델용",
    )
    p.add_argument(
        "--cache",
        type=Path,
        help="LLM 답 캐시 jsonl (기본: <out>.cache.jsonl). 같은 입력이면 다시 안 부름",
    )
    p.add_argument("--no-cache", action="store_true", help="캐시를 쓰지 않음")
    p.add_argument(
        "--grep",
        action="store_true",
        help="m2: grep 경고를 프롬프트에 붙이고 규칙 판정을 detail에 남김",
    )
    a = p.parse_args(argv)

    answers = load_answers(a.answers)[: a.limit]
    if a.dry_run:

        def warn(x):
            return (
                format_for_prompt(
                    grep_warnings(
                        x.get("gold_answer") or "",
                        x.get("answer"),
                        x.get("question") or "",
                    )
                )
                if a.grep
                else ""
            )

        first = answers[0]
        msgs = build_messages(
            first.get("question") or "",
            first.get("gold_answer") or "",
            first.get("answer"),
            first.get("type"),
            warn(first),
        )
        print(msgs[0]["content"], "\n---\n", msgs[1]["content"], sep="")
        chars = sum(
            len(m["content"])
            for x in answers
            for m in build_messages(
                x.get("question") or "",
                x.get("gold_answer") or "",
                x.get("answer"),
                x.get("type"),
                warn(x),
            )
        )
        print(
            f"\n답 {len(answers)}개 · 프롬프트 글자 합 {chars:,} (한 번 채점 기준, 출력 · 다시 묻기 제외)"
        )
        return 0

    temperature = None if a.temperature.lower() == "none" else float(a.temperature)
    # 표시는 OpenAIChat.settings()와 같은 칸 + base_url. LLM 클라이언트를 만들기 전에 먼저 확인 (키 없이도 멈추게)
    setup = {
        "model": a.model,
        "temperature": temperature,
        "reasoning_effort": a.reasoning_effort,
        "base_url": a.base_url,
        "prompt": prompt_id(),
    }
    if a.grep:
        setup["grep"] = grep_id()
    try:
        check_setup(load_done(a.out), setup, a.out)
    except SetupMismatch as e:
        print(f"멈춤: {e}")
        return 2

    from dotenv import find_dotenv, load_dotenv

    load_dotenv(find_dotenv(usecwd=True))
    chat = OpenAIChat(
        a.model,
        temperature=temperature,
        reasoning_effort=a.reasoning_effort,
        base_url=a.base_url,
        timeout=a.timeout,
    )
    if not a.no_cache:
        chat = CachedChat(chat, a.cache or a.out.with_name(a.out.stem + ".cache.jsonl"))
    print(
        f"{'m2 (grep 경고)' if a.grep else 'm1'} · {a.model} · 답 {len(answers)}개 → {a.out}",
        flush=True,
    )
    report = run(
        answers,
        a.out,
        chat,
        model=a.model,
        price_in=a.price_in,
        price_out=a.price_out,
        setup=setup,
        grep=a.grep,
    )
    config = judge_config(setup, grep=a.grep)
    config_path(a.out).write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    labels = load_labels(a.labels) if a.labels else None
    summary = summarize_m1(answers, load_done(a.out), labels)
    if labels:
        summary["labels_source"] = a.labels_note or "사람 라벨"
    print(
        json.dumps(
            {"config": config, "this_run": report, "summary": summary},
            ensure_ascii=False,
            indent=2,
        )
    )
    line = metrics_line(summary)
    if line:
        print(line)
    if summary["not_judged"]:
        gold = summary["not_judged_no_gold"]
        print(
            f"⚠️ 채점 못 함 {summary['not_judged']}개 (정답 칸이 빔 {gold}개 · LLM 연결 실패 "
            f"{summary['not_judged'] - gold}개). 연결 실패는 다시 돌리면 그것만 채점해요"
        )
    if summary["judge_failed"]:
        print(
            f"⚠️ 판정 실패 {summary['judge_failed']}개 (판정 검사 두 번 걸림, 재현율 · 정밀도에서 뺌)"
        )
    print(f"저장: {a.out}")
    return 1 if report["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())
