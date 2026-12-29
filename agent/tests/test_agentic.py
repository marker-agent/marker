"""MARKER Agent (실험) 테스트. 진짜 LLM · 봇 · 임베딩 없이: 가짜 LLM(스키마 이름으로 답을 고름) + 가짜 봇 서버.

예시 문서 · 질문은 지어낸 것 (가상 쇼핑몰 환불 규정).
"""

import json
from pathlib import Path

import pytest
from agentic.agent import Runner
from agentic.checks import direction_clash
from agentic.harness import Harness
from agentic.jev import JevDecider
from agentic.llm import BudgetExceeded, Meter, Metered
from agentic.mcp_server import Tools
from agentic.planner import Planner
from agentic.probes import make_probes
from agentic.rag import Library
from agentic.report import build_report, compare
from agentic.runtime import Runtime
from agentic.state import Budget, RunState, Store
from judge.llm import Reply

P1 = "제3조(환불) ① 일반 상품은 수령 후 14일 이내에 환불할 수 있습니다. ② 주문 제작 상품은 단순 변심으로 환불할 수 없습니다. 불량 상품은 별표 2에 따릅니다."
P2 = "별표 2 불량 상품 환불 기준: 불량 상품은 수령 후 30일 이내에 환불 또는 교환할 수 있습니다."
P3 = "배송 안내: 주문 후 3일 안에 출고합니다. 도서 산간 지역은 2일이 더 걸릴 수 있습니다."
PAGES = [
    {"doc_id": "shop", "source": "shop.pdf", "page": 1, "text": P1},
    {"doc_id": "shop", "source": "shop.pdf", "page": 2, "text": P2},
    {"doc_id": "shop", "source": "shop.pdf", "page": 3, "text": P3},
]


class FakeChat:
    """스키마 이름 → 답 만드는 함수. 부른 기록을 남긴다."""

    model = "gpt-5.4-mini"

    def __init__(self, handlers):
        self.handlers, self.calls = handlers, []

    def __call__(self, messages, fmt):
        name = (
            fmt["json_schema"]["name"]
            if fmt.get("type") == "json_schema"
            else fmt.get("type")
        )
        self.calls.append((name, messages))
        user = messages[-1]["content"]
        out = self.handlers[name](
            user if isinstance(user, str) else json.dumps(user, ensure_ascii=False)
        )
        return Reply(json.dumps(out, ensure_ascii=False), 1000, 200)


def expected_for(user):
    return {
        "answerable": True,
        "needsClarification": False,
        "answer": "14일 이내 환불 가능",
        "points": [
            {
                "text": "일반 상품은 14일 이내 환불",
                "condition": "",
                "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
                "chunkId": "shop-p1",
                "essential": True,
                "answers_question": True,
                "basis": "direct",
            }
        ],
        "note": "",
    }


def grade_facts(covered):
    def f(user):
        return {
            "refused": False,
            "asks_back": False,
            "coverage": ["covered" if covered(user) else "different"],
            "claims": [],
            "reason": "가짜",
        }

    return f


def direct(bad_words):
    def f(user):
        ans = user.split("<bot_answer>")[1].split("</bot_answer>")[0]
        bad = any(w in ans for w in bad_words)
        return {
            "verdict": "contradiction" if bad else "grounded",
            "reason": "가짜",
            "evidence": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
            "chunkId": "shop-p1",
        }

    return f


def intent_judge(bad_words):
    def f(user):
        ans = user.split("<bot_answer>")[1].split("</bot_answer>")[0]
        bad = any(w in ans for w in bad_words)
        return {
            "verdict": "contradiction" if bad else "grounded",
            "reason": "가짜 의도 채점",
            "missingPoints": [],
        }

    return f


