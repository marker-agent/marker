"""출제 실험 결정표 방식(author4.py): 결정표 → 코드 거르기 → 경우 만들기 → 질문 → 검사 → 다시 풀기. LLM은 가짜.

예시 문서는 지어낸 것 (가상 동호회 신고 규정).
"""

from __future__ import annotations

from agentic.author4 import (
    author_doc,
    boundary_issue,
    clarify_verdict,
    fact_issue,
    filter_rules,
    pick,
    variants,
)
from test_agentic import FakeChat

A = "회원 수가 100명 이상인 동호회는 결성한 날부터 7일 이내에 구청에 신고해야 합니다."
B_ = "회원 수가 100명 미만인 동호회는 결성한 날부터 30일 이내에 신고하면 됩니다."
C = "다만, 학교 안에서만 활동하는 동호회는 신고하지 않아도 됩니다."
PAGES = [
    {
        "doc_id": "club",
        "source": "club.pdf",
        "page": 1,
        "text": f"동호회 신고\n{A}\n{B_}",
        "chunk_id": "club-p1",
    },
    {
        "doc_id": "club",
        "source": "club.pdf",
        "page": 2,
        "text": f"신고 예외\n{C}\n문의는 구청으로.",
        "chunk_id": "club-p2",
    },
]


def out(text, quote, page):
    return {"text": text, "quote": quote, "page": page}


def cond(**kw):
    d = {
        "name": "회원 수",
        "value": "100명 이상",
        "fact_yes": "회원 100명",
        "fact_no": "회원 99명",
        "flip_outcome": out("결성일부터 30일 이내 신고", B_, 1),
        "quote": A,
        "page": 1,
    }
    d.update(kw)
    return d


def rule(**kw):
    d = {
        "keyword": "동호회 신고 기한",
        "who": "동호회를 만든 사람",
        "outcome": out("결성일부터 7일 이내 구청에 신고", A, 1),
        "conditions": [cond()],
        "exceptions": [
            {
                "name": "학교 안 동호회",
                "fact": "학교 안에서만 활동",
                "outcome": out("신고하지 않아도 됨", C, 2),
                "quote": C,
                "page": 2,
            }
        ],
        "decoys": [],
    }
    d.update(kw)
    return d


def test_boundary_checked_by_code():
    assert boundary_issue(cond()) == ""
    # 경계를 잘못 만든 것 (100명 '이상'인데 fact_no가 100명)
    assert "fact_no가 기준을 맞춤" in boundary_issue(cond(fact_no="회원 100명"))
    assert "fact_yes가 기준을 못 맞춤" in boundary_issue(cond(fact_yes="회원 90명"))
    # 사실에 숫자가 여럿이면 기준값과 가까운 것으로 봄 ("건물 1동"의 1이 아니라)
    assert (
        boundary_issue(
            cond(
                value="바닥면적 합계 1천제곱미터 이상",
                fact_yes="건물 1동, 바닥면적 합계 1,000제곱미터",
                fact_no="건물 1동, 바닥면적 합계 999제곱미터",
            )
        )
        == ""
    )
    # 등급은 숫자 크기와 반대라 못 봄
    assert (
        boundary_issue(cond(value="3급 이상", fact_yes="2급 대상", fact_no="해당 없음"))
        == ""
    )
    # 숫자 기준이 아니면 못 봄 ("" = 거르지 않음)
    assert (
        boundary_issue(cond(value="법인인 동호회", fact_yes="법인", fact_no="개인"))
        == ""
    )


def test_filter_drops_unquoted_and_guessed_flip():
    r1 = rule()
    r2 = rule(
        keyword="지어낸 결론",
        outcome=out("10일 이내", "동호회는 10일 이내에 신고합니다.", 1),
    )
    r3 = rule(
        keyword="짐작한 경계",
        conditions=[cond(flip_outcome=out("신고 안 해도 됨", "", 0))],
    )
    kept, dropped = filter_rules([r1, r2, r3], PAGES)
    assert [r["keyword"] for r in kept] == ["동호회 신고 기한", "짐작한 경계"]
    assert (
        kept[0]["conditions"][0]["flip_ok"] and not kept[1]["conditions"][0]["flip_ok"]
    )
    whys = {(d["keyword"], d["why"]) for d in dropped}
    assert ("지어낸 결론", "결론 인용이 원문에 없음") in whys
    assert ("짐작한 경계", "바뀐 결론을 원문에서 못 읽음") in whys


