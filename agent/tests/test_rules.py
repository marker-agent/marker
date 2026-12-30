"""규칙 연결 (12/29): 위키 문장 사이 '한도 · 감액 · 예외' 관계 → 겹치는 사례 출제 → 정말 겹치는지 확인."""

from __future__ import annotations

import json

from agentic import cycle, rules
from test_agentic import FakeChat


def _wiki():
    def st(kind, text, page, doc="D1"):
        return {"kind": kind, "text": text, "quote": text, "page": page, "doc": doc}

    return {
        "topics": [
            {
                "id": "T001",
                "title": "보존치료",
                "statements": [
                    st("금액 · 비율", "크라운은 1개당 20만원", 1),
                    st("조건", "종류별 연간 3개까지", 2),
                    st("예외", "1년 미만이면 50% 감액", 5),
                    st("조건", "보장개시일 이후 진단", 2),
                    st("절차", "청구 서류를 냅니다", 9),
                ],
            }
        ]
    }


def _bundles():
    chat = FakeChat(
        {
            "relations": lambda u: {
                "bundles": [
                    {
                        "title": "크라운 보존치료비",
                        "base": "C001",
                        "modifiers": [
                            {"id": "C002", "type": "한도", "effect": "3개까지만"},
                            {"id": "C003", "type": "감액", "effect": "절반"},
                            {"id": "C001", "type": "한도", "effect": "자기 자신"},
                            {"id": "C999", "type": "예외", "effect": "없는 번호"},
                        ],
                    },
                    {"title": "빈 묶음", "base": "C999", "modifiers": []},
                ]
            }
        }
    )
    return rules.build(_wiki(), chat), chat


def test_build_keeps_only_relations_between_real_claims():
    bundles, chat = _bundles()
    [b] = bundles
    assert b["base"]["page"] == 1 and b["base"]["doc"] == "D1"
    assert [(m["type"], m["page"]) for m in b["modifiers"]] == [
        ("한도", 2),
        ("감액", 5),
    ]
    sent = chat.calls[0][1][-1]["content"]
    assert "종류별 연간 3개까지" in sent and "청구 서류" not in sent


def test_combos_need_two_modifiers():
    bundles, _ = _bundles()
    [c] = rules.combos(bundles, 5)
    assert {m["type"] for m in c["modifiers"]} == {"한도", "감액"}
    lonely = [{**bundles[0], "modifiers": bundles[0]["modifiers"][:1]}]
    assert rules.combos(lonely, 5) == []


def _judge(changes):
    def reply(user):
        items = json.loads(user.split("<items>\n")[1].split("\n</items>")[0])
        return {
            "items": [
                {"item": i["item"], "changes": changes(i["rule"]), "why": ""}
                for i in items
            ]
        }

    return FakeChat({"rule_needed": reply})


def test_needed_reports_which_rules_change_the_answer():
    bundles, _ = _bundles()
    [c] = rules.combos(bundles, 1)
    q = {"question": "q", "answer": "a"}
    chat = _judge(lambda rule: "감액" not in rule)
    assert rules.needed(q, c, chat) == ["기본", "한도"]
    assert len(chat.calls) == 1
    silent = FakeChat({"rule_needed": lambda u: {"items": []}})
    assert rules.needed(q, c, silent) is None


def test_author_rules_maps_pages_back_and_drops_questions_that_do_not_combine():
    bundles, _ = _bundles()
    [c] = rules.combos(bundles, 1)
    by_doc = {
        "D1": [
            {"doc_id": "D1", "page": n, "chunk_id": f"D1-p{n}", "text": f"글{n}"}
            for n in range(1, 8)
        ]
    }
    seen = {}

    def run_one(doc, pages, types, focus):
        seen.update(pages=[p["page"] % 10000 for p in pages], types=types, focus=focus)
        q = {
            "question": "q",
            "answer": "a",
            "evidence": [{"page": pages[0]["page"], "quote": "글1"}],
        }
        return [{"ok": True, "disposition": "사용", "q": q, "flags": [], "why": ""}]

    [r] = cycle.author_rules([c], by_doc, run_one, lambda q, combo: ["기본", "감액"])
    assert seen["types"] == ["계산"] and seen["pages"] == [1, 2, 3, 4, 5, 6]
    assert "[한도]" in seen["focus"] and "[감액]" in seen["focus"]
    assert r["q"]["evidence"][0] == {"page": 1, "quote": "글1", "doc": "D1"}
    assert r["disposition"] == "사용" and r["rulesNeeded"] == ["기본", "감액"]

    [r] = cycle.author_rules([c], by_doc, run_one, lambda q, combo: ["기본"])
    assert r["disposition"] == "제외" and "겹치지 않음" in r["why"]
    [r] = cycle.author_rules([c], by_doc, run_one, lambda q, combo: None)
    assert r["disposition"] == "사람 확인"