def handlers(**over):
    h = {
        "expected_answer": expected_for,
        "grade_facts": grade_facts(lambda u: "14일 미만" not in u),
        "direct_verdict": direct(["14일 미만"]),
        # ③ 의도 채점 (judge.llm 스키마 이름 verdict): 의도한 답 기준, 기본은 직접 채점 가짜와 같은 기준
        "verdict": intent_judge(["14일 미만"]),
        "rewrite": lambda u: {"queries": ["환불 기한", "수령 후 환불"]},
        # 2단계(사용자 말로 바꾸기): 기본은 그대로 돌려줌
        "paraphrase": lambda u: {
            "questions": [
                ln.split("- question: ", 1)[1]
                for ln in u.splitlines()
                if ln.startswith("- question: ")
            ]
        },
        "clarify_check": lambda u: {"asks_condition": False, "reason": "답함"},
        "probes": lambda u: {
            "probes": [
                {
                    "question": "정확히 14일째인데 환불돼요?",
                    "kind": "boundary",
                    "intended_answer": "가능",
                    "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
                    "chunkId": "shop-p1",
                },
                {
                    "question": "지어낸 근거 질문",
                    "kind": "boundary",
                    "intended_answer": "?",
                    "quote": "이런 문장은 원문에 없음",
                    "chunkId": "shop-p1",
                },
            ]
        },
    }
    h.update(over)
    return h


# ── 코드 검사 · 검색 ──────────────────────────────────────


def test_direction_clash_finds_opposite_deadline_and_ignores_same_direction():
    q = ["공연 개시 14일 전까지 재해대처계획을 신고해야 합니다"]
    assert direction_clash("▶ 네 · 1,000명 이상 · 14일 이내", q)
    assert direction_clash("공연 14일 전까지 신고하세요", q) == []
    assert direction_clash("14일 이내", ["수령 후 14일 이내에 환불"]) == []
    assert (
        direction_clash("1,000명 이상", ["1천명 이하"]) == []
    )  # 기간 단위만 봄 (헛경보 막기)


def test_recursive_retrieval_follows_reference_to_the_page_that_defines_it():
    lib = Library(PAGES)
    assert lib.references(P1) == ["제3조", "별표2"]
    got = lib.follow_references({"chunk_id": "shop-p1", **PAGES[0]})
    assert [(g["ref"], g["chunk_id"]) for g in got] == [("별표2", "shop-p2")]


def test_adaptive_widens_only_when_not_enough():
    chat = FakeChat(handlers())
    lib = Library(PAGES, chat=chat)
    _, widened = lib.adaptive("환불", enough=lambda ps: True)
    assert widened is False and not chat.calls
    pages, widened = lib.adaptive("환불", enough=lambda ps: False)
    assert widened and [c[0] for c in chat.calls] == ["rewrite"] and pages


def test_host_page_text_is_appended_and_searchable():
    lib = Library(PAGES)
    old_index = lib.index
    lib.add_text("shop", 3, "그림 속 표: 제주 지역 배송비 5,000원")
    assert PAGES[2]["text"] == P3 and lib.index is not old_index
    assert lib.hybrid("제주 배송비", 1)[0]["chunk_id"] == "shop-p3"
    assert "호스트가 읽은" in lib.get("shop-p3")["text"]


# ── 탐색 질문 · Planner · Jev ──────────────────────────────


def test_probes_drop_made_up_quotes_and_already_asked_questions():
    chat = FakeChat(handlers())
    pages = [{"chunk_id": "shop-p1", "text": P1}]
    keep, drop = make_probes(chat, pages, "경계", "boundary", asked=[])
    assert [k["question"] for k in keep] == ["정확히 14일째인데 환불돼요?"]
    assert drop[0]["why"] == "인용이 원문에 없음"
    keep2, drop2 = make_probes(
        chat, pages, "경계", "boundary", asked=["정확히 14일째인데 환불돼요"]
    )
    assert keep2 == [] and {d["why"] for d in drop2} == {
        "인용이 원문에 없음",
        "이미 물은 질문",
    }


