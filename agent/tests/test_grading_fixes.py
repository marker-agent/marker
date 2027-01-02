"""채점 고치기 (12/22 E2b 하윤 라벨에서 나온 3가지) + 다시 채점(regrade). LLM · 봇은 가짜.

1. 말만 바꿔 다시 묻는 질문은 원래 질문의 모범 답으로 채점 (Harness.share_expected)
2. 채점 A가 이유에서 '없다'고 한 말이 자기 인용 원문에 그대로 있으면 A 표를 뺌 (checks.denied_but_present)
3. 인용이 원문과 거의 그대로면 인정, 값 · 방향이 바뀌면 안 됨 (judge.expected.quote_close)

예시 문서는 지어낸 것 (가상 쇼핑몰 환불 규정 · 가상 빈집 규정).
"""

from __future__ import annotations

from agentic.agent import _clarified_from_turns
from agentic.checks import denied_but_present
from agentic.state import Budget, RunState, Store
from judge.expected import quote_close
from judge.grade import check_claims
from test_agentic import FakeChat, grade_facts, handlers, make_harness
from test_weakness import RIGHT, WRONG, _run

RULE = "시장은 위에 따른 조치 명령(개축·수리는 제외)을 받은 자가 정당한 사유 없이 그 명령을 이행하지 않을 때에는 직권으로 그 빈집을 철거할 수 있습니다."


# ── 2. A 자기모순 ─────────────────────────────────────────


def test_denied_phrase_that_is_in_the_quote_is_caught():
    reason = "문서에는 직권 철거를 할 수 있다고 되어 있고, ‘개축·수리는 제외’라는 내용은 없습니다."
    assert denied_but_present(reason, [RULE]) == ["개축·수리는 제외"]


def test_denial_check_is_narrow():
    # 따옴표 뒤 부정이 그 말에 대한 것이 아님 (공공 80 r1 T-PUB-W1-08 모양)
    other = "“탑승하지 않은 경우는 제외”되어 주차할 수 없습니다."
    assert denied_but_present(other, ["탑승하지 않은 경우는 제외"]) == []
    # 정말로 원문에 없는 말을 없다고 함 → 맞는 지적
    assert denied_but_present("‘7일 전까지’라는 내용은 없습니다.", ["7일 이내"]) == []
    # 너무 짧은 말은 안 봄 (우연히 겹치기 쉬움)
    assert denied_but_present("‘60일’은 원문에 없습니다", ["60일 이내"]) == []


def _self_contradicting_a(user):
    return {
        "verdict": "contradiction",
        "reason": "‘14일 이내’라는 내용은 원문에 없습니다.",
        "evidence": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
        "chunkId": "shop-p1",
    }


def test_harness_drops_a_vote_when_a_contradicts_its_own_quote():
    chat = FakeChat(
        handlers(
            grade_facts=grade_facts(lambda u: True),
            direct_verdict=_self_contradicting_a,
        )
    )
    h, _ = make_harness(chat)
    v = h.grade("일반 상품 10일째 환불돼요?", "네, 14일 이내라 가능해요")
    assert v["a"]["selfContradiction"] == ["14일 이내"]
    assert v["aDropped"] and v["verdict"] == "grounded"


def test_harness_keeps_wrong_when_b_also_says_wrong():
    chat = FakeChat(
        handlers(
            grade_facts=grade_facts(lambda u: False),
            direct_verdict=_self_contradicting_a,
        )
    )
    h, _ = make_harness(chat)
    v = h.grade("일반 상품 10일째 환불돼요?", "14일 미만만 돼요")
    assert v["verdict"] == "contradiction"  # A 표를 빼도 B가 틀림


# ── 3. 거의 그대로 인용 ───────────────────────────────────


def test_quote_close_accepts_small_edit_at_the_edge():
    near = "빈집에 대한 조치 명령(개축·수리는 제외)을 받은 자가 정당한 사유 없이 그 명령을 이행하지 않을 때에는 직권으로 그 빈집을 철거할 수 있습니다."
    assert quote_close(near, RULE)


def test_quote_close_rejects_changed_value_or_direction():
    page = "철거 예정일 7일 전까지 철거통지서를 송달받을 수 있도록 보내야 합니다."
    assert not quote_close(
        "철거 예정일 7일 이내에 철거통지서를 송달받을 수 있도록 보내야 합니다.", page
    )
    assert not quote_close(
        "철거 예정일 7일 전까지 철거통지서를 송달받을 수 있도록 보내야 합니다. 30일",
        page,
    )
    assert not quote_close("짧은 인용 다름", "짧은 인용 같음")


def test_check_claims_keeps_near_quote_supported():
    pages = [{"chunk_id": "e-p20", "text": RULE}]
    claims = [
        {
            "text": "다만 개축·수리는 제외됩니다.",
            "status": "supported",
            "point_id": "",
            "quote": "빈집에 대한 조치 명령(개축·수리는 제외)을 받은 자가 정당한 사유 없이 그 명령을 이행하지 않을 때에는",
            "chunkId": "e-p20",
        },
        {
            "text": "지어냄",
            "status": "supported",
            "point_id": "",
            "quote": "조치 명령을 받은 자는 30일 이내에 이의를 신청할 수 있습니다.",
            "chunkId": "e-p20",
        },
    ]
    got = check_claims(claims, pages)
    assert got[0]["status"] == "supported" and got[0]["nearQuote"]
    assert got[1]["status"] == "not_in_doc" and got[1]["downgraded"]


# ── 1. 다시 묻기는 같은 모범 답 ───────────────────────────


