"""문서 그래프 시제품(docgraph.py): 절 나누기 · 인용 확인 · 같은 표 대안 · 절 사이 관계. LLM은 가짜.

예시 문서는 지어낸 것 (가상 매장 운영 안내서).
"""

from __future__ import annotations

import json

import prompts
from agentic.docgraph import (
    batches,
    build,
    chain_candidates,
    chains,
    clue_hints,
    sections,
    stats,
    table_edges,
    to_html,
)
from agentic.runtime import Runtime
from test_agentic import FakeChat

TOC = "목차\n1.1. 매장 열기\n1.1.1. 매장 기준\n1.2. 직원\n1.2.1. 관리자 선임\n찾기 쉬운 생활법령\n1 / 3"
P2 = (
    "1. 매장 운영\n"
    "1.1. 매장 열기\n"
    "1.1.1. 매장 기준\n"
    "매장을 열 때에는 다음의 기준에 따라야 합니다.\n"
    "1. 진열 공간의 바닥면적 합이 150제곱미터 이상일 것\n"
    "2. 창고를 따로 1개 이상 설치할 것\n"
    "※ 인구 3만명 미만인 군 지역은 기준에 따르지 않을 수 있습니다.\n"
    "| 설비 | 설치 기준 |\n"
    "| --- | --- |\n"
    "| 큰 소화 상자 | 매장 면적 3천㎡ 이상 |\n"
    "| 경보기 | 매장 면적 400㎡ 이상 |\n"
    "찾기 쉬운 생활법령\n"
    "2 / 3"
)
P3 = (
    "1.2. 직원\n"
    "1.2.1. 관리자 선임\n"
    "점주는 관리자가 그만둔 날부터 30일 이내에 새 관리자를 선임해야 합니다.\n"
    "관리자를 선임한 날부터 14일 이내에 구청에 신고해야 합니다.\n"
    "찾기 쉬운 생활법령\n"
    "3 / 3"
)
PAGES = [
    {"doc_id": "shop", "source": "shop.pdf", "page": i, "text": t}
    for i, t in [(1, TOC), (2, P2), (3, P3)]
]


def node(nid, quote, page, kind="기준", **kw):
    d = {
        "id": nid,
        "kind": kind,
        "subject": "매장",
        "condition": "",
        "result": quote[:20],
        "values": [],
        "unstated": [],
        "quote": quote,
        "page": page,
    }
    d.update(kw)
    return d


def test_sections_skip_toc_and_noise():
    secs = sections("shop", PAGES)
    assert [s["id"] for s in secs] == [
        "1.1.1",
        "1.2.1",
    ]  # 목차 쪽 제목은 건너뜀, 빈 절(1.1 · 1.2)은 안 만듦
    s = secs[0]
    assert s["title"] == "매장 기준" and s["pages"] == [2]
    assert s["text"].startswith("[쪽 2]")
    assert "생활법령" not in s["text"] and "2 / 3" not in s["text"]
    assert "| --- |" not in s["text"]
    # 번호 목록 '1. 진열 …'은 절 제목이 아님
    assert "1. 진열 공간" in s["text"]
    assert any(h.startswith("※ 인구 3만명") for h in clue_hints(s))


def test_batches_by_size():
    secs = [{"text": "가" * 5000}, {"text": "나" * 3000}, {"text": "다" * 5000}]
    assert [len(b) for b in batches(secs)] == [2, 1]


def _graph_handler(user):
    if 'id="1.1.1"' in user:
        return {
            "nodes": [
                node("1.1.1#1", "진열 공간의 바닥면적 합이 150제곱미터 이상일 것", 2),
                node(
                    "1.1.1#2",
                    "※ 인구 3만명 미만인 군 지역은 기준에 따르지 않을 수 있습니다.",
                    2,
                    kind="예외",
                ),
                node("1.1.1#3", "| 큰 소화 상자 | 매장 면적 3천㎡ 이상 |", 2),
                node("1.1.1#4", "| 경보기 | 매장 면적 400㎡ 이상 |", 2),
                node("1.1.1#5", "매장은 연중무휴로 운영해야 합니다.", 2),  # 원문에 없음
            ],
            "edges": [
                {"src": "1.1.1#2", "dst": "1.1.1#1", "rel": "예외", "note": "군 지역"},
                {
                    "src": "1.1.1#5",
                    "dst": "1.1.1#1",
                    "rel": "조건",
                    "note": "버려질 것",
                },
            ],
        }
    return {"nodes": [], "edges": []}


