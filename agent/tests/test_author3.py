"""출제 v1.2(author3.py): 지점 찾기 → 주변 확인(코드) → 질문 → 검사 · 다시 풀기 → 고치기 → 고르기. LLM은 가짜.

예시 문서는 지어낸 것 (가상 쇼핑몰 환불 규정 + 가상 설비 표).
"""

from __future__ import annotations

import json

from agentic import intent_check
from agentic.author3 import (
    _point_card,
    author_doc,
    clues,
    near_pages,
    prepare,
    select,
    trap_hits,
)
from agentic.runtime import Runtime
from test_agentic import PAGES, FakeChat
from test_author2 import Q1, Q2, pages, q, rc

TABLE = (
    "설비 기준은 다음과 같습니다.\n"
    "| 소화 상자 | 모든 매장에 설치 |\n"
    "| 큰 소화 상자 | 매장 면적 3천㎡ 이상 |\n"
    "| 경보기 | 지하 매장 바닥면적 150㎡ 이상 |\n"
    "다만, 임시 매장은 위 기준에 따르지 않을 수 있습니다.\n"
    "배송 안내는 다음 장에 있습니다."
)


def point(typ="직접 확인", evidence=None, **kw):
    d = {
        "type": typ,
        "rule": "일반 상품은 수령 후 14일 이내 환불",
        "conditions": ["일반 상품인지 불량 상품인지"],
        "flip": {"change": "", "after": "", "evidence": []},
        "decoy": "불량 상품 30일",
        "decoy_page": 2,
        "missing": "",
        "subject_terms": [],
        "search_terms": [],
        "evidence": [{"page": 1, "quote": Q1}] if evidence is None else evidence,
    }
    d.update(kw)
    return d


def written(i, **kw):
    return {"point": i, **q(**kw)}


def test_clues_table_rows_and_markers():
    ps = [{"page": 5, "text": TABLE}]
    got = clues(
        [{"page": 5, "quote": "| 경보기 | 지하 매장 바닥면적 150㎡ 이상 |"}], ps
    )
    texts = [c["text"] for c in got]
    # 같은 표의 다른 행(면적 3천㎡ 기준)과 바로 아래 '다만 …' 단서를 붙임 (M-02 · M-12)
    assert any("3천㎡" in t for t in texts) and any(t.startswith("다만") for t in texts)
    assert {c["kind"] for c in got} == {"같은 표", "단서"}
    assert not any("배송 안내" in t for t in texts)


def test_trap_hits_and_prepare():
    ps = pages()
    assert trap_hits(["배송 안내"], ["해외 배송 환불"], ps) == ([], [])
    hits, loose = trap_hits(
        ["배송 안내"], ["출고합니다", "ab"], ps
    )  # 너무 짧은 말은 안 찾음
    assert [h["page"] for h in hits] == [3] and loose == []
    # 속성어만 다른 맥락(불량 상품 쪽)에 있고 대상어 근처가 아니면 버리지 않고 loose로 남김 (CX-15 다른 전화번호)
    hits, loose = trap_hits(["배송 안내"], ["30일 이내"], ps)
    assert hits == [] and [h["page"] for h in loose] == [2]
    got = prepare(
        [
            point(),
            point(
                "문서에 없음",
                evidence=[],
                missing="출고 기한",
                subject_terms=["배송 안내"],
                search_terms=["3일 안에 출고"],
            ),
            point(evidence=[{"page": 1, "quote": "환불은 1년 안에 됩니다"}]),
            point(
                "문서에 없음", evidence=[], search_terms=["출고 기한"]
            ),  # 대상어 없음
        ],
        ps,
    )
    assert got[0]["why"] == ""
    assert "함정 검색어가 대상 근처에 있음" in got[1]["why"]
    assert "원문에 없음" in got[2]["why"]
    assert "확인 못 함" in got[3]["why"]  # 예전엔 검색어가 비면 그냥 통과


