"""출제 v1.2(author3.py): 지점 찾기 → 주변 확인(코드) → 질문 → 검사 · 다시 풀기 → 고치기 → 고르기. LLM은 가짜.

예시 문서는 지어낸 것 (가상 쇼핑몰 환불 규정 + 가상 설비 표).
"""

from __future__ import annotations

from agentic.author3 import author_doc, clues, near_pages, prepare, select, trap_hits
from agentic.runtime import Runtime
from test_agentic import PAGES, FakeChat
from test_author2 import Q1, pages, q, rc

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
        "decoy": "불량 상품 30일",
        "decoy_page": 2,
        "missing": "",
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
    assert trap_hits(["해외 배송 환불"], ps) == []
    hit = trap_hits(["출고합니다", "ab"], ps)  # 너무 짧은 말은 안 찾음
    assert [h["page"] for h in hit] == [3]
    got = prepare(
        [
            point(),
            point(
                "문서에 없음",
                evidence=[],
                missing="출고 기한",
                search_terms=["3일 안에 출고"],
            ),
            point(evidence=[{"page": 1, "quote": "환불은 1년 안에 됩니다"}]),
        ],
        ps,
    )
    assert got[0]["why"] == ""
    assert "함정 검색어가 문서에 있음" in got[1]["why"]
    assert "원문에 없음" in got[2]["why"]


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
            search_terms=["해외 배송"],
            decoy_page=3,
        ),
        point(
            "문서에 없음", evidence=[], search_terms=["출고합니다"]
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
