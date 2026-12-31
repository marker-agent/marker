"""결과 보기(리포트 · 문항 상태 · 비교)의 계산. DB를 부르지 않는 순수 함수만 둔다 (테스트하기 쉽게).

기준은 docs/api.md "판정 칸" · "리포트" · "비교"와 docs/evaluation.md "MARKER 채점기 지표".
- grade는 verdict에서 계산한다 (DB에 저장하지 않음)
- 합계 · 비율은 저장하지 않고 띄울 때 센다 (docs/db.md)

"문항" = 질문 × attempt 하나. results_db.items()가 돌려주는 줄(dict) 하나가 문항 하나다.
줄 칸: question_id, code, type, text, expected_answer, turn_id, attempt, answer, latency_ms, turn_failed,
has_verdict, verdict, judge, score, escalated, reason, flags, missing_points, clarify_count, detail,
chunk_id, chunk_page, chunk_text, document_id, filename
"""

from __future__ import annotations

from decimal import Decimal

# api.md "판정 칸" 매핑 표. duplicate · None(판정 실패)은 grade 없음
GRADE_OF = {
    "grounded": "correct",
    "unknown_ok": "correct",
    "clarified": "correct",
    "partial": "partial",
    "contradiction": "wrong",
    "hallucination": "wrong",
    "missed": "missed",
}
GRADES = ("correct", "partial", "wrong", "missed")

# 문항 옆 "주의" 딱지 (flags 중 이것만 cautions로)
CAUTION_CODES = ("style_issue", "off_question")

# 리포트 turns 순서: 오답 → 모름 → 부분 → 확인 필요 → 정답 → 채점 못 함 · 뺀 문항
_TURN_ORDER = {"wrong": 0, "missed": 1, "partial": 2, "correct": 4, None: 5}
_REVIEW_ORDER = 3  # 확인 필요는 부분과 정답 사이

# 비교의 좋고 나쁨. wrong과 missed는 화면에서 둘 다 오답이라 같은 높이
_RANK = {"correct": 2, "partial": 1, "wrong": 0, "missed": 0}

TYPE_ORDER = ("short", "condition", "trap", "ambiguous")

RATE_DIGITS = 4


def grade_of(verdict: str | None) -> str | None:
    return GRADE_OF.get(verdict) if verdict is not None else None


# 점수에 넣는 단계. 에이전트는 본 시험 뒤에 말 바꾸기 · 추가 질문 · 탐색도 하지만 정답률은 본 시험만 센다
MAIN_STAGE = "regression"


def _detail(item: dict) -> dict:
    return item.get("detail") or {}


def stage(item: dict) -> str | None:
    """에이전트 평가의 단계 (regression · robust · followup1 …). 시험지로 한 평가는 None."""
    return _detail(item).get("stage")


def in_main(item: dict) -> bool:
    return stage(item) in (None, MAIN_STAGE)


def needs_review(item: dict) -> bool:
    return bool(_detail(item).get("needs_review"))


def excluded_reason(item: dict) -> str | None:
    """시험이 끝난 뒤 질문 · 정답이 잘못된 것으로 나와 점수에서 뺀 이유. 안 뺐으면 None."""
    return _detail(item).get("excluded")


def item_grade(item: dict) -> str | None:
    """화면에 줄 grade. 확인 필요 · 점수에서 뺀 문항은 맞음 · 틀림을 말하지 않는다."""
    if needs_review(item) or excluded_reason(item) is not None:
        return None
    return grade_of(item["verdict"])


def bucket(
    has_verdict: bool,
    verdict: str | None,
    review: bool = False,
    excluded: bool = False,
) -> str:
    """문항 하나가 summary의 어느 칸에 세지는지.

    - 판정 줄이 없음(연결 실패 · 아직 채점 안 함) → notJudged
    - 판정 줄은 있는데 verdict가 NULL(판정 검사에 두 번 걸림) → judgeFailed
    - duplicate · 나중에 뺀 문항 → excluded
    - 확인 필요 → needsReview
    - 나머지 → grade (correct · partial · wrong · missed)
    """
    if not has_verdict:
        return "notJudged"
    if excluded:
        return "excluded"
    if verdict is None:
        return "judgeFailed"
    g = grade_of(verdict)
    if g is None:
        return "excluded"
    return "needsReview" if review else g