def test_build_verifies_quotes_tables_and_links():
    pages = [dict(p) for p in PAGES]
    small = {
        "1.2.1": [
            node(
                "1.2.1#1",
                "점주는 관리자가 그만둔 날부터 30일 이내에 새 관리자를 선임해야 합니다.",
                3,
                kind="기한",
            ),
            node(
                "1.2.1#2",
                "관리자를 선임한 날부터 14일 이내에 구청에 신고해야 합니다.",
                3,
                kind="기한",
            ),
        ]
    }

    def graph(user):
        got = _graph_handler(user)
        if 'id="1.2.1"' in user:
            got["nodes"] += small["1.2.1"]
        return got

    def links(user):
        assert "quote" not in user  # 노드 목록만 (인용 · 원문 없이)
        return {
            "edges": [
                {
                    "src": "shop:1.2.1#1",
                    "dst": "shop:1.2.1#2",
                    "rel": "이어짐",
                    "note": "같은 절 이어짐은 받음 (CX-01 선임 → 신고)",
                },
                {
                    "src": "shop:1.2.1#2",
                    "dst": "shop:1.2.1#1",
                    "rel": "참조",
                    "note": "같은 절 참조는 버림",
                },
                {
                    "src": "shop:1.1.1#1",
                    "dst": "shop:1.2.1#1",
                    "rel": "참조",
                    "note": "절 사이",
                },
            ]
        }

    chat = FakeChat({"graph": graph, "links": links})
    g = build("shop", pages, {"graph": chat, "link": chat})
    ids = [n["id"] for n in g["nodes"]]
    assert ids == [
        "shop:1.1.1#1",
        "shop:1.1.1#2",
        "shop:1.1.1#3",
        "shop:1.1.1#4",
        "shop:1.2.1#1",
        "shop:1.2.1#2",
    ]
    rels = {(e["src"], e["dst"], e["rel"], e["by"]) for e in g["edges"]}
    assert ("shop:1.1.1#2", "shop:1.1.1#1", "예외", "절 안") in rels
    # 같은 표 이웃 행은 코드가 '같은 표'로 (M-02)
    assert ("shop:1.1.1#3", "shop:1.1.1#4", "같은 표", "코드") in rels
    assert ("shop:1.1.1#1", "shop:1.2.1#1", "참조", "절 사이") in rels
    assert ("shop:1.2.1#1", "shop:1.2.1#2", "이어짐", "같은 절 이어짐") in rels
    assert len(rels) == 4
    whys = [d["why"] for d in g["dropped"]]
    assert whys.count("인용이 원문에 없음") == 1
    assert "관계 끝 노드가 없음" in whys and "놓친 관계로 받을 수 없음" in whys
    s = stats(g)
    assert s["nodes"] == 6
    assert s["byRel"] == {"예외": 1, "같은 표": 1, "참조": 1, "이어짐": 1}
    html = to_html({"shop": g})
    assert "매장 기준" in html and "같은 표" in html


def test_table_edges_only_same_table():
    pages = [
        {
            "page": 1,
            "text": "| 가 | 1 |\n| 나 | 2 |\n설명 문장입니다.\n| 다 | 3 |",
        }
    ]
    ns = [
        {"id": x, "quote": f"| {x} | {i} |", "page": 1}
        for i, x in enumerate("가나다", 1)
    ]
    got = table_edges(ns, pages)
    assert [(e["src"], e["dst"]) for e in got] == [("가", "나")]


def test_runtime_graph_only(tmp_path):
    other = {"doc_id": "zzz", "source": "z.pdf", "page": 1, "text": "1.1.1. 없음\n글"}
    chat = FakeChat({"graph": _graph_handler, "links": lambda u: {"edges": []}})
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES] + [dict(other)],
    )
    got = rt.graph("shop", only=["shop"])
    s = got["summary"]
    assert list(got["graphs"]) == ["shop"] and s["errors"] == {}
    assert s["docs"]["shop"]["nodes"] == 4
    # 한 절뿐이어도 같은 절 이어짐을 물음 (link v1.1)
    assert set(s["cost"]["byPart"]) == {"graph", "link"}
    assert s["prompts"] == {
        "agent.graph": "v1.0",
        "agent.graph-link": "v1.1",
        "agent.graph-chain": "v1.0",
    }
    ids = {e["id"] for e in prompts.registry()}
    assert {f"{k}.{v}" for k, v in s["prompts"].items()} <= ids
    json.dumps(got["graphs"], ensure_ascii=False)  # 저장 가능


