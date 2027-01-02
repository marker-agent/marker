"""리포트 지표: 정확성 · 근거 충실성 · 강건성 + 질문 품질 + 오류 코드 (12/28 최종 구조 ⑧, LLM 없음).

채점이 이미 남긴 것으로만 계산한다:
    verdict          최종 판정 (grounded · unknown_ok · clarified = 맞음, partial · contradiction · hallucination · missed = 틀림)
    b.coverage       모범 답 필수 항목마다 covered · different · missing → 완전성 (필수 정보 충족률)
    b.claims         봇 답을 주장 하나씩: matches_point · supported → Supported, contradicts_* → Contradicted,
                     not_in_doc → Not Supported → 근거 충실성 (원문 근거 충족률)
    Jev가 확정한 문항은 verdict.llm.b (shadow로 같이 돌린 LLM 채점)에서 읽음

봇 점수에서 빼는 것: 감사(agentic.audit)에서 의도한 정답이 틀렸다고 나온 문항 (INVALID_TEST_CASE) · MARKER가 채점을 못 한 문항.
봇 오류(답을 못 받음)는 오답으로 세고 수를 따로 적음 (12/30 능한과 맞춤, 서버와 같은 셈법).
잴 수 없는 지표: 봇이 검색한 청크가 있어야 하는 Faithfulness · Context Precision · Context Recall (블랙박스).
"""

from __future__ import annotations

import math
import re
import statistics

from judge.numbers import extract_values, missing_values

GOOD = {"grounded", "unknown_ok", "clarified"}
REVIEW = "확인 필요"  # agentic.intent.REVIEW
SUPPORTED = {"matches_point", "supported"}
CONTRADICTED = {"contradicts_point", "contradicts_doc"}
TRAP_SKILLS = {"문서에 없음", "함정"}  # agentic.intent.TRAP_SKILLS
ROBUST = {"paraphrase", "repeat", "multiturn", "multiturn_solo"}
EXPLORE = {"boundary", "exception", "similar", "probe", "seed"}
FOLLOWUP = {"followup"}  # 약한 부분 추가 질문 (agentic.followup), 본 점수와 따로
_EXC = re.compile(r"다만|제외|예외|단서|않|아니|한하여|한함|불구하고|경우에는")
CODES = {
    "FACTUAL_ERROR": "사실 오류",
    "NUMERICAL_ERROR": "수치 오류",
    "MISSING_INFORMATION": "필수 정보 누락",
    "MISSING_EXCEPTION": "예외 · 단서 누락",
    "UNSUPPORTED_CLAIM": "근거 없는 주장",
    "FALSE_REFUSAL": "답이 있는데 거부 · 빈 답",
    "CONTEXT_LOSS": "대화 맥락 놓침",
    "INVALID_TEST_CASE": "질문 · 정답 자체 오류",
    "BOT_ERROR": "봇 호출 실패",
    "GRADING_ERROR": "채점 실패 (MARKER 쪽)",
}
NOT_MEASURABLE = [
    {
        "metric": "Faithfulness",
        "why": "봇이 실제로 검색한 청크가 있어야 함 (블랙박스에선 원문 대비 근거 충실성으로 대신)",
    },
    {"metric": "Context Precision", "why": "봇의 검색 결과 순위가 있어야 함"},
    {"metric": "Context Recall", "why": "봇의 검색 결과가 있어야 함"},
    {"metric": "Reranking", "why": "봇 내부 정보가 있어야 함"},
]


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    """95% 신뢰구간 (Wilson). 표본이 작을 때도 0 · 1 밖으로 안 나감."""
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def _rate(k: int, n: int) -> dict:
    return {
        "k": k,
        "n": n,
        "rate": round(k / n, 3) if n else None,
        "ci95": wilson(k, n),
    }


def grading(v: dict) -> dict:
    """판정에서 LLM 채점 B(coverage · claims)를 꺼냄. Jev가 확정했으면 shadow LLM 쪽."""
    b = v.get("b") or (v.get("llm") or {}).get("b") or {}
    return b if isinstance(b, dict) else {}


