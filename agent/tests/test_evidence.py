"""근거 검색 테스트. 진짜 임베딩 모델 · LLM은 부르지 않아요 (가짜 임베딩)."""

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from evidence.index import EvidenceIndex, char2, chunk_id
from evidence.reader import available_engine, decide, parse_pages, read_pdf
from evidence.split import split_text


def page(doc, n, text):
    return {"doc_id": doc, "source": f"{doc}.pdf", "page": n, "text": text}


PAGES = [
    page(
        "loan",
        1,
        "청년 전세자금 대출은 만 19세 이상 34세 이하 무주택 세대주가 받을 수 있습니다.",
    ),
    page("loan", 2, "대출 한도는 최대 2억원이며 금리는 연 1.5%부터 시작합니다."),
    page("loan", 3, "2026년 6월 1일 이후 신청분부터 소득 기준이 5천만원으로 바뀝니다."),
    page("loan", 4, "   \n "),  # 빈 쪽은 색인에서 빠짐
]


# ── 쪼개기 · 자르기 ────────────────────────────────────────


def test_char2_keeps_units_with_numbers():
    assert char2("6월부터 15시간!") == ["6월", "월부", "부터", "15", "5시", "시간"]
    assert char2("가") == ["가"]
    assert char2("… —") == []


def test_split_short_text_is_one_piece():
    assert split_text("짧은 글", 500, 50) == ["짧은 글"]


def test_split_respects_size_and_overlaps():
    text = "\n".join(f"{i}번째 줄은 이런 내용입니다." for i in range(200))
    pieces = split_text(text, 500, 50)
    assert len(pieces) > 1
    assert all(len(p) <= 500 for p in pieces)
    assert (
        pieces[0].split("\n")[-1] in pieces[1]
    )  # 앞 조각 끝 줄을 다음 조각이 다시 품음


def test_split_very_long_word_falls_back_to_chars():
    pieces = split_text("가" * 1200, 500, 50)
    assert [len(p) for p in pieces] == [500, 500, 300]


# ── 검색 ───────────────────────────────────────────────────


def test_bm25_only_finds_page_and_shape():
    idx = EvidenceIndex(PAGES)
    hits = idx.search("6월 1일 이후 소득 기준", k=2)
    assert hits[0]["chunk_id"] == "loan-p3"
    assert set(hits[0]) == {"chunk_id", "doc_id", "source", "page", "text", "score"}
    assert all(h["page"] != 4 for h in idx.search("아무거나", k=10))


def test_empty_documents_raise():
    with pytest.raises(ValueError):
        EvidenceIndex([page("x", 1, "  ")])


class FakeEmbedder:
    """'금리'가 들어간 글을 한 방향으로, 나머지는 다른 방향으로 보내는 가짜 임베딩."""

    def __init__(self):
        self.calls = []

    def encode(self, texts):
        self.calls.append(len(texts))
        v = np.array(
            [[1.0, 0.0] if ("금리" in t or "이자" in t) else [0.0, 1.0] for t in texts],
            dtype=np.float32,
        )
        return v / np.linalg.norm(v, axis=1, keepdims=True)


def test_hybrid_uses_meaning_when_words_differ():
    # "이자"는 문서에 없는 말이라 BM25로는 못 찾지만, 가짜 임베딩은 "금리" 쪽과 같은 방향으로 봄
    assert EvidenceIndex(PAGES).bm25_scores("이자").max() == 0
    idx = EvidenceIndex(PAGES, FakeEmbedder())
    assert idx.search("이자", k=1)[0]["chunk_id"] == "loan-p2"


def test_hybrid_scores_are_between_0_and_1():
    idx = EvidenceIndex(PAGES, FakeEmbedder())
    s = idx.scores("대출 한도")
    assert ((s >= 0) & (s <= 1)).all()


def test_weight_zero_equals_bm25_ranking():
    a = [h["chunk_id"] for h in EvidenceIndex(PAGES).search("대출 한도 금리", 3)]
    b = [
        h["chunk_id"]
        for h in EvidenceIndex(PAGES, FakeEmbedder(), weight=0.0).search(
            "대출 한도 금리", 3
        )
    ]
    assert a == b


def test_chunk_id():
    assert chunk_id(PAGES[1]) == "loan-p2"


# ── PDF 읽기 · OCR 표시 ─────────────────────────────────────


def test_parse_pages():
    assert parse_pages("49-51, 60") == {49, 50, 51, 60}
    assert parse_pages("") == set()


def _stats(**kw):
    return {
        "chars": 1000,
        "image_ratio": 0.0,
        "biggest_image": 0.0,
        "broken_ratio": 0.0,
    } | kw


def test_decide_rules():
    assert not decide(_stats())["needs_ocr"]
    assert decide(_stats(chars=10))["reason"] == ["글자 층 없음"]
    assert decide(_stats(chars=200, biggest_image=0.95))["reason"] == ["쪽 전체 그림"]
    assert not decide(_stats(chars=2000, biggest_image=0.95))[
        "needs_ocr"
    ]  # 배경 그림 + 글자 많음
    assert decide(_stats(broken_ratio=0.3))["reason"] == ["글자 층 깨짐"]
    r = decide(_stats(image_ratio=0.2))
    assert r["image_rich"] and not r["needs_ocr"]


SAMPLE = (
    Path(__file__).parent / "fixtures" / "scan-sample.pdf"
)  # 1 글자 · 2 빈 쪽 · 3 쪽 전체 그림 + 짧은 글 · 4 긴 글 + 작은 로고
HAS_PYMUPDF = importlib.util.find_spec("pymupdf") is not None


