"""페르소나 (12/21 설계 · 12/22 하윤 결정). LLM · 봇은 가짜, 예시 페르소나 · 문서는 지어낸 것."""

from __future__ import annotations

import json

from agentic.mcp_server import TOOL_NAMES, Tools, load_personas
from agentic.personas import GENERAL, GENERAL_SHARE, normalize, pick
from agentic.report import build_report
from agentic.runtime import Runtime
from agentic.state import Budget, RunState
from test_agentic import PAGES, FakeChat, bot_conf, handlers, runner_for
from test_weakness import WRONG, WRONG2

SHOP = [
    {"name": "자영업자", "role": "온라인 쇼핑몰을 처음 연 1인 판매자", "weight": 2},
    {"name": "고령 구매자", "role": "온라인 주문이 서툰 70대", "weight": 1},
]


def _share(ps, name):
    return next(p["weight"] for p in ps if p["name"] == name) / sum(
        p["weight"] for p in ps
    )


def test_normalize_always_mixes_general_at_least_30_percent():
    assert normalize(None) == [GENERAL]
    ps = normalize(SHOP)
    assert [p["name"] for p in ps] == ["자영업자", "고령 구매자", "일반인"]
    assert abs(_share(ps, "일반인") - GENERAL_SHARE) < 1e-6
    # 사용자가 일반인을 조금만 줘도 30%로 올림, 많이 주면 그대로
    low = normalize([*SHOP, {"name": "일반인", "weight": 0.1}])
    assert abs(_share(low, "일반인") - GENERAL_SHARE) < 1e-6
    high = normalize([*SHOP, {"name": "일반인", "weight": 9}])
    assert _share(high, "일반인") > 0.7


def test_normalize_cleans_user_input():
    ps = normalize(
        [
            "보호자",  # 이름만
            {"name": "보호자", "role": "중복"},  # 같은 이름은 하나만
            {"name": "x" * 99, "role": "y" * 999},
            {"name": "0가중치", "weight": 0},
            {"name": "", "role": "이름 없음"},
            {"name": "이상한 가중치", "weight": "많이"},
        ]
    )
    names = [p["name"] for p in ps]
    assert names[0] == "보호자" and "0가중치" not in names and len(names) == 4
    assert len(ps[1]["name"]) == 30 and len(ps[1]["role"]) == 200
    assert ps[2]["weight"] == 1.0


def test_pick_follows_weights_and_is_deterministic():
    ps = normalize(SHOP)
    used, order = {}, []
    for _ in range(10):
        p = pick(ps, used)
        used[p["name"]] = used.get(p["name"], 0) + 1
        order.append(p["name"])
    assert used == {"자영업자": 5, "고령 구매자": 2, "일반인": 3}  # 2 : 1 : (30%)
    used2, again = {}, []
    for _ in range(10):
        p = pick(ps, used2)
        used2[p["name"]] = used2.get(p["name"], 0) + 1
        again.append(p["name"])
    assert again == order


def test_explore_asks_as_personas_and_reports_by_persona(fake_bot, tmp_path):
    chat = FakeChat(handlers())
    bot = fake_bot([WRONG, WRONG2, WRONG, WRONG2])
    from agentic.state import Store

    store = Store(tmp_path / "runs")
    r = runner_for(
        chat,
        store,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "경계",
                "why": "경계",
            }
        ],
    )
    r.bot = bot_conf(bot.url)
    st = RunState("exp-p", "explore", r.bot, Budget(5, 3, 5.0))
    st.personas = normalize(SHOP)
    r.explore(st, [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}])
    probe = next(i for i in st.items if i.origin == "boundary")
    assert probe.persona == "자영업자"  # 가중치가 가장 큰 사람부터
    sent = [m for name, m in chat.calls if name == "paraphrase"]
    assert (
        "<persona>자영업자 — 온라인 쇼핑몰을 처음 연 1인 판매자</persona>"
        in (sent[0][-1]["content"])
    )
    rep = build_report(store.load("exp-p"))
    assert rep["byPersona"]["자영업자"]["asked"] == 1
    assert rep["byPersona"][""]["asked"] == 1  # 사람이 준 시드는 페르소나 없음
    assert [p["name"] for p in rep["personas"]] == ["자영업자", "고령 구매자", "일반인"]
    suite = json.loads((tmp_path / "runs" / "exp-p" / "suite.json").read_text("utf-8"))
    assert [p["name"] for p in suite["personas"]] == [
        "자영업자",
        "고령 구매자",
        "일반인",
    ]