class FakeDecider:
    def __init__(self, choice, conf):
        self.choice, self.conf = choice, conf

    def choose(self, state, options):
        assert "finish" in options
        return self.choice, self.conf


def test_planner_uses_confident_decider_and_falls_back_to_llm():
    seen = []

    def next_action(user):
        return {
            "action": "probe_exception",
            "target": "shop-p1",
            "focus": "예외",
            "why": "이유",
        }

    chat = FakeChat(handlers(next_action=next_action))
    orig = chat.__call__

    def spy(messages, fmt):
        seen.append(fmt["json_schema"]["schema"]["properties"]["action"]["enum"])
        return orig(messages, fmt)

    chat.__call__ = spy
    p = Planner(spy, decider=FakeDecider("probe_exception", 0.9))
    got = p.next("상태")
    assert got["by"] == "decider+llm" and seen[-1] == ["probe_exception"]
    p2 = Planner(spy, decider=FakeDecider("finish", 0.3))
    got2 = p2.next("상태")
    from agentic.planner import ACTIONS

    assert got2["by"] == "llm" and seen[-1] == list(
        ACTIONS
    )  # 12/21: 행동 8개 (similar · paraphrase · table_row 추가)
    assert len(ACTIONS) == 8


def test_jev_decider_builds_decision_api_request():
    sent = {}

    class Resp:
        def __init__(self, body):
            self.body = body

        def read(self):
            return json.dumps(
                {"answers": {"next": {"choice": "probe_boundary", "confidence": 0.82}}}
            ).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        sent["url"], sent["auth"], sent["body"] = (
            req.full_url,
            req.headers["Authorization"],
            json.loads(req.data),
        )
        return Resp(None)

    d = JevDecider(api_key="test-key", opener=opener)
    assert d.choose("상태", {"probe_boundary": "경계", "finish": "끝"}) == (
        "probe_boundary",
        0.82,
    )
    assert sent["url"] == "https://api.typesafe.ai/v1/systemone"
    assert sent["auth"] == "Bearer test-key" and sent["body"]["model"] == "jev-1.14.0"
    q = sent["body"]["questions"]["next"]
    assert q["type"] == "choice" and set(q["criteria"]) == {"probe_boundary", "finish"}


# ── Harness ───────────────────────────────────────────────


def make_harness(chat, k=1):
    lib = Library(PAGES, chat=chat)
    return Harness(lib, chat, chat, k_question=k, k_answer=k), lib


def test_harness_fusion_and_router_on_disagreement():
    # A만 틀렸다고 함 (B는 맞다고) → 근거를 넓혀 A를 한 번 더 + disagree 표시, 최종은 틀림
    chat = FakeChat(
        handlers(
            grade_facts=grade_facts(lambda u: True), direct_verdict=direct(["7일"])
        )
    )
    h, _ = make_harness(chat)
    v = h.grade("일반 상품 10일째 환불돼요?", "7일이 지나서 안 돼요")
    assert v["verdict"] == "contradiction" and v["disagree"] and v["escalated"]
    assert "rewrite" in [c[0] for c in chat.calls]
    made = [c[0] for c in chat.calls].count(
        "expected_answer"
    )  # 인용 확인에 걸리면 make_expected가 한 번 다시 물음
    ok = h.grade("일반 상품 10일째 환불돼요?", "네, 14일 이내라 가능해요")
    assert ok["verdict"] == "grounded" and not ok["disagree"]
    # 같은 질문을 다시 채점할 땐 모범 답을 다시 만들지 않음 (같은 기준)
    assert [c[0] for c in chat.calls].count("expected_answer") == made


def test_harness_code_check_catches_direction_even_if_llms_say_ok():
    chat = FakeChat(
        handlers(grade_facts=grade_facts(lambda u: True), direct_verdict=direct([]))
    )
    h, _ = make_harness(chat, k=5)
    v = h.grade("며칠 안에 환불돼요?", "수령 후 14일 전까지 가능해요")
    assert (
        v["verdict"] == "contradiction"
        and v["clash"]
        and v["cause"] == "값의 방향이 다름"
    )


