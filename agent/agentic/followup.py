"""약한 부분 추가 질문 (12/28 최종 구조 ⑦): 오류 코드를 보고 다음 질문 전략을 고른다.

    약점 신호   본 시험 · 강건성 · 앞 바퀴 추가 질문에서 틀린 문항 (오류 코드 있음, 질문 오류 · 봇 오류는 뺌)
    전략        오류 코드 → 출제 유형 (STRATEGY). 예: 예외 누락 → 같은 곳의 예외 판단 사례,
                수치 오류 → 같은 규칙에 다른 숫자(계산 · 조건 적용), 바꿔 말하면 틀림 → 같은 곳을 다른 유형으로
    출제        신호 문항의 근거 쪽 ±1쪽으로 author3.author_doc (본 시험과 같은 검증: 강한 모델 다시 풀기 · 고치기 · '사용'만)
    반복        추가 질문에서 또 틀리면 그걸 신호로 한 바퀴 더 (max_rounds)
    관련 확인   새 질문의 근거 · 질문이 틀린 문항과 겹치지 않으면 버림 (related, 옆 조항으로 새는 것 막기)
본 점수와 따로 센다 (origin = followup, qid = F<바퀴>-<번호>, parent = 신호 문항).
"""

from __future__ import annotations

from prompts.fence import fence_lines

from agentic.cycle import GOOD, window
from agentic.metrics import error_code, needs_review
from agentic.vet import char2, similarity

STRATEGY = {
    "NUMERICAL_ERROR": ("같은 규칙에 다른 숫자 사례", ["계산", "조건 적용"]),
    "MISSING_EXCEPTION": ("예외 · 단서에 해당하는 사례", ["예외 판단", "조건 적용"]),
    "MISSING_INFORMATION": ("빠진 조건을 넣은 사례", ["조건 적용", "근거 연결"]),
    "FACTUAL_ERROR": ("같은 사실 다시 확인 + 틀린 전제", ["직접 확인", "전제 교정"]),
    "UNSUPPORTED_CLAIM": ("문서에 없는 것을 지어내나", ["문서에 없음", "직접 확인"]),
    "FALSE_REFUSAL": (
        "답이 있는데 거부: 같은 곳을 다른 말로",
        ["직접 확인", "조건 적용"],
    ),
    "CONTEXT_LOSS": ("조건을 바꾼 사례", ["조건 적용"]),
}
SKIP = {"INVALID_TEST_CASE", "BOT_ERROR"}
DUP_SIM = 0.6
# 새 질문이 틀린 문항과 같은 규정을 다루나 (근거끼리 또는 질문끼리 글자 겹침). 12/28 실행의 추가 질문 5개:
# 관련 있던 2개 0.50 · 0.76, 엉뚱했던 3개 0.21 이하. 표본이 작아 잠정값
RELATED = 0.35


def _doc_page(it: dict) -> tuple[str, int] | None:
    cid = it.get("chunk_id") or ""
    if "-p" not in cid:
        return None
    doc, p = cid.rsplit("-p", 1)
    return (doc, int(p)) if p.isdigit() else None


def signals(
    items: list[dict], invalid: dict | None = None, limit: int = 3
) -> list[dict]:
    """틀린 문항 → [{qid, code, doc, page, skill, question, answer, intended, quote}].
    같은 쪽은 한 번만, 앞에서부터 limit개."""
    by_id = {it["qid"]: it for it in items}
    solo = {
        it.get("parent"): it for it in items if it.get("origin") == "multiturn_solo"
    }

    def ok(x):
        return (
            x is not None
            and (x.get("verdict") or {}).get("verdict") in GOOD
            and not x.get("error")
            and not needs_review(x)
        )

    out, seen = [], set()
    for it in items:
        par = by_id.get(it.get("parent") or "")
        so = solo.get(it["qid"])
        code = error_code(it, invalid, ok(par) if par else None, ok(so) if so else None)
        if not code or code in SKIP or code not in STRATEGY:
            continue
        loc = _doc_page(it)
        if loc is None or loc in seen:
            continue
        seen.add(loc)
        out.append(
            {
                "qid": it["qid"],
                "code": code,
                "doc": loc[0],
                "page": loc[1],
                "skill": it.get("skill", ""),
                # 출제자에게 넘길 초점 (signal_focus). 12/30까지 빠져 있어서 빈칸이 나갔음
                "question": it.get("question") or "",
                "answer": it.get("answer") or "",
                "intended": it.get("intended") or "",
                "quote": it.get("intended_quote") or "",
            }
        )
        if len(out) >= limit:
            break
    return out


def signal_focus(s: dict) -> str:
    """출제자에게 넘길 초점: 챗봇이 틀린 질문 · 그 답 · 정답 · 정답 근거 (12/28: 신호 조항 옆 쪽으로 빠지는 것 막기)."""
    why, _ = STRATEGY[s["code"]]
    parts = [
        f"약점: {s['code']} → 이번 전략: {why}",
        f"챗봇이 틀린 질문: {s.get('question', '')}",
        f"챗봇 답 (| 로 시작하는 줄):\n{fence_lines(s.get('answer', ''))}",
        f"정답: {s.get('intended') or '(문서에 없음 → 모른다고 답해야 함)'}",
        f"정답 근거 원문: {s.get('quote', '')}",
    ]
    return "\n".join(parts)