def test_shared_expected_is_made_once_and_marked():
    chat = FakeChat(handlers())
    h, _ = make_harness(chat)
    h.grade("일반 상품 10일째 환불돼요?", "네, 가능해요")
    made = [c[0] for c in chat.calls].count("expected_answer")
    h.share_expected("산 지 열흘 됐는데 무를 수 있어요?", "일반 상품 10일째 환불돼요?")
    v = h.grade("산 지 열흘 됐는데 무를 수 있어요?", "네, 가능해요")
    assert [c[0] for c in chat.calls].count("expected_answer") == made
    assert v["expected"]["sharedFrom"] == "일반 상품 10일째 환불돼요?"


def test_paraphrase_in_explore_uses_original_expected(fake_bot, tmp_path):
    chat = FakeChat(
        handlers(
            paraphrase=lambda u: {"questions": ["산 지 열흘 됐는데 무를 수 있어요?"]}
        )
    )
    st, _, _ = _run(
        fake_bot,
        tmp_path,
        [{"action": "probe_paraphrase", "target": "S001", "focus": "", "why": "확인"}],
        [WRONG, RIGHT],
        chat=chat,
    )
    p = st.items[1]
    assert p.verdict["expected"]["sharedFrom"] == st.items[0].question
    # 모범 답은 첫 질문에서 한 번만 만듦 (인용 확인으로 다시 묻는 것 포함해서 첫 질문 몫만)
    asked = [c for c in chat.calls if c[0] == "expected_answer"]
    assert all("산 지 열흘" not in c[1][-1]["content"] for c in asked)


def test_source_page_is_added_to_expected_pages():
    chat = FakeChat(handlers())
    h, _ = make_harness(chat)  # 검색은 1쪽만
    q = "배송은 며칠 걸려요?"
    h.set_source(q, "shop-p2")
    h.grade(q, "3일이요")
    first = next(c for c in chat.calls if c[0] == "expected_answer")
    assert 'id="shop-p2"' in first[1][-1]["content"]


def test_paraphrase_with_same_answer_reuses_original_verdict(fake_bot, tmp_path):
    chat = FakeChat(
        handlers(
            paraphrase=lambda u: {"questions": ["산 지 열흘 됐는데 무를 수 있어요?"]}
        )
    )
    st, _, _ = _run(
        fake_bot,
        tmp_path,
        [{"action": "probe_paraphrase", "target": "S001", "focus": "", "why": "확인"}],
        [WRONG, WRONG],  # 글자까지 같은 답
        chat=chat,
    )
    p = st.items[1]
    assert p.verdict["sameAnswerAs"] == "S001"
    assert p.verdict["verdict"] == st.items[0].verdict["verdict"]
    graded = [c for c in chat.calls if c[0] == "grade_facts"]
    assert len(graded) == 1  # 다시 묻기는 채점기를 안 부름
    f = st.findings[0]  # 복사한 판정은 독립 확인이 아님 → 후보 그대로
    assert f.status == "candidate" and "같은 답 반복" in f.notes[0]


def test_same_text_keeps_decimal_point():
    from agentic.agent import _same_text

    assert _same_text("▶ 60일 이상.", "▶ 60일 이상")
    assert not _same_text("1.5일", "15일")
    assert not _same_text("", "")


def test_vet_expected_and_graded_expected_are_kept_apart():
    chat = FakeChat(handlers())
    h, _ = make_harness(chat)  # 검색 1쪽
    q = "배송은 며칠 걸려요?"
    h.expected(q)  # vet: 출제 쪽 등록 전
    h.set_source(q, "shop-p2")
    h.grade(q, "3일이요")  # 채점: 출제 쪽을 넣은 모범 답을 새로 만듦
    made = [c for c in chat.calls if c[0] == "expected_answer"]
    assert 'id="shop-p2"' not in made[0][1][-1]["content"]
    assert any('id="shop-p2"' in c[1][-1]["content"] for c in made[1:])


# ── 다시 채점 ─────────────────────────────────────────────


def test_clarified_condition_from_old_turns():
    turns = [
        {"role": "marker", "text": "Q"},
        {"role": "bot", "text": "어떤 상품인가요?", "clarify": True},
        {"role": "marker", "text": "일반 상품"},
    ]
    assert _clarified_from_turns(turns) == "일반 상품"
    turns[2]["text"] = "질문에 조건이 다 있어요"
    assert _clarified_from_turns(turns) == ""
    assert _clarified_from_turns([]) == ""


def test_regrade_uses_saved_answers_and_regroups_findings(fake_bot, tmp_path):
    from test_agentic import runner_for

    st, _, store = _run(fake_bot, tmp_path, [], [WRONG])
    assert st.findings and st.items[0].verdict["verdict"] == "contradiction"
    old = store.load("exp-w")
    # 채점기가 바뀌었다고 치고: 이번엔 B · A 모두 맞다고 함 → 봇은 안 부르고 판정만 바뀜
    chat = FakeChat(
        handlers(
            grade_facts=grade_facts(lambda u: True),
            direct_verdict=lambda u: {
                "verdict": "grounded",
                "reason": "가짜",
                "evidence": "",
                "chunkId": "",
            },
        )
    )
    r = runner_for(chat, Store(tmp_path / "runs"), [])
    new = RunState("reg-1", "regrade", old["bot"], Budget(5, 0, 5.0))
    new.regraded_from = "exp-w"
    r.regrade(old, new)
    assert new.status == "done" and new.items[0].answer == old["items"][0]["answer"]
    assert new.items[0].verdict["verdict"] == "grounded" and new.findings == []
    assert not any(c[0] in ("probes", "next_action") for c in chat.calls)
    from agentic.report import compare

    cmp = compare(old, store.load("reg-1"))
    assert cmp["comparable"] and cmp["changed"] == {"S001": "contradiction → grounded"}
