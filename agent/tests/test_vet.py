"""탐색 질문 검증(vet.py): 봇에게 묻기 전에 '답할 수 있는 질문'만 남기는지. LLM은 가짜."""

from __future__ import annotations

import json

from agentic.harness import Harness
from agentic.rag import Library
from agentic.state import Budget, RunState, Store
from agentic.vet import answers_disagree, polarity, standalone_issue, vet
from test_agentic import PAGES, FakeChat, bot_conf, handlers, runner_for


def _exp(
    answer="14일 이내 환불 가능",
    answerable=True,
    quote="일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
):
    return {
        "answerable": answerable,
        "answer": answer,
        "points": [{"quote": quote, "chunkId": "shop-p1", "verified": True}],
    }


def test_standalone_catches_missing_context_only():
    assert standalone_issue("이 경우에도 환불돼요?") == "이 경우"
    assert standalone_issue("위 조건이면 신고해야 하나요?") == "위 조건"
    assert standalone_issue("해당 시설은 몇 dB까지 괜찮아요?") == "해당 시설"
    assert standalone_issue("일반 상품을 15일째에 환불할 수 있나요?") == ""
    assert standalone_issue("이동소음 규제지역은 누가 정해요?") == ""


def test_polarity():
    assert polarity("네, 신고해야 해요") == "yes"
    assert polarity("아니요, 환불할 수 없어요") == "no"
    assert polarity("14일 이내 환불 가능") == "yes"
    assert polarity("45dB(A) 이하예요") == ""


def test_answers_disagree_roundtrip():
    assert answers_disagree("가능", _exp()) == ""
    assert answers_disagree("14일 이내면 돼요", _exp()) == ""
    assert "30일" in answers_disagree(
        "30일 이내면 돼요", _exp()
    )  # 출제자 값이 모범 답에 없음
    assert "반대" in answers_disagree("아니요, 불가", _exp())
    assert "직접 근거" in answers_disagree("가능", _exp(answerable=False))


def test_vet_order_and_reasons():
    chat = FakeChat(handlers())
    lib = Library(PAGES, chat=chat)
    h = Harness(lib, chat, chat)
    ok = {
        "question": "정확히 14일째인데 환불돼요?",
        "intended_answer": "가능",
        "chunkId": "shop-p1",
    }
    assert vet(ok, lib, h) == ""
    n_calls = len(chat.calls)
    # ① 맥락 빠진 질문은 LLM을 부르지 않고 바로 버림
    assert "안 읽힘" in vet({**ok, "question": "이 경우에도 환불돼요?"}, lib, h)
    assert len(chat.calls) == n_calls
    # ③ 모범 답과 값이 다르면 버림
    assert "값" in vet({**ok, "intended_answer": "30일 이내 가능"}, lib, h)
    # ② 근거 쪽을 질문으로 못 찾으면 버림 (배송 쪽을 근거로 냈는데 질문은 환불)
    assert "못 찾음" in vet({**ok, "chunkId": "shop-p9"}, lib, h)


def test_explore_does_not_ask_bot_rejected_probes(fake_bot, tmp_path):
    bad = {
        "question": "이 경우에도 환불돼요?",
        "kind": "boundary",
        "intended_answer": "가능",
        "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
        "chunkId": "shop-p1",
    }
    good = {**bad, "question": "정확히 14일째인데 환불돼요?"}
    bot = fake_bot(
        [
            (200, {"answer": "네, 가능해요."}),
            (200, {"answer": "14일 미만만 가능합니다."}),
        ]
    )
    chat = FakeChat(handlers(probes=lambda u: {"probes": [bad, good]}))
    store = Store(tmp_path / "runs")
    r = runner_for(
        chat,
        store,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "14일 경계",
                "why": "경계",
            }
        ],
    )
    r.bot = bot_conf(bot.url)
    st = RunState(
        "exp-vet", "explore", r.bot, Budget(max_questions=5, max_steps=5, max_usd=5.0)
    )
    r.explore(st, [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}])
    assert st.status == "done", st.error
    asked = [i.question for i in st.items]
    assert (
        "이 경우에도 환불돼요?" not in asked and "정확히 14일째인데 환불돼요?" in asked
    )
    ev = next(e for e in store.events("exp-vet") if e["kind"] == "probes")
    assert [x["question"] for x in ev["rejected"]] == ["이 경우에도 환불돼요?"]
    assert "검증 탈락 1" in st.steps[0]["result"]
    assert json.dumps(ev, ensure_ascii=False)  # 기록은 JSON으로 저장 가능


# ── 2단계 생성(사용자 말로) · 문서 말 그대로 검사 · 넓힌 검색 (12/21) ──


def test_paraphrase_changes_only_question_and_l0_skips_llm():
    from agentic.probes import paraphrase

    p = {
        "question": "일반 상품의 환불 신청 기한은?",
        "kind": "basic",
        "intended_answer": "수령 후 14일 이내",
        "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
        "chunkId": "shop-p1",
    }
    chat = FakeChat(
        handlers(
            paraphrase=lambda u: {
                "questions": ["산 거 맘에 안 들면 며칠 안에 돌려줘야 돼요?"]
            }
        )
    )
    got = paraphrase(chat, [p], "L2")[0]
    assert got["question"] == "산 거 맘에 안 들면 며칠 안에 돌려줘야 돼요?"
    assert got["doc_question"] == p["question"] and got["level"] == "L2"
    assert got["intended_answer"] == p["intended_answer"] and got["quote"] == p["quote"]
    n = len(chat.calls)
    assert paraphrase(chat, [p], "L0")[0]["question"] == p["question"]
    assert len(chat.calls) == n  # L0은 LLM 안 부름
    bad = FakeChat(handlers(paraphrase=lambda u: {"questions": []}))
    assert (
        paraphrase(bad, [p], "L2")[0]["question"] == p["question"]
    )  # 개수 안 맞으면 원래대로


def test_vet_rejects_doc_copy_unless_l0():
    chat = FakeChat(handlers())
    lib = Library(PAGES, chat=chat)
    h = Harness(lib, chat, chat)
    quote = "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다."
    copy = {
        "question": "일반 상품은 수령 후 14일 이내에 환불할 수 있나요?",
        "intended_answer": "가능",
        "quote": quote,
        "chunkId": "shop-p1",
    }
    assert "문서 말 그대로" in vet(copy, lib, h) and copy["overlap"] >= 0.6
    assert vet({**copy, "level": "L0"}, lib, h) == ""  # 비교용 L0은 통과
    plain = {
        "question": "산 거 맘에 안 들면 며칠 안에 돌려줘야 돼요?",
        "intended_answer": "가능",
        "quote": quote,
        "chunkId": "shop-p1",
    }
    vet(plain, lib, h)
    assert plain["overlap"] < 0.6


def test_vet_finds_source_by_widened_search():
    chat = FakeChat(handlers(rewrite=lambda u: {"queries": ["불량 상품 환불 기준"]}))
    lib = Library(PAGES, chat=chat)
    h = Harness(lib, chat, chat)
    p = {
        "question": "고장난 물건 받았으면 언제까지 바꿔 줘요?",
        "intended_answer": "수령 후 30일 이내",
        "quote": "불량 상품은 수령 후 30일 이내에 환불 또는 교환할 수 있습니다.",
        "chunkId": "shop-p2",
    }
    why = vet(p, lib, h, k=1)
    assert p["found_by"] == "widened"  # 기본 검색 1쪽엔 없지만 검색어를 바꿔 찾음
    assert "값" in why  # (가짜 모범 답은 14일이라 왕복 일치에서 걸림 — 검색은 통과)
