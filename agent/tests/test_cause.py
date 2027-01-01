"""왜 틀렸나 1단계 (#358) 테스트. AI도 봇도 안 부른다. 예시 글은 전부 지어낸 것이다."""

from judge.cause import find_cause, find_causes

DOC = "가나 예금 약관.pdf"


def src(page, text="신청 방법 안내", source=DOC):
    return {"source": source, "page": page, "text": text}


def run(
    verdict="contradiction",
    pages=(7,),
    sources=(),
    gold="",
    question="",
    type="short",
    **kw,
):
    answer = {
        "type": type,
        "question": question,
        "gold_source": DOC if pages else "",
        "gold_pages": list(pages) or None,
        "gold_answer": gold,
        "sources": list(sources),
    }
    return find_cause(answer, {"verdict": verdict, **kw.pop("v", {})}, **kw)


# ── 분석하는 답만 ─────────────────────────────────────────────


def test_맞은_답은_분석하지_않음():
    for v in ("grounded", "unknown_ok", "clarified", "duplicate", None):
        assert run(v, sources=[src(7)]) is None


def test_봇_호출이_실패한_답은_분석하지_않음():
    assert run("missed", v={"flags": ["no_answer"]}) is None


def test_부분과_거절도_분석():
    for v in ("partial", "missed"):
        assert run(v, sources=[src(5)])["cause"] == "not_found"


# ── 못 찾음 ───────────────────────────────────────────────────


def test_정답_쪽을_안_봤으면_못_찾음():
    r = run(sources=[src(5), src(6)])
    assert (r["cause"], r["sure"], r["next"]) == ("not_found", False, "agent")
    assert (r["goldPages"], r["seenPages"], r["missingPages"]) == ([7], [5, 6], [7])


def test_본_글을_전부_주는_봇이면_확실():
    r = run(sources=[src(5)], gold="3천 원이에요", full_sources=True)
    assert (r["cause"], r["sure"], r["next"]) == ("not_found", True, "done")


def test_다른_문서의_같은_쪽은_안_본_것():
    r = run(sources=[src(7, source="다라 보험 약관.pdf")], full_sources=True)
    assert r["cause"] == "not_found"
    assert r["seenPages"] == []


def test_정답_쪽은_아니어도_정답_값이_본_글에_있으면_확실하지_않음():
    # 같은 내용이 다른 쪽에도 적혀 있을 수 있다
    r = run(
        sources=[src(5, "수수료는 3,000원")], gold="3천 원이에요", full_sources=True
    )
    assert (r["sure"], r["next"]) == (False, "agent")


def test_여러_쪽_중_일부만_봤으면_빠진_쪽을_적고_넘김():
    r = run("partial", pages=(7, 9), sources=[src(7)], full_sources=True)
    assert (r["cause"], r["sure"], r["next"]) == ("not_found", False, "agent")
    assert r["missingPages"] == [9]


# ── 봤는데 잘못 씀 ────────────────────────────────────────────


def test_정답_값이_든_글을_봤으면_잘못_씀():
    r = run(
        question="타행 이체 수수료는 얼마예요?",
        sources=[src(7, "타행 이체 수수료는 3,000원")],
        gold="3천 원이에요",
    )
    assert (r["cause"], r["sure"], r["next"]) == ("misused", True, "done")


def test_같은_쪽이지만_정답_값이_든_조각은_못_봤을_수_있음():
    r = run(sources=[src(7, "신청 방법 안내")], gold="3천 원이에요", full_sources=True)
    assert (r["cause"], r["sure"], r["next"]) == ("unknown", False, "agent")


def test_정답에_숫자가_없으면_추정():
    r = run(sources=[src(7, "은행은 책임지지 않는다")], gold="은행은 책임지지 않아요")
    assert (r["cause"], r["sure"], r["next"]) == ("misused", False, "agent")


# ── 지어냄 · 문서 문제 · 모름 ─────────────────────────────────


def test_문서에_없는_말이면_지어냄_추정():
    r = run("hallucination", sources=[src(7, "수수료는 3,000원")], gold="3천 원")
    assert (r["cause"], r["sure"], r["next"]) == ("made_up", False, "agent")