def test_trap_checks_every_registered_doc():
    # 봇은 등록된 문서를 다 가짐 → 다른 문서에 답이 있으면 '문서에 없음'이 아님
    other = {
        "doc_id": "faq",
        "page": 7,
        "text": "해외 배송 상품의 환불은 수령 후 7일 이내에 신청합니다.",
    }
    p = point(
        "문서에 없음",
        evidence=[],
        missing="해외 배송 환불 기한",
        subject_terms=["해외 배송 상품"],
        search_terms=["7일 이내"],
    )
    assert prepare([dict(p)], pages())[0]["why"] == ""  # 이 문서만 보면 없음
    got = prepare([dict(p)], pages(), pages() + [other])[0]
    assert "faq 쪽 7" in got["why"]


def test_flip_checked_and_sent_to_writer():
    flip = {
        "change": "일반 상품 → 불량 상품",
        "after": "수령 후 30일 이내 환불 또는 교환",
        "evidence": [{"page": 1, "quote": Q2}],  # 쪽을 틀리게 적어도 코드가 고침
    }
    got = prepare(
        [
            point("조건 적용"),  # 조건 유형인데 반례 없음 → 버림
            point(
                "조건 적용",
                flip={**flip, "evidence": [{"page": 2, "quote": "30일 뒤에도 됩니다"}]},
            ),
            point("조건 적용", flip=flip),
            point(),  # 직접 확인은 반례가 없어도 됨
        ],
        pages(),
    )
    assert got[0]["why"].startswith("반례 없음")
    assert got[1]["why"].startswith("반례 인용이 원문에 없음")
    assert got[2]["why"] == "" and got[2]["point"]["flip"]["evidence"][0]["page"] == 2
    assert got[3]["why"] == ""
    card = _point_card(1, got[2])
    assert card["flip"]["change"] == "일반 상품 → 불량 상품"
    assert "flip" not in _point_card(2, got[3])


def _run(pts, written_qs, types):
    chat = FakeChat(
        {
            "points": lambda u: {"points": pts},
            "written": lambda u: {"questions": written_qs},
            "recheck": lambda u: {"items": [rc()] * 5},
            "fixed": lambda u: {"items": []},
        }
    )
    return author_doc(
        "shop", pages(), types, {k: chat for k in ("find", "write", "recheck", "fix")}
    )


def test_written_matched_by_point_number_only():
    # 예전 버그: 2번 질문만 오면 1번 자리에 순서로 채워 같은 질문을 두 번 쓰고 유형을 1번 것으로 덮었음
    pts = [point("전제 교정"), point()]
    out = _run(pts, [written(2)], ["전제 교정", "직접 확인"])
    assert out[0]["why"] == "질문을 안 씀" and out[0]["q"] is None
    assert out[1]["q"]["type"] == "직접 확인"
    out = _run([point(), point()], [written(1), written(1)], ["직접 확인"] * 2)
    assert [r["why"] for r in out] == ["질문 번호가 겹침", "질문을 안 씀"]


def test_near_pages():
    ps = pages()
    assert [p["page"] for p in near_pages(ps, {1})] == [1, 2]
    assert near_pages(ps, {0}) == []


