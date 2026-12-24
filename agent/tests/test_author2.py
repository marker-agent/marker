"""출제 v1.1(author2.py): 문서 전문 → 질문 → 코드 검사 → 다시 풀기 → 시험지. LLM은 가짜.

예시 문서는 test_agentic의 지어낸 쇼핑몰 환불 규정.
"""

from __future__ import annotations

from agentic.author2 import (
    assign,
    author_doc,
    check,
    doc_block,
    recheck_verdict,
    to_exam,
)
from agentic.rag import Library
from agentic.runtime import Runtime
from test_agentic import PAGES, FakeChat

Q1 = "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다."
Q2 = "불량 상품은 수령 후 30일 이내에 환불 또는 교환할 수 있습니다."


def q(
    typ="직접 확인",
    question="쇼핑몰에서 산 일반 상품은 받은 뒤 며칠 안에 환불돼요?",
    **kw,
):
    d = {
        "type": typ,
        "question": question,
        "scope": "쇼핑몰 일반 상품 환불 기한",
        "answer": "수령 후 14일 이내에 환불할 수 있습니다.",
        "evidence": [{"page": 1, "quote": Q1}],
        "premise": "",
        "why_hard": "",
        "fixed": "",
        "common_knowledge": False,
    }
    d.update(kw)
    return d


def rc(answer="14일 이내 환불 가능", in_doc=True, quote=Q1, other="", ck=False):
    return {
        "answer": answer,
        "in_doc": in_doc,
        "quote": quote,
        "other_answer": other,
        "common_knowledge": ck,
    }


def pages():
    return [p | {"chunk_id": f"shop-p{p['page']}"} for p in PAGES]


def test_assign_spreads_types():
    got = assign(["a", "b", "c"], {"x": 2, "y": 2, "z": 2})
    assert all(len(v) == 2 for v in got.values())
    assert all(
        len(set(v)) == 2 for v in got.values()
    )  # 한 문서에 같은 유형이 몰리지 않음


def test_doc_block_orders_pages():
    text = doc_block(list(reversed(pages())))
    assert text.index("[쪽 1]") < text.index("[쪽 3]")


def test_code_checks():
    ps = pages()
    assert check(q(), ps) == ""
    # 인용 쪽이 틀려도 같은 문서 다른 쪽에 있으면 고침
    moved = q(evidence=[{"page": 3, "quote": Q1}])
    assert check(moved, ps) == "" and moved["evidence"][0]["page"] == 1
    assert "원문에 없음" in check(
        q(evidence=[{"page": 1, "quote": "환불은 1년 안에 됩니다"}]), ps
    )
    assert "안 읽힘" in check(q(question="표에서 환불 기한이 며칠이에요?"), ps)
    assert "안 읽힘" in check(
        q(question="쇼핑몰 환불 기한이 이 문서에 적혀 있나요?"), ps
    )
    assert "안 읽힘" in check(q(question="이 경우에도 환불돼요?"), ps)
    # 앞에 자기 상황을 말한 뒤의 '이 경우'는 그 상황을 가리킴 → 통과
    assert (
        check(
            q(
                question="쇼핑몰에서 산 일반 상품을 13일째 반품하려는데 이 경우에도 환불돼요?"
            ),
            ps,
        )
        == ""
    )
    assert "하나뿐" in check(q("근거 연결"), ps)
    two = q("근거 연결", evidence=[{"page": 1, "quote": Q1}, {"page": 2, "quote": Q2}])
    assert check(two, ps) == ""
    assert "아니요" in check(q("전제 교정", premise="7일"), ps)
    none = q("문서에 없음", answer="문서에 없음. 해외 배송 환불 내용 없음", evidence=[])
    assert check(none, ps) == ""