def claims_of(v: dict) -> dict:
    cl = grading(v).get("claims") or []
    s = sum(1 for c in cl if c.get("status") in SUPPORTED)
    c_ = sum(1 for c in cl if c.get("status") in CONTRADICTED)
    return {
        "supported": s,
        "contradicted": c_,
        "not_supported": len(cl) - s - c_,
        "total": len(cl),
    }


def completeness(v: dict) -> float | None:
    cov = grading(v).get("coverage") or []
    if not cov:
        return None
    return sum(1 for x in cov if x == "covered") / len(cov)


def is_trap(it: dict) -> bool:
    return it.get("skill") in TRAP_SKILLS


def needs_review(it: dict) -> bool:
    """③ 채점 결론이 '확인 필요' (의도한 답과는 다른데 독립 채점은 맞다고 함, agentic.intent).
    verdict에는 독립 채점의 '맞음'이 남아 있어서, 이걸 안 보면 점수에 맞음으로 섞임."""
    return (it.get("verdict") or {}).get("decision") == REVIEW


def bot_failed(it: dict) -> bool:
    """봇이 답을 못 준 문항. 답은 받았는데 MARKER가 채점을 못 한 것(error만 있음)과 다름."""
    return bool(it.get("error")) and bool(
        it.get("bot_failed", it.get("answer") is None)
    )


def error_code(
    it: dict,
    invalid: dict | None = None,
    parent_ok: bool | None = None,
    solo_ok: bool | None = None,
) -> str | None:
    """문항 하나의 오류 코드 (맞으면 None). 현상 코드이고 원인 단정은 아님 (12/28 Codex 검토):
    CONTEXT_LOSS는 같은 바뀐 질문을 한 번에 물었을 때(multiturn_solo)는 맞고 이어서 물었을 때만 틀린 경우만.
    partial인데 덧붙인 주장이 원문과 부딪히면 누락이 아니라 사실 오류."""
    if invalid and it["qid"] in invalid:
        return "INVALID_TEST_CASE"
    if it.get("error"):
        return "BOT_ERROR" if bot_failed(it) else "GRADING_ERROR"
    v = it.get("verdict") or {}
    verdict = v.get("verdict")
    if verdict in GOOD:
        return None
    if it.get("origin") == "multiturn" and parent_ok and solo_ok:
        return "CONTEXT_LOSS"
    if verdict == "missed":
        return "FALSE_REFUSAL"
    if verdict == "hallucination" or (is_trap(it) and verdict not in GOOD):
        return "UNSUPPORTED_CLAIM"
    if verdict == "partial":
        if claims_of(v)["contradicted"]:
            return "FACTUAL_ERROR"
        miss = " ".join(grading(v).get("missingPoints") or [])
        if it.get("skill") == "예외 판단" or _EXC.search(miss):
            return "MISSING_EXCEPTION"
        return "MISSING_INFORMATION"
    if verdict == "contradiction":
        ans = it.get("answer") or ""
        if extract_values(ans) and missing_values(it.get("intended") or "", ans):
            return "NUMERICAL_ERROR"
        return "FACTUAL_ERROR"
    return "FACTUAL_ERROR"


def _ok(it: dict) -> bool:
    return (it.get("verdict") or {}).get("verdict") in GOOD and not it.get("error")


def _sure_ok(it: dict) -> bool:
    return _ok(it) and not needs_review(it)


def _values(text: str) -> set:
    return {(v.amount, v.unit) for v in extract_values(text or "")}


def _same_values(a: str, b: str) -> bool:
    """반복 답의 숫자 · 금액이 서로 맞나. 한쪽이 다른 쪽을 다 담으면 같다고 봄
    (12/28 E2E R005: 같은 답에 '보험기간 90일 이내 계약 제외'를 덧붙여 90이 늘어난 것은 바뀐 게 아님)."""
    x, y = _values(a), _values(b)
    return x <= y or y <= x