def test_pipeline_fixes_and_selects():
    pts = [
        point(),
        point("전제 교정", rule="일반 상품 환불 기한 14일"),
        point(
            "문서에 없음",
            evidence=[],
            missing="해외 배송 상품 환불",
            subject_terms=["해외 배송 상품"],
            search_terms=["해외 배송"],
            decoy_page=3,
        ),
        point(
            "문서에 없음",
            evidence=[],
            subject_terms=["배송 안내"],
            search_terms=["출고합니다"],
        ),  # 문서에 있음 → 코드가 버림
    ]
    w = [
        written(1, question="쇼핑몰 일반 상품은 받은 뒤 며칠 안에 환불돼요?"),
        written(
            2,
            type="전제 교정",
            question="쇼핑몰 일반 상품은 받고 30일 안이면 환불되죠?",
            answer="아니요. 일반 상품은 수령 후 14일 이내입니다.",
            premise="30일",
        ),
        written(
            3,
            type="문서에 없음",
            question="쇼핑몰에서 해외 배송으로 받은 상품도 환불돼요?",
            answer="문서에 없음. 해외 배송 상품 환불 내용 없음",
            evidence=[],
        ),
    ]
    fixed = dict(
        q(question="쇼핑몰에서 산 일반 상품(불량 아님)은 받은 뒤 며칠 안에 환불돼요?"),
        give_up=False,
    )
    rechecks = iter(
        [
            {
                "items": [
                    rc(other="불량 상품이면 30일로 읽힐 수 있음"),
                    rc(answer="아니요, 14일 이내입니다."),
                    rc(answer="해외 배송 언급 없음", in_doc=False, quote=""),
                ]
            },
            {"items": [rc()]},  # 고친 질문 다시 풀기
        ]
    )
    chat = FakeChat(
        {
            "points": lambda u: {"points": pts},
            "written": lambda u: {"questions": w},
            "recheck": lambda u: next(rechecks),
            "fixed": lambda u: {"items": [fixed]},
        }
    )
    chats = {k: chat for k in ("find", "write", "recheck", "fix")}
    out = author_doc("shop", pages(), ["직접 확인", "전제 교정", "문서에 없음"], chats)
    names = [c[0] for c in chat.calls]
    assert names == ["points", "written", "recheck", "fixed", "recheck"]
    ok = [r for r in out if r["ok"]]
    assert [r["q"]["type"] for r in ok] == ["직접 확인", "전제 교정", "문서에 없음"]
    # '다른 답 가능'이던 직접 확인은 고쳐서 통과, 원래 질문은 fixedFrom에
    first = ok[0]
    assert "불량 아님" in first["q"]["question"] and first["flags"] == []
    assert "30일로 읽힐" in first["fixedFrom"]["problem"]
    dropped = [r for r in out if not r["ok"]]
    assert len(dropped) == 1 and "함정 검색어" in dropped[0]["why"]
    # ③ 질문 쓰기는 지점이 있는 쪽만 (문서 전문이 아님), 단서 · 미끼가 같이 감
    write_user = chat.calls[1][1][-1]["content"]
    assert (
        write_user.startswith('<pages doc="shop">')
        and "불량 상품 30일 (쪽 2)" in write_user
    )
    # 다시 풀기에는 정답을 안 보여 줌
    check_user = chat.calls[2][1][-1]["content"]
    assert (
        check_user.startswith('<document id="shop">') and "[쪽 3]" in check_user
    )  # 문서 전문
    assert "14일" not in check_user.split("<questions>")[1]


def test_fix_failure_keeps_flagged_original():
    pts = [point()]
    chat = FakeChat(
        {
            "points": lambda u: {"points": pts},
            "written": lambda u: {"questions": [written(1)]},
            "recheck": lambda u: {"items": [rc(other="다르게 읽힘")]},
            "fixed": lambda u: {
                "items": [dict(q(question="표에서 기한은요?"), give_up=False)]
            },
        }
    )
    out = author_doc(
        "shop",
        pages(),
        ["직접 확인"],
        {k: chat for k in ("find", "write", "recheck", "fix")},
    )
    # 고친 질문이 코드 검사에 걸림 → 원래(표시만 있던 통과) 질문으로 되돌림
    assert out[0]["ok"] and out[0]["flags"] and "fixedFrom" not in out[0]
    assert out[0]["fixTried"].startswith("고친 뒤 실패해 원래 질문으로")


def test_select_prefers_unflagged_and_marks_spare():
    def r(t, flags=()):
        return {"ok": True, "q": {"type": t}, "flags": list(flags), "why": ""}

    a, b, c = r("직접 확인", ["다른 답 가능: x"]), r("직접 확인"), r("조건 적용")
    recs = [a, b, c]
    select(recs, ["직접 확인", "예외 판단"])
    # 직접 확인은 표시 없는 b, 예외 판단이 없으니 남은 것 중 표시 없는 c로 수를 채움, a는 예비
    assert b["ok"] and c["ok"] and not a["ok"] and a["spare"]


def test_runtime_author3(tmp_path):
    chat = FakeChat(
        {
            "points": lambda u: {"points": [point(), point()]},
            "written": lambda u: {
                "questions": [
                    written(1),
                    written(2, question="쇼핑몰 일반 상품 환불 기한이 며칠이에요?"),
                ]
            },
            "recheck": lambda u: {"items": [rc(), rc()]},
            "fixed": lambda u: {"items": []},
        }
    )
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )
    got = rt.author3("shop", {"직접 확인": 1})
    s = got["summary"]
    assert s["passed"] == 1 and s["spare"] == 1 and s["dropped"] == []
    assert set(s["cost"]["byPart"]) == {"find", "write", "recheck"}