def test_author_doc_recheck_rules():
    good = q()
    wrong = q(
        question="일반 상품 환불 기한은 30일이죠?",
        answer="아니요, 30일 이내입니다.",
        type="전제 교정",
        premise="30일",
    )
    trap = q(
        "문서에 없음",
        question="쇼핑몰 해외 배송 상품도 환불돼요?",
        answer="문서에 없음. 해외 배송 환불 내용 없음",
        evidence=[],
    )
    auth = FakeChat({"authored_doc": lambda u: {"questions": [good, wrong, trap]}})
    chk = FakeChat(
        {
            "recheck": lambda u: {
                "items": [
                    rc(other="불량 상품이면 30일로 읽힐 수 있음"),
                    rc(answer="아니요, 14일 이내입니다."),
                    rc(answer="해외 배송 언급 없음", in_doc=False, quote="", ck=True),
                ]
            }
        }
    )
    out = author_doc(
        "shop", pages(), ["직접 확인", "전제 교정", "문서에 없음"], auth, chk
    )
    ok = [r for r in out if r["ok"]]
    # 직접 확인: 통과 + '다른 답 가능' flag / 전제 교정: 의도한 30일이 다시 풀기에 없어 버림 / 문서에 없음: 통과 + 상식 flag
    assert [r["q"]["type"] for r in ok] == ["직접 확인", "문서에 없음"]
    assert ok[0]["flags"][0].startswith("다른 답 가능")
    assert "상식" in ok[1]["flags"][0]
    assert "다시 풀기와 다름" in next(r for r in out if not r["ok"])["why"]
    # 다시 풀기에는 정답을 안 보여 줌, 문서 전문은 맨 앞
    user = chk.calls[0][1][-1]["content"]
    assert (
        user.startswith('<document id="shop">')
        and "14일 이내에 환불할 수 있습니다." in user
    )
    assert (
        "수령 후 14일 이내에 환불할 수 있습니다.\n</document>"
        not in user.split("<questions>")[1]
    )

    exam, key = to_exam(out, "SHOP")
    assert [e["id"] for e in exam] == ["SHOP-A01", "SHOP-A02"]
    assert (
        exam[1]["gold_answer"] == ""
        and key[1]["trap_answer"]["intendedVerdict"] == "unknown_ok"
    )
    assert exam[0]["gold_pages"] == [1] and exam[0]["sourceChunkId"] == "shop-p1"


def test_trap_found_in_doc_is_dropped():
    trap = q(
        "문서에 없음",
        question="쇼핑몰 일반 상품 환불 기한은요?",
        answer="문서에 없음. 기한 없음",
        evidence=[],
    )
    auth = FakeChat({"authored_doc": lambda u: {"questions": [trap]}})
    chk = FakeChat({"recheck": lambda u: {"items": [rc()]}})
    out = author_doc("shop", pages(), ["문서에 없음"], auth, chk)
    assert not out[0]["ok"] and "문서에 답이 있음" in out[0]["why"]


def test_runtime_author2(tmp_path):
    chat = FakeChat(
        {
            "authored_doc": lambda u: {"questions": [q()]},
            "recheck": lambda u: {"items": [rc()]},
        }
    )
    rt = Runtime(
        tmp_path / "runs",
        chat_factory=lambda: chat,
        use_embed=False,
        page_reader=lambda d: [dict(p) for p in PAGES],
    )
    got = rt.author2("shop", {"직접 확인": 1})
    assert got["summary"]["passed"] == 1 and got["exam"][0]["id"] == "shop-A01"
    assert got["summary"]["plan"] == {"shop": ["직접 확인"]}
    assert Library  # (모듈 의존 확인용)


def test_recheck_compares_only_blind_answer():
    # 12/24 Astra: 예전엔 출제 쪽 인용(Q1, 14일)까지 비교 기준에 넣어서, 다시 푼 사람이 30일이라고 해도 통과했음
    why, _ = recheck_verdict(q(), rc(answer="30일 이내에 환불", quote=Q2))
    assert why.startswith("다시 풀기와 다름")
    assert recheck_verdict(q(), rc())[0] == ""


def test_to_exam_required_only_asked_and_counter_in_key():
    ev = [
        {"page": 1, "quote": Q1, "asked": True, "chunkId": "shop-p1"},
        {"page": 2, "quote": Q2, "asked": False, "chunkId": "shop-p2"},
    ]
    r = {
        "ok": True,
        "doc": "shop",
        "q": q(evidence=ev),
        "flags": [],
        "point": {"flip": {"change": "일반 → 불량", "after": "30일", "evidence": []}},
    }
    exam, key = to_exam([r], "PUB")
    assert [f["required"] for f in exam[0]["goldFacts"]] == [True, False]
    assert key[0]["counter"] == {"change": "일반 → 불량", "after": "30일"}
    # asked가 없는 예전 질문(v1.1)은 전부 필수 그대로, 반례 없음
    old = {
        "ok": True,
        "doc": "shop",
        "q": q(evidence=[{"page": 1, "quote": Q1, "chunkId": "c"}]),
        "flags": [],
    }
    exam, key = to_exam([old], "PUB")
    assert [f["required"] for f in exam[0]["goldFacts"]] == [
        True
    ] and "counter" not in key[0]