def test_variants_kinds_and_facts():
    kept, _ = filter_rules([rule()], PAGES)
    vs = variants(kept[0], "club-R1")
    assert [v["kind"] for v in vs] == ["기본", "경계", "예외", "되묻기"]
    base, flip, exc, ask = vs
    assert base["facts"] == ["회원 100명"] and flip["facts"] == ["회원 99명"]
    assert (
        flip["outcome"].startswith("결성일부터 30일")
        and flip["key_fact"] == "회원 99명"
    )
    assert (
        exc["facts"] == ["회원 100명", "학교 안에서만 활동"]
        and exc["outcome"] == "신고하지 않아도 됨"
    )
    assert (
        ask["facts"] == []
        and ask["omit"] == ["회원 수"]
        and "회원 99명이면" in ask["outcome"]
    )
    # 예외 문항은 원래 결론이 적용되는지 물음 (예외 문장을 그대로 묻지 않게)
    assert exc["ask_about"] == "결성일부터 7일 이내 구청에 신고"
    # 함정 종류부터, 같은 종류 안에서는 규칙마다 돌아가며
    two = pick([vs, variants(kept[0], "club-R2")], limit=3)
    assert [(v["rule"], v["kind"]) for v in two] == [
        ("club-R1", "경계"),
        ("club-R2", "경계"),
        ("club-R1", "예외"),
    ]


def test_no_clarify_from_exception():
    """경계 결론이 원문에 없으면 되묻기도 안 만듦 (예외로 되묻기는 보통 답이 하나로 정해짐)."""
    r = rule(conditions=[cond(flip_outcome=out("", "", 0))])
    kept, _ = filter_rules([r], PAGES)
    assert [v["kind"] for v in variants(kept[0], "club-R1")] == ["기본", "예외"]


def test_omitted_value_also_in_kept_fact_is_fine():
    v = {"facts": ["지상 11층 업무시설"], "omit_facts": ["층수 11층 이상인 아파트"]}
    assert fact_issue(v, "지상 11층 업무시설인데 방염 해야 하나요?") == ""


def test_fact_issue():
    kept, _ = filter_rules([rule()], PAGES)
    _, flip, _, ask = variants(kept[0], "club-R1")
    assert (
        fact_issue(flip, "회원이 99명인 동호회를 만들었어요. 언제까지 신고해요?") == ""
    )
    assert "가르는 사실이 질문에 없음" in fact_issue(
        flip, "작은 동호회를 만들었어요. 언제까지 신고해요?"
    )
    assert fact_issue(ask, "동호회를 만들었어요. 언제까지 신고해요?") == ""
    assert "뺀 조건이 질문에 있음" in fact_issue(
        ask, "회원 100명 동호회를 만들었어요. 언제까지 신고해요?"
    )


def test_clarify_verdict():
    assert clarify_verdict({"missing_condition": "회원 수: 100명 이상이면 7일"}) == (
        "",
        [],
    )
    why, flags = clarify_verdict({"missing_condition": "", "answer": "7일 이내입니다."})
    assert why == "" and flags[0].startswith("다른 답 가능: 되묻기 문항인데")