def test_decide_rules_without_image_size():
    """pypdf는 그림 크기를 모름 (image_ratio · biggest_image = None): 규칙 1 · 3은 그대로, 규칙 2는 추정, 규칙 4는 안 됨."""
    st = lambda **kw: (
        {
            "chars": 1000,
            "image_ratio": None,
            "biggest_image": None,
            "broken_ratio": 0.0,
            "has_image": False,
        }
        | kw
    )
    assert decide(st(chars=10))["reason"] == ["글자 층 없음"]
    assert decide(st(chars=200, has_image=True))["reason"] == ["쪽 전체 그림(추정)"]
    assert not decide(st(chars=2000, has_image=True))["needs_ocr"]
    assert decide(st(broken_ratio=0.3))["reason"] == ["글자 층 깨짐"]
    assert decide(st(has_image=True))["image_rich"] is False


@pytest.mark.parametrize(
    "engine",
    [
        "pypdf",
        pytest.param(
            "pymupdf",
            marks=pytest.mark.skipif(
                not HAS_PYMUPDF,
                reason="PyMuPDF가 없음 (선택 설치 --extra pymupdf, CI는 기본 설치라 건너뜀)",
            ),
        ),
    ],
)
def test_read_pdf_same_shape_for_both_engines(engine):
    pages = read_pdf(SAMPLE, exclude={2}, engine=engine)
    assert [p["page"] for p in pages] == [1, 3, 4]
    assert all(
        set(p) == {"doc_id", "source", "page", "text", "scan", "engine"}
        and p["engine"] == engine
        for p in pages
    )
    assert pages[0]["doc_id"] == "scan-sample" and "200 million" in pages[0]["text"]
    assert (
        not pages[0]["scan"]["needs_ocr"] and not pages[2]["scan"]["needs_ocr"]
    )  # 글자 쪽 · 긴 글 + 작은 로고
    assert read_pdf(SAMPLE, engine=engine)[1]["scan"]["reason"] == [
        "글자 층 없음"
    ]  # 빈 쪽
    chart = pages[1]["scan"]
    if engine == "pymupdf":
        assert (
            chart["reason"] == ["쪽 전체 그림"]
            and chart["image_rich"]
            and chart["biggest_image"] == 1.0
        )
    else:
        assert (
            chart["reason"] == ["쪽 전체 그림(추정)"]
            and not chart["image_rich"]
            and chart["biggest_image"] is None
        )


def test_engine_falls_back_to_pypdf_and_can_be_forced(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_pymupdf(name, *a, **kw):
        if name == "pymupdf":
            raise ImportError("선택 설치 안 함")
        return real_import(name, *a, **kw)

    monkeypatch.delenv("MARKER_PDF_ENGINE", raising=False)
    monkeypatch.setattr(builtins, "__import__", no_pymupdf)
    assert available_engine() == "pypdf"
    monkeypatch.setenv("MARKER_PDF_ENGINE", "pypdf")
    assert available_engine() == "pypdf"
    monkeypatch.setenv("MARKER_PDF_ENGINE", "fitz")
    with pytest.raises(ValueError):
        available_engine()


TABLE = (
    Path(__file__).parent / "fixtures" / "table-sample.pdf"
)  # make_table_sample.py로 만든 합친 칸 표


@pytest.mark.skipif(not HAS_PYMUPDF, reason="PyMuPDF가 없음")
def test_table_merged_cells_filled_and_headers_joined():
    """합친 칸을 칸 좌표로 채우고(세로 '2025년부터' · 가로 '수수료(원)'), 두 줄 열 제목을 합침."""
    import pymupdf
    from evidence.tables import fill_table

    with pymupdf.open(TABLE) as d:
        t = fill_table(d[0].find_tables().tables[0])
    assert t["header"] == ["구분", "수수료(원) · 평일", "수수료(원) · 주말", "적용시기"]
    assert t["rows"] == [
        ["관광", "100", "150", "2025년부터"],
        ["유학", "200", "250", "2025년부터"],  # 세로로 합친 칸이 아래 줄에도 채워짐
        ["취업", "300", "350", "2026년부터"],
    ]


@pytest.mark.skipif(not HAS_PYMUPDF, reason="PyMuPDF가 없음")
def test_read_pdf_puts_markdown_table_in_place():
    """표 영역의 글은 빼고 그 자리에 제목이 붙은 마크다운 표. 표 위 · 아래 글은 그대로."""
    p = read_pdf(TABLE, engine="pymupdf")[0]
    lines = p["text"].splitlines()
    i = lines.index("| 구분 | 수수료(원) · 평일 | 수수료(원) · 주말 | 적용시기 |")
    assert lines[i - 1] == "[표] 표 1. 은하 체류 수수료 기준 [단위: 원]"
    assert "| 유학 | 200 | 250 | 2025년부터 |" in lines
    assert (
        lines[0] == "표 1. 은하 체류 수수료 기준"
        and lines[-1] == "수수료는 입국 심사 때 냅니다."
    )
    assert p["text"].count("관광") == 1  # 표 안 글이 줄글로 한 번 더 들어가지 않음
    assert p["scan"]["tables"] == 1
    assert read_pdf(TABLE, engine="pymupdf", tables=False)[0]["text"].count("|") == 0


@pytest.mark.skipif(not HAS_PYMUPDF, reason="PyMuPDF가 없음")
def test_page_without_table_is_unchanged():
    """표가 없는 쪽은 예전 글(get_text)과 똑같음 → 12/13 근거 검색 점수가 그대로."""
    import pymupdf

    with pymupdf.open(SAMPLE) as d:
        raw = [pg.get_text() for pg in d]
    assert [p["text"] for p in read_pdf(SAMPLE, engine="pymupdf")] == raw
    assert read_pdf(SAMPLE, engine="pypdf")[0]["scan"]["tables"] is None