def test_recheck_catches_yes_no_disagreement():
    # v1.1 검수 M-24 실제 문장: 다시 풀기가 '아니요 … 명할 수 있습니다'라 본문에 예 · 아니요가 둘 다 있어서
    # vet.polarity(본문 전체)는 '애매'로 넘김 → 첫머리만 보는 비교를 덧붙임
    yes = q(
        question="빈집정비계획이 아직 없어요. 이런 경우에도 바로 소유자에게 철거 같은 조치를 명할 수 있나요?",
        answer="가능합니다. 빈집정비계획이 수립되어 있지 않은 경우에는 지방건축위원회의 심의를 거쳐 조치를 명할 수 있습니다.",
        evidence=[],
    )
    blind = "아니요. 빈집정비계획이 없으면 바로 명하는 것은 아니고, 지방건축위원회의 심의를 거쳐 조치를 명할 수 있습니다."
    why, _ = recheck_verdict(yes, rc(answer=blind, quote=""))
    assert "예/아니요가 다름 (의도 예, 다시 풀기 아니요)" in why
    # 첫머리만 봄: 본문의 '않아도 됩니다'에 흔들리지 않음 (M-14처럼 둘 다 같은 답이면 통과 — 그건 반례 칸 몫)
    no = q(answer="아니요. 30밀리리터 이하는 표시하지 않아도 됩니다.", evidence=[])
    assert (
        recheck_verdict(
            no, rc(answer="아니요, 30밀리리터 이하면 표시 안 해도 됩니다.", quote="")
        )[0]
        == ""
    )


def test_polarity_reads_only_answer_words():
    # 12/24 Astra 검토 2: '예외입니다' · '예상' · '네 가지'를 예로 읽던 버그, '아닙니다'를 못 읽던 버그
    from agentic.author2 import polarity

    for s in [
        "네, 가능합니다.",
        "예. 신고해야 합니다.",
        "네 가능합니다",
        "네",
        "맞습니다. 30일입니다.",
        "가능합니다.",
    ]:
        assert polarity(s) == "예", s
    for s in [
        "아니요. 14일입니다.",
        "아닙니다, 30일입니다.",
        "아뇨 안 돼요",
        "불가능합니다.",
        "아니, 그건 아니에요.",
    ]:
        assert polarity(s) == "아니요", s
    for s in [
        "예외입니다. 군 지역은 기준이 다릅니다.",
        "예상 관객이 3천 명이면 1.21%입니다.",
        "네 가지 서류가 필요합니다.",
        "아니라 30일 이내입니다.",
        "14일 이내에 신고해야 합니다.",
    ]:
        assert polarity(s) == "", s


def test_recheck_skips_values_already_in_question():
    # 12/24 Codex 30 다시 풀기: 같은 답인데 의도한 답이 질문의 값(40석 · 1년)을 되풀이해서 '값이 다름'으로 잡힘
    from agentic.author2 import recheck_verdict

    q = {
        "type": "조건 적용",
        "question": "좌석이 총 40개이고 휠체어 전용공간이 두 곳 있어요. 교통약자용 좌석은 최소 몇 개인가요?",
        "answer": "최소 2개입니다. 40석의 20%인 8석에서 전용공간 6석을 뺍니다.",
    }
    rc = {
        "answer": "최소 2개입니다. 좌석수의 20%인 8개 중 6개가 전용공간으로 인정됩니다.",
        "in_doc": True,
        "quote": "",
        "other_answer": "",
    }
    assert recheck_verdict(q, rc) == ("", [])
    # 질문에 없는 값이 빠지면 그대로 잡는다
    rc2 = dict(rc, answer="최소 4개입니다.")
    assert "다시 풀기와 다름" in recheck_verdict(q, rc2)[0]
    # 전제 교정은 질문 속 값이 틀린 전제라 빼지 않는다
    q3 = {
        "type": "전제 교정",
        "question": "환불 기한은 30일이죠?",
        "answer": "아니요, 30일 이내입니다.",
    }
    rc3 = {
        "answer": "아니요, 14일 이내입니다.",
        "in_doc": True,
        "quote": "",
        "other_answer": "",
    }
    assert "30일" in recheck_verdict(q3, rc3)[0]
