"""PDF에서 정답 숫자만 칠하기 (evidence/highlight.py). 글은 모두 지어낸 것."""

import builtins
import importlib.util
from pathlib import Path

import pytest
from evidence.highlight import find_values, highlight, locate

TABLE = Path(__file__).parent / "fixtures" / "table-sample.pdf"
needs_pymupdf = pytest.mark.skipif(
    importlib.util.find_spec("pymupdf") is None, reason="PyMuPDF가 없음 (선택 설치)"
)

PAGE = (
    "은하 체류 신고는 도착한 날부터 30일 이내에 해야 합니다.\n"
    "체류증을 잃어버리면 30일 이내에 다시 신\n청합니다.\n"
    "별빛 관람은 1시간 이상 3시간 이하이고 오후 1시에 시작합니다.\n"
    "보행로 폭은 2m 이상, 난간은 2일마다 점검합니다.\n"
    "신청 기간은 7월 1일부터 12월 31일까지입니다.\n"
)


def painted(quote, gold, question="", page=PAGE):
    spots = find_values({1: page}, [{"page": 1, "quote": quote}], gold, question)
    return [(page[s:e], page[:s].count("\n") + 1) for _, s, e in spots]


def test_same_number_elsewhere_is_not_painted():
    """30일이 두 번 나와도 근거 문장 안의 것만. 줄바꿈으로 끊긴 문장도 찾는다."""
    assert painted("도착한 날부터 30일 이내에", "30일 이내") == [("30일", 1)]
    assert painted("잃어버리면 30일 이내에 다시 신청합니다", "30일") == [("30일", 2)]


def test_unit_is_painted_and_compared():
    line = "별빛 관람은 1시간 이상 3시간 이하이고 오후 1시에 시작합니다."
    assert painted(line, "1시간 이상 3시간 이하") == [("1시간", 4), ("3시간", 4)]
    assert painted(line, "오후 1시") == [("1시", 4)]
    assert painted("보행로 폭은 2m 이상, 난간은 2일마다", "2미터 이상") == [("2m", 5)]


def test_date_is_one_piece():
    q = "신청 기간은 7월 1일부터 12월 31일까지"
    assert painted(q, "7월 1일부터 12월 31일까지") == [("7월 1일", 6), ("12월 31일", 6)]
    # 정답과 날짜가 일부만 겹치면 칠하지 않음
    assert painted(q, "7월 1일부터 11월 30일까지") == []


@pytest.mark.parametrize(
    "quote, gold",
    [
        ("30일 이내에", "30일"),  # 근거 문장이 두 곳
        ("문서에 없는 문장 30일", "30일"),
        ("도착한 날부터 30일 이내에", "30일 또는 60일"),  # 60일이 근거에 없음
        ("도착한 날부터 30일 이내에", "신고해야 해요"),  # 숫자 없는 정답
    ],
)
def test_unsure_paints_nothing(quote, gold):
    assert painted(quote, gold) == []


def test_repeated_number_in_one_quote():
    """뜻이 다른 1년이 한 근거에 두 번 → 안 칠함. 값이 여럿이면 가까이 모인 묶음 하나만."""
    page = "우주선 수리는 90일 (엔진은 1년 부담보) O (1년)\n"
    assert painted(page, "1년", page=page) == []
    page = "최근 12개월 이상 10 kWh 이하\n최근 12개월 평균에서 5 kWh 이하\n"
    got = painted(page, "10kWh 이하가 12개월 이상", page=page)
    assert got == [("12개월", 1), ("10 kWh", 1)]


def test_number_already_in_question_is_skipped():
    page = "실태조사는 5년마다 합니다. 10년마다 하던 것을 바꿨습니다.\n"
    gold, q = "아니요, 10년이 아니라 5년마다 해요", "10년마다 하죠?"
    assert painted(page, gold, q, page) == [("5년", 1)]
    assert painted(page, "네, 5년마다 해요", "5년마다 하죠?", page) == [("5년", 1)]


def test_table_quote_row():
    """마크다운 표로 바뀐 근거는 줄마다 찾는다 (칸막이 · 구분선 · 되풀이된 합친 칸을 뺌)."""
    page = "구분\n평일\n관광\n100원\n유학\n200원\n"
    quote = "| 구분 | 평일 |\n| --- | --- |\n| 유학 | 200원 | 200원 |"
    assert painted(quote, "200원", page=page) == [("200원", 6)]


def test_locate_needs_exactly_one():
    assert locate("가 나\n다", "나 다") == (2, 5)
    assert locate("가나 가나", "가나") is None
    assert locate("가나", "") is None


@needs_pymupdf
def test_highlight_returns_ratio_boxes():
    ev = [{"page": 1, "quote": "| 유학 | 200 | 250 |"}]
    [spot] = highlight(TABLE, ev, "200원", "유학은 평일에 얼마예요?")
    assert (spot["page"], spot["text"], len(spot["rects"])) == (1, "200", 1)
    x0, y0, x1, y1 = spot["rects"][0]
    # make_table_sample.py에서 "200"을 쓴 칸(172~272, 240~270) 안에 있다
    assert 172 / 595 < x0 < x1 < 272 / 595 and 240 / 842 < y0 < y1 < 270 / 842
    assert highlight(TABLE, [{"page": 99, "quote": "200"}], "200원") == []


def test_without_pymupdf_returns_empty(monkeypatch):
    real = builtins.__import__

    def no_pymupdf(name, *a, **kw):
        if name == "pymupdf":
            raise ImportError(name)
        return real(name, *a, **kw)

    monkeypatch.setattr(builtins, "__import__", no_pymupdf)
    assert highlight(TABLE, [{"page": 1, "quote": "200"}], "200원") == []


PAGE = """제1조 (신고)
행사를 열려는 사람은 미리 신고한다.
신고는 행사 14일 전까지 안내 창구에 낸다.
제2조 (요금)
주차장 이용 요금은 하루 10,000원이다.
제3조 (반납)
빌린 도서는 14일 안에 돌려준다."""


def test_정답과_맞는_줄만_고른다():
    from evidence.highlight import closest_lines

    def line(gold, question=""):
        at = closest_lines(PAGE, gold, question)
        return at and PAGE[at[0] : at[1]]

    # 같은 "14일"이 두 번 나와도 정답의 말이 겹치는 줄을 고른다
    got = line("행사 14일 전까지 신고한다", "신고는 언제까지?")
    assert "행사 14일 전까지" in got and "도서" not in got
    assert "10,000원" in line("하루 10,000원", "주차 요금은?")
    # 값이 이 쪽에 없거나, 아예 딴 이야기면 안 고른다
    assert line("하루 9,000원", "주차 요금은?") is None
    assert line("보험금은 청구서를 접수하면 지급해요") is None