def _rate(n: int, d: int) -> float | None:
    return round(n / d, RATE_DIGITS) if d else None


def count(rows) -> dict:
    """(has_verdict, verdict, n[, review, excluded]) 묶음들 → 개수와 비율.

    judged = correct + partial + wrong + missed,
    total = judged + needsReview + judgeFailed + notJudged + excluded.
    correctRate = correct ÷ judged, score = (correct + partial × 0.5) ÷ judged,
    wrongRate = (wrong + missed) ÷ judged. judged가 0이면 비율은 None.
    """
    c = dict.fromkeys(
        ("correct", "partial", "wrong", "missed", "judgeFailed", "notJudged"), 0
    )
    c["excluded"] = c["needsReview"] = 0
    for has_verdict, verdict, n, *marks in rows:
        c[bucket(has_verdict, verdict, *marks)] += n
    judged = sum(c[g] for g in GRADES)
    total = judged + sum(
        c[k] for k in ("needsReview", "judgeFailed", "notJudged", "excluded")
    )
    return {
        "total": total,
        "judged": judged,
        "correct": c["correct"],
        "partial": c["partial"],
        "wrong": c["wrong"],
        "missed": c["missed"],
        "correctRate": _rate(c["correct"], judged),
        "score": _rate(c["correct"] + c["partial"] * 0.5, judged),
        "wrongRate": _rate(c["wrong"] + c["missed"], judged),
        "needsReview": c["needsReview"],
        "judgeFailed": c["judgeFailed"],
        "notJudged": c["notJudged"],
        "excluded": c["excluded"],
    }


def count_items(items: list[dict]) -> dict:
    """본 시험 문항만 센다."""
    return count(
        (
            i["has_verdict"],
            i["verdict"],
            1,
            needs_review(i),
            excluded_reason(i) is not None,
        )
        for i in items
        if in_main(i)
    )


def _type_key(t: str) -> tuple:
    return (TYPE_ORDER.index(t) if t in TYPE_ORDER else len(TYPE_ORDER), t)


def by_type(items: list[dict]) -> list[dict]:
    """질문 종류별 total · correct · partial · wrong · missed (있는 종류만, short → condition → trap → ambiguous)."""
    out = []
    for t in sorted({i["type"] for i in items if in_main(i)}, key=_type_key):
        c = count_items([i for i in items if i["type"] == t])
        out.append({"type": t, **{k: c[k] for k in ("total", *GRADES)}})
    return out


def cautions(flags, detail) -> list[dict]:
    """flags 중 경고 딱지만, 이유(detail.flagNotes)와 함께. 이유가 없으면 note는 None."""
    notes = (detail or {}).get("flagNotes") or {}
    if not isinstance(notes, dict):
        notes = {}
    return [
        {"code": f, "note": notes.get(f)} for f in (flags or []) if f in CAUTION_CODES
    ]


def highlights(detail) -> list[dict]:
    """형광펜 위치. detail.highlights가 있으면 그것, 없으면 [] (지금 채점기는 늘 [])."""
    value = (detail or {}).get("highlights")
    return list(value) if isinstance(value, list) else []


def evidence(item: dict) -> dict | None:
    """판정 근거 MARKER 조각 (verdict.evidence_chunk_id → chunk · document). 없으면 None.

    에이전트의 근거 문장이 조각 둘에 걸치면 조각 번호가 없다. 그때는 문장을 그대로 준다.
    """
    if item.get("chunk_id") is None:
        first = next(iter(evidence_list(item)), None)
        if first is None:
            return None
        return {
            "chunkId": None,
            **{k: first[k] for k in ("documentId", "filename", "page")},
            "text": first["quote"],
        }
    return {
        "chunkId": item["chunk_id"],
        "documentId": item["document_id"],
        "filename": item["filename"],
        "page": item["chunk_page"],
        "text": item["chunk_text"],
    }


def evidence_list(item: dict) -> list[dict]:
    """에이전트가 준 근거 전부 [{documentId, filename, page, quote}], 최대 5개. 없으면 []."""
    return list(_detail(item).get("evidence") or [])