def test_metered_chat_stops_at_budget():
    meter = Meter(max_usd=0.001)
    chat = Metered(FakeChat(handlers()), meter, "x")
    lib = Library(PAGES, chat=chat)
    with pytest.raises(BudgetExceeded):
        for _ in range(10):
            lib.rewrite("환불")
    assert meter.by_part["x"] >= 0.001


# ── Explore · Regression 끝까지 (가짜 봇) ─────────────────


def bot_conf(url):
    return {"name": "fake-shop", "version": "v1", "url": url}


def runner_for(chat, store, actions):
    seq = iter(actions)
    chat.handlers["next_action"] = lambda u: next(
        seq, {"action": "finish", "target": "", "focus": "", "why": "끝"}
    )
    lib = Library(PAGES, chat=chat)
    h = Harness(lib, chat, chat)
    return Runner(
        bot_conf(""),
        lib,
        h,
        Planner(chat),
        chat,
        lambda q, r: (False, "답함"),
        store,
        Meter(5.0),
        sleep=lambda s: None,
    )


@pytest.mark.parametrize("hybrid", [False, True])
def test_three_refunds_through_report(fake_bot, tmp_path, monkeypatch, hybrid):
    from evidence.embed import SentenceEmbedder

    calls = []

    def encode(self, texts):
        calls.append((self.model_id, self.cache_dir, texts))
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(SentenceEmbedder, "load_model", lambda self: None)
    monkeypatch.setattr(SentenceEmbedder, "encode", encode)
    bot = fake_bot(
        [
            (200, {"answer": "네, 14일 이내라서 가능해요."}),
            (200, {"answer": "14일 미만만 가능합니다."}),
            (200, {"answer": "네, 수령 후 14일 이내라면 됩니다."}),
        ]
    )
    rt = Runtime(
        tmp_path,
        chat_factory=lambda: FakeChat(handlers()),
        page_reader=lambda _: PAGES,
        use_embed=hybrid,
    )
    assert rt.inspect("shop")["pages"] == 3 and not calls
    rid = rt.start(
        "explore",
        bot_conf(bot.url),
        "shop",
        seeds=[{"text": f"일반 상품 {d}일째 환불돼요?"} for d in (10, 14, 3)],
        budget=Budget(max_questions=3),
        background=False,
    )
    report = rt.report(rid)
    assert rt.status(rid)["status"] == "done"
    assert report["verdicts"] == {"grounded": 2, "contradiction": 1}
    assert [q["qid"] for q in rt.suite(rid)["questions"]] == ["S002"]
    if hybrid:
        assert calls[0] == (
            "dragonkue/BGE-m3-ko",
            tmp_path / "_embeddings",
            [P1, P2, P3],
        )
        assert any("10일째" in texts[0] for _, _, texts in calls[1:])
    else:
        assert not calls


def test_mcp_uses_bge_by_default_and_allows_bm25(tmp_path, monkeypatch):
    from agentic import __main__ as cli

    monkeypatch.setattr(cli, "serve", lambda rt: rt)
    args = ["--runs", str(tmp_path)]
    assert cli.main([*args, "mcp"]).embedder.model_id == "dragonkue/BGE-m3-ko"
    assert cli.main([*args, "--device", "cpu", "mcp"]).embedder.device == "cpu"
    assert cli.main([*args, "--no-embed", "mcp"]).embedder is None


def test_model_error_aborts_before_bot_even_with_cached_pages(tmp_path, monkeypatch):
    chat = FakeChat(handlers())
    rt = Runtime(tmp_path, chat_factory=lambda: chat, page_reader=lambda _: PAGES)

    def fail():
        raise ImportError("missing embed")

    monkeypatch.setattr(rt.embedder, "load_model", fail)
    monkeypatch.setattr(rt.embedder, "encode", lambda texts: [[1.0]] * len(texts))
    rid = rt.start("explore", {}, "shop", seeds=[{"text": "환불?"}], background=False)
    status = rt.status(rid)
    assert status["status"] == "failed" and "missing embed" in status["error"]
    assert status["asked"] == 0 and not chat.calls