def _n(nid, subject, condition, result, section="1.2.1"):
    return {
        "id": nid,
        "kind": "기한",
        "subject": subject,
        "condition": condition,
        "result": result,
        "values": [],
        "unstated": [],
        "quote": result,
        "page": 3,
        "section": section,
    }


CHAIN_NODES = [
    _n(
        "s:1#1",
        "점포 관리자의 퇴직",
        "관리자가 퇴직한 경우",
        "퇴직한 날부터 30일 이내에 새 관리자를 선임해야 함",
    ),
    _n(
        "s:1#2",
        "점포 보조원",
        "보조원을 둬야 하는 경우",
        "30일 이내에 보조원을 선임해야 함",
    ),
    _n(
        "s:1#3",
        "점주",
        "관리자를 선임한 경우",
        "선임한 날부터 14일 이내에 구청에 신고해야 함",
    ),
    _n(
        "s:1#4",
        "점주",
        "보조원을 선임한 경우",
        "선임한 날부터 14일 이내에 구청에 신고해야 함",
    ),
]


def test_chain_candidates_match_action_and_target():
    # 12/24 허브 실험 규칙 B: A 'X해야' → B 'X한 날부터', B가 대상(관리자/보조원)을 밝혔으면 A에도 있어야 함
    got = {(c["src"], c["dst"]) for c in chain_candidates(CHAIN_NODES)}
    assert got == {
        ("s:1#1", "s:1#3"),
        ("s:1#2", "s:1#4"),
    }  # 관리자 ↔ 보조원 엇갈림은 안 나옴


def test_chains_confirms_candidates_with_llm():
    g = {"nodes": [dict(n) for n in CHAIN_NODES], "edges": [], "dropped": []}
    seen = []

    def confirm(user):
        seen.append(user)
        return {
            "items": [
                {"pair": 1, "linked": True, "note": "선임한 날부터 신고 기한"},
                {"pair": 2, "linked": False, "note": "다른 제도"},
            ]
        }

    chains(g, FakeChat({"chains": confirm}))
    assert "quote" not in seen[0]  # 후보 쌍의 짧은 요약만 보냄
    assert [(e["src"], e["dst"], e["rel"], e["by"]) for e in g["edges"]] == [
        ("s:1#1", "s:1#3", "이어짐", "기한 사슬")
    ]
    assert g["chainCandidates"] == 2
    assert g["dropped"][0]["why"] == "기한 사슬 후보를 LLM이 아니라고 함"
    # 후보가 없으면 LLM을 부르지 않음
    empty = {"nodes": [dict(CHAIN_NODES[0])], "edges": [], "dropped": []}
    chains(empty, FakeChat({}))
    assert empty["chainCandidates"] == 0


def test_chains_checks_pair_even_with_other_relation():
    # 12/24 Astra 검토 2: 두 노드 사이에 '조건' 같은 다른 관계가 있어도 이어짐 후보는 확인 (이미 이어짐인 쌍만 뺌)
    nodes = [dict(n) for n in CHAIN_NODES]
    g = {
        "nodes": nodes,
        "edges": [
            {"src": "s:1#1", "dst": "s:1#3", "rel": "조건", "note": "", "by": "LLM"},
            {"src": "s:1#2", "dst": "s:1#4", "rel": "이어짐", "note": "", "by": "LLM"},
        ],
        "dropped": [],
    }
    seen = []

    def confirm(user):
        seen.append(user)
        return {"items": [{"pair": 1, "linked": True, "note": "기한"}]}

    chains(g, FakeChat({"chains": confirm}))
    assert g["chainCandidates"] == 1 and len(seen) == 1  # 이미 이어짐인 #2→#4만 빠짐
    assert ("s:1#1", "s:1#3", "이어짐") in {
        (e["src"], e["dst"], e["rel"]) for e in g["edges"]
    }
