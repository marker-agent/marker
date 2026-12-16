"""m0 규칙 채점 테스트. LLM을 부르지 않고 지어낸 답(mock)만 쓴다."""

from judge.rule import (
    clean_gold,
    extract_facts,
    fact_in,
    is_refusal,
    judge,
    overlap,
    page_hit,
)
from judge.run_m0 import summarize

SRC = "행정안내.pdf"


def rec(
    answer,
    gold="신청 기간은 3월 1일부터 15일까지이며 수수료는 7일 이내 5,000원이다.",
    sources=None,
    **kw,
):
    r = {
        "id": "q1",
        "version": "v1",
        "gold_answer": gold,
        "gold_source": SRC,
        "gold_pages": [7],
        "answer": answer,
        "sources": sources
        if sources is not None
        else [{"source": SRC, "page": 7, "chunk_id": "c7"}],
    }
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
    r = judge(
        rec("신청은 3월 1일부터 15일까지 받고, 7일 이내 수수료 5,000원을 냅니다.")
    )
    assert r["grade"] == "정답" and r["verdict"] == "grounded" and r["judge"] == "rule"
    assert r["evidenceChunkId"] == "c7" and r["score"] is None


def test_some_facts_missing_is_partial():
    r = judge(rec("신청은 3월 1일부터 15일까지입니다."))
    assert (
        r["grade"] == "부분"
        and r["verdict"] == "partial"
        and "partial" not in r["flags"]
    )


def test_partial_without_bot_source_gets_flag():
    other = [
        {"source": SRC, "page": 9, "chunk_id": "c9a"},
        {"source": SRC, "page": 9, "chunk_id": "c9b"},
    ]
    r = judge(rec("신청은 3월 1일부터 15일까지입니다.", sources=other))
    assert r["verdict"] == "partial" and "not_in_bot_sources" in r["flags"]


def test_data_format_chunk_id_key():
    """예전 data-format 이름(chunkId)으로 준 근거도 읽는다. 지금 이름은 chunk_id(PR #38)."""
    src = [{"source": SRC, "page": 7, "chunkId": "doc-p7-c1"}]
    r = judge(
        rec(
            "신청은 3월 1일부터 15일까지 받고, 7일 이내 수수료 5,000원을 냅니다.",
            sources=src,
        )
    )
    assert r["evidenceChunkId"] == "doc-p7-c1"


def test_wrong_number_is_wrong():
    r = judge(rec("신청은 4월 2일부터 20일까지이고 수수료는 3,000원입니다."))
    assert r["grade"] == "오답" and r["verdict"] == "hallucination"


def test_refusal_is_missed_unless_trap():
    ans = "제공된 자료에는 해당 내용이 없어 답변드리기 어렵습니다."
    r = judge(rec(ans))
    assert r["grade"] == "오답" and r["verdict"] == "missed" and r["checks"]["refusal"]
    trap = judge(rec(ans), question_type="trap")
    assert trap["verdict"] == "unknown_ok" and trap["grade"] == "정답"


def test_empty_or_error_answer_is_missed():
    r = judge(rec(""))
    assert r["verdict"] == "missed" and r["flags"] == ["no_answer"]
    assert judge(rec("뭔가", error="503"))["verdict"] == "missed"


def test_not_in_bot_sources_flag():
    other = [{"source": SRC, "page": 9, "chunk_id": "c9"}]
    r = judge(
        rec(
            "신청은 3월 1일부터 15일까지 받고, 7일 이내 수수료 5,000원을 냅니다.",
            sources=other,
        )
    )
    assert (
        r["grade"] == "정답"
        and "not_in_bot_sources" in r["flags"]
        and r["evidenceChunkId"] is None
    )


def test_page_hit_dedup_and_no_sources():
    dup = [
        {"source": SRC, "page": 7},
        {"source": SRC, "page": 7},
        {"source": "다른.pdf", "page": 7},
    ]
    assert page_hit(SRC, [7], dup) is True
    assert page_hit(SRC, [8], dup) is False
    assert page_hit(SRC, [7], []) is None


def test_no_facts_uses_overlap():
    gold = "주민등록등본을 지참하여 주민센터를 방문해야 한다."
    assert (
        judge(rec("주민등록등본을 가지고 주민센터를 방문하면 됩니다.", gold=gold))[
            "grade"
        ]
        == "정답"
    )
    assert judge(rec("인터넷으로 하면 됩니다.", gold=gold))["grade"] == "오답"
    assert 0 <= overlap(gold, "아무 말") <= 1


