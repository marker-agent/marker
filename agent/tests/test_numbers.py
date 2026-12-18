"""m2 숫자 정규화기 (#115) 테스트. 하윤님이 judge/numbers.py를 채우면 하나씩 통과해요.

돌리기 (agent 폴더에서):  uv run pytest tests/test_numbers.py -q
하나만 돌리기:             uv run pytest tests/test_numbers.py -q -k 띄어쓰기
"""

from decimal import Decimal

import pytest
from judge.numbers import Value, extract_values, missing_values

억 = Decimal(10) ** 8
조 = Decimal(10) ** 12


def one(text):
    """글에서 값이 딱 하나 나와야 할 때 그 값을 꺼낸다."""
    values = extract_values(text)
    assert len(values) == 1, f"{text!r}에서 값이 {len(values)}개 나왔어요: {values}"
    return values[0]


# ── 1단계: 기본 ───────────────────────────────────────────────


def test_숫자가_없으면_빈_목록():
    assert extract_values("자료에 나와 있지 않습니다.") == []


def test_숫자와_단위():
    assert one("90일") == Value(Decimal("90"), "일")
    assert one("35개 기관") == Value(Decimal("35"), "개")


def test_쉼표와_소수점():
    assert one("1,096.3원") == Value(Decimal("1096.3"), "원")


# ── 2단계: 띄어쓰기 · 큰 단위 ──────────────────────────────────


@pytest.mark.parametrize("text", ["1,000억 원", "1000억원", "1,000 억원", "1천억원"])
def test_띄어쓰기_쉼표가_달라도_같은_값(text):
    assert one(text) == Value(1000 * 억, "원")


def test_큰_단위_만_억_조():
    assert one("200만 원") == Value(Decimal("2000000"), "원")
    assert one("3.2조원") == Value(Decimal("3.2") * 조, "원")


def test_원문_조각은_남겨_두되_비교에는_안_씀():
    v = one("1,000억 원")
    assert "1,000억" in v.text
    assert v == Value(1000 * 억, "원", text="다른 글자")


# ── 3단계: 단위 이름 · 음수 ────────────────────────────────────


@pytest.mark.parametrize("text", ["14.7%", "14.7 %", "14.7퍼센트"])
def test_퍼센트는_모두_같은_단위(text):
    assert one(text) == Value(Decimal("14.7"), "%")


def test_세모는_음수():
    assert one("한전(△4.7조원)") == Value(Decimal("-4.7") * 조, "원")


# ── 4단계: 다른 값은 다르게 ───────────────────────────────────


def test_다른_값은_다르게():
    assert one("200만") != one("2,000만")
    assert one("3.5%") != one("35%")
    assert one("3.5%") != one("3.5배")  # 값이 같아도 단위가 다르면 다름


# ── 5단계: 한 문장에서 여러 개 ────────────────────────────────


def test_여러_값을_순서대로():
    text = (
        "최저자본금은 시중은행 1,000억원, 지방은행과 인터넷은행은 250억원이 필요합니다."
    )
    assert extract_values(text) == [Value(1000 * 억, "원"), Value(250 * 억, "원")]


def test_조와_억이_이어지면_더함():
    assert one("3조 2천억 원") == Value(Decimal("3.2") * 조, "원")


def test_숫자_없이_천억():
    assert one("천억 원") == Value(1000 * 억, "원")


def test_법_조항은_값이_아님():
    # 금융 120 튜닝셋에서 나온 버그: "은행법 제8조"를 8조(8 × 10^12)로 읽었음
    assert extract_values("은행법 제8조에 따라") == []
    assert extract_values("같은 법 제18조 제 3항") == []
    assert extract_values("제8조에 따라 1,000억원") == [Value(1000 * 억, "원")]


@pytest.mark.parametrize("text", ["1만 2천 명", "1만 2000명", "1만2천명"])
def test_만_뒤에_천이나_숫자가_이어지면_한_값(text):
    # 영동님 리뷰(#120): "1만 2천 명"을 1만 · 2천명 두 값으로 읽었음
    assert one(text) == Value(Decimal("12000"), "명")


def test_범위는_이어_붙이지_않음():
    assert extract_values("10만~20만 원") == [
        Value(Decimal("100000"), ""),
        Value(Decimal("200000"), "원"),
    ]
    # 같은 단위가 다시 나오면 나열 (원래 30만으로 합쳐 읽던 것)
    assert extract_values("10만 20만 원") == [
        Value(Decimal("100000"), ""),
        Value(Decimal("200000"), "원"),
    ]


# ── 6단계: grep 경고 재료 ─────────────────────────────────────


def test_정답에만_있는_값():
    gold = "시중은행은 1,000억원, 지방은행은 250억원이 필요합니다."
    answer = "시중은행은 1천억 원이 필요합니다."
    assert missing_values(gold, answer) == [Value(250 * 억, "원")]


