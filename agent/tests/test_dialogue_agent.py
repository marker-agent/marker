"""되묻기 판정을 Agent 채점에 연결 (m4, 12/22) + '조건이 다 있어요' 뒤 거절 따로 보기. LLM · 봇은 가짜, 예시는 지어낸 것."""

from __future__ import annotations

from agentic import dialogue
from agentic.agent import Runner
from agentic.harness import Harness
from agentic.llm import Meter
from agentic.planner import Planner
from agentic.rag import Library
from agentic.report import build_report
from agentic.review import review_reasons, solid
from agentic.state import Budget, RunState, Store
from connect.clarify import NO_CONDITION
from test_agentic import PAGES, FakeChat, bot_conf, expected_for, handlers

ASKS = (200, {"answer": "어떤 상품인지 알려 주시겠어요?"})
REFUSE = (200, {"answer": "답변드리기 어렵습니다."})
RIGHT = (200, {"answer": "네, 14일 이내라서 가능해요."})


def v(final, a=None, b=None, **kw):
    return {
        "verdict": final,
        "a": {"verdict": a or final},
        "b": {"verdict": b or final},
        **kw,
    }


def test_apply_rules():
    assert dialogue.apply(v("grounded"), 0, None, None)["clarifyCount"] == 0
    assert dialogue.apply(v("clarified"), 0, None, None)["verdict"] == "grounded"
    # 조건을 받고 맞게 답함 → clarified, 틀리면 그대로
    assert dialogue.apply(v("grounded"), 1, "일반 상품", {})["verdict"] == "clarified"
    assert dialogue.apply(v("partial"), 1, "일반 상품", {})["verdict"] == "partial"
    # 줄 조건이 없었는데 모범 답은 조건이 필요 없다고 봄 → 괜히 되물음, 거절이면 따로 원인
    got = dialogue.apply(
        v("missed", cause="답이 있는데 거절 · 되묻기만"),
        1,
        None,
        {"needsClarification": False},
    )
    assert (
        got["clarifyNote"] == dialogue.NEEDLESS
        and got["cause"] == dialogue.NEEDLESS_CAUSE
    )
    # 모범 답도 조건이 필요하다고 봄 → 질문이 애매했을 수 있음 (사람 확인, 약점 확정에서 뺌)
    amb = dialogue.apply(v("missed"), 1, None, {"needsClarification": True})
    assert amb["clarifyNote"] == dialogue.AMBIGUOUS and not solid(amb)
    assert "질문이 애매했을 수 있음" in review_reasons(amb)[0]


def test_from_turns():
    turns = [
        {"role": "marker", "text": "Q"},
        {"role": "bot", "text": "어떤 상품?", "clarify": True},
        {"role": "marker", "text": NO_CONDITION},
        {"role": "bot", "text": "답변드리기 어렵습니다.", "clarify": False},
    ]
    assert dialogue.from_turns(turns) == (1, "")
    turns[2]["text"] = "일반 상품"
    assert dialogue.from_turns(turns) == (1, "일반 상품")
    assert dialogue.from_turns(turns[:1]) == (0, "")


def _runner(chat, store, bot):
    chat.handlers["next_action"] = lambda u: {
        "action": "finish",
        "target": "",
        "focus": "",
        "why": "끝",
    }
    lib = Library([dict(p) for p in PAGES], chat=chat)
    return Runner(
        bot_conf(bot.url),
        lib,
        Harness(lib, chat, chat),
        Planner(chat),
        chat,
        lambda q, a: ("알려 주시겠어요" in a, "조건을 물음"),  # 가짜 되묻기 감지
        store,
        Meter(5.0),
        sleep=lambda s: None,
    )


def _refusing():
    return handlers(
        grade_facts=lambda u: {
            "refused": True,
            "asks_back": False,
            "coverage": ["missing"],
            "claims": [],
            "reason": "거절",
        },
        direct_verdict=lambda u: {
            "verdict": "missed",
            "reason": "거절",
            "evidence": "",
            "chunkId": "",
        },
    )


def test_needless_clarify_then_refusal_is_its_own_weakness(fake_bot, tmp_path):
    store = Store(tmp_path / "runs")
    bot = fake_bot([ASKS, REFUSE, ASKS, REFUSE])
    r = _runner(FakeChat(_refusing()), store, bot)
    st = RunState("exp-d", "explore", r.bot, Budget(2, 1, 5.0))
    r.explore(
        st,
        [
            {"id": "S001", "text": "일반 상품 10일째 환불돼요?"},
            {"id": "S002", "text": "일반 상품 3일째 환불돼요?"},
        ],
    )
    a = st.items[0]
    assert a.clarify_count == 1 and a.turns[2]["text"] == NO_CONDITION
    assert a.verdict["clarifyNote"] == dialogue.NEEDLESS
    assert a.verdict["cause"] == dialogue.NEEDLESS_CAUSE
    f = st.findings[0]
    assert len(st.items) == 2, [
        (i.qid, i.answer, i.verdict.get("verdict"), i.error) for i in st.items
    ]
    assert len(st.findings) == 1, [
        (x.fid, x.items, x.chunk_ids, x.notes) for x in st.findings
    ]
    assert f.kind == dialogue.NEEDLESS_CAUSE and f.status == "confirmed"
    rep = build_report(store.load("exp-d"))
    assert (
        rep["clarify"]["askedBack"] == 2 and rep["clarify"]["needlessThenNoAnswer"] == 2
    )


def test_condition_given_and_right_answer_is_clarified(fake_bot, tmp_path):
    def ambiguous(u):
        e = expected_for(u)
        e["needsClarification"] = True
        e["points"][0]["condition"] = "일반 상품"
        return e

    store = Store(tmp_path / "runs")
    bot = fake_bot([ASKS, RIGHT])
    r = _runner(FakeChat(handlers(expected_answer=ambiguous)), store, bot)
    st = RunState("exp-c", "explore", r.bot, Budget(1, 1, 5.0))
    r.explore(st, [{"id": "S001", "text": "10일째 환불돼요?"}])
    it = st.items[0]
    assert it.clarified == "일반 상품" and it.verdict["verdict"] == "clarified"
    rep = build_report(store.load("exp-c"))
    assert rep["clarify"]["clarified"] == 1 and rep["wrong"] == 0


def test_regrade_restores_clarify_count_from_turns(fake_bot, tmp_path):
    store = Store(tmp_path / "runs")
    bot = fake_bot([ASKS, REFUSE])
    chat = FakeChat(_refusing())
    r = _runner(chat, store, bot)
    st = RunState("exp-g", "explore", r.bot, Budget(1, 1, 5.0))
    r.explore(st, [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}])
    old = store.load("exp-g")
    for i in old["items"]:  # 예전 실행처럼 칸 없음
        i.pop("clarify_count", None)
    new = RunState("reg-g", "regrade", old["bot"], Budget(1, 0, 5.0))
    _runner(chat, store, bot).regrade(old, new)
    assert new.items[0].clarify_count == 1
    assert new.items[0].verdict["cause"] == dialogue.NEEDLESS_CAUSE