def test_함정_질문에_답하면_지어냄_추정():
    r = run(pages=(), type="trap", sources=[src(3)])
    assert (r["cause"], r["next"]) == ("made_up", "agent")


def test_함정_질문에_거절했는데_틀림이면_사람이_확인():
    # 문서에 답이 없으니 거절이 맞을 수 있다. 판정은 그대로 두고 표시만
    r = run("missed", pages=(), type="trap", sources=[src(3)])
    assert (r["cause"], r["next"]) == ("unknown", "human")


def test_정답_쪽_글자가_깨졌으면_문서_문제_추정():
    r = run(
        sources=[src(7, "수수료\ufffd\ufffd\ufffd 3,000원 \ue000\ue001")], gold="3천 원"
    )
    assert (r["cause"], r["sure"], r["next"]) == ("document", False, "agent")


def test_봇이_본_글을_안_주면_모름():
    r = run(sources=[])
    assert (r["cause"], r["sure"], r["next"]) == ("unknown", False, "agent")


def test_쪽_번호가_없는_근거는_없는_것으로():
    assert run(sources=[{"source": DOC}])["cause"] == "unknown"


def test_판정은_바꾸지_않음():
    v = {"verdict": "partial", "flags": []}
    find_cause({"gold_source": DOC, "gold_pages": [7], "sources": [src(5)]}, v)
    assert v == {"verdict": "partial", "flags": []}


def test_부분은_값이_보여도_추정():
    # 빠뜨린 내용이 본 글에 있었는지는 숫자만으로 알 수 없다
    r = run("partial", sources=[src(7, "수수료는 3,000원")], gold="3천 원이에요")
    assert (r["cause"], r["sure"], r["next"]) == ("misused", False, "agent")


def test_질문에_이미_나온_값은_증거가_아님():
    r = run(
        sources=[src(7, "예: 3,000원을 빌리면")],
        gold="빌린 3,000원은 없어져요",
        question="3천 원을 빌렸는데요",
    )
    assert (r["cause"], r["sure"]) == ("misused", False)


def test_거절은_봇_규칙_때문일_수_있어_늘_추정():
    saw = run("missed", sources=[src(7, "3,000원")], gold="3천 원", full_sources=True)
    not_saw = run("missed", sources=[src(5)], full_sources=True)
    assert (saw["cause"], saw["sure"], saw["next"]) == ("misused", False, "agent")
    assert (not_saw["cause"], not_saw["sure"]) == ("not_found", False)


def test_맥에서_온_파일_이름도_같은_문서로():
    import unicodedata

    r = run(
        sources=[src(7, "3,000원", unicodedata.normalize("NFD", DOC))], gold="3천 원"
    )
    assert (r["cause"], r["seenPages"]) == ("misused", [7])


# ── 봇 규칙이 막음 ────────────────────────────────────────────

RULE = "요금 질문만 받습니다. 답변드리기 어렵습니다."
NOT_FOUND = "안내 문서에서는 찾을 수 없습니다. 답변드리기 어렵습니다."
VAGUE = "답변드리기 어렵습니다."


def many(texts, verdict="missed"):
    answers = [
        {"answer": t, "gold_source": DOC, "gold_pages": [7], "sources": [src(5)]}
        for t in texts
    ]
    rows = find_causes(answers, [{"verdict": verdict}] * len(texts))
    return [(r["cause"], r["sure"], r["next"]) for r in rows]


def test_규칙_같은_말이_되풀이되면_추정으로_끝():
    assert many([RULE] * 3) == [("blocked", False, "done")] * 3