def test_다_있으면_빈_목록():
    assert missing_values("부채비율 183.0%", "부채 비율은 183%입니다") == []


def test_정답에_두_번_나와도_한_번만():
    assert missing_values("4%, 그리고 다시 4%", "없음") == [Value(Decimal("4"), "%")]


# ── 도전 (안 해도 돼요): 한글로 쓴 숫자 ────────────────────────


@pytest.mark.skip(
    reason="도전 과제: 한글 수사(이백만 · 구십일). 시간 나면 skip을 지우고 해 보세요"
)
def test_도전_한글_숫자():
    assert one("이백만 원") == Value(Decimal("2000000"), "원")
    assert one("구십일") == Value(Decimal("90"), "일")


def test_한쪽에만_단위가_없으면_같은_값으로_봄():
    # 영동님 리뷰(#120): "250억"과 "250억원"을 다르게 봤음. 단위가 한쪽에만 없으면 값만 비교
    assert missing_values("250억원이 필요합니다", "250억이면 돼요") == []
    assert missing_values("250억", "250억원") == []
    assert missing_values("250억원, 다시 250억", "없음") == [
        Value(250 * 억, "원")
    ]  # 같은 값은 한 번만


def test_단위가_둘_다_있는데_다르면_여전히_다름():
    assert missing_values("3.5% 올랐습니다", "3.5배 올랐습니다") == [
        Value(Decimal("3.5"), "%")
    ]


# ── 두 자리 연도 (#146) ───────────────────────────────────────


@pytest.mark.parametrize(
    "text, year", [("'21년", 2021), ("’23년", 2023), ("‘19년도", 2019)]
)
def test_따옴표_두_자리_연도는_2000년대(text, year):
    v = one(text)
    assert v.amount == Decimal(year) and v.unit in ("년", "년도")
    assert (
        "'" in v.text or "’" in v.text or "‘" in v.text
    )  # 원문 조각에 따옴표까지 남김


@pytest.mark.parametrize("text", ["21년간 근무", "21년 동안", "그로부터 21년"])
def test_따옴표_없는_두_자리는_그대로(text):
    assert one(text) == Value(Decimal("21"), "년")


def test_두_자리_연도와_네_자리_연도는_같은_값():
    assert missing_values("2021년 기준 99개 기관", "'21년 기준 99개 기관") == []


# ── #191: 영업일 · 점 날짜 (#120 리뷰) ─────────────────────────


@pytest.mark.parametrize(
    "text, unit",
    [("30영업일", "영업일"), ("14 영업일", "영업일"), ("5근무일", "근무일")],
)
def test_영업일은_일과_다른_단위(text, unit):
    v = one(text)
    assert v.unit == unit and v.amount == int(text.strip("영업근무일 "))


def test_30일과_30영업일은_다른_값():
    # 단위가 둘 다 있고 다르면 값이 같아도 다른 값 (한쪽에만 단위가 없을 때만 값만 비교)
    assert missing_values("처리 기한은 30일", "처리 기한은 30영업일") != []


@pytest.mark.parametrize(
    "text", ["2026.3.1", "2026. 3. 1.", "'26.3.1", "시행일 2026.03.01부터"]
)
def test_점_날짜는_숫자로_읽지_않음(text):
    # 날짜는 rule.DATE_RE가 따로 읽음. 숫자 도구가 2026.3(소수)로 읽으면 날짜와 엇갈림
    assert extract_values(text) == []


def test_소수는_그대로():
    assert one("3.5%") == Value(Decimal("3.5"), "%")
    assert one("부채비율 183.0%").amount == Decimal("183.0")


# ── #192 리뷰 Nit (12/17 영동): 거래일 · 두 자리 연도 점 날짜 ─────────────


def test_거래일도_일과_다른_단위():
    # 정답 "2일 뒤" · 봇 "2거래일 뒤" → 예전엔 "2거래일"을 단위 없는 2로 읽어 경고가 안 났음
    assert one("3거래일") == Value(Decimal("3"), "거래일")
    assert missing_values("2일 뒤에 입금돼요", "2거래일 뒤에 입금돼요") != []


def test_문장끝_소수_뒤_숫자는_날짜로_지우지_않음():
    # "평균 12.5. 3년 후" — 두 자리 + 점 + 숫자를 날짜로 지워서 12.5와 3년이 같이 사라졌음
    vals = extract_values("평균 12.5. 3년 후에 다시 봐요")
    assert [v.amount for v in vals] == [Decimal("12.5"), Decimal("3")]


def test_두자리_연도_점_날짜는_따옴표가_있을_때만():
    assert extract_values("'26.3.1") == []  # 따옴표 있으면 날짜
    assert extract_values("’26. 3. 1.") == []