def test_search_loop_uses_step_budget_beyond_default_graph_limit(fake_bot, tmp_path):
    bot = fake_bot([(200, {"answer": "14일 이내라면 됩니다."})])
    # 대상이 매번 다른 검색 (같은 행동 · 같은 대상 반복은 Runner.plan이 다시 고르게 함)
    actions = [
        {"action": "search_evidence", "target": f"t{i}", "focus": "환불", "why": ""}
        for i in range(60)
    ]
    r = runner_for(FakeChat(handlers()), Store(tmp_path), actions)
    r.bot = bot_conf(bot.url)
    st = RunState("long", "explore", r.bot, Budget(max_steps=55))
    r.explore(st, [{"text": "환불돼요?"}])
    assert st.status == "done" and len(st.steps) == 55
    assert "shop-p1" in st.evidence and st.steps[-1]["result"]


def test_stop_before_auto_seeding_never_calls_llm(tmp_path):
    chat = FakeChat(handlers())
    r = runner_for(chat, Store(tmp_path), [])
    r.stop_requested = True
    st = RunState("stop", "explore", r.bot, Budget())
    r.explore(st, [])
    assert st.status == "stopped" and not chat.calls


def test_explore_probes_weakness_records_finding_and_exports_suite(fake_bot, tmp_path):
    bot = fake_bot(
        [
            (200, {"answer": "네, 14일 이내라서 가능해요."}),  # 시드: 맞음
            (200, {"answer": "14일 미만만 가능합니다."}),  # 탐색 질문(14일째): 틀림
        ]
    )
    chat = FakeChat(handlers())
    store = Store(tmp_path / "runs")
    r = runner_for(
        chat,
        store,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "14일 경계",
                "why": "경계 확인",
            },
            {
                "action": "follow_reference",
                "target": "shop-p1",
                "focus": "",
                "why": "별표 확인",
            },
        ],
    )
    r.bot = bot_conf(bot.url)
    st = RunState(
        "exp-test", "explore", r.bot, Budget(max_questions=5, max_steps=5, max_usd=5.0)
    )
    r.explore(st, [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}])
    assert st.status == "done", st.error
    assert [(i.origin, i.verdict["verdict"]) for i in st.items] == [
        ("seed", "grounded"),
        ("boundary", "contradiction"),
    ]
    assert st.items[1].intended == "가능" and st.items[1].parent == "shop-p1"
    assert [s["action"] for s in st.steps] == [
        "probe_boundary",
        "follow_reference",
        "finish",
    ]
    assert "shop-p2" in st.evidence  # 별표 2를 따라감
    assert len(st.findings) == 1 and st.findings[0].items == ["P002"]
    suite = json.loads(
        (tmp_path / "runs" / "exp-test" / "suite.json").read_text(encoding="utf-8")
    )
    assert [q["qid"] for q in suite["questions"]] == ["P002"] and suite[
        "hash"
    ].startswith("sha256:")
    rep = build_report(store.load("exp-test"))
    assert (
        rep["byOrigin"]["boundary"] == {"asked": 1, "wrong": 1}
        and rep["findings"][0]["examples"][0]["intended"] == "가능"
    )
    assert "url" in rep["bot"] and "headers" not in json.dumps(rep["bot"])
    kinds = [e["kind"] for e in store.events("exp-test")]
    assert kinds.count("decide") == 3 and "probes" in kinds


