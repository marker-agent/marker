"""server/report.py: grade 매핑 · 점수 세기 · 정렬 · 문항 상태 · 비교 (DB 없이)."""

import pytest

from server import report


def item(code="q1", verdict="grounded", **kw):
    """results_db.items() 한 줄 모양 (판정 있음이 기본)."""
    row = {
        "question_id": code,  # 질문마다 다르게 (시험지 질문 수 세기용)
        "code": code,
        "type": "short",
        "text": f"{code} 질문",
        "expected_answer": "정답",
        "turn_id": 10,
        "attempt": 1,
        "answer": "봇 답",
        "latency_ms": 1800,
        "has_verdict": True,
        "verdict": verdict,
        "judge": "llm",
        "score": None,
        "escalated": False,
        "reason": "이유",
        "flags": [] if verdict is not None else ["judge_failed"],
        "missing_points": None,
        "clarify_count": 0,
        "detail": {},
        "chunk_id": None,
        "chunk_page": None,
        "chunk_text": None,
        "document_id": None,
        "filename": None,
    }
    row.update(kw)
    return row


@pytest.mark.parametrize(
    "verdict, grade",
    [
        ("grounded", "correct"),
        ("unknown_ok", "correct"),
        ("clarified", "correct"),
        ("partial", "partial"),
        ("contradiction", "wrong"),
        ("hallucination", "wrong"),
        ("missed", "missed"),
        ("duplicate", None),
        (None, None),
    ],
)
def test_grade_mapping(verdict, grade):
    assert report.grade_of(verdict) == grade


def test_count_matches_api_md_example():
    # api.md 리포트 예: 정답 19 · 부분 3 · 오답 4 · 모름 2 · 판정 실패 2 → total 30, judged 28
    rows = [
        (True, "grounded", 17),
        (True, "unknown_ok", 2),
        (True, "partial", 3),
        (True, "contradiction", 3),
        (True, "hallucination", 1),
        (True, "missed", 2),
        (True, None, 2),
    ]
    c = report.count(rows)
    assert c["total"] == 30 and c["judged"] == 28
    assert (c["correct"], c["partial"], c["wrong"], c["missed"]) == (19, 3, 4, 2)
    assert c["correctRate"] == round(19 / 28, 4)  # 0.6786
    assert c["score"] == round((19 + 3 * 0.5) / 28, 4)  # 0.7321
    assert c["wrongRate"] == round(6 / 28, 4)  # 0.2143
    assert (c["judgeFailed"], c["notJudged"], c["excluded"]) == (2, 0, 0)


def test_count_buckets_and_total_invariant():
    rows = [
        (True, "grounded", 1),
        (True, "duplicate", 2),  # excluded
        (False, None, 3),  # 판정 줄 없음 → notJudged
        (True, None, 4),  # judge_failed
    ]
    c = report.count(rows)
    assert (c["judged"], c["excluded"], c["notJudged"], c["judgeFailed"]) == (
        1,
        2,
        3,
        4,
    )
    assert c["total"] == c["judged"] + c["excluded"] + c["notJudged"] + c["judgeFailed"]


def test_count_empty_rates_are_none():
    c = report.count([(True, None, 2)])
    assert c["judged"] == 0
    assert c["correctRate"] is None and c["score"] is None and c["wrongRate"] is None


def test_report_turns_order_wrong_missed_partial_correct_failed_no_response():
    items = [
        item(
            "q0", None, turn_id=None, has_verdict=False, attempt=None, answer=None
        ),  # 안 물음
        item("q1", "grounded"),
        item("q2", None),
        item("q3", "partial"),
        item("q4", "missed"),
        item("q5", "hallucination"),
        item("q6", "contradiction"),
        item("q7", "duplicate"),
        item("q8", None, has_verdict=False, turn_failed=True, answer=None),  # 연결 실패
        item("q9", None, has_verdict=False),  # 답은 있는데 판정 줄 없음
    ]
    turns = report.report_turns(items)
    assert len(turns) == len(items)  # 시험지의 모든 문항
    assert [(t["questionId"], t["grade"], t["state"]) for t in turns] == [
        ("q5", "wrong", "judged"),
        ("q6", "wrong", "judged"),
        ("q4", "missed", "judged"),
        ("q3", "partial", "judged"),
        ("q1", "correct", "judged"),
        ("q2", None, "failed"),
        ("q7", None, "excluded"),
        ("q9", None, "failed"),
        ("q0", None, "no_response"),
        ("q8", None, "no_response"),
    ]
    no_resp = turns[-2]
    assert no_resp["turnId"] is None and no_resp["answer"] is None
    assert no_resp["attempt"] == 1 and no_resp["cautions"] == []
    # summary와 같은 기준: 봇 응답 없음도 total에 들어가고 notJudged로 세짐
    c = report.count_items(items)
    assert c["total"] == len(items) == len(turns)
    assert (c["judged"], c["judgeFailed"], c["excluded"], c["notJudged"]) == (
        5,
        1,
        1,
        3,
    )


