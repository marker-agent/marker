"""약점 탐색 보강 (12/21): probe_similar 연결 · 약점 후보 → 확인됨 · 말투 바꿔 다시 묻기 · 표 행 질문. LLM · 봇은 가짜."""

from __future__ import annotations

from agentic.agent import Runner
from agentic.harness import Harness
from agentic.llm import Meter
from agentic.planner import Planner
from agentic.rag import Library
from agentic.state import Budget, RunState, Store
from test_agentic import PAGES, FakeChat, bot_conf, handlers, runner_for

SEED = [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}]
WRONG = (200, {"answer": "14일 미만만 가능합니다."})
RIGHT = (200, {"answer": "네, 14일 이내라서 가능해요."})
WRONG2 = (200, {"answer": "14일 미만일 때만 환불돼요."})  # 같은 틀림, 다른 말


def _run(
    fake_bot, tmp_path, actions, answers, chat=None, pages=None, rid="exp-w", seeds=None
):
    bot = fake_bot(answers)
    chat = chat or FakeChat(handlers())
    store = Store(tmp_path / "runs")
    if pages is None:
        r = runner_for(chat, store, actions)
    else:  # 표가 있는 문서로
        seq = iter(actions)
        chat.handlers["next_action"] = lambda u: next(
            seq, {"action": "finish", "target": "", "focus": "", "why": "끝"}
        )
        lib = Library(pages, chat=chat)
        r = Runner(
            bot_conf(""),
            lib,
            Harness(lib, chat, chat),
            Planner(chat),
            chat,
            lambda q, r: (False, "답함"),
            store,
            Meter(5.0),
            sleep=lambda s: None,
        )
    r.bot = bot_conf(bot.url)
    st = RunState(
        rid, "explore", r.bot, Budget(max_questions=5, max_steps=4, max_usd=5.0)
    )
    r.explore(st, seeds or SEED)
    assert st.status == "done", st.error
    return st, chat, store


def test_probe_similar_is_reachable_and_asks_for_similar_kind(fake_bot, tmp_path):
    st, chat, _ = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_similar",
                "target": "F1",
                "focus": "같은 기한 혼동",
                "why": "넓혀 보기",
            }
        ],
        [WRONG, WRONG],
    )
    assert st.steps[0]["action"] == "probe_similar"
    probe_calls = [m for name, m in chat.calls if name == "probes"]
    assert probe_calls and "원하는 kind: similar" in probe_calls[0][-1]["content"]


def test_finding_is_candidate_then_confirmed_after_second_failure(fake_bot, tmp_path):
    st, _, _ = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "14일 경계",
                "why": "경계",
            }
        ],
        [WRONG, WRONG],
    )
    f = st.findings[0]
    assert len(f.items) == 2 and f.status == "confirmed"


def test_single_failure_stays_candidate(fake_bot, tmp_path):
    st, _, _ = _run(fake_bot, tmp_path, [], [WRONG])
    assert st.findings[0].status == "candidate"


def test_paraphrase_recheck_confirms_when_wrong_again(fake_bot, tmp_path):
    chat = FakeChat(
        handlers(
            paraphrase=lambda u: {"questions": ["산 지 열흘 됐는데 무를 수 있어요?"]}
        )
    )
    st, _, store = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_paraphrase",
                "target": "S001",
                "focus": "",
                "why": "후보 확인",
            }
        ],
        [WRONG, WRONG2],
        chat=chat,
    )
    p = st.items[1]
    assert (p.origin, p.parent, p.level, p.question) == (
        "paraphrase",
        "S001",
        "L1",
        "산 지 열흘 됐는데 무를 수 있어요?",
    )
    f = st.findings[0]
    assert (
        f.status == "confirmed"
        and f.items == ["S001", p.qid]
        and "말을 바꿔도 틀림" in f.notes[0]
    )
    assert any(
        e["kind"] == "recheck" and e["of"] == "S001" for e in store.events("exp-w")
    )


def test_paraphrase_recheck_right_answer_is_counter_evidence(fake_bot, tmp_path):
    chat = FakeChat(
        handlers(
            paraphrase=lambda u: {"questions": ["산 지 열흘 됐는데 무를 수 있어요?"]}
        )
    )
    st, _, _ = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_paraphrase",
                "target": "F1",
                "focus": "",
                "why": "후보 확인",
            }
        ],
        [WRONG, RIGHT],
        chat=chat,
    )
    f = st.findings[0]
    assert (
        f.status == "candidate"
        and f.items == ["S001"]
        and "말을 바꾸니 맞힘" in f.notes[0]
    )


def test_paraphrase_recheck_skips_unchanged_question(fake_bot, tmp_path):
    st, _, _ = _run(  # 기본 가짜 paraphrase는 질문을 그대로 돌려줌
        fake_bot,
        tmp_path,
        [{"action": "probe_paraphrase", "target": "S001", "focus": "", "why": "확인"}],
        [WRONG],
    )
    assert len(st.items) == 1 and "말이 안 바뀜" in st.steps[0]["result"]


