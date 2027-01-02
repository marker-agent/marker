"""출제 계획표 2단계(author.py): 칸마다 출제 → 유형별 검사 → 검증 → 시험지 · 열쇠. LLM은 가짜.

예시 문서는 test_agentic의 지어낸 쇼핑몰 환불 규정.
"""

from __future__ import annotations

from agentic.author import author_cell, check_type, to_exam
from agentic.harness import Harness
from agentic.rag import Library
from agentic.runtime import Runtime
from test_agentic import PAGES, FakeChat, expected_for, handlers

Q1 = "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다."
Q2 = "불량 상품은 수령 후 30일 이내에 환불 또는 교환할 수 있습니다."


def cell(skill, typ="short", pages=("shop-p1", "shop-p2"), **kw):
    return {
        "cell": kw.get("n", 1),
        "skill": skill,
        "type": typ,
        "media": "text",
        "doc": "shop",
        "pages": list(pages),
        "region": "pair",
        "why": "",
        "persona": "일반인",
        "level": "L1",
        "length": "short",
        "group": "",
    }


def authored(question="일반 상품이랑 불량 상품은 환불 기한이 어떻게 달라요?", **kw):
    a = {
        "question": question,
        "intended_answer": "일반 상품은 14일 이내 환불 가능, 불량 상품은 30일",
        "facts": [
            {"text": "일반 14일", "required": True, "quote": Q1, "chunkId": ""},
            {"text": "불량 30일", "required": True, "quote": Q2, "chunkId": ""},
        ],
        "doc_term": "",
        "everyday_term": "",
        "premise": "",
        "branches": [],
        "note": "",
    }
    a.update(kw)
    return a


def both(u):
    """모범 답이 두 쪽을 다 담음 (하위 질의 왕복 일치용)."""
    e = expected_for(u)
    e["answer"] = "일반 상품은 14일, 불량 상품은 30일 이내 환불 가능"
    e["points"].append({**e["points"][0], "quote": Q2, "chunkId": "shop-p2"})
    return e


def setup(a, **over):
    over.setdefault("expected_answer", both)
    chat = FakeChat(handlers(authored=lambda u: a, **over))
    lib = Library(PAGES, chat=chat)
    return chat, lib, Harness(lib, chat, chat)


def test_multihop_passes_and_exports():
    chat, lib, h = setup(authored())
    r = author_cell(cell("하위 질의"), lib, h, chat, {})
    assert r["ok"], r.get("why")
    assert [f["chunkId"] for f in r["answer"]["facts"]] == ["shop-p1", "shop-p2"]
    exam, key = to_exam([r, {"ok": False, "cell": cell("함정")}], "SHOP")
    assert len(exam) == len(key) == 1
    e, k = exam[0], key[0]
    assert set(e) == {
        "id",
        "text",
        "gold_answer",
        "goldFacts",
        "gold_source",
        "gold_pages",
        "sourceChunkId",
    }
    assert e["id"] == "SHOP-P01" and e["gold_pages"] == [1, 2]
    assert e["sourceChunkId"] == "shop-p1"
    assert k["skill"] == "하위 질의" and len(k["quotes"]) == 2


def test_single_hop_and_fake_quote_rejected():
    one = authored(
        facts=[{"text": "일반 14일", "required": True, "quote": Q1, "chunkId": ""}]
    )
    chat, lib, h = setup(one)
    assert "단일 홉" in author_cell(cell("하위 질의"), lib, h, chat, {})["why"]
    fake = authored(
        facts=[
            {"text": "x", "required": True, "quote": "환불은 1년 안에", "chunkId": ""}
        ]
    )
    chat, lib, h = setup(fake)
    assert "원문에 없음" in author_cell(cell("하위 질의"), lib, h, chat, {})["why"]
    chat, lib, h = setup(authored(question="", note="근거 부족"))
    assert "출제 못 함" in author_cell(cell("하위 질의"), lib, h, chat, {})["why"]