def test_clues_numbered_list_and_note():
    # PDF 줄바꿈 · 번호 항목 사이에서도 근거 위치를 찾고, 바로 아래 ※ 단서를 붙임 (M-12 군 지역)
    text = (
        "매장을 열 때에는 다음의 기준에 따라야 합니다.\n"
        "1. 진열 공간의 바닥면적 합이 150제곱미터 이상\n"
        "일 것\n"
        "2. 창고를 따로 1개 이상 둘 것\n"
        "※ 인구 3만명 미만인 지역의 매장은 기준에 따르지 않을 수\n"
        "있습니다."
    )
    got = clues(
        [{"page": 1, "quote": "1. 진열 공간의 바닥면적 합이 150제곱미터 이상일 것"}],
        [{"page": 1, "text": text}],
    )
    assert [c["text"] for c in got] == [
        "※ 인구 3만명 미만인 지역의 매장은 기준에 따르지 않을 수 있습니다."
    ]


def test_select_marks_filled_type():
    # 12/24 Astra 검토 2: 모자란 유형을 다른 유형으로 채운 칸은 표시 → 같은 유형 비교에선 미달로 셈
    def r(t):
        return {"ok": True, "q": {"type": t}, "flags": [], "why": ""}

    a, b = r("직접 확인"), r("조건 적용")
    select([a, b], ["직접 확인", "예외 판단"])
    assert "filledFor" not in a and b["filledFor"] == "예외 판단"


def test_fix_gets_flip():
    # 12/24 Astra 검토 2: 고치기 입력에 반례가 빠져 있었음
    flip = {"change": "불량 상품이면", "after": "30일 이내", "evidence": []}
    seen = []

    def fixer(u):
        seen.append(u)
        return {"items": [dict(q(), give_up=True)]}

    chat = FakeChat(
        {
            "points": lambda u: {"points": [point(flip=flip)]},
            "written": lambda u: {"questions": [written(1)]},
            "recheck": lambda u: {"items": [rc(other="다르게 읽힘")]},
            "fixed": fixer,
        }
    )
    author_doc(
        "shop",
        pages(),
        ["직접 확인"],
        {k: chat for k in ("find", "write", "recheck", "fix")},
    )
    assert '"change": "불량 상품이면"' in seen[0] and '"after": "30일 이내"' in seen[0]


# --- 출제 v1.3 (12/24): 빠진 조건 · 단계 섞임 · 답 앞뒤 모순 · 최종 처리 · 세 칸 유형 · 다시 풀기 모델 ---


def test_recheck3_flags_missing_condition_and_stage():
    from agentic.author3 import recheck3_verdict

    qq = q()
    why, flags = recheck3_verdict(
        qq,
        dict(
            rc(),
            missing_condition="매장 면적: 3천㎡ 이상이면 큰 소화 상자도",
            stage_mix="",
        ),
    )
    assert why == "" and flags == [
        "조건 빠짐: 매장 면적: 3천㎡ 이상이면 큰 소화 상자도"
    ]
    _, flags = recheck3_verdict(
        qq, dict(rc(), stage_mix="환불 뒤 절차를 환불 조건처럼 씀")
    )
    assert flags == ["단계 섞임: 환불 뒤 절차를 환불 조건처럼 씀"]
    # 문서에 없음 문항은 두 칸을 안 봄 (답할 게 없으니 조건도 단계도 없음)
    trap = q(type="문서에 없음", answer="문서에 없음. 해외 배송 없음", evidence=[])
    _, flags = recheck3_verdict(
        trap, dict(rc(in_doc=False, quote=""), missing_condition="어느 나라인지")
    )
    assert not any(f.startswith("조건 빠짐") for f in flags)


