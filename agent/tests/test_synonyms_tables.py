"""동의어 확장(evidence.synonyms) · 표 행 질의(evidence.table_rows). LLM 0번."""

from __future__ import annotations

import json

from agentic.harness import Harness
from agentic.rag import Library
from evidence.synonyms import expand, from_pages, load_glossary, merge
from evidence.table_rows import check_claim, locate, parse_tables
from test_agentic import PAGES, FakeChat, handlers

TABLE_PAGE = {
    "chunk_id": "PUB-D05-p11",
    "text": """자원순환보증금액
[표] 자원순환보증금액
| 대상 품목 | 규격 | 2016년 12월 31일 이전 출고 기준 | 2017년 1월 1일 이후 출고 기준 |
| --- | --- | --- | --- |
| 빈용기 | 190㎖ 미만 | 20원/개 | 70원/개 |
| 빈용기 | 190㎖ 이상 400㎖ 미만 | 40원/개 | 100원/개 |
| 빈용기 | 400㎖ 이상 1,000㎖ 미만 | 50원/개 | 130원/개 |
| 빈용기 | 1,000㎖ 이상 | 100원 이상 300원 이하/개 | 350원/개 |
| 1회용 컵 | - | 300원/개 | 300원/개 |
그 밖의 본문""",
}


# ── 동의어 ──


def test_synonyms_from_document_aliases_and_acronyms():
    pages = [
        {"text": '대학수학능력시험(이하 "수능"이라 한다)은 11월에 본다.'},
        {"text": "식품안전관리인증기준(HACCP) 적용 업소"},
        {"text": '이 법에 따른 청소년(이하 "청소년"이라 함)'},  # 앞말 == 약칭이면 버림
    ]
    syn = from_pages(pages)
    assert "대학수학능력시험" in syn["수능"] and "수능" in syn["대학수학능력시험"]
    assert "식품안전관리인증기준" in syn["HACCP"]
    assert "청소년" not in syn


def test_expand_adds_partners_once(tmp_path):
    g = tmp_path / "g.json"
    g.write_text(
        json.dumps({"포크레인": ["굴착기"]}, ensure_ascii=False), encoding="utf-8"
    )
    syn = merge(load_glossary(g), {"수능": {"대학수학능력시험"}})
    assert expand("학교 옆 포크레인 공사", syn) == "학교 옆 포크레인 공사 굴착기"
    assert expand("굴착기 신고", syn) == "굴착기 신고 포크레인"
    assert expand("수능 성적", None) == "수능 성적"
    assert (
        expand("대학수학능력시험 수능", {"수능": {"대학수학능력시험"}})
        == "대학수학능력시험 수능"
    )


def test_library_search_uses_synonyms_only_when_given():
    pages = [
        {
            "doc_id": "edu",
            "source": "edu.pdf",
            "page": 1,
            "text": "대학수학능력시험은 11월 19일에 실시합니다.",
        },
        {
            "doc_id": "edu",
            "source": "edu.pdf",
            "page": 2,
            "text": "모의평가는 언제 보는지 학교에서 따로 안내합니다.",
        },
        {
            "doc_id": "edu",
            "source": "edu.pdf",
            "page": 3,
            "text": "고교학점제 과목 선택 안내와 수강 신청 방법.",
        },
        {
            "doc_id": "edu",
            "source": "edu.pdf",
            "page": 4,
            "text": "학교생활기록부 기재 요령과 출결 관리.",
        },
    ]
    q = "수능 언제 봐요"
    plain = Library(pages).hybrid(q, 1)[0]["chunk_id"]
    syn = Library(pages, synonyms={"수능": {"대학수학능력시험"}}).hybrid(q, 1)[0][
        "chunk_id"
    ]
    assert plain == "edu-p2" and syn == "edu-p1"


# ── 표 행 질의 ──


def test_parse_tables_title_rows_and_skips_toc():
    t = parse_tables(TABLE_PAGE["text"])
    assert (
        len(t) == 1 and t[0]["title"] == "자원순환보증금액" and len(t[0]["rows"]) == 5
    )
    toc = "| 빈집 이용 및 관리 . . . . . . . . . . 3 |\n| 1. 개요 . . . . . . . . . 5 |\n| 2. 신고 . . . . . . . . 7 |"
    assert parse_tables(toc) == []


def test_locate_finds_row_and_column():
    h = locate(["300원 이하"], [TABLE_PAGE])
    assert (
        h and h[0]["row"] == ["빈용기", "1,000㎖ 이상"] and "2016년" in h[0]["column"]
    )


def test_check_claim_flags_value_without_its_row_condition():
    # W1-38 v02 모양: 크기 · 출고 시기를 말하지 않고 한 행의 값만
    r = check_claim(
        "100원 이상 300원 이하예요", "빈 병을 돌려주면 보증금이 얼마예요?", [TABLE_PAGE]
    )
    assert "condition_unstated" in r["flags"] and "1,000㎖ 이상" in r["notes"][0]


def test_check_claim_quiet_when_condition_is_said_or_value_unique_to_asked_row():
    ok = check_claim(
        "1,000㎖ 이상 빈용기는 350원이에요",
        "1리터 넘는 빈용기 2017년 이후 출고분 보증금은?",
        [TABLE_PAGE],
    )
    assert ok["flags"] == []
    cup = check_claim(
        "1회용 컵 보증금은 300원/개입니다.", "1회용 컵 보증금은 얼마예요?", [TABLE_PAGE]
    )
    assert (
        cup["flags"] == [] and cup["cells"][0]["row"][0] == "1회용 컵"
    )  # 같은 300원이라도 컵 행을 고름


def test_check_claim_other_row():
    r = check_claim(
        "20원이에요",
        "190㎖ 이상 400㎖ 미만 빈용기 보증금은 얼마예요?",
        [TABLE_PAGE],
    )
    assert "other_row" in r["flags"]


def test_harness_table_check_is_off_by_default_and_reports_only():
    chat = FakeChat(handlers())
    lib = Library(PAGES, chat=chat)
    h = Harness(lib, chat, chat)
    v = h.grade("일반 상품 10일째 환불돼요?", "네, 14일 이내라 가능해요.")
    assert "tableChecks" not in v
    h.table_check = True
    v2 = h.grade("일반 상품 10일째 환불돼요?", "네, 14일 이내라 가능해요.")
    assert (
        v2["tableChecks"] == [] and v2["verdict"] == v["verdict"]
    )  # 표 없음 → 비어 있음, 판정 그대로