def test_verified_relations_only_are_combined_but_the_rest_stay_visible():
    """1형 감액을 3형에 붙인 것 같은 관계는 출제에 안 쓰되, 지도에 보이게 남김 (12/30)."""
    bundles, _ = _bundles()
    pages = [{"doc_id": "D1", "page": n, "text": f"원문{n}"} for n in range(1, 8)]
    said = {"R001-C002": "ok"}

    def reply(user):
        items = json.loads(user.split("<items>\n")[1].split("\n</items>")[0])
        return {
            "items": [
                {"id": i["id"], "result": said.get(i["id"], "unrelated"), "why": "w"}
                for i in items
            ]
        }

    chat = FakeChat({"rule_check": reply})
    rules.verify(bundles, pages, chat)
    sent = chat.calls[0][1][-1]["content"]
    assert "원문1" in sent and "원문5" in sent and "원문7" not in sent
    assert [m["check"]["result"] for m in bundles[0]["modifiers"]] == [
        "ok",
        "unrelated",
    ]
    assert rules.combos(bundles, 5) == []  # 맞는 관계가 하나뿐이면 겹치는 사례가 아님
    said["R001-C003"] = "ok"
    assert len(rules.combos(rules.verify(bundles, pages, chat), 5)) == 1
    silent = FakeChat({"rule_check": lambda u: {"items": []}})
    rules.verify(bundles, pages, silent)
    assert {m["check"]["result"] for m in bundles[0]["modifiers"]} == {"unclear"}


def _scoped():
    """가상 여행자 보험: '실속형'의 감액은 '고급형' 보장에 걸리지 않고, 대기기간은 build가 빠뜨린 규칙."""

    def st(kind, text, page):
        return {"kind": kind, "text": text, "quote": text, "page": page, "doc": "D1"}

    return {
        "topics": [
            {
                "id": "T001",
                "title": "휴대품",
                "statements": [
                    st("금액 · 비율", "고급형 휴대품 손해는 1개당 30만원", 1),
                    st("예외", "가입 첫 달에는 절반만 지급", 2),
                    st("기한 · 기간", "휴대품 손해는 가입 3일 뒤부터 보장", 3),
                ],
            }
        ]
    }


PAGES_D1 = [
    {"doc_id": "D1", "page": 1, "text": "고급형 휴대품 손해는 1개당 30만원"},
    {"doc_id": "D1", "page": 2, "text": "실속형\n가입 첫 달에는 절반만 지급"},
    {"doc_id": "D1", "page": 3, "text": "휴대품 손해는 가입 3일 뒤부터 보장"},
]


def test_scope_is_read_from_the_page_and_blocks_other_plans_without_llm():
    said = {
        "C001": {"유형": ["고급형"], "보장": ["휴대품 손해"]},
        "C002": {"유형": ["실속형", "지어낸 유형"]},
        "C003": {"보장": ["휴대품손해"]},
    }
    chat = FakeChat(
        {
            "rule_scope": lambda u: {
                "items": [
                    {"id": k, "유형": [], "보장": [], "계약": [], "원인": [], **x}
                    for k, x in said.items()
                ]
            }
        }
    )
    rows = rules.scope(rules.claims(_scoped()), PAGES_D1, chat)
    base, cut, wait = rows
    assert cut["scope"]["유형"] == ["실속형"]  # 쪽에 없는 이름은 버림
    assert "실속형" in rules.conflict(base, cut)
    assert (
        rules.conflict(base, wait) == ""
    )  # 띄어쓰기만 다른 같은 보장, 빈 칸은 모두에게
    assert rules.conflict({"text": "x"}, cut) == ""

    b = {
        "id": "R001",
        "title": "t",
        "base": base,
        "modifiers": [{**cut, "type": "감액"}],
    }
    never = FakeChat({})
    rules.verify([b], PAGES_D1, never)
    check = b["modifiers"][0]["check"]
    assert check["result"] == "unrelated" and check["by"] == "code" and not never.calls


def test_fill_finds_the_rule_build_missed_and_records_empty_slots():
    rows = rules.claims(_scoped())
    rows[0]["scope"], rows[1]["scope"] = {"유형": ["고급형"]}, {"유형": ["실속형"]}
    b = {"id": "R001", "title": "휴대품", "base": rows[0], "modifiers": []}
    chat = FakeChat(
        {
            "rule_fill": lambda u: {
                "items": [
                    {
                        "base": "R001",
                        "found": [
                            {
                                "id": "C003",
                                "type": "기간",
                                "effect": "3일 전이면 못 받음",
                            },
                            {"id": "C002", "type": "감액", "effect": "후보에 없는 것"},
                            {"id": "C001", "type": "한도", "effect": "자기 자신"},
                        ],
                        "empty": ["한도", "우선"],
                    }
                ]
            }
        }
    )
    rules.fill([b], rows, chat)
    sent = chat.calls[0][1][-1]["content"]
    assert (
        "3일 뒤부터" in sent and "절반만" not in sent
    )  # 대상이 다른 문장은 후보에서 빠짐
    [m] = b["modifiers"]
    assert (m["id"], m["type"], m["by"]) == ("C003", "기간", "fill")
    assert b["empty"] == ["한도", "우선"]
    rules.fill([b], rows, chat)
    assert len(b["modifiers"]) == 1  # 두 번 돌려도 겹치지 않음