def test_answer_contradicts_negative_question():
    from agentic.author3 import answer_contradicts

    # M-14: '안 해도 되나요?'에 '아니요 … 하지 않아도 됩니다'
    m14 = {
        "question": "내용물이 30밀리리터 이하인 포장재는 분리배출 표시를 안 해도 되나요?",
        "answer": "아니요. 내용물이 30밀리리터 이하인 포장재는 표시를 하지 않아도 됩니다.",
    }
    assert answer_contradicts(m14).startswith("답 앞뒤 모순")
    assert answer_contradicts(dict(m14, answer="네. 표시를 하지 않아도 됩니다.")) == ""
    # 부정 질문이 아니면 '아니요, 14일입니다'는 정상
    assert (
        answer_contradicts(
            {"question": "환불은 30일 안이죠?", "answer": "아니요, 14일입니다."}
        )
        == ""
    )
    # '네'로 시작하고 '할 수 없습니다'
    bad = {
        "question": "중고 상품도 환불돼요?",
        "answer": "네, 중고 상품은 환불할 수 없습니다.",
    }
    assert answer_contradicts(bad).startswith("답 앞뒤 모순")


def test_contradiction_goes_to_fix_then_passes():
    pts = [point()]
    neg = written(
        1,
        question="쇼핑몰 일반 상품은 받고 14일이 지나도 환불을 안 해도 되나요?",
        answer="아니요, 14일이 지나면 환불을 안 해도 됩니다.",
    )
    good = dict(
        q(
            question="쇼핑몰 일반 상품은 받고 14일이 지나도 환불을 안 해도 되나요?",
            answer="네, 수령 후 14일이 지나면 환불하지 않아도 됩니다.",
        ),
        give_up=False,
    )
    chat = FakeChat(
        {
            "points": lambda u: {"points": pts},
            "written": lambda u: {"questions": [neg]},
            "recheck": lambda u: {"items": [rc(answer="네, 14일 이내입니다.")]},
            "fixed": lambda u: {"items": [good]},
        }
    )
    out = author_doc(
        "shop",
        pages(),
        ["직접 확인"],
        {k: chat for k in ("find", "write", "recheck", "fix")},
    )
    names = [c[0] for c in chat.calls]
    assert names == [
        "points",
        "written",
        "fixed",
        "recheck",
    ]  # 모순은 다시 풀기 전에 코드가 잡아 바로 고치기로
    fix_user = chat.calls[2][1][-1]["content"]
    assert "답 앞뒤 모순" in fix_user and "질문 말 그대로" in fix_user
    assert out[0]["ok"] and out[0]["q"]["answer"].startswith("네")
    assert out[0]["disposition"] == "사용"


def test_finalize_disposition_and_tags():
    from agentic.author3 import finalize

    def r(ok=True, flags=(), typ="직접 확인", ev=None, flip="", spare=False):
        d = {
            "ok": ok,
            "flags": list(flags),
            "q": {
                "type": typ,
                "evidence": ev or [{"page": 1, "quote": "a", "asked": True}],
            },
            "point": {"type": typ, "flip": {"change": flip}},
        }
        if spare:
            d["spare"] = True
        return d

    cases = [
        (r(), "사용"),
        (r(flags=["조건 빠짐: 연면적"]), "사람 확인"),
        (r(flags=["다른 답 가능: x"]), "사람 확인"),
        (
            r(
                flags=["상식 답 가능 (봇이 답하면 지어냄으로 보고 사람 확인)"],
                typ="문서에 없음",
            ),
            "사용",
        ),
        (r(ok=False), "제외"),
        (r(ok=False, spare=True), "예비"),
    ]
    for d, want in cases:
        finalize(d)
        assert d["disposition"] == want, (d, want)
    a = r(typ="근거 연결")
    finalize(a)
    assert a["tags"] == {"hop": "멀티홉", "skill": "규칙 연결", "made": "독립 문항"}
    b = r(typ="조건 적용", flip="관객 2,999명이면")
    finalize(b)
    assert b["tags"]["skill"] == "경계값" and b["tags"]["hop"] == "단일 홉"
    two = [
        {"page": 1, "quote": "a", "asked": True},
        {"page": 4, "quote": "b", "asked": True},
    ]
    c = r(ev=two)
    finalize(c)
    assert c["tags"]["hop"] == "멀티홉"
    e = r(typ="문서에 없음", ev=[])
    finalize(e)
    assert e["tags"]["skill"] == "지어냄 확인"


