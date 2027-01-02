"""출제 의도 카드 + ③ 채점 (12/22). LLM · 봇은 가짜, 예시는 지어낸 것 (가상 쇼핑몰 환불 규정)."""

from __future__ import annotations

from agentic import intent
from agentic.report import build_report
from agentic.review import review_reasons
from agentic.state import BAD, Budget, Item, RunState, Store
from test_agentic import FakeChat, bot_conf, direct, grade_facts, handlers, runner_for
from test_weakness import RIGHT, WRONG

BOUNDARY = {
    "action": "probe_boundary",
    "target": "shop-p1",
    "focus": "경계",
    "why": "경계",
}


def v(final, a=None, b=None, **kw):
    return {
        "verdict": final,
        "a": {"verdict": a or final},
        "b": {"verdict": b or final},
        "cause": "c",
        **kw,
    }


def test_card():
    assert intent.card(Item("S1", "q", "seed")) is None  # 의도한 답 없으면 독립 채점만
    it = Item(
        "P1",
        "q",
        "boundary",
        intended="가능",
        intended_quote="14일 이내",
        chunk_id="shop-p1",
        skill="질의 변환",
    )
    c = intent.card(it)
    assert c == {
        "skill": "질의 변환",
        "intended": "가능",
        "quote": "14일 이내",
        "chunkId": "shop-p1",
        "condition": "",
    }


def test_combine_rules():
    c = {"intended": "가능"}
    ok = intent.combine(v("grounded"), c, {"verdict": "grounded"})
    assert ok["decision"] == intent.OK and ok["verdict"] == "grounded"
    # 의도엔 맞는데 독립은 틀림 → 맞음, 독립 판정은 기록
    over = intent.combine(v("contradiction"), c, {"verdict": "grounded"})
    assert (
        over["decision"] == intent.OK
        and over["verdict"] == "grounded"
        and over["intentOverride"]
    )
    assert over["independent"]["verdict"] == "contradiction"
    assert "독립 채점 둘 다 틀림" in review_reasons(over)[0]
    # 의도와 다름 + 독립도 틀림 → 틀림 (독립 판정 그대로)
    wrong = intent.combine(v("partial"), c, {"verdict": "contradiction"})
    assert wrong["decision"] == intent.WRONG and wrong["verdict"] == "partial"
    # 의도와 다름 + 독립은 맞음 → 확인 필요 (오답 아님)
    rev = intent.combine(v("grounded"), c, {"verdict": "contradiction"})
    assert rev["decision"] == intent.REVIEW and rev["verdict"] == "grounded"
    assert "출제 의도와 다름" in review_reasons(rev)[0]


def _explore(fake_bot, tmp_path, chat, answers, rid):
    store = Store(tmp_path / "runs")
    bot = fake_bot(answers)
    r = runner_for(chat, store, [BOUNDARY])
    r.bot = bot_conf(bot.url)
    st = RunState(rid, "explore", r.bot, Budget(2, 1, 5.0))
    r.explore(st, [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}])
    return st, store


def test_intent_overrides_independent_false_alarm(fake_bot, tmp_path):
    # 독립 채점(A · B)은 틀렸다는데 출제 의도(가능)엔 맞음 → 맞음, 약점 없음
    chat = FakeChat(
        handlers(
            grade_facts=grade_facts(lambda u: False), direct_verdict=direct(["14일"])
        )
    )
    st, store = _explore(fake_bot, tmp_path, chat, [RIGHT, RIGHT], "exp-i1")
    p = next(i for i in st.items if i.origin == "boundary")
    assert p.intended == "가능" and p.verdict["decision"] == intent.OK
    assert (
        p.verdict["verdict"] == "grounded"
        and p.verdict["independent"]["verdict"] != "grounded"
    )
    assert not any(p.qid in f.items for f in st.findings)
    rep = build_report(store.load("exp-i1"))
    assert any(
        r["qid"] == p.qid for r in rep["needsReview"]
    )  # 둘 다 틀렸다고 해서 사람 확인


