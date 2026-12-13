"""근거 검색 테스트. 진짜 임베딩 모델 · LLM은 부르지 않아요 (가짜 임베딩)."""

import numpy as np
import pymupdf
import pytest

from evidence.index import EvidenceIndex, char2, chunk_id
from evidence.reader import decide, parse_pages, read_pdf
from evidence.split import split_text


def page(doc, n, text):
    return {"doc_id": doc, "source": f"{doc}.pdf", "page": n, "text": text}


PAGES = [
    page("loan", 1, "청년 전세자금 대출은 만 19세 이상 34세 이하 무주택 세대주가 받을 수 있습니다."),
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
    assert pieces[0].split("\n")[-1] in pieces[1]  # 앞 조각 끝 줄을 다음 조각이 다시 품음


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
        v = np.array([[1.0, 0.0] if ("금리" in t or "이자" in t) else [0.0, 1.0] for t in texts], dtype=np.float32)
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
    b = [h["chunk_id"] for h in EvidenceIndex(PAGES, FakeEmbedder(), weight=0.0).search("대출 한도 금리", 3)]
    assert a == b


def test_chunk_id():
    assert chunk_id(PAGES[1]) == "loan-p2"


# ── PDF 읽기 · OCR 표시 ─────────────────────────────────────

def test_parse_pages():
    assert parse_pages("49-51, 60") == {49, 50, 51, 60}
    assert parse_pages("") == set()


def _stats(**kw):
    return {"chars": 1000, "image_ratio": 0.0, "biggest_image": 0.0, "broken_ratio": 0.0} | kw


def test_decide_rules():
    assert not decide(_stats())["needs_ocr"]
    assert decide(_stats(chars=10))["reason"] == ["글자 층 없음"]
    assert decide(_stats(chars=200, biggest_image=0.95))["reason"] == ["쪽 전체 그림"]
    assert not decide(_stats(chars=2000, biggest_image=0.95))["needs_ocr"]  # 배경 그림 + 글자 많음
    assert decide(_stats(broken_ratio=0.3))["reason"] == ["글자 층 깨짐"]
    r = decide(_stats(image_ratio=0.2))
    assert r["image_rich"] and not r["needs_ocr"]


def test_read_pdf(tmp_path):
    f = tmp_path / "doc.pdf"
    with pymupdf.open() as d:
        for t in ["Loan limit is 200 million won. " * 5, "", "Interest rate starts at 1.5 percent. " * 5]:
            d.new_page().insert_text((72, 72), t)
        d.save(f)
    pages = read_pdf(f, exclude={2})
    assert [p["page"] for p in pages] == [1, 3]
    assert pages[0]["doc_id"] == "doc" and "200 million" in pages[0]["text"]
    assert not pages[0]["scan"]["needs_ocr"]
    blank = read_pdf(f)[1]
    assert blank["scan"]["reason"] == ["글자 층 없음"]