def test_되풀이된_거절도_정답_값을_못_봤으면_더_봄():
    def last(gold, *sources):
        a = {"answer": RULE, "gold_source": DOC, "gold_pages": [7]}
        rows = [{**a, "gold_answer": gold, "sources": list(sources)}] * 3
        r = find_causes(rows, [{"verdict": "missed"}] * 3)[-1]
        return r["cause"], r["sure"], r["next"]

    assert last("3,000원", src(7, "수수료 안내")) == ("blocked", False, "agent")
    assert last("3,000원, 5일", src(7, "3,000원")) == ("blocked", False, "agent")
    # 단위 없는 숫자(목록 · 쪽 번호)는 정답 값을 봤다는 증거가 아님
    assert last("5년", src(7, "별표 5 수수료")) == ("blocked", False, "agent")
    # 값을 보고도 거절했거나, 숫자로 확인할 수 없으면 규칙 탓으로 끝냄
    assert last("3,000원", src(7, "수수료 3,000원")) == ("blocked", False, "done")
    assert last("창구에서 내요", src(7, "수수료 안내")) == ("blocked", False, "done")
    assert last("3,000원") == ("blocked", False, "done")


def test_규칙_같은_말이_한_번이면_더_봄():
    assert many([RULE]) == [("blocked", False, "agent")]


def test_애매한_거절도_되풀이되면_규칙_후보():
    assert many([VAGUE] * 3) == [("blocked", False, "agent")] * 3
    assert many([VAGUE] * 2) == [("not_found", False, "agent")] * 2


def test_못_찾았다는_말은_되풀이돼도_규칙이_아님():
    assert many([NOT_FOUND] * 5) == [("not_found", False, "agent")] * 5


def test_되묻는_말은_규칙이_아님():
    assert (
        many(["어떤 상품을 말씀하시나요?"] * 3) == [("not_found", False, "agent")] * 3
    )


def test_거절이_아닌_답은_규칙으로_보지_않음():
    assert many([RULE] * 3, "contradiction") == [("not_found", False, "agent")] * 3


def test_근거를_안_주는_봇도_규칙은_알아봄():
    a = {"answer": RULE, "gold_source": DOC, "gold_pages": [7], "sources": []}
    assert find_cause(a, {"verdict": "missed"})["cause"] == "blocked"


# ── #360 리뷰: 확인이 안 되면 확실이라고 하지 않는다 ─────────────

UNSURE = (False, "agent")


def sure(r):
    return r["sure"], r["next"]


def test_정답지의_출처_표시와_목록_번호는_값이_아님():
    r = run(sources=[src(7, "2. 면책")], gold="은행은 책임지지 않습니다 (context 2)")
    assert (r["cause"], *sure(r)) == ("misused", *UNSURE)


def test_문서_이름이_없으면_어느_쪽을_봤는지_모름():
    r = run(sources=[src(7, source=None)], gold="3천 원", full_sources=True)
    assert (r["cause"], *sure(r)) == ("unknown", *UNSURE)


def test_문서를_제목으로만_알려_주면_다른_문서라고_하지_않음():
    r = run(sources=[src(7, source="예금 안내")], gold="3천 원", full_sources=True)
    assert (r["cause"], *sure(r)) == ("unknown", *UNSURE)


def test_폴더나_확장자가_달라도_같은_문서():
    for name in ("docs/" + DOC, "C:\\문서\\" + DOC, DOC.removesuffix(".pdf")):
        assert run(sources=[src(7, source=name)])["seenPages"] == [7]


def test_쪽_번호가_없는_조각도_값_찾기에_넣음():
    r = run(
        sources=[src(5), src(None, "수수료 3,000원")], gold="3천 원", full_sources=True
    )
    assert (r["cause"], *sure(r)) == ("not_found", *UNSURE)
    assert "정답 값이 있음" in r["reason"]


def test_쪽이나_글이_빠진_조각이_섞이면_추정():
    for odd in (src(None), src(6, ""), src(6, source="")):
        r = run(sources=[src(5), odd], gold="3천 원", full_sources=True)
        assert (r["cause"], *sure(r)) == ("not_found", *UNSURE)


def test_숫자_없는_정답은_다른_쪽에서_봤을_수_있어_추정():
    r = run(
        sources=[src(5, "은행은 책임지지 않는다")],
        gold="은행은 책임지지 않아요",
        full_sources=True,
    )
    assert (r["cause"], *sure(r)) == ("not_found", *UNSURE)


def test_정답_값_일부만_다른_쪽에_있어도_추정():
    r = run(sources=[src(5, "수수료 3,000원")], gold="3천 원, 연 2%", full_sources=True)
    assert (r["cause"], *sure(r)) == ("not_found", *UNSURE)