def test_author_doc_end_to_end():
    w = [
        {
            "variant": 4,
            "question": "회원이 100명인 동호회를 새로 만들었어요. 구청에 언제까지 신고해야 하나요?",
            "answer": "결성한 날부터 7일 이내에 신고해야 합니다.",
            "evidence": [{"page": 1, "quote": A, "asked": True}],
            "why_hard": "100명 미만 30일과 헷갈림",
        },
        {
            "variant": 1,
            "question": "회원이 99명인 동호회를 새로 만들었어요. 구청에 언제까지 신고해야 하나요?",
            "answer": "결성한 날부터 30일 이내에 신고하면 됩니다.",
            "evidence": [{"page": 1, "quote": B_, "asked": True}],
            "why_hard": "100명 이상 7일과 헷갈림",
        },
        {
            "variant": 2,
            "question": "회원 100명이고 학교 안에서만 활동하는 동호회를 만들었어요. 구청에 신고해야 하나요?",
            "answer": "아니요, 신고하지 않아도 됩니다.",
            "evidence": [{"page": 2, "quote": C, "asked": True}],
            "why_hard": "7일 신고와 헷갈림",
        },
        {
            "variant": 3,
            "question": "동호회를 새로 만들었어요. 구청에 언제까지 신고해야 하나요?",
            "answer": "조건에 따라 다릅니다. 회원 100명 이상이면 7일, 미만이면 30일 이내입니다.",
            "evidence": [
                {"page": 1, "quote": A, "asked": True},
                {"page": 1, "quote": B_, "asked": True},
            ],
            "why_hard": "",
        },
    ]
    rc = [
        {
            "answer": "30일 이내",
            "in_doc": True,
            "quote": B_,
            "missing_condition": "",
            "stage_mix": "",
            "other_answer": "",
            "common_knowledge": False,
        },
        {
            "answer": "아니요, 신고하지 않아도 됩니다",
            "in_doc": True,
            "quote": C,
            "missing_condition": "",
            "stage_mix": "",
            "other_answer": "",
            "common_knowledge": False,
        },
        {
            "answer": "회원 수에 따라 7일 또는 30일",
            "in_doc": True,
            "quote": A,
            "missing_condition": "회원 수: 100명 이상이면 7일, 미만이면 30일",
            "stage_mix": "",
            "other_answer": "",
            "common_knowledge": False,
        },
        {
            "answer": "7일 이내",
            "in_doc": True,
            "quote": A,
            "missing_condition": "",
            "stage_mix": "",
            "other_answer": "",
            "common_knowledge": False,
        },
    ]
    chat = FakeChat(
        {
            "table": lambda u: {"rules": [rule()]},
            "written4": lambda u: {"questions": w},
            "recheck": lambda u: {"items": rc},
        }
    )
    got = author_doc("club", PAGES, {k: chat for k in ("table", "write", "recheck")})
    recs = got["records"]
    assert [c[0] for c in chat.calls] == ["table", "written4", "recheck"]
    assert [(r["kind"], r["disposition"]) for r in recs] == [
        ("경계", "사용"),
        ("예외", "사용"),
        ("되묻기", "사용"),
        ("기본", "사용"),
    ]
    assert {r["rule"] for r in recs} == {"club-R1"}
    assert recs[0]["tags"]["skill"] == "경계값"
    # 다시 풀기에는 정답을 안 보여 줌, 질문 쓰기에는 정해 준 사실 · 뺄 조건이 감
    check_user = chat.calls[2][1][-1]["content"]
    assert "30일 이내에 신고하면" not in check_user.split("<questions>")[1]
    write_user = chat.calls[1][1][-1]["content"]
    assert '"omit": [\n   "회원 수"\n  ]' in write_user or '"회원 수"' in write_user


def test_question_missing_key_fact_is_dropped():
    w = [
        {
            "variant": i,
            "question": "동호회를 만들었어요. 언제까지 신고해요?",
            "answer": "7일 이내입니다.",
            "evidence": [{"page": 1, "quote": A, "asked": True}],
            "why_hard": "",
        }
        for i in (1, 2)
    ]
    chat = FakeChat(
        {
            "table": lambda u: {"rules": [rule(exceptions=[])]},
            "written4": lambda u: {"questions": w},
            "recheck": lambda u: {
                "items": [
                    {
                        "answer": "7일",
                        "in_doc": True,
                        "quote": A,
                        "missing_condition": "회원 수",
                        "stage_mix": "",
                        "other_answer": "",
                        "common_knowledge": False,
                    }
                ]
            },
        }
    )
    got = author_doc("club", PAGES, {k: chat for k in ("table", "write", "recheck")})
    by = {r["kind"]: r for r in got["records"]}
    assert (
        "가르는 사실이 질문에 없음" in by["경계"]["why"]
        and by["경계"]["disposition"] == "제외"
    )
    assert by["기본"]["why"] == "질문을 안 씀"