def test_runtime_author3_review_kept_out_of_exam(tmp_path):
    # '사람 확인'(빠진 조건 표시가 고친 뒤에도 남음)은 시험지에 안 들어가고 review로
    chat = FakeChat(
        {
            "points": lambda u: {"points": [point(), point()]},
            "written": lambda u: {
                "questions": [
                    written(1),
                    written(2, question="쇼핑몰 일반 상품 환불 기한이 며칠이에요?"),
                ]
            },
            "recheck": lambda u: {
                "items": [
                    dict(rc(), missing_condition="불량인지"),
                    dict(rc(), missing_condition="불량인지"),
                ]
            },
            "fixed": lambda u: {
                "items": [dict(q(), give_up=True), dict(q(), give_up=True)]
            },
        }
    )
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )
    got = rt.author3("shop", {"직접 확인": 1})
    s = got["summary"]
    assert got["exam"] == [] and len(got["review"]) == 1
    assert s["disposition"] == {"사람 확인": 1, "예비": 1}
    assert s["review"][0]["flags"] == ["조건 빠짐: 불량인지"]
    assert s["recheckModel"] == "gpt-6.2-sol"


def test_runtime_recheck_uses_its_own_model(tmp_path):
    base = FakeChat(
        {
            "points": lambda u: {"points": [point()]},
            "written": lambda u: {"questions": [written(1)]},
        }
    )
    strong = FakeChat({"recheck": lambda u: {"items": [rc()]}})
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: base,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )
    asked = []
    rt.model_chat = lambda m, e: asked.append((m, e)) or strong
    got = rt.author3("shop", {"직접 확인": 1})
    assert asked == [("gpt-6.2-sol", "medium")]
    assert [c[0] for c in base.calls] == ["points", "written"]
    assert [c[0] for c in strong.calls] == ["recheck"]
    assert got["summary"]["disposition"] == {"사용": 1}


def test_value_conflict_only_when_other_value_said():
    from agentic.author3 import recheck3_verdict, value_conflict

    # Codex 30 Q-20: 설명용 값(50석 미만)을 다시 푼 답이 안 말했을 뿐 → 다르지 않음
    assert (
        value_conflict(
            "최소 2개입니다. 50석 미만이라 40석의 20%인 8석",
            "최소 2개입니다(8개 중 6개 인정).",
        )
        == ""
    )
    assert (
        value_conflict("환불은 30일 이내입니다.", "아니요, 14일 이내입니다.")
        == "30일 → 14일"
    )
    q28 = q(
        question="악취 민원이 1년 2개월 계속됐고 기준을 세 번 넘었어요. 자동으로 지정되나요?",
        answer="민원이 1년 이상 지속되고 3회 이상 초과하면 지정할 수 있습니다. 자동 지정은 아닙니다.",
    )
    why, _ = recheck3_verdict(
        q28, rc(answer="아니요, 자동으로 되지 않고 지정해야 합니다.")
    )
    assert why == ""
    wrong = q(answer="수령 후 30일 이내 환불됩니다.")
    why, _ = recheck3_verdict(wrong, rc(answer="수령 후 14일 이내입니다."))
    assert "30일 → 14일" in why


def test_polarity_reads_answer_head_only():
    # Codex 30 Q-28: 의도한 답에 네/아니요가 없는데 '지정할 수 있습니다'를 '예'로 읽어 '반대'로 잡던 것
    from agentic.author3 import recheck3_verdict

    q28 = q(answer="1년 이상 지속되면 지정할 수 있습니다. 자동 지정은 아닙니다.")
    why, _ = recheck3_verdict(q28, rc(answer="아니요. 1년 이상이면 지정해야 합니다."))
    assert why == ""
    # 둘 다 첫머리에 있고 반대면 그대로 잡음 (M-09)
    m09 = q(answer="네. 비상저감조치를 해야 합니다.")
    why, _ = recheck3_verdict(m09, rc(answer="아니요. 당일 요건도 있어야 합니다."))
    assert "예/아니요가 다름" in why