def test_prompts_do_not_name_one_product():
    """한 상품의 말이 프롬프트에 들어가면 다른 문서에서 틀림 (12/30 과적합 막기)."""
    for name in ("SCOPE", "FILL", "CHECK", "RELATE"):
        text = getattr(rules, name)
        assert not [w for w in ("1형", "치아", "임플란트", "보철", "교보") if w in text]


def test_place_follows_article_numbers_inside_the_same_contract_part():
    """'제2조에 따라'가 어느 조인지: 주계약과 특약에 같은 번호가 있으면 그 문장이 있는 쪽 것만 (12/30, 암 약관 27개 겹침)."""
    pages = [
        {
            "doc_id": "D1",
            "page": 1,
            "text": "제1조(목적) 이 계약은\n제2조(휴대품 보장) 1개당 30만원을 줍니다.\n"
            "제3조(감액) 첫 달은\n제2조(휴대품 보장)에 따른 금액의 절반만 줍니다.",
        },
        {
            "doc_id": "D1",
            "page": 2,
            "text": "이어지는 글입니다.\n제1조(특약 목적) 이 특약은\n제2조(지연 보장) 5만원을 줍니다.\n"
            "제3조(제한) 제2조의 금액은 한 번만 줍니다. 제9조는 없는 조입니다.",
        },
        {
            "doc_id": "D2",
            "page": 1,
            "text": "요약: 제2조의 금액을 줍니다. 제3조도 봅니다.",
        },
    ]

    def c(doc, page, quote):
        return {"id": quote, "doc": doc, "page": page, "quote": quote, "text": quote}

    rows = rules.place(
        [
            c("D1", 1, "제2조(휴대품 보장)에 따른 금액의 절반만"),
            c("D1", 2, "이어지는 글입니다"),
            c("D1", 2, "제2조의 금액은 한 번만 줍니다. 제9조는"),
            c("D2", 1, "제2조의 금액을 줍니다"),
        ],
        pages,
    )
    assert [r["article"] for r in rows] == [
        "제3조 감액",
        "제3조 감액",
        "제3조 제한",
        "",
    ]
    assert rows[0]["refs"] == ["제2조 휴대품보장"]  # 줄 머리에 온 참조는 제목이 아님
    assert rows[2]["refs"] == ["제2조 지연보장"]  # 특약 안의 제2조, 없는 조는 버림
    assert rows[3]["refs"] == []  # 다른 문서에서 둘 중 어느 것인지 모르면 잇지 않음


def test_fill_puts_a_rule_that_points_at_the_base_article_first():
    rows = rules.claims(_scoped())
    rows[0]["article"] = "제2조 휴대품 보장"
    rows[1]["refs"] = ["제2조 휴대품 보장"]
    b = {"id": "R001", "title": "휴대품", "base": rows[0], "modifiers": []}
    chat = FakeChat({"rule_fill": lambda u: {"items": []}})
    rules.fill([b], rows, chat, n=1)
    sent = chat.calls[0][1][-1]["content"]
    assert "절반만" in sent and "가리키는 조항: 제2조 휴대품 보장" in sent


def test_place_ignores_law_articles_and_reads_wrapped_titles():
    text = (
        "제1조(목적) 글\n제2조(납입이 늦은 경우 납입최고(독촉)와\n계약의 해지) 글\n"
        "제3조(확인) \n(별표1) “분류표”에서 정한 의료법 제2조의 의사와 제2조에 따른 해지를 확인합니다.\n"
        "(별표1)\n표에는 조항이 없습니다"
    )
    pages = [{"doc_id": "D1", "page": 1, "text": text}]
    quotes = ["의료법 제2조의 의사", "제2조에 따른 해지", "표에는 조항이 없습니다"]
    rows = rules.place(
        [{"id": q, "doc": "D1", "page": 1, "quote": q, "text": q} for q in quotes],
        pages,
    )
    assert [r["article"] for r in rows] == ["제3조 확인", "제3조 확인", ""]
    assert [r["refs"] for r in rows] == [
        [],
        ["제2조 납입이늦은경우납입최고독촉와계약의해지"],
        [],
    ]