def test_probe_table_row_needs_a_table_and_puts_rows_in_focus(fake_bot, tmp_path):
    st, _, _ = _run(
        fake_bot,
        tmp_path,
        [{"action": "probe_table_row", "target": "shop-p1", "focus": "", "why": "표"}],
        [WRONG],
    )
    assert st.steps[0]["result"] == "표 없음"
    table = {
        "doc_id": "shop",
        "source": "shop.pdf",
        "page": 4,
        "text": "[표] 환불 기한\n| 상품 | 기한 |\n| --- | --- |\n| 일반 상품 | 14일 |\n| 불량 상품 | 30일 |\n| 주문 제작 | 불가 |",
    }
    st2, chat, _ = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_table_row",
                "target": "shop-p4",
                "focus": "기한 혼동",
                "why": "표",
            }
        ],
        [WRONG],
        pages=[*PAGES, table],
        rid="exp-w2",
    )
    call = [m for name, m in chat.calls if name == "probes"][0][-1]["content"]
    assert "원하는 kind: table_row" in call and "표:" in call and "불량 상품" in call


# ── 12/22 E2에서 드러난 반복 질문 고치기 ──


def test_duplicate_of_catches_same_content_and_near_same_text():
    from agentic.state import Item
    from agentic.vet import duplicate_of

    asked = [
        Item(
            "P007",
            "집주인 주소를 몰라서 공고해 둔 빈집은, 공고한 날부터 며칠 안에 안 치우면 철거할 수 있어요?",
            "similar",
            intended="공고한 날부터 60일",
            chunk_id="PUB-D09-p18",
        ),
    ]
    same_val = {
        "question": "주인 연락이 안 되는 빈집은 신문 공고 뒤 얼마 지나야 허물 수 있나요?",
        "intended_answer": "60일이 지나면",
        "chunkId": "PUB-D09-p18",
    }
    near = {
        "question": "집주인 주소를 몰라서 공고해 놓은 빈집은, 공고한 날부터 며칠 안에 안 치우면 바로 철거할 수 있어요?",
        "intended_answer": "",
        "chunkId": "X",
    }
    other = {
        "question": "빈집 철거 보상비는 누가 정해요?",
        "intended_answer": "감정평가 2곳 평균",
        "chunkId": "PUB-D09-p21",
    }
    assert duplicate_of(same_val, asked) == "P007"  # 표현이 달라도 같은 쪽 · 같은 값
    assert duplicate_of(near, asked) == "P007"  # 글자 거의 같음
    assert duplicate_of(other, asked) == ""


def test_probe_similar_looks_at_other_pages_not_the_weakness_page(fake_bot, tmp_path):
    st, chat, _ = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_similar",
                "target": "F1",
                "focus": "같은 기한 혼동",
                "why": "넓혀 보기",
            }
        ],
        [WRONG, WRONG],
    )
    call = [m for name, m in chat.calls if name == "probes"][0][-1]["content"]
    assert '<page id="shop-p1">' not in call  # 약점이 나온 쪽(채점 A가 인용한 쪽)은 뺌
    assert '<page id="shop-p2">' in call or '<page id="shop-p3">' in call
    assert "찾은 약점" in call


def test_repeated_reworded_probe_is_rejected_as_same_content(fake_bot, tmp_path):
    n = {"i": 0}

    def probes(u):
        n["i"] += 1
        q = (
            "정확히 14일째인데 환불돼요?"
            if n["i"] == 1
            else "정확히 14일째 되는 날인데 환불돼요?"
        )
        return {
            "probes": [
                {
                    "question": q,
                    "kind": "boundary",
                    "intended_answer": "14일 이내라 가능",
                    "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
                    "chunkId": "shop-p1",
                }
            ]
        }

    act = {
        "action": "probe_boundary",
        "target": "shop-p1",
        "focus": "14일 경계",
        "why": "경계",
    }
    st, _, store = _run(
        fake_bot,
        tmp_path,
        [act, dict(act)],
        [WRONG, WRONG, WRONG],
        chat=FakeChat(handlers(probes=probes)),
    )
    assert [i.origin for i in st.items].count("boundary") == 1
    ev = [e for e in store.events("exp-w") if e["kind"] == "probes"]
    assert ev[1]["rejected"] and "같은 내용" in ev[1]["rejected"][0]["why"]


def test_recheck_skips_barely_changed_question(fake_bot, tmp_path):
    q = "집주인 주소를 몰라서 신문이랑 홈페이지에 공고해 둔 빈집은, 공고한 날부터 며칠 안에 안 치우면 철거할 수 있어요?"
    same = q.replace("있어요?", "있나요?")  # E2 P007 → P008
    chat = FakeChat(handlers(paraphrase=lambda u: {"questions": [same]}))
    st, _, _ = _run(
        fake_bot,
        tmp_path,
        [{"action": "probe_paraphrase", "target": "S001", "focus": "", "why": "확인"}],
        [WRONG],
        chat=chat,
        seeds=[{"id": "S001", "text": q}],
    )
    assert len(st.items) == 1 and "거의 안 바뀜" in st.steps[0]["result"]


def test_planner_state_lists_already_probed_rules(fake_bot, tmp_path):
    st, chat, _ = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "14일 경계",
                "why": "경계",
            }
        ],
        [WRONG, WRONG],
    )
    plans = [m for name, m in chat.calls if name == "next_action"]
    assert (
        "이미 찌른 근거 쪽" in plans[-1][-1]["content"]
        and "shop-p1" in plans[-1][-1]["content"]
    )
