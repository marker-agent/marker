"""m0 규칙 채점 테스트. LLM을 부르지 않고 지어낸 답(mock)만 쓴다."""

from judge.rule import extract_facts, fact_in, judge, overlap, page_hit
from judge.run_m0 import summarize

SRC = "행정안내.pdf"


def rec(answer, gold="신청 기간은 3월 1일부터 15일까지이며 수수료는 7일 이내 5,000원이다.", sources=None, **kw):
    r = {"id": "q1", "version": "v1", "gold_answer": gold, "gold_source": SRC, "gold_pages": [7],
         "answer": answer, "sources": sources if sources is not None else [{"source": SRC, "page": 7, "chunk_id": "c7"}]}
    r.update(kw)
    return r


def test_number_needs_same_unit_and_value():
    facts = extract_facts("7일")
    assert not fact_in(facts[0], "17일 안에", extract_facts("17일 안에"))
    assert fact_in(facts[0], "7일 안에", extract_facts("7일 안에"))


def test_number_with_comma_and_missing_unit():
    f = extract_facts("5,000원")[0]
    assert fact_in(f, "5000원", extract_facts("5000원"))
    assert fact_in(f, "수수료 5,000", extract_facts("수수료 5,000"))


def test_all_facts_present_is_correct():
    r = judge(rec("신청은 3월 1일부터 15일까지 받고, 7일 이내 수수료 5,000원을 냅니다."))
    assert r["grade"] == "정답" and r["verdict"] == "grounded" and r["judge"] == "rule"
    assert r["evidenceChunkId"] == "c7" and r["score"] is None


def test_some_facts_missing_is_partial():
    r = judge(rec("신청은 3월 1일부터 15일까지입니다."))
    assert r["grade"] == "부분" and "partial" in r["flags"]


def test_wrong_number_is_wrong():
    r = judge(rec("신청은 4월 2일부터 20일까지이고 수수료는 3,000원입니다."))
    assert r["grade"] == "오답" and r["verdict"] == "hallucination"


def test_refusal_is_wrong_unless_trap():
    ans = "제공된 자료에는 해당 내용이 없어 답변드리기 어렵습니다."
    assert judge(rec(ans))["grade"] == "오답"
    assert "refused" in judge(rec(ans))["flags"]
    trap = judge(rec(ans), question_type="trap")
    assert trap["verdict"] == "unknown_ok" and trap["grade"] == "정답"


def test_empty_or_error_answer():
    assert judge(rec(""))["flags"] == ["no_answer"]
    assert judge(rec("뭔가", error="503"))["grade"] == "오답"


def test_not_in_bot_sources_flag():
    other = [{"source": SRC, "page": 9, "chunk_id": "c9"}]
    r = judge(rec("신청은 3월 1일부터 15일까지 받고, 7일 이내 수수료 5,000원을 냅니다.", sources=other))
    assert r["grade"] == "정답" and "not_in_bot_sources" in r["flags"] and r["evidenceChunkId"] is None


def test_page_hit_dedup_and_no_sources():
    dup = [{"source": SRC, "page": 7}, {"source": SRC, "page": 7}, {"source": "다른.pdf", "page": 7}]
    assert page_hit(SRC, [7], dup) is True
    assert page_hit(SRC, [8], dup) is False
    assert page_hit(SRC, [7], []) is None


def test_no_facts_uses_overlap():
    gold = "주민등록등본을 지참하여 주민센터를 방문해야 한다."
    assert judge(rec("주민등록등본을 가지고 주민센터를 방문하면 됩니다.", gold=gold))["grade"] == "정답"
    assert judge(rec("인터넷으로 하면 됩니다.", gold=gold))["grade"] == "오답"
    assert 0 <= overlap(gold, "아무 말") <= 1


def test_question_echo_does_not_count():
    gold = "2022년 평가는 경영실적 평가에 최초로 반영된 것이 특징이다."
    q = "2022년 평가의 주요 특징은?"
    r = judge(rec("2022년 평가는 배점이 1,000점이고 심사 방법이 다양합니다.", gold=gold, question=q))
    assert "2022년" not in r["checks"]["facts_matched"] and r["grade"] != "정답"
    refusal = "질문하신 2022년 평가의 주요 특징은 제시된 자료에 포함되어 있지 않습니다."
    assert judge(rec(refusal, gold=gold, question=q))["flags"] == ["refused"]


def test_summary_agreement_and_version_points():
    results = [judge(rec("신청은 3월 1일부터 15일까지 받고, 7일 이내 수수료 5,000원을 냅니다.", id="a", version="v2")),
               judge(rec("모르겠습니다", id="a", version="v1"))]
    s = summarize(results, {("a", "v2"): "정답", ("a", "v1"): "부분"})
    assert s["labels"]["agreement"] == 0.5
    assert s["labels"]["v2"]["m0_point"] > s["labels"]["v1"]["m0_point"]
    assert s["labels"]["top_disagreements"][0]["version"] == "v1"