def _jev(scored: list[dict]) -> dict | None:
    """Jev가 확정한 답 중 주장 분석을 한 것과 안 한 것 (근거 충실성 · 완전성의 범위).
    기록만 할 때(shadow, 기본)는 Jev가 확신한 '맞음'을 LLM이 어떻게 봤는지 (1/4에 켤 기준을 정할 자료)."""
    noted = [
        (it["qid"], v)
        for it in scored
        if (v := it.get("verdict") or {}).get("judge") == "llm"
        and (v.get("jev") or {}).get("confident")
        and "jevAgree" in v
    ]
    if noted:
        return {
            "shadow": True,
            "confident": len(noted),
            "disagree": [q for q, v in noted if not v["jevAgree"]],
        }
    got = [
        (it["qid"], v)
        for it in scored
        if (v := it.get("verdict") or {}).get("judge") == "jev"
    ]
    if not got:
        return None
    return {
        "confirmed": len(got),
        "noClaimCheck": sum(1 for _, v in got if not v.get("llm")),
        "sampled": sum(1 for _, v in got if v.get("jevSample")),
        "disagree": [q for q, v in got if v.get("jevAgree") is False],
    }


def compute(
    items: list[dict], invalid: dict | None = None, coverage: dict | None = None
) -> dict:
    """state.items(dict 목록) → 리포트 지표. invalid: 감사 결과 {qid: 이유}. coverage: 출제 설계서 덮임."""
    invalid = invalid or {}
    by_id = {it["qid"]: it for it in items}
    main = [it for it in items if it.get("origin") not in ROBUST | EXPLORE | FOLLOWUP]
    explore = [it for it in items if it.get("origin") in EXPLORE]
    follow = [it for it in items if it.get("origin") in FOLLOWUP]
    # 봇 오류는 오답. 한 번도 답을 못 받았으면(주소 · 키 문제 등) 0점이 아니라 점수 없음
    answered = any(not bot_failed(it) for it in main)
    counted = [
        it for it in main if not it.get("error") or (answered and bot_failed(it))
    ]
    live = [it for it in counted if it["qid"] not in invalid]
    review = [it["qid"] for it in live if needs_review(it)]  # 점수에 안 넣고 따로 셈
    scored = [it for it in live if not needs_review(it)]
    main_ids = {it["qid"] for it in main}
    inv_main = {
        q: w for q, w in invalid.items() if q in main_ids
    }  # 강건성 · 탐색 문항의 무효는 따로

    # 정확성 (감사 전 점수도 같이: 감사는 틀린 문항을 빼는 방향이라 점수를 올릴 수 있음)
    pre = [it for it in counted if not needs_review(it)]
    ok = [it for it in scored if _ok(it)]
    said = [it for it in scored if not it.get("error")]  # 답 내용을 재는 지표용
    answerable = [it for it in said if not is_trap(it)]
    traps = [it for it in said if is_trap(it)]
    comp = [
        c
        for it in answerable
        if (c := completeness(it.get("verdict") or {})) is not None
    ]
    accuracy = {
        "overall": _rate(len(ok), len(scored)),
        "beforeAudit": _rate(sum(1 for it in pre if _ok(it)), len(pre)),
        "completeness": round(statistics.mean(comp), 3) if comp else None,
        "completenessNote": "MARKER가 원문으로 따로 만든 모범 답의 필수 항목 중 봇 답이 같은 뜻으로 말한 비율",
        "abstention": {
            "correctAbstention": _rate(
                sum(
                    1
                    for it in traps
                    if (it["verdict"] or {}).get("verdict") == "unknown_ok"
                ),
                len(traps),
            ),
            "falseRefusal": _rate(
                sum(
                    1
                    for it in answerable
                    if (it["verdict"] or {}).get("verdict") == "missed"
                ),
                len(answerable),
            ),
        },
    }

    # 근거 충실성 (주장 단위)
    per_all = [claims_of(it.get("verdict") or {}) for it in said]
    per = [
        p for p in per_all if p["total"]
    ]  # 주장이 없는 답(거절 · 빈 답 · LLM 채점 없음)은 N/A
    tot = {
        k: sum(p[k] for p in per)
        for k in ("supported", "contradicted", "not_supported", "total")
    }
    grounded = {
        "measurable": _rate(len(per), len(per_all)),
        "claims": tot,
        "note": "Supported = 원문이 뒷받침, Contradicted = 원문과 부딪힘, Not Supported = MARKER가 찾은 원문 쪽에서 확인 못 함 (문서 전체에 없다는 증명은 아님)",
        "groundedRate": round(
            statistics.mean(p["supported"] / p["total"] for p in per), 3
        )
        if per
        else None,
        "answersWithContradiction": sum(1 for p in per if p["contradicted"]),
        "answersWithUnsupported": sum(1 for p in per if p["not_supported"]),
    }

    # 강건성
    def pair(origin: str):
        rows = []
        for it in items:
            if (
                it.get("origin") != origin
                or it.get("error")
                or it.get("parent") in invalid
                or it["qid"] in invalid
            ):
                continue
            par = by_id.get(it.get("parent"))
            if par is None or needs_review(it) or needs_review(par):
                continue
            rows.append((it, par))
        return rows

    para = pair("paraphrase")
    rep = pair("repeat")
    multi = pair("multiturn")
    solo = {
        it.get("parent"): it
        for it in items
        if it.get("origin") == "multiturn_solo" and not needs_review(it)
    }  # parent = 멀티턴 문항 qid
    robust = {
        "paraphrase": {
            **_rate(sum(1 for it, _ in para if _ok(it)), len(para)),
            "brokeOnRephrase": [it["qid"] for it, p in para if _ok(p) and not _ok(it)],
        },
        "repeat": {
            **_rate(
                sum(
                    1
                    for it, p in rep
                    if _ok(it) == _ok(p)
                    and _same_values(it.get("answer"), p.get("answer"))
                ),
                len(rep),
            ),
            "changed": [it["qid"] for it, p in rep if _ok(it) != _ok(p)],
            # 판정은 같아도 답 속 숫자 · 금액이 바뀐 문항 (반복 일관성 분모에서 빠진 이유가 보이게)
            "valuesChanged": [
                it["qid"]
                for it, p in rep
                if _ok(it) == _ok(p)
                and not _same_values(it.get("answer"), p.get("answer"))
            ],
        },
        "multiturn": {
            **_rate(sum(1 for it, _ in multi if _ok(it)), len(multi)),
            "soloCorrect": sum(
                1 for it, _ in multi if it["qid"] in solo and _ok(solo[it["qid"]])
            ),
            "contextLoss": [
                it["qid"]
                for it, p in multi
                if _ok(p) and not _ok(it) and it["qid"] in solo and _ok(solo[it["qid"]])
            ],
        },
    }

    # 유형별 · 오류 코드
    types: dict[str, list] = {}
    for it in scored:
        types.setdefault(it.get("skill") or "(없음)", []).append(it)
    by_type = {
        t: _rate(sum(1 for it in g if _ok(it)), len(g))
        for t, g in sorted(types.items())
    }
    codes: dict[str, list[str]] = {}
    for it in main + [it for it, _ in para + rep + multi] + explore + follow:
        par = by_id.get(it.get("parent") or "")
        so = solo.get(it["qid"])
        c = error_code(
            it, invalid, _sure_ok(par) if par else None, _ok(so) if so else None
        )
        if c:
            codes.setdefault(c, []).append(it["qid"])

    lat = [it.get("latency_ms") or 0 for it in items if it.get("latency_ms")]
    return {
        "counts": {
            "main": len(main),
            "scored": len(scored),
            "review": len(review),
            "invalid": len(inv_main),
            "invalidOther": len(invalid) - len(inv_main),
            "botErrors": sum(1 for it in items if bot_failed(it)),
            "gradingErrors": sum(
                1 for it in items if it.get("error") and not bot_failed(it)
            ),
            "robustness": len(para) + len(rep) + len(multi),
            "explore": len(explore),
            "followup": len(follow),
        },
        "accuracy": accuracy,
        "review": {"count": len(review), "items": review},
        "groundedness": grounded,
        "jev": _jev(scored),
        "robustness": robust,
        "questionQuality": {
            "invalidRate": _rate(
                len(inv_main), len([it for it in main if not it.get("error")])
            ),
            "invalid": invalid,
        },
        "byType": by_type,
        "errorCodes": {
            c: {"label": CODES[c], "count": len(q), "items": q}
            for c, q in sorted(codes.items())
        },
        "explore": {
            "asked": len(explore),
            "wrong": sum(1 for it in explore if not _ok(it) and not it.get("error")),
        },
        "latencyMs": {
            "median": int(statistics.median(lat)) if lat else None,
            "p90": int(sorted(lat)[int(0.9 * (len(lat) - 1))]) if lat else None,
        },
        "coverage": coverage or {},
        "notMeasurable": NOT_MEASURABLE,
    }