def test_cautions_only_warning_flags_with_notes():
    flags = ["not_in_bot_sources", "style_issue", "off_question"]
    detail = {"flagNotes": {"style_issue": "너무 짧음"}}
    assert report.cautions(flags, detail) == [
        {"code": "style_issue", "note": "너무 짧음"},
        {"code": "off_question", "note": None},
    ]
    assert report.cautions([], None) == []


def test_report_turn_fields():
    row = item(
        "q9",
        "partial",
        missing_points=["3.2조원"],
        detail={"highlights": [{"start": 1, "end": 3}]},
        chunk_id="doc1-p9-c3",
        chunk_page=9,
        chunk_text="원문",
        document_id=1,
        filename="약관.pdf",
    )
    t = report.report_turn(row)
    assert t["evidence"] == {
        "chunkId": "doc1-p9-c3",
        "documentId": 1,
        "filename": "약관.pdf",
        "page": 9,
        "text": "원문",
    }
    assert t["missingPoints"] == ["3.2조원"]
    assert t["highlights"] == [{"start": 1, "end": 3}]
    assert report.report_turn(item())["evidence"] is None
    assert report.report_turn(item())["highlights"] == []


@pytest.mark.parametrize(
    "row, status, state",
    [
        (item(turn_id=None, has_verdict=False, verdict=None), "running", "waiting"),
        (item(turn_id=None, has_verdict=False, verdict=None), "done", "failed"),
        (item(has_verdict=False, verdict=None), "running", "judging"),
        (item(has_verdict=False, verdict=None), "failed", "failed"),
        (item(verdict=None), "done", "failed"),
        (item(verdict="duplicate"), "done", "excluded"),
        (item(verdict="missed"), "done", "judged"),
    ],
)
def test_turn_state(row, status, state):
    assert report.turn_state(row, status) == state


def test_run_turn_waiting_has_nulls():
    t = report.run_turn(
        item(turn_id=None, attempt=None, has_verdict=False, verdict=None, judge=None),
        "queued",
    )
    assert t["state"] == "waiting" and t["attempt"] == 1
    assert t["judge"] is None and t["clarifyCount"] is None and t["flags"] == []


def test_changed_turns_better_worse_and_skips():
    base = [
        item("q1", "hallucination"),
        item("q2", "grounded"),
        item("q3", "contradiction"),
        item("q4", None),
        item("q5", "partial"),
    ]
    target = [
        item("q1", "grounded"),
        item("q2", "partial"),
        item("q3", "missed"),  # 오답 ↔ 모름은 둘 다 오답 → 뺌
        item("q4", "grounded"),  # 한쪽이 채점 못 함 → 뺌
        item("q5", "partial"),
    ]
    out = report.changed_turns(base, target)
    assert [(c["questionId"], c["result"]) for c in out] == [
        ("q1", "better"),
        ("q2", "worse"),
    ]
    assert out[0]["baseGrade"] == "wrong" and out[0]["targetGrade"] == "correct"


def test_compare_excluded_count():
    base = [
        item("q1", "grounded"),
        item("q2", None),  # base 채점 못 함
        item("q3", "partial"),
        item("q4", "grounded", turn_id=None, has_verdict=False),  # base 답 없음
        item("q5", "grounded"),
    ]
    target = [
        item("q1", "hallucination"),
        item("q2", "grounded"),
        item("q3", "duplicate"),  # target grade 없음
        item("q4", "grounded"),
        item("q5", "grounded"),  # 안 바뀜 → 빼지 않음
        item("q6", "grounded"),  # base에 없음
    ]
    base[3]["verdict"] = None
    assert report.compare_excluded_count(base, target) == 4  # q2 · q3 · q4 · q6