def test_value_conflict_ignores_value_repeated_from_question():
    """12/27 R-36: 다시 풀기가 질문 속 '49층'을 되풀이했을 뿐인데 의도 '50층 미만'과 다르다고 봄."""
    from agentic.author3 import value_conflict

    intended = (
        "반기에 1회 이상입니다. 50층 미만이어도 높이 200미터 이상이면 특급입니다."
    )
    rc = "반기 1회 이상. 높이 200m 이상이라 49층이어도 특급"
    assert value_conflict(intended, rc) != ""  # 질문을 모르면 다르다고 봄 (예전 동작)
    assert (
        value_conflict(intended, rc, "지상 49층 아파트인데 종합점검은 얼마마다?") == ""
    )
    # 질문에 없는 다른 값을 말하면 여전히 다름
    assert (
        value_conflict("30일 이내", "14일 이내", "기한이 며칠인가요?") == "30일 → 14일"
    )


# 12/28 출제 v1.4: 계산 · 비교 · 표 읽기 (지어낸 보험 예시)
def test_safe_eval_rounds_half_up_and_rejects_names():
    import pytest
    from agentic.author3 import safe_eval

    assert safe_eval("round(12345 * 0.1)") == 1235  # 원 미만 사사오입
    assert safe_eval("5,000,000 * 2") == 10000000
    with pytest.raises(ValueError):
        safe_eval("__import__('os')")


def test_calc_issue_checks_result_and_number_source():
    from agentic.author3 import calc_issue

    base = {
        "type": "계산",
        "question": "가입금액 2,000만원으로 가입했는데 암 진단을 받으면 얼마 받나요?",
        "answer": "1,000만원입니다. 1,000만원 기준 500만원이라 2배입니다.",
        "evidence": [{"page": 1, "quote": "(기준: 보험가입금액1,000 만원) 500 만원"}],
    }
    assert calc_issue({**base, "formula": "5000000 * 20000000 / 10000000"}) == ""
    assert "없음" in calc_issue({**base, "formula": ""})
    assert "답의 숫자와 다름" in calc_issue({**base, "formula": "5000000 * 3"})
    # 결과는 맞아도 지어낸 숫자로 만든 식은 버림
    assert "질문 · 근거에 없음" in calc_issue({**base, "formula": "2500000 * 4"})
    # 10% 할인 → 0.9
    disc = {
        "type": "계산",
        "question": "월 보험료가 35,000원인데 걷기 할인을 받으면 얼마 내요?",
        "answer": "31,500원입니다.",
        "evidence": [{"page": 1, "quote": "보험료 합계액의10%로한다"}],
        "formula": "round(35000 * 0.9)",
    }
    assert calc_issue(disc) == ""


def test_type_issue_compare_and_table():
    from agentic.author3 import type_issue

    pages_ = [
        {"page": 1, "text": "[표] 지급\n| 암 진단보험금 | 500 만원 |"},
        {"page": 2, "text": "글만 있는 쪽"},
    ]
    one = [{"page": 1, "quote": "암 진단보험금"}]
    assert "하나뿐" in type_issue(
        {"type": "비교", "question": "x", "evidence": one}, pages_
    )
    tq = {"type": "표 읽기", "question": "암 진단받으면 얼마예요?", "evidence": one}
    assert type_issue(tq, pages_) == ""
    assert "'표'" in type_issue({**tq, "question": "표에서 암 진단 금액은?"}, pages_)
    assert "표가 없음" in type_issue(
        {**tq, "evidence": [{"page": 2, "quote": "글만"}]}, pages_
    )


# ---------- 출제 의도 확인 (12/29 하윤: 의도가 맞는지 검증하고 아니면 피드백) ----------


def _items(user):
    return json.loads(user.split("<items>\n")[1].split("\n</items>")[0])


def _rec(intent, evidence):
    q_ = {
        "type": "직접 확인",
        "intent": intent,
        "question": "q",
        "answer": "a",
        "evidence": evidence,
    }
    return {"ok": True, "why": "", "flags": [], "q": q_}