def test_글이_없으면_확인_불가():
    r = run(sources=[src(1, "")], gold="3천 원", full_sources=True)
    assert (r["cause"], *sure(r)) == ("not_found", *UNSURE)
    r = run(sources=[src(7, "")], gold="3천 원", full_sources=True)
    assert (r["cause"], *sure(r)) == ("unknown", *UNSURE)
    assert "알려 주지 않음" in r["reason"]


def test_평범한_거절은_규칙이_아님():
    for text in ("죄송하지만 답변해 드리기 어렵습니다", "VIP 고객만 가능합니다"):
        assert many([text]) == [("not_found", *UNSURE)]


def test_못_찾았다는_여러_말투():
    for text in (
        "자료에서 확인할 수 없습니다",
        "관련 내용을 확인할 수 없습니다",
        "찾을 수가 없습니다",
        "찾아볼 수 없습니다",
    ):
        assert many([text] * 3) == [("not_found", *UNSURE)] * 3


def test_물음표_없는_되묻기도_규칙이_아님():
    ask = "어떤 상품인지 알려 주세요."
    assert many([ask] * 3) == [("not_found", *UNSURE)] * 3
    a = {"answer": RULE, "gold_source": DOC, "gold_pages": [7], "sources": [src(5)]}
    for more in (
        {"clarifyExhausted": True},
        {"turns": [{"role": "bot", "clarify": True}]},
    ):
        r = find_cause(a | more, {"verdict": "missed"}, repeated=3)
        assert r["cause"] == "not_found"


def test_되묻기_뒤에_규칙으로_거절하면_규칙():
    turns = [{"role": "bot", "clarify": True}, {"role": "bot", "clarify": False}]
    a = {"answer": RULE, "gold_pages": [7], "turns": turns}
    assert find_cause(a, {"verdict": "missed"})["cause"] == "blocked"


def test_정답_쪽을_안_적은_질문은_함정이_아니라_모름():
    for kind in (None, "short"):
        for v in ("contradiction", "missed"):
            r = run(v, pages=(), type=kind, sources=[src(3)])
            assert (r["cause"], *sure(r)) == ("unknown", *UNSURE)


# ── 숫자만 맞춰 보고 확실이라고 하지 않기 (#360 리뷰) ──────────


def test_기간을_다르게_적은_글을_봤으면_추정():
    for text in ("3개월 이내 신청", "석 달 안에 신청", "12주 안에 신청"):
        r = run(
            question="보험금은 언제까지 청구해요?",
            gold="90일",
            sources=[src(5, text)],
            full_sources=True,
        )
        assert (r["cause"], r["sure"], r["next"]) == ("not_found", False, "agent"), text


def test_기간이_아닌_값이나_연도는_다르게_적은_것이_아님():
    for gold, text in (("3천 원", "3개월 이내 신청"), ("90일", "2026년 개정")):
        r = run(gold=gold, sources=[src(5, text)], full_sources=True)
        assert (r["cause"], r["sure"], r["next"]) == ("not_found", True, "done"), gold


def test_같은_쪽이라도_다른_조항의_숫자면_추정():
    r = run(
        question="해지 환급금은 며칠 안에 받아요?",
        gold="30일 이내",
        sources=[src(7, "이의신청은 30일 이내에 할 수 있습니다.")],
    )
    assert (r["cause"], r["sure"], r["next"]) == ("misused", False, "agent")


def test_숫자마다_질문에_나온_말이_가까이_있어야_확실():
    question = "해지 환급금은 며칠 안에 얼마를 받아요?"
    near = "해지 환급금은 30일 이내에 지급합니다."
    far = "가입 안내입니다. " * 30 + "심사 수수료는 5,000원입니다."
    gold = "30일 이내, 5천 원"
    r = run(question=question, gold=gold, sources=[src(7, f"{near} {far}")])
    assert (r["sure"], r["next"]) == (False, "agent")
    r = run(question=question, gold=gold, sources=[src(7, f"{near} 5,000원입니다.")])
    assert (r["cause"], r["sure"], r["next"]) == ("misused", True, "done")