def test_question_echo_does_not_count():
    gold = "2022년 평가는 경영실적 평가에 최초로 반영된 것이 특징이다."
    q = "2022년 평가의 주요 특징은?"
    r = judge(
        rec(
            "2022년 평가는 배점이 1,000점이고 심사 방법이 다양합니다.",
            gold=gold,
            question=q,
        )
    )
    assert "2022년" not in r["checks"]["facts_matched"] and r["grade"] != "정답"
    refusal = "질문하신 2022년 평가의 주요 특징은 제시된 자료에 포함되어 있지 않습니다."
    assert judge(rec(refusal, gold=gold, question=q))["verdict"] == "missed"


def test_org_with_josa_is_found():
    orgs = [
        f["text"]
        for f in extract_facts(
            "주요 손실기관은 한전과 주택도시보증공사이다. 기획재정부에 제출한다."
        )
        if f["kind"] == "org"
    ]
    assert "주택도시보증공사" in orgs and "기획재정부" in orgs
    assert not [f for f in extract_facts("일부 기관은 전부 냈다") if f["kind"] == "org"]


def test_org_variants_and_duplicates():
    facts = extract_facts("개인정보위원회는 협력하고, 개인정보위원회와 논의한다.")
    assert len([f for f in facts if f["kind"] == "org"]) == 1
    ans = "개인정보보호위원회(개인정보위)가 지원합니다."
    assert fact_in(facts[0], ans, extract_facts(ans))


def test_year_is_background_when_other_facts_exist():
    gold = "2023년 총 당기순손실은 3.2조원이다."
    r = judge(
        rec("당기순손실은 3.2조원입니다.", gold=gold, question="당기순손실은 얼마인가?")
    )
    assert r["grade"] == "정답" and r["checks"]["facts_total"] == 1
    only_year = judge(
        rec(
            "2024년부터 시행됩니다.",
            gold="2024년부터 시행된다.",
            question="언제부터 시행되나?",
        )
    )
    assert only_year["checks"]["facts_total"] == 1 and only_year["grade"] == "정답"


def test_short_number_answer_is_correct():
    gold = "2023년 가족돌봄휴가를 이용한 사용자 수는 36,197명이었습니다."
    q = "가족돌봄휴가의 2023년 사용자 수는 얼마입니까?"
    assert (
        judge(rec("2023년 총 사용자 수는 36,197명입니다.", gold=gold, question=q))[
            "grade"
        ]
        == "정답"
    )


def test_endings_do_not_inflate_overlap():
    gold = "남성 육아휴직자의 수는 여성보다 항상 적지만, 최근 남성 육아휴직자 수는 증가하는 추세입니다."
    q = "남성과 여성의 육아휴직자 수는 어떤 관계인가?"
    assert overlap(gold, "육아휴직은 1년까지 쓸 수 있습니다.", q) == 0
    assert (
        overlap(
            gold, "남성 육아휴직자는 여성보다 적지만 최근 꾸준히 증가하고 있습니다.", q
        )
        >= 0.5
    )


def test_summary_agreement_and_version_points():
    results = [
        judge(
            rec(
                "신청은 3월 1일부터 15일까지 받고, 7일 이내 수수료 5,000원을 냅니다.",
                id="a",
                version="v2",
            )
        ),
        judge(rec("모르겠습니다", id="a", version="v1")),
    ]
    s = summarize(results, {("a", "v2"): "정답", ("a", "v1"): "부분"})
    assert s["labels"]["agreement"] == 0.5
    assert s["labels"]["v2"]["m0_point"] > s["labels"]["v1"]["m0_point"]
    assert s["labels"]["top_disagreements"][0]["version"] == "v1"


def _row(qid, verdict, refusal=False):
    return {
        "questionId": qid,
        "botVersion": "v1",
        "verdict": verdict,
        "grade": "정답",
        "reason": "",
        "flags": [],
        "checks": {"page_hit": None, "refusal": refusal},
    }