def test_intent_check_looks_at_one_place_at_a_time():
    two = [
        {"page": 1, "quote": Q1, "asked": True},
        {"page": 2, "quote": Q2, "asked": True},
    ]
    first_text = pages()[0]["text"]
    chat = FakeChat(
        {
            "intent_check": lambda u: {
                "items": [
                    {
                        "item": i["item"],
                        "ok": i["sources"] == [first_text],
                        "missing": "",
                    }
                    for i in _items(u)
                ]
            }
        }
    )
    recs = [
        _rec("다중홉", two),
        _rec("단일 확인", two),
        _rec("다중홉", two[:1]),
        _rec("단일 확인", two[:1]),
    ]
    intent_check.apply(recs, pages(), chat)
    assert [r["ok"] for r in recs] == [False, True, False, True]
    assert "1쪽만 보고도 답이 나옴" in recs[0]["why"] and "한 곳" in recs[2]["why"]
    assert (
        len(chat.calls) == 2
    )  # 같은 문항의 두 곳은 서로 다른 호출에 (옆 글을 보고 답하지 않게)


def test_intent_mismatch_goes_back_to_fix():
    two = [
        {"page": 1, "quote": Q1, "asked": True},
        {"page": 2, "quote": Q2, "asked": True},
    ]
    w = written(1, evidence=two, intent="다중홉")
    fixed = dict(
        q(question="불량 상품이 아니면 쇼핑몰 환불은 며칠이에요?", evidence=two),
        give_up=False,
    )
    verdicts = iter(
        [True, False, False, False]
    )  # 처음엔 한 곳으로 답이 나옴 → 고친 뒤엔 안 나옴
    chat = FakeChat(
        {
            "points": lambda u: {"points": [point()]},
            "written": lambda u: {"questions": [w]},
            "recheck": lambda u: {"items": [rc()]},
            "fixed": lambda u: {"items": [fixed]},
            "intent_check": lambda u: {
                "items": [
                    {"item": i["item"], "ok": next(verdicts), "missing": ""}
                    for i in _items(u)
                ]
            },
        }
    )
    chats = {k: chat for k in ("find", "write", "recheck", "fix", "intent")}
    out = author_doc("shop", pages(), ["직접 확인"], chats, intents=True)
    names = [c[0] for c in chat.calls]
    assert names == [
        "points",
        "written",
        "recheck",
        "intent_check",
        "intent_check",
        "fixed",
        "recheck",
        "intent_check",
        "intent_check",
    ]
    assert "의도 불일치" in chat.calls[5][1][-1]["content"]
    [r] = out
    assert r["ok"] and r["q"]["intent"] == "다중홉" and r["tags"]["hop"] == "멀티홉"
    assert "의도 불일치" in r["fixedFrom"]["problem"] and r["intentCheck"]["ok"]


def _three_pages():
    return [{"page": n, "text": f"글{n}"} for n in (1, 2, 3)]


def _prune(answerable):
    """answerable(보여 준 쪽 글 집합) → 그 글만으로 답이 나오나."""
    chat = FakeChat(
        {
            "intent_check": lambda u: {
                "items": [
                    {
                        "item": i["item"],
                        "ok": answerable(set(i["sources"])),
                        "missing": "",
                    }
                    for i in _items(u)
                ]
            }
        }
    )
    ev = [{"page": n, "quote": f"글{n}", "asked": True} for n in (1, 2, 3)]
    recs = [_rec("다중홉", ev)]
    intent_check.apply(recs, _three_pages(), chat)
    return recs[0]


def test_intent_check_drops_evidence_pages_that_are_not_needed():
    r = _prune(lambda s: {"글1", "글2"} <= s)
    assert r["ok"] and [e["page"] for e in r["q"]["evidence"]] == [1, 2]
    assert r["intentCheck"]["pruned"] == ["3쪽"]


def test_intent_check_drops_only_one_of_two_duplicate_pages():
    # 2쪽과 3쪽이 같은 내용: 하나씩은 빼도 되지만 둘 다 빼면 안 됨
    r = _prune(lambda s: "글1" in s and bool(s & {"글2", "글3"}))
    assert r["ok"] and [e["page"] for e in r["q"]["evidence"]] == [1, 3]
    assert r["intentCheck"]["pruned"] == ["2쪽"]
