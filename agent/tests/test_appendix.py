"""약관 끝 '인용 법령' 부록은 위키에서 빼고 검색에는 남김 (12/29). 모두 지어낸 글."""

from agentic import appendix
from agentic.runtime import Runtime

INTRO = "▪ 아래 법령은 약관에서 인용된 법령으로 이해를 돕기 위해 마련되었습니다.\n제2조(정의) 법령꼬리표"


def _pages(*texts, doc="INS-X1"):
    return [
        {"doc_id": doc, "page": n, "chunk_id": f"{doc}-p{n}", "text": t}
        for n, t in enumerate(texts, 1)
    ]


def _nums(pages):
    return [p["page"] for p in pages]


def test_appendix_is_dropped_up_to_the_glossary():
    pages = _pages(
        "목차 인용된 법령 . 5",
        "제1조 보험금",
        INTRO,
        "제3조(대체공휴일)",
        "[ 보험용어해설] 1. 보험약관",
    )
    kept, dropped = appendix.split(pages)
    assert _nums(kept) == [1, 2, 5]
    assert dropped == {"INS-X1": [3, 4]}


def test_appendix_runs_to_the_end_unless_contract_text_returns():
    kept, _ = appendix.split(_pages("제1조", INTRO, "법 제9조"))
    assert _nums(kept) == [1]
    kept, _ = appendix.split(
        _pages("제1조", INTRO, "법 제9조", "무배당 시험특약 약관 제1조", "제2조")
    )
    assert _nums(kept) == [1, 4, 5]


def test_nothing_is_dropped_without_the_intro_sentence():
    pages = _pages("제1조 이 약관에서 인용된 법령은 다음과 같습니다", "관련 법령 제2조")
    assert appendix.split(pages) == (pages, {})
    # 쪽 가운데 나온 말로는 시작하지 않음 (앞의 약관 글이 같이 빠지지 않게)
    mid = _pages("제1조 " + "보험금을 드립니다. " * 30 + INTRO, "제2조")
    assert appendix.split(mid) == (mid, {})


def test_each_document_is_split_on_its_own():
    pages = _pages("제1조", INTRO) + _pages("제1조 다른 문서", doc="INS-X2")
    kept, _ = appendix.split(pages)
    assert [(p["doc_id"], p["page"]) for p in kept] == [("INS-X1", 1), ("INS-X2", 1)]


def bot_conf(url):
    return {"name": "fake-shop", "version": "v1", "url": url}


class Stop(Exception):
    pass


def test_cycle_keeps_appendix_searchable_but_out_of_the_wiki(tmp_path):
    seen = []

    class Chat:
        def __call__(self, messages, response_format=None):
            seen.append("\n".join(m["content"] for m in messages))
            raise Stop

    pages = _pages("제1조(보험금) 입원 1일당 3만원을 지급합니다", INTRO)
    rt = Runtime(
        tmp_path, chat_factory=Chat, page_reader=lambda _: pages, use_embed=False
    )
    try:
        rt.cycle(
            bot_conf("http://127.0.0.1:1"), "docs", tmp_path / "out", log=lambda _: None
        )
    except Stop:
        pass
    assert seen and "3만원" in seen[0]
    assert not any("법령꼬리표" in s for s in seen)
    assert [p["page"] for p in rt.load_docs("docs").pages] == [1, 2]