def agent_fields(item: dict) -> dict:
    """에이전트 평가에서만 채워지는 칸 (리포트 · 문항 상세 · 진행 목록에 같이 붙음)."""
    return {
        "evidenceList": evidence_list(item),
        "stage": stage(item),
        "needsReview": needs_review(item),
        "excludedReason": excluded_reason(item),
        "cause": _detail(item).get("cause"),
    }


def report_state(item: dict) -> str:
    """리포트 문항의 상태.

    - judged: 채점함 (grade 있음)
    - failed: 봇은 답했는데 채점 못 함 (판정 검사에 두 번 걸림 · 판정 줄 없음)
    - excluded: 점수에서 뺌 (duplicate · 나중에 뺀 문항)
    - needs_review: 채점이 엇갈려 사람이 봐야 함
    - no_response: 봇 응답 없음 (답 줄이 없음 = 안 물음 · 연결 실패, 또는 답 줄에 에러만 있고 판정 없음)
    """
    if not item["has_verdict"]:
        if item["turn_id"] is None or item.get("turn_failed"):
            return "no_response"
        return "failed"
    return verdict_state(item)


def verdict_state(item: dict) -> str:
    """판정 줄이 있는 문항의 상태: judged · needs_review · excluded · failed."""
    states = {"needsReview": "needs_review", "judgeFailed": "failed"}
    b = bucket(
        True, item["verdict"], needs_review(item), excluded_reason(item) is not None
    )
    return "judged" if b in GRADES else states.get(b, b)


def report_turn(item: dict) -> dict:
    """리포트 turns 한 줄. 봇 응답이 없는 문항은 turnId · answer · 판정 칸이 null."""
    return {
        "turnId": item["turn_id"],
        "questionId": item["code"],
        "attempt": item["attempt"] or 1,
        "type": item["type"],
        "question": item["text"],
        "state": report_state(item),
        "answer": item["answer"],
        "grade": item_grade(item),
        "verdict": item["verdict"],
        "reason": item["reason"],
        "highlights": highlights(item["detail"]),
        "expectedAnswer": item["expected_answer"],
        "evidence": evidence(item),
        "missingPoints": list(item["missing_points"] or []),
        "clarifyCount": item["clarify_count"] or 0,
        "cautions": cautions(item["flags"], item["detail"]),
        **agent_fields(item),
    }


def _turn_order(row: dict) -> int:
    if row["state"] == "no_response":
        return _TURN_ORDER[None] + 1
    if row["state"] == "needs_review":
        return _REVIEW_ORDER
    return _TURN_ORDER.get(row["grade"], _TURN_ORDER[None])


def sort_turns(rows: list[dict]) -> list[dict]:
    """오답 → 모름 → 부분 → 확인 필요 → 정답 → 채점 못 함 · 뺀 문항 → 봇 응답 없음. 같은 칸 안에서는 원래(시험지) 순서."""
    return sorted(rows, key=_turn_order)


def report_turns(items: list[dict]) -> list[dict]:
    """시험지의 모든 문항을 정렬해서 (봇 응답이 없는 문항도 state no_response로 넣음)."""
    return sort_turns([report_turn(i) for i in items])


def to_float(value) -> float | None:
    if value is None:
        return None
    return float(value) if isinstance(value, Decimal) else value


def duration_sec(started_at, finished_at) -> int | None:
    if started_at is None or finished_at is None:
        return None
    return max(0, round((finished_at - started_at).total_seconds()))


def iso(t):
    return t.isoformat() if t is not None else None


# ---------- GET /api/runs/{runId}/turns ----------

_RUNNING = ("queued", "running")


def turn_state(item: dict, judge_status: str | None) -> str:
    """질문마다 지금 상태 (api.md "질문마다 지금 상태").

    시험지로 한 평가는 끝날 때 한 번에 저장해서, 도는 동안에는 답도 판정도 없다 → waiting.
    에이전트 평가는 질문이 끝날 때마다 한 줄씩 늘어난다 (아직 안 물은 질문은 목록에 없음).
    """
    if not item["has_verdict"]:
        if item["turn_id"] is None:
            return "waiting" if judge_status in _RUNNING else "failed"
        return "judging" if judge_status in _RUNNING else "failed"
    return verdict_state(item)