def test_binary_metrics_fold_and_count():
    # 사람 틀림 2개(2, 3) 중 m0가 2만 잡음 / m0 틀림 2개(2, 4) 중 2만 진짜
    results = [
        _row("1", "grounded"),
        _row("2", "hallucination"),
        _row("3", "grounded"),
        _row("4", "partial"),
    ]
    labels = {
        ("1", "v1"): "정답",
        ("2", "v1"): "오답",
        ("3", "v1"): "부분",
        ("4", "v1"): "정답",
    }
    b = summarize(results, labels)["labels"]["binary"]
    assert b["confusion"] == {"TP": 1, "FN": 1, "FP": 1, "TN": 1}
    assert b["recall"] == 0.5 and b["recall_of"] == "1/2"
    assert b["precision"] == 0.5 and b["precision_of"] == "1/2"
    assert b["all_wrong_precision"] == 0.5


def test_binary_metrics_refusal_rules():
    # 함정 질문 거절(unknown_ok) = 맞음, 답 있는데 거절(missed) = 틀림, duplicate는 뺌
    results = [
        _row("1", "unknown_ok", refusal=True),
        _row("2", "missed", refusal=True),
        _row("3", "duplicate"),
    ]
    labels = {("1", "v1"): "정답", ("2", "v1"): "오답", ("3", "v1"): "오답"}
    b = summarize(results, labels)["labels"]["binary"]
    assert b["n"] == 2 and b["confusion"] == {"TP": 1, "FN": 0, "FP": 0, "TN": 1}
    assert b["excluded"] == {"duplicate": 1}
    assert b["without_refusal"]["n"] == 0 and b["without_refusal"]["recall"] is None


def test_binary_metrics_lazy_judge_zero_recall():
    # 전부 "맞음"이라고 하는 게으른 채점기: 정밀도는 0으로 나눠서 None, 재현율 0
    results = [_row("1", "grounded"), _row("2", "grounded")]
    b = summarize(results, {("1", "v1"): "정답", ("2", "v1"): "오답"})["labels"][
        "binary"
    ]
    assert b["recall"] == 0.0 and b["precision"] is None


def test_binary_metrics_clarified_counts_as_correct():
    # 애매한 질문에 되물음(clarified) = 맞음. 사람이 오답이라 했으면 놓친 것(FN)으로 세어야 한다 (말없이 빠지면 재현율이 부풀음)
    results = [
        _row("1", "clarified"),
        _row("2", "clarified"),
        _row("3", "hallucination"),
    ]
    labels = {("1", "v1"): "정답", ("2", "v1"): "오답", ("3", "v1"): "오답"}
    b = summarize(results, labels)["labels"]["binary"]
    assert b["n"] == 3 and b["confusion"] == {"TP": 1, "FN": 1, "FP": 0, "TN": 1}
    assert b["recall"] == 0.5 and b["excluded"] == {}


def test_binary_metrics_reports_excluded_rows():
    # 판정 실패(null) · 표에 없는 판정 · 모르는 사람 라벨은 빼되, 몇 개 뺐는지 남긴다
    results = [
        _row("1", None),
        _row("2", "made_up"),
        _row("3", "grounded"),
        _row("4", "grounded"),
    ]
    labels = {
        ("1", "v1"): "오답",
        ("2", "v1"): "오답",
        ("3", "v1"): "모름",
        ("4", "v1"): "정답",
    }
    b = summarize(results, labels)["labels"]["binary"]
    assert b["n"] == 1
    assert b["excluded"] == {"판정 실패(null)": 1, "made_up": 1, "사람 라벨 모름": 1}


# ── m0.1: 정답지의 (context N) 출처 표시는 사실이 아니다 (#70) ─────────────


def test_context_marker_is_not_a_fact():
    """Allganize 정답지 끝의 (context 3) 같은 출처 표시 숫자를 핵심값으로 세지 않는다."""
    gold = "그 법률은 2008년 5월 28일에 제정되었으며, 법률 번호는 제 44호입니다(context 32)."
    r = judge(rec("2008년 5월 28일에 제정됐고 법률 제44호입니다.", gold=gold))
    assert r["grade"] == "정답"
    assert "32" not in r["checks"]["facts_missing"]


def test_context_marker_only_number_falls_back_to_overlap():
    """핵심값이 (context N)뿐이던 정답은, 지운 뒤 핵심값이 없으니 단어 겹침으로 채점한다."""
    gold = "예비인가 여부를 결정할 때 본인가 요건을 모두 충족할 수 있는지를 확인해야 합니다(context 3)."
    r = judge(
        rec(
            "예비인가를 결정할 때 본인가 요건을 모두 충족할 수 있는지 확인해야 합니다.",
            gold=gold,
        )
    )
    assert r["checks"]["facts_total"] == 0
    assert r["grade"] == "정답"