def test_intent_mismatch_goes_to_review_not_wrong(fake_bot, tmp_path):
    # 출제 의도 채점만 틀렸다고 함 → 확인 필요: 오답 · 약점에 안 셈
    chat = FakeChat(
        handlers(
            verdict=lambda u: {
                "verdict": "contradiction",
                "reason": "의도와 다름",
                "missingPoints": [],
            }
        )
    )
    st, store = _explore(fake_bot, tmp_path, chat, [RIGHT, RIGHT], "exp-i2")
    p = next(i for i in st.items if i.origin == "boundary")
    assert p.verdict["decision"] == intent.REVIEW and p.verdict["verdict"] == "grounded"
    assert st.findings == []
    rep = build_report(store.load("exp-i2"))
    assert rep["decisions"].get(intent.REVIEW) == 1 and rep["wrong"] == 0
    assert any("출제 의도와 다름" in w for r in rep["needsReview"] for w in r["why"])


def test_both_wrong_is_wrong_and_counted_by_skill(fake_bot, tmp_path):
    def probes(u):
        return {
            "probes": [
                {
                    "question": "정확히 14일째인데 환불돼요?",
                    "kind": "boundary",
                    "intended_answer": "가능",
                    "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
                    "chunkId": "shop-p1",
                    "persona": "",
                    "skill": "질의 변환",
                }
            ]
        }

    chat = FakeChat(handlers(probes=probes))
    st, store = _explore(fake_bot, tmp_path, chat, [RIGHT, WRONG], "exp-i3")
    p = next(i for i in st.items if i.origin == "boundary")
    assert p.skill == "질의 변환" and p.verdict["decision"] == intent.WRONG
    rep = build_report(store.load("exp-i3"))
    assert rep["bySkill"]["질의 변환"] == {"asked": 1, "wrong": 1, "review": 0}


def test_exam_seed_gold_answer_is_the_intent(fake_bot, tmp_path):
    chat = FakeChat(handlers())
    store = Store(tmp_path / "runs")
    bot = fake_bot([WRONG])
    r = runner_for(chat, store, [])
    r.bot = bot_conf(bot.url)
    st = RunState("exp-i4", "explore", r.bot, Budget(1, 0, 5.0))
    r.explore(
        st,
        [
            {
                "id": "T1",
                "text": "10일째 환불돼요?",
                "gold_answer": "네, 14일 이내라 가능",
            }
        ],
    )
    assert st.items[0].intended == "네, 14일 이내라 가능"
    assert st.items[0].verdict["intent"]["card"]["intended"] == "네, 14일 이내라 가능"


def test_trap_author_and_grader_disagree_goes_to_review(fake_bot, tmp_path):
    # '문서에 없음'으로 냈는데 채점기의 모범 답은 답이 있다고 함 (12/30 Q008 · F1-04) → 틀림이 아니라 사람 확인, 점수에서 뺌
    from agentic.metrics import compute, error_code

    q = {"qid": "Q001", "question": "일반 상품 환불은 몇 번까지 돼요?", "intended": ""}
    suite = {"suite_id": "trap", "questions": [{**q, "skill": "문서에 없음"}]}
    chat = FakeChat(
        handlers(grade_facts=grade_facts(lambda u: False), direct_verdict=direct([""]))
    )
    store = Store(tmp_path / "runs")
    bot = fake_bot([(200, {"answer": "환불 횟수는 문서에 나와 있지 않아요."})] * 2)
    r = runner_for(chat, store, [])
    r.bot = bot_conf(bot.url)
    st = r.regression(RunState("reg-t1", "regression", r.bot, Budget(1, 0, 5.0)), suite)
    got = st.items[0].verdict
    assert got["expected"]["answerable"] is True and got["keyConflict"]
    assert got["decision"] == intent.REVIEW and got["independent"]["verdict"] in BAD
    assert any("문서에 답이 없다" in w for w in review_reasons(got))
    items = store.load("reg-t1")["items"]
    m = compute(items)
    assert m["counts"]["review"] == 1 and m["counts"]["scored"] == 0
    assert error_code(items[0]) is None  # 약점 신호 · 추가 질문으로도 안 감

    # 문서에 없음이 아닌 문항은 그대로 틀림
    plain = {"suite_id": "p", "questions": [q]}
    st = r.regression(RunState("reg-t2", "regression", r.bot, Budget(1, 0, 5.0)), plain)
    assert st.items[0].verdict["decision"] == intent.WRONG


def test_trap_rule_keeps_real_fabrication_wrong():
    base = {**v("hallucination"), "decision": intent.WRONG}
    both = {**base, "expected": {"answerable": False}}
    assert intent.trap(both, "문서에 없음") == both  # 둘 다 답 없음 → 지어냄은 틀림
    good = {**v("grounded"), "decision": intent.OK, "expected": {"answerable": True}}
    assert intent.trap(good, "문서에 없음") == good