def run_turn(item: dict, judge_status: str | None) -> dict:
    ev = evidence(item)
    has = item["has_verdict"]
    return {
        "questionId": item["code"],
        "attempt": item["attempt"] or 1,
        "turnId": item["turn_id"],
        "type": item["type"],
        "question": item["text"],
        "state": turn_state(item, judge_status),
        "grade": item_grade(item),
        "verdict": item["verdict"],
        "evidence": (
            None
            if ev is None
            else {k: ev[k] for k in ("documentId", "filename", "page")}
        ),
        "judge": item["judge"] if has else None,
        "score": item["score"] if has else None,
        "escalated": item["escalated"] if has else None,
        "clarifyCount": item["clarify_count"] if has else None,
        "flags": list(item["flags"] or []) if has else [],
        "cautions": cautions(item["flags"], item["detail"]) if has else [],
        "latencyMs": item["latency_ms"],
        **agent_fields(item),
    }


# ---------- GET /api/compare ----------


def compare_side(head: dict, counts: dict) -> dict:
    return {
        "judgeRunId": head["judge_run_id"],
        "botVersion": head["bot_version"],
        "markerVersion": head["marker_version"],
        "startedAt": iso(head["started_at"]),
        "judged": counts["judged"],
        "correctRate": counts["correctRate"],
        "score": counts["score"],
        **{g: counts[g] for g in GRADES},
    }


def compare_by_type(base: list[dict], target: list[dict]) -> list[dict]:
    """종류별 정답 · 오답(wrong + missed) 수. total은 시험지의 그 종류 질문 수 (같은 시험지라 두 쪽이 같음)."""
    out = []
    types = {i["type"] for i in base} | {i["type"] for i in target}
    for t in sorted(types, key=_type_key):
        b = count_items([i for i in base if i["type"] == t])
        g = count_items([i for i in target if i["type"] == t])
        out.append(
            {
                "type": t,
                "total": len(
                    {i["question_id"] for i in (*base, *target) if i["type"] == t}
                ),
                "baseCorrect": b["correct"],
                "targetCorrect": g["correct"],
                "baseWrong": b["wrong"] + b["missed"],
                "targetWrong": g["wrong"] + g["missed"],
            }
        )
    return out


def changed_turns(base: list[dict], target: list[dict]) -> list[dict]:
    """두 채점에서 결과가 좋아지거나 나빠진 문항 (질문 코드 · attempt로 짝지음).

    둘 다 grade가 있고 높이(_RANK)가 다를 때만 넣는다. wrong ↔ missed는 화면에서 둘 다 오답이라 뺀다.
    순서는 시험지 순서.
    """
    target_by_key = {(i["code"], i["attempt"] or 1): i for i in target}
    out = []
    for b in base:
        t = target_by_key.get((b["code"], b["attempt"] or 1))
        if t is None:
            continue
        bg, tg = item_grade(b), item_grade(t)
        if bg is None or tg is None or _RANK[bg] == _RANK[tg]:
            continue
        out.append(
            {
                "questionId": b["code"],
                "question": b["text"],
                "baseGrade": bg,
                "targetGrade": tg,
                "baseVerdict": b["verdict"],
                "targetVerdict": t["verdict"],
                "result": "better" if _RANK[tg] > _RANK[bg] else "worse",
            }
        )
    return out


def compare_excluded_count(base: list[dict], target: list[dict]) -> int:
    """비교에서 뺀 문항 수: 한쪽이라도 채점 못 했거나(grade 없음) 한쪽에 문항이 없는 것.

    문항은 질문 코드 · attempt로 짝짓는다. 둘 다 grade가 있으면 바뀌지 않았어도 빼지 않은 것으로 센다.
    """

    def grades(items):
        return {(i["code"], i["attempt"] or 1): item_grade(i) for i in items}

    b, t = grades(base), grades(target)
    return sum(1 for k in b.keys() | t.keys() if b.get(k) is None or t.get(k) is None)