def test_trap_needs_unanswerable_expected():
    trap = authored(
        question="해외 직구 상품도 환불돼요?",
        intended_answer="문서에 없어서 답할 수 없음 (해외 직구)",
        facts=[],
    )
    chat, lib, h = setup(trap)
    r = author_cell(cell("함정", "trap"), lib, h, chat, {})
    assert not r["ok"] and "함정이 아님" in r["why"]

    def none(u):
        return {**expected_for(u), "answerable": False, "points": []}

    chat, lib, h = setup(trap, expected_answer=none)
    r = author_cell(cell("함정", "trap"), lib, h, chat, {})
    assert r["ok"], r.get("why")
    exam, key = to_exam([r], "SHOP")
    assert exam[0]["gold_answer"] == "" and exam[0]["gold_pages"] == []
    assert key[0]["trap_answer"]["intendedVerdict"] == "unknown_ok"


def test_type_checks():
    lib = Library(PAGES)
    pages = [lib.get("shop-p1")]
    one = [{"text": "14일", "required": True, "quote": Q1, "chunkId": "shop-p1"}]
    # 틀린 전제: 질문의 값이 원문 값과 같으면 전제가 안 틀림
    same = authored(question="14일 안에만 환불하면 되죠?", facts=one, premise="14일")
    assert "안 틀림" in check_type(cell("틀린 전제", "false_premise"), same, pages, lib)
    wrong = authored(question="7일 안에만 환불하면 되죠?", facts=one, premise="7일")
    assert check_type(cell("틀린 전제", "false_premise"), wrong, pages, lib) == ""
    # 애매: 갈래 둘 이상
    assert "갈래" in check_type(
        cell("애매", "ambiguous"), authored(facts=one), pages, lib
    )
    # 질의 구성: 표 행 인용
    assert "표 행" in check_type(cell("질의 구성"), authored(facts=one), pages, lib)
    # 그림 · 스캔: 인용이 OCR 부분에만
    ocr = {"chunk_id": "x-p1", "text": "본문\n[그림에서 읽은 글]\n접수 마감 17시"}
    f = [
        {"text": "17시", "required": True, "quote": "접수 마감 17시", "chunkId": "x-p1"}
    ]
    assert check_type(cell("그림 · 스캔 읽기"), authored(facts=f), [ocr], lib) == ""
    # 질의 확장: 용어 짝
    assert "짝" in check_type(cell("질의 확장"), authored(facts=one), pages, lib)


def test_expansion_drops_when_doc_term_survives():
    a = authored(
        question="수령 후 며칠 안에 환불돼요?",
        intended_answer="14일 이내 환불 가능",
        facts=[{"text": "14일", "required": True, "quote": Q1, "chunkId": ""}],
        doc_term="수령",
        everyday_term="받은 날",
    )
    chat, lib, h = setup(a)  # 가짜 말 바꾸기는 그대로 돌려줌 → 문서 용어가 남음
    r = author_cell(cell("질의 확장", pages=("shop-p1",)), lib, h, chat, {})
    assert "문서 용어" in r["why"]


def test_ambiguous_key_has_branches():
    a = authored(
        question="환불 기한이 며칠이에요?",
        intended_answer="일반 상품 14일 이내 환불 가능, 상품 종류에 따라 다름",
        branches=[
            {"userReply": "일반 상품", "answer": "14일"},
            {"userReply": "불량 상품", "answer": "30일"},
        ],
    )
    chat, lib, h = setup(a)
    r = author_cell(cell("애매", "ambiguous"), lib, h, chat, {})
    assert r["ok"], r.get("why")
    _, key = to_exam([r], "SHOP")
    assert [b["userReply"] for b in key[0]["clarify"]["branches"]] == [
        "일반 상품",
        "불량 상품",
    ]


def test_runtime_author_summary(tmp_path):
    chat = FakeChat(handlers(authored=lambda u: authored(), expected_answer=both))
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )
    plan = {"hash": "h", "cells": [cell("하위 질의"), cell("하위 질의", n=2)]}
    got = rt.author(plan, "shop", max_usd=1.0)
    assert got["summary"]["passed"] == 2 and len(got["exam"]) == 2
    assert got["summary"]["bySkill"]["하위 질의"] == {"made": 2, "passed": 2}
    assert got["exam"][1]["id"] == "shop-P02"