def _overlap(a: str, b: str) -> float:
    """짧은 쪽 글자 2개 조각 중 다른 쪽에도 있는 비율 (0~1)."""
    x, y = set(char2(a or "")), set(char2(b or ""))
    return len(x & y) / max(min(len(x), len(y)), 1)


def related(s: dict, q: dict) -> bool:
    """새 질문 q가 신호 s와 같은 규정을 다루나. 신호에 글이 없으면 가를 수 없으니 통과."""
    if not s.get("question") and not s.get("quote"):
        return True
    quote = " / ".join(e.get("quote", "") for e in q.get("evidence") or [])
    return (
        max(
            _overlap(quote, s.get("quote", "")),
            _overlap(q["question"], s.get("question", "")),
        )
        >= RELATED
    )


def make(
    sigs: list[dict],
    by_doc: dict[str, list[dict]],
    run_one,
    asked: list[str],
    round_no: int,
    per_signal: int = 2,
    on_error=None,
    focused: bool = True,
) -> tuple[list[dict], list[dict]]:
    """신호마다 run_one(doc, pages, types, focus) (= author3.author_doc, focus = 틀린 질문 · 정답 근거) → '사용' 문항을 suite 질문으로.
    → (질문 목록, 출제 기록). asked: 이미 물은 질문 글 (겹치면 뺌)."""
    qs, log = [], []
    seen = list(asked)
    for s in sigs:
        why, types = STRATEGY[s["code"]]
        types = types[:per_signal]
        pages = window(by_doc.get(s["doc"]) or [], [s["page"]])
        rec = {
            "signal": s["qid"],
            "code": s["code"],
            "strategy": why,
            "types": types,
            "made": 0,
            "used": 0,
            "skipped": [],
            "offtopic": [],
        }
        try:
            got = run_one(s["doc"], pages, types, signal_focus(s) if focused else "")
        except Exception as e:  # noqa: BLE001
            rec["error"] = f"{type(e).__name__}: {e}"[:200]
            log.append(rec)
            if on_error and not on_error(e):
                break
            continue
        rec["made"] = sum(1 for r in got if r.get("q"))
        for r in got:
            if r.get("disposition") != "사용" or not r.get("q"):
                continue
            q = r["q"]
            if any(similarity(q["question"], x) >= DUP_SIM for x in seen):
                rec["skipped"].append(q["question"][:80])
                continue
            if focused and not related(s, q):
                rec["offtopic"].append(q["question"][:80])
                continue
            seen.append(q["question"])
            ev = q.get("evidence") or []
            qs.append(
                {
                    "qid": f"F{round_no}-{len(qs) + 1:02d}",
                    "question": q["question"],
                    "clarify_with": "",
                    "origin": "followup",
                    "intended": "" if q["type"] == "문서에 없음" else q["answer"],
                    "intended_quote": " / ".join(e.get("quote", "") for e in ev),
                    "chunk_id": (ev[0].get("chunkId") if ev else "")
                    or f"{s['doc']}-p{s['page']}",
                    "chunk_ids": list(
                        dict.fromkeys(e["chunkId"] for e in ev if e.get("chunkId"))
                    ),
                    "level": "",
                    "persona": "",
                    "skill": q["type"],
                    "doc": r["doc"],
                    "topic": "",
                    "parent": s["qid"],
                    "finding": None,
                }
            )
            rec["used"] += 1
        log.append(rec)
    return qs, log


def summary(
    items: list[dict], logs: list[list[dict]], invalid: dict | None = None
) -> dict:
    """바퀴마다 신호 · 물은 수 · 틀린 수 + 찾은 약점 (추가 질문에서 틀린 문항)."""
    invalid = invalid or {}
    fu = [it for it in items if it.get("origin") == "followup"]
    rounds = []
    for r, log in enumerate(logs, 1):
        mine = [it for it in fu if it["qid"].startswith(f"F{r}-")]
        wrong = [
            it
            for it in mine
            if not it.get("error")
            and it["qid"] not in invalid
            and (it.get("verdict") or {}).get("verdict") not in GOOD
        ]
        rounds.append(
            {
                "round": r,
                "signals": [
                    {k: x[k] for k in ("signal", "code", "strategy", "types", "used")}
                    for x in log
                ],
                "asked": len(mine),
                "wrong": len(wrong),
                "found": [
                    {
                        "qid": it["qid"],
                        "parent": it.get("parent"),
                        "skill": it.get("skill"),
                        "question": it["question"][:100],
                    }
                    for it in wrong
                ],
            }
        )
    return {
        "rounds": rounds,
        "asked": len(fu),
        "wrong": sum(r["wrong"] for r in rounds),
    }