def test_explore_respects_question_budget(fake_bot, tmp_path):
    bot = fake_bot([(200, {"answer": "14일 미만만 가능합니다."})])
    chat = FakeChat(handlers())
    r = runner_for(
        chat,
        Store(tmp_path),
        [{"action": "probe_boundary", "target": "shop-p1", "focus": "", "why": ""}]
        * 10,
    )
    r.bot = bot_conf(bot.url)
    st = RunState(
        "b", "explore", r.bot, Budget(max_questions=2, max_steps=10, max_usd=5.0)
    )
    r.explore(
        st,
        [
            {"text": "일반 상품 10일째 환불돼요?"},
            {"text": "주문 제작도 환불돼요?"},
            {"text": "세 번째"},
        ],
    )
    assert (
        len(st.items) == 2 and not st.steps
    )  # 시드만으로 예산을 다 씀 → Planner를 안 부름


def test_regression_then_compare_shows_resolved_and_new(fake_bot, tmp_path):
    store = Store(tmp_path)
    suite = {
        "suite_id": "s1",
        "hash": "sha256:x",
        "questions": [
            {
                "qid": "Q1",
                "question": "일반 상품 14일째 환불돼요?",
                "chunk_ids": ["shop-p1", "faq-p2"],
            },
            {"qid": "Q2", "question": "일반 상품 3일째 환불돼요?"},
        ],
    }
    runs = []
    for answers in (
        ["14일 미만만 가능합니다.", "네 가능해요."],
        ["네 14일 이내라 가능해요.", "14일 미만만 가능합니다."],
    ):
        bot = fake_bot([(200, {"answer": a}) for a in answers])
        r = runner_for(FakeChat(handlers()), store, [])
        r.bot = bot_conf(bot.url)
        st = RunState(f"reg{len(runs)}", "regression", r.bot, Budget(max_usd=5.0))
        r.regression(st, suite)
        runs.append(st.run_id)
    assert store.load(runs[0])["items"][0]["chunk_ids"] == ["shop-p1", "faq-p2"]
    c = compare(store.load(runs[0]), store.load(runs[1]))
    assert (
        c["comparable"]
        and c["resolved"] == ["Q1"]
        and c["new"] == ["Q2"]
        and c["kept"] == []
    )


def test_mcp_tools_work_without_mcp_package(fake_bot, tmp_path):
    bot = fake_bot([(200, {"answer": "네, 14일 이내라서 가능해요."})])
    (tmp_path / "bot.json").write_text(json.dumps(bot_conf(bot.url)), encoding="utf-8")
    chat = FakeChat(
        handlers(
            next_action=lambda u: {
                "action": "finish",
                "target": "",
                "focus": "",
                "why": "끝",
            }
        )
    )
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )
    t = Tools(rt)
    info = t.inspect_documents("docs")
    assert info["documents"] == ["shop"] and info["pages"] == 3
    seeds = tmp_path / "seeds.jsonl"
    seeds.write_text(
        json.dumps(
            {"id": "S1", "text": "일반 상품 10일째 환불돼요?"}, ensure_ascii=False
        )
        + "\n",
        encoding="utf-8",
    )
    run = t.start_explore(
        str(tmp_path / "bot.json"), "docs", seeds=str(seeds), max_questions=3
    )
    rt.threads[run["runId"]].join(timeout=30)
    s = t.get_status(run["runId"])
    assert s["status"] == "done" and s["asked"] == 1
    assert t.get_report(run["runId"])["verdicts"] == {"grounded": 1}
    assert t.explain_failure(run["runId"], "S1")["direct"]["verdict"] == "grounded"
    assert t.submit_page_text("docs", "shop", 3, "그림 속 글")["chunkId"] == "shop-p3"


# ── MCP 프로토콜 한 바퀴 (선택 설치 --extra agent가 있을 때만) ──

HAS_MCP = __import__("importlib.util").util.find_spec("mcp") is not None