def test_compare_by_type_total_is_question_count():
    # 한쪽 문항이 attempt 2까지 있어도 total은 시험지의 질문 수
    base = [
        item("q1", "grounded", question_id=1),
        item("q2", "grounded", question_id=2),
    ]
    target = [
        item("q1", "grounded", question_id=1),
        item("q1", "grounded", question_id=1, attempt=2),
        item("q2", "grounded", question_id=2),
    ]
    assert report.compare_by_type(base, target)[0]["total"] == 2


def test_compare_by_type_wrong_includes_missed():
    base = [
        item("q1", "missed", type="trap", question_id=1),
        item("q2", "grounded", question_id=2),
    ]
    target = [
        item("q1", "unknown_ok", type="trap", question_id=1),
        item("q2", "hallucination", question_id=2),
    ]
    assert report.compare_by_type(base, target) == [
        {
            "type": "short",
            "total": 1,
            "baseCorrect": 1,
            "targetCorrect": 0,
            "baseWrong": 0,
            "targetWrong": 1,
        },
        {
            "type": "trap",
            "total": 1,
            "baseCorrect": 0,
            "targetCorrect": 1,
            "baseWrong": 1,
            "targetWrong": 0,
        },
    ]


# ---------- 에이전트 평가: 확인 필요 · 뺀 문항 · 단계 ----------


def agent_item(code, verdict="grounded", stage="regression", **detail):
    return item(code, verdict, detail={"stage": stage, "needs_review": False, **detail})


def test_only_main_exam_counts_and_review_excluded_leave_denominator():
    items = [
        agent_item("Q1"),
        agent_item("Q2", "contradiction"),
        agent_item("Q3", needs_review=True),
        agent_item("Q4", "contradiction", excluded="정답이 달라요"),
        agent_item("Q5", needs_review=True, excluded=""),  # 이유가 비어도 뺀 것
        agent_item("R1", "contradiction", stage="robust"),
        agent_item("S1", "missed", stage="explore"),
    ]
    c = report.count_items(items)
    assert (c["judged"], c["correct"], c["wrong"], c["missed"]) == (2, 1, 1, 0)
    assert c["correctRate"] == 0.5
    assert (c["needsReview"], c["excluded"], c["total"]) == (1, 2, 5)
    assert report.by_type(items)[0]["total"] == 5


def test_review_and_excluded_turns_have_no_grade():
    rows = report.report_turns(
        [
            agent_item("Q1"),
            agent_item("Q2", needs_review=True),
            agent_item("Q3", excluded="정답이 달라요"),
            agent_item("Q4", "partial"),
            agent_item("R1", "missed", stage="robust"),
        ]
    )
    assert [(r["questionId"], r["state"], r["grade"]) for r in rows] == [
        ("R1", "judged", "missed"),
        ("Q4", "judged", "partial"),
        ("Q2", "needs_review", None),
        ("Q1", "judged", "correct"),
        ("Q3", "excluded", None),
    ]
    assert rows[0]["stage"] == "robust"
    assert rows[4]["excludedReason"] == "정답이 달라요"


def test_evidence_uses_quote_when_no_chunk():
    quote = {"documentId": 1, "filename": "약관.pdf", "page": 9, "quote": "90일 이내"}
    row = report.report_turn(agent_item("Q1", evidence=[quote]))
    assert row["evidenceList"] == [quote]
    assert row["evidence"] == {
        "chunkId": None,
        "documentId": 1,
        "filename": "약관.pdf",
        "page": 9,
        "text": "90일 이내",
    }


def test_question_set_run_has_empty_agent_fields():
    row = report.run_turn(item(), "done")
    assert row["evidenceList"] == [] and row["needsReview"] is False
    assert row["stage"] is row["excludedReason"] is row["cause"] is None


def test_bot_error_counts_as_wrong():
    """봇이 답하지 못한 문항도 분모에 들어가고 오답으로 센다 (오너 결정). 표시는 flags의 no_answer."""
    error = item("q2", "missed", answer=None, flags=["no_answer"])
    c = report.count_items([item("q1"), error])
    assert (c["judged"], c["correct"], c["missed"]) == (2, 1, 1)
    assert (c["correctRate"], c["wrongRate"]) == (0.5, 0.5)
    assert report.run_turn(error, "done")["flags"] == ["no_answer"]