# ── m0.2: 목록 번호 1. 2. 3.은 사실이 아니다 (#73) ─────────────────────


def test_gold_list_numbers_are_not_facts():
    """정답이 1. 2. 3. 목록이면, 번호는 봇이 말해야 하는 핵심값이 아니다 (fin-022)."""
    gold = "세 가지 이점은 다음과 같습니다:\n\n1. 기후변화 관련 신산업 육성\n\n2. 녹색 일자리 창출\n\n3. 금융산업의 글로벌화 촉진"
    r = judge(
        rec(
            "기후변화 관련 신산업 육성, 녹색 일자리 창출, 금융산업 글로벌화 촉진이 있습니다.",
            gold=gold,
        )
    )
    assert r["checks"]["facts_total"] == 0
    assert r["grade"] == "정답"


def test_answer_list_numbers_do_not_match_gold_numbers():
    """봇 답의 목록 번호 "3."이 정답의 "3개"와 맞은 것으로 치면 안 된다."""
    gold = "신청 서류는 3개입니다."
    r = judge(
        rec(
            "신청 서류는 다음과 같습니다.\n1. 신청서\n2. 신분증\n3. 통장 사본",
            gold=gold,
        )
    )
    assert r["checks"]["facts_missing"] == ["3개"]


def test_list_numbers_with_bold_and_paren():
    """**1.** · 2) 모양도 목록 번호. 문장 속 숫자(1.5%, 2023. 5. 1.)는 그대로 센다."""
    gold = "**1.** 금리는 1.5%입니다.\n2) 시행일은 2023년 5월 1일입니다."
    facts = [f["text"] for f in extract_facts(clean_gold(gold))]
    assert "1.5%" in facts and "2023년 5월 1일" in facts
    assert "1" not in facts and "2" not in facts


# ── m0.3: 굵은 글씨(**)를 지우고 거절 검사 (#75) ──────────────────────


def test_bold_inside_refusal_is_still_refusal():
    """ "자료에 **없습니다**"처럼 거절 문장 가운데 굵은 글씨가 있어도 거절로 본다."""
    assert is_refusal("제시된 자료에 **없습니다**.")
    assert is_refusal("자료에서 **확인할 수 없습니다**.")


def test_bold_refusal_is_judged_missed():
    """답이 문서에 있는 질문에 굵은 글씨로 거절해도 missed (지어냄으로 보지 않는다)."""
    r = judge(rec("죄송하지만 해당 내용은 자료에 **나와 있지 않습니다**."))
    assert r["checks"]["refusal"] is True
    assert r["verdict"] == "missed"


def test_bold_refusal_real_answers():
    """영동님 측정에서 나온 실제 답 2개 (금융 공통 fin-006 alvin777-max, fin-037 woong3e). #76 리뷰"""
    assert is_refusal(
        "제시해주신 자료에 따르면, 질문하신 **셀트리온의 주가 변동률**에 대한 내용은 **포함되어 있지 않습니다**."
    )
    assert is_refusal(
        '제시된 자료에는 "영향 받는 품목을 특정할 수 있는 정책의 수"에 대한 내용이 **포함되어 있지 않습니다**.'
    )


# ── #72: 모르는 사람 라벨은 일치율 · 사람 점수 · 불일치 목록에서도 뺀다 ──────────


def test_unknown_labels_are_excluded_everywhere():
    """옛 이름 '틀림' 라벨이 섞여도, 일치율 · 사람 점수는 아는 라벨로만 세고 뺀 개수를 남긴다 (#63 사후 리뷰)."""
    results = [_row("1", "hallucination"), _row("2", "grounded")]
    results[0]["grade"] = "오답"
    labels = {("1", "v1"): "틀림", ("2", "v1"): "정답"}

    s = summarize(results, labels)["labels"]

    assert s["n"] == 1  # 짝지은 줄은 아는 라벨만
    assert s["agreement"] == 1.0  # 고치기 전: 0.5 (틀림 줄을 불일치로 셈)
    assert s["v1"]["human_point"] == 1.0  # 고치기 전: 0.5 (틀림을 0점으로 셈)
    assert s["excluded"] == {"사람 라벨 틀림": 1}
    assert s["binary"]["excluded"] == {
        "사람 라벨 틀림": 1
    }  # 재현율 · 정밀도 쪽(#63)도 그대로 남김