def test_recheck_keeps_the_same_persona(fake_bot, tmp_path):
    chat = FakeChat(
        handlers(
            paraphrase=lambda u: {
                "questions": [
                    "산 지 열흘 됐는데 무를 수 있어요?"
                    if "열흘" not in u
                    else "열흘 지난 물건 반품 돼요?"
                ]
                * u.count("- question: ")
            }
        )
    )
    from agentic.agent import Runner
    from agentic.harness import Harness
    from agentic.llm import Meter
    from agentic.planner import Planner
    from agentic.rag import Library
    from agentic.state import Store

    seq = iter(
        [{"action": "probe_paraphrase", "target": "S001", "focus": "", "why": "확인"}]
    )
    chat.handlers["next_action"] = lambda u: next(
        seq, {"action": "finish", "target": "", "focus": "", "why": "끝"}
    )
    long_pages = [
        {**p, "text": (p["text"] + " ") * 4} for p in PAGES
    ]  # 시드는 300자 넘는 쪽에서
    lib = Library(long_pages, chat=chat)
    bot = fake_bot([WRONG, WRONG2])
    r = Runner(
        bot_conf(bot.url),
        lib,
        Harness(lib, chat, chat),
        Planner(chat),
        chat,
        lambda q, r: (False, "답함"),
        Store(tmp_path / "runs"),
        Meter(5.0),
        sleep=lambda s: None,
    )
    st = RunState("exp-s", "explore", r.bot, Budget(2, 2, 5.0))
    r.explore(st, [])  # 시드를 문서에서 만듦 → 페르소나 · 출제 쪽이 붙음
    assert len(st.items) == 2, (st.steps, [i.question for i in st.items], st.error)
    seed, again = st.items[0], st.items[1]
    assert seed.persona == "일반인" and seed.chunk_id  # 문서 시드: 페르소나 · 출제 쪽
    assert again.origin == "paraphrase" and again.persona == seed.persona


def test_suggest_personas_tool_and_argument_parsing(tmp_path):
    chat = FakeChat(
        handlers(
            persona_suggestions=lambda u: {
                "personas": [
                    {"name": "일반인", "role": "빼야 함", "why": "-"},
                    {"name": "자영업자", "role": "1인 판매자", "why": "환불 기한"},
                ]
            }
        )
    )
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )
    got = Tools(rt).suggest_personas("docs", n=3)
    assert [p["name"] for p in got["candidates"]] == [
        "자영업자"
    ]  # 일반인은 코드가 넣음
    assert got["alwaysIncluded"]["name"] == "일반인"
    assert "suggest_personas" in TOOL_NAMES
    assert load_personas("") is None
    assert load_personas('[{"name": "보호자"}]') == [{"name": "보호자"}]
    f = tmp_path / "p.json"
    f.write_text(json.dumps(SHOP, ensure_ascii=False), encoding="utf-8")
    assert load_personas(str(f)) == SHOP


# ── 출제에도 반영 (agent.probe v1.2) ──────────────────────


def test_make_probes_tells_who_asks_and_keeps_only_known_names():
    from agentic.probes import make_probes

    people = normalize(SHOP)

    def probes(u):
        base = {
            "kind": "boundary",
            "intended_answer": "가능",
            "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
            "chunkId": "shop-p1",
        }
        return {
            "probes": [
                {
                    **base,
                    "question": "판매자인데 14일째 환불해 줘야 해요?",
                    "persona": "자영업자",
                },
                {**base, "question": "열나흘째 반품되나요?", "persona": "지어낸 사람"},
            ]
        }

    chat = FakeChat(handlers(probes=probes))
    keep, _ = make_probes(
        chat,
        [{"chunk_id": "shop-p1", "text": PAGES[0]["text"]}],
        "경계",
        "boundary",
        [],
        n=2,
        personas=people[:2],
    )
    sent = chat.calls[0][1][-1]["content"]
    assert (
        "<personas>\n1. <persona>자영업자 — 온라인 쇼핑몰을 처음 연 1인 판매자</persona>"
        in sent
    )
    assert keep[0]["persona"]["name"] == "자영업자"
    assert "persona" not in keep[1]  # 목록에 없는 이름은 버리고 나중에 차례로 채움