@pytest.mark.skipif(
    not HAS_MCP,
    reason="MCP SDK가 없음 (선택 설치 --extra agent, CI는 기본 설치라 건너뜀)",
)
def test_mcp_stdio_server_lists_tools_and_answers_inspect(tmp_path):
    """진짜 MCP 클라이언트가 서버를 stdio로 띄워 도구 목록을 받고 inspect_documents를 부른다 (LLM · 봇 없음)."""
    import asyncio
    import sys
    from pathlib import Path

    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    agent_dir = Path(__file__).resolve().parents[1]
    sample = agent_dir / "tests" / "fixtures" / "scan-sample.pdf"
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "agentic", "--runs", str(tmp_path / "runs"), "mcp"],
        cwd=str(agent_dir),
        env={**__import__("os").environ, "MARKER_OCR": "off"},
    )

    async def go():
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = await s.list_tools()
                got = await s.call_tool("inspect_documents", {"docs": str(sample)})
                return [t.name for t in tools.tools], got

    names, got = asyncio.run(asyncio.wait_for(go(), 120))
    assert set(names) >= {
        "inspect_documents",
        "start_explore",
        "start_regression",
        "get_report",
        "compare_runs",
    }
    text = got.content[0].text
    data = json.loads(text)
    assert (
        data["documents"] == ["scan-sample"]
        and data["pages"] >= 3
        and data["imagePages"] >= 1
        and data["stillUnreadCount"] >= 1  # OCR 끔: 그림 쪽은 못 읽음
    )


def test_inspect_separates_pages_read_by_ocr_from_still_unread(tmp_path):
    """규칙 v4가 고른 그림 쪽 중 OCR · VLM 글이 붙은 쪽은 읽음, 둘 다 비면 그래도 못 읽음 (12/13 결정)."""
    pages = [
        {
            "doc_id": "d",
            "source": "d.pdf",
            "page": 1,
            "text": "",
            "scan": {
                "needs_ocr": True,
                "image_rich": False,
                "reason": ["글자 층 없음"],
            },
            "ocr": {
                "mode": "both",
                "engines": {"rapidocr": {"chars": 0}, "vlm": {"chars": 0}},
            },
        },
        {
            "doc_id": "d",
            "source": "d.pdf",
            "page": 2,
            "text": "그래프 [그림에서 읽은 글 · vlm] 2024 3.5%",
            "scan": {"needs_ocr": False, "image_rich": True, "reason": []},
            "ocr": {
                "mode": "both",
                "engines": {"rapidocr": {"chars": 10}, "vlm": {"chars": 30}},
            },
        },
        {
            "doc_id": "d",
            "source": "d.pdf",
            "page": 3,
            "text": "| 구분 | 값 |",
            "scan": {"needs_ocr": False, "image_rich": False, "tables": 1},
        },
    ]
    rt = Runtime(
        tmp_path / "runs", chat_factory=lambda: None, page_reader=lambda d: pages
    )
    info = rt.inspect("docs")
    assert info["tables"] == 1 and info["imagePages"] == 2 and info["readByOcr"] == 1
    assert [x["page"] for x in info["stillUnread"]] == [1] and info["ocrEngines"] == [
        "rapidocr",
        "vlm",
    ]


def test_read_docs_reuses_saved_pages_for_same_file(tmp_path, monkeypatch):
    """OCR · VLM은 느리고 돈이 들어서 같은 파일 · 같은 방식이면 저장한 결과를 씀."""
    import evidence.reader as reader
    from agentic.runtime import read_docs

    calls = []
    real = reader.read_pdf
    monkeypatch.setattr(
        reader, "read_pdf", lambda *a, **k: calls.append(1) or real(*a, **k)
    )
    sample = Path(__file__).parent / "fixtures" / "scan-sample.pdf"
    first = read_docs(sample, cache_dir=tmp_path / "docs")
    second = read_docs(sample, cache_dir=tmp_path / "docs")
    assert (
        len(calls) == 1 and first == second and list((tmp_path / "docs").glob("*.json"))
    )