def test_explore_uses_the_persona_the_probe_was_written_for(fake_bot, tmp_path):
    from agentic.state import Store

    def probes(u):
        return {
            "probes": [
                {
                    "question": "주문이 서툰데 14일째도 환불돼요?",
                    "kind": "boundary",
                    "intended_answer": "가능",
                    "quote": "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다.",
                    "chunkId": "shop-p1",
                    "persona": "고령 구매자",  # 알려 준 사람 중 첫 사람(자영업자)이 아니어도 출제 때 고른 사람을 따름
                }
            ]
        }

    chat = FakeChat(handlers(probes=probes))
    bot = fake_bot([WRONG, WRONG2, WRONG, WRONG2])
    store = Store(tmp_path / "runs")
    r = runner_for(
        chat,
        store,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "경계",
                "why": "경계",
            }
        ],
    )
    r.bot = bot_conf(bot.url)
    st = RunState(
        "exp-q", "explore", r.bot, Budget(4, 2, 5.0)
    )  # 출제 때 3명까지 알려 줌
    st.personas = normalize(SHOP)
    r.explore(st, [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}])
    probe = next(i for i in st.items if i.origin == "boundary")
    assert probe.persona == "고령 구매자"
    gen = next(m for name, m in chat.calls if name == "probes")
    assert "<personas>" in gen[-1]["content"]


def test_prompt_versions():
    from agentic import personas, probes

    assert probes.PROMPTS == {"agent.probe": "v1.3", "agent.paraphrase": "v1.1"}
    assert personas.PROMPTS == {"agent.persona": "v1.1"}


def test_probe_quote_with_extra_period_is_kept():
    from agentic.probes import make_probes

    page = "철거 예정일 7일 전까지 철거통지서를 송달받을 수 있습니다(「시행령」 제9조)."
    base = {"kind": "boundary", "intended_answer": "7일 전", "chunkId": "x-p1"}
    chat = FakeChat(
        handlers(
            probes=lambda u: {
                "probes": [
                    {
                        **base,
                        "question": "며칠 전에 알려 줘요?",
                        "quote": "철거 예정일 7일 전까지 철거통지서를 송달받을 수 있습니다.",
                    },
                    {
                        **base,
                        "question": "언제까지 알려 줘요?",
                        "quote": "철거 예정일 7일 이내에 철거통지서를 송달받을 수 있습니다.",
                    },
                ]
            }
        )
    )
    keep, drop = make_probes(
        chat, [{"chunk_id": "x-p1", "text": page}], "경계", "boundary", [], n=2
    )
    assert [k["question"] for k in keep] == ["며칠 전에 알려 줘요?"]
    assert drop[0]["why"] == "인용이 원문에 없음"  # 전까지 → 이내로 바뀐 인용은 버림


def test_planner_is_asked_again_when_it_repeats_the_same_action(fake_bot, tmp_path):
    from agentic.state import Store

    same = {
        "action": "follow_reference",
        "target": "shop-p1",
        "focus": "",
        "why": "참조",
    }
    chat = FakeChat(handlers())
    r = runner_for(chat, Store(tmp_path / "runs"), [same, dict(same), dict(same)])
    bot = fake_bot([WRONG])
    r.bot = bot_conf(bot.url)
    st = RunState("exp-r", "explore", r.bot, Budget(2, 2, 5.0))
    r.explore(st, [{"id": "S001", "text": "일반 상품 10일째 환불돼요?"}])
    assert [s["action"] for s in st.steps] == ["follow_reference", "follow_reference"]
    second = st.steps[1]
    assert (
        second["retriedFrom"] == "follow_reference"
    )  # 다시 골랐는데 가짜 Planner가 또 같은 걸 냄
    plans = [m for name, m in chat.calls if name == "next_action"]
    assert "이미 했어요" in plans[2][-1]["content"]
    assert "follow_reference(shop-p1) →" in plans[1][-1]["content"]
