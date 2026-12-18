"""m2 숫자 정규화기 (#115): 글에서 숫자 값을 뽑아, 같은 값이면 같은 모양으로 맞춘다.

왜: grep 경고("정답의 250억이 봇 답에 없음")를 만들려면 `1,000억 원`과 `1000억원`과 `천억 원`을
같은 값으로 알아봐야 한다. 안 그러면 맞는 답을 틀렸다고 경고한다 (m0 한계: 단위 띄어쓰기).

쓰는 법
    extract_values("시중은행은 1,000억원, 지방은행은 250억원")
    → [Value(amount=Decimal('100000000000'), unit='원', text='1,000억원'),
       Value(amount=Decimal('25000000000'),  unit='원', text='250억원')]

    missing_values(정답, 봇 답) → 정답에는 있는데 봇 답에는 없는 값들

규칙 (tests/test_numbers.py가 기준)
- 쉼표 · 띄어쓰기는 무시: 1,000억 원 = 1000억원
- 큰 단위는 곱해서 기본 단위로: 만 = 10^4, 억 = 10^8, 조 = 10^12
  - "3조 2천억 원"처럼 이어지면 더한다 → 3.2조
  - 숫자 없이 "천억"이면 천 = 1000 → 1000억
  - "1만 2천 명" · "1만 2000명"처럼 큰 단위 뒤에 천 · 숫자가 이어지면 한 값 (12000명)
  - 조 → 억 → 만처럼 작아질 때만 잇는다. "10만 20만 원"은 나열이라 두 값
- 단위 이름 통일: 퍼센트 → %
- 보도자료의 △(감소 · 손실 표시)는 음수
- 따옴표가 붙은 두 자리 연도는 2000년대 ('21년 = 2021년). 따옴표 없는 "21년"은 기간일 수 있어 그대로
- 값이 같아도 단위가 다르면 다른 값 (3.5% ≠ 3.5배)
- 단, 비교(same_value · missing_values)에서는 한쪽에만 단위가 없으면 값만 본다 ("250억" = "250억원")
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

# ── 정규식 부품 ───────────────────────────────────────────────
# 숫자: 1 · 1,000 · 1,096.3 · 3.2  (쉼표는 세 자리씩, 소수점은 있어도 없어도 됨)
_NUM = r"\d+(?:,\d{3})*(?:\.\d+)?"

# 큰 단위 조각의 앞부분: 1,000 · 1 천 · 1천 · 천 (숫자 없이 "천"이면 바로 앞이 한글이 아니어야 함, "삼천억"을 "천억"으로 잘못 읽지 않게)
_HEAD = rf"(?:{_NUM}\s?(?:천\s?)?|(?<![가-힣])천\s?)"

# 큰 단위 조각을 잇는 법: 조 → 억 → 만처럼 작아지는 순서일 때만 한 값 (3조 2천억 · 3억 5천만)
#   "10만 20만"처럼 같은 단위가 다시 나오면 나열이라 따로 읽는다
_BIG_RE = (
    rf"{_HEAD}조(?:\s?{_HEAD}억)?(?:\s?{_HEAD}만)?|{_HEAD}억(?:\s?{_HEAD}만)?|{_HEAD}만"
)

# 단위: 긴 것을 앞에 (정규식은 | 후보를 왼쪽부터 시도하니까 "개"가 "개월"보다 먼저 맞으면 안 됨)
# "영업일 · 근무일 · 거래일"은 "일"과 다른 단위 (30영업일 ≠ 30일, #191 · #120 리뷰, 거래일은 #192 리뷰). "일"보다 앞에 둬야 먼저 맞음
_UNIT = "퍼센트|%|개월|개소|개|명|곳|건|년도|년|월|영업일|근무일|거래일|일|시|분|층|점|배|위|차|호|쪽|회|세|km|㎡|원"

# 큰 단위 조각 뒤의 꼬리: "1만 2천 명"의 "2천", "1만 2000명"의 "2000" (#120 리뷰)
#   그냥 숫자 꼬리는 바로 뒤에 단위가 올 때만 붙인다 ("10만 20" 같은 나열을 한 값으로 합치지 않게)
_TAIL = rf"{_NUM}\s?천|{_NUM}(?=\s?(?:{_UNIT}))"

# 수량 전체: 큰 단위 조각(3조 2천억 · 1만 2천), 5천, 그냥 숫자
_AMOUNT = rf"(?:{_BIG_RE})(?:\s?(?:{_TAIL}))?|{_NUM}\s?천|{_NUM}"

# 시작 자리 막기
#   (?<!\d)(?<!\d[.,])  숫자 중간에서 시작하지 않게 ("제18조"를 "8조"로, "1.5"를 "5"로 잡지 않게)
#   (?<!제)(?<!제\s)     법 조항 "제8조" · "제 3항"은 값이 아님 (조 = 10^12로 읽으면 안 됨)
_START = r"(?<!\d)(?<!\d[.,])(?<!제)(?<!제\s)"

VALUE_RE = re.compile(
    rf"{_START}(?P<neg>△\s?)?(?P<amount>{_AMOUNT})(?:\s?(?P<unit>{_UNIT}))?"
)

_TOKEN_RE = re.compile(rf"{_NUM}|[천만억조]")
_BIG = {"만": Decimal(10) ** 4, "억": Decimal(10) ** 8, "조": Decimal(10) ** 12}
_UNIT_ALIAS = {"퍼센트": "%"}
_YEAR_MARKS = "'’‘"  # 두 자리 연도 앞의 따옴표 ('21년 = 2021년)


@dataclass(frozen=True)
class Value:
    """글에서 찾은 숫자 값 하나.

    amount: 기본 단위로 바꾼 값 (1,000억 → Decimal('100000000000'))
    unit:   단위 (원 · % · 명 · 개 · 년 · 월 · 일 …), 단위가 없으면 ""
    text:   원래 글에서 찾은 조각 (비교할 때는 안 봄, 보여 줄 때만 씀)
    """

    amount: Decimal
    unit: str
    text: str = field(default="", compare=False)


# 점 날짜: 네 자리 연도(2026.3.1) 또는 따옴표 붙은 두 자리 연도('26.3.1)만.
# 따옴표 없는 두 자리는 받지 않음 — "평균 12.5. 3년 후"를 날짜로 지워 12.5와 3년이 사라졌음 (#192 리뷰)
_DOT_DATE_RE = re.compile(
    r"(?:[’'‘]\d{2}|(?<!\d)\d{4})\.\s?\d{1,2}\.\s?\d{1,2}\.?(?!\d)"
)


def extract_values(text: str) -> list[Value]:
    """글에서 숫자 값을 순서대로 뽑는다. 숫자가 없으면 빈 목록.

    방법: 정규식으로 "△ + 수량 + 단위" 조각을 찾고(VALUE_RE), 수량은 _to_decimal로 계산한다.
    """
    values = []
    # 점 날짜(2026.3.1 · 2026. 3. 1. · '26.3.1)는 숫자가 아니라 날짜라 지움. 날짜는 rule.DATE_RE가 따로 읽음 (#191)
    text = _DOT_DATE_RE.sub(lambda m: " " * len(m.group(0)), text)
    for m in VALUE_RE.finditer(text):
        amount = _to_decimal(m.group("amount"))
        if m.group("neg"):
            amount = -amount
        unit = m.group("unit") or ""
        unit = _UNIT_ALIAS.get(unit, unit)
        piece = m.group(0).strip()
        # 보도자료의 "'21년" · "’23년도"는 2021년 · 2023년 (#146). 따옴표가 없는 "21년"은 "21년 동안"일 수 있어 그대로
        if (
            unit in ("년", "년도")
            and re.fullmatch(r"\d{2}", m.group("amount"))
            and m.start() > 0
            and text[m.start() - 1] in _YEAR_MARKS
        ):
            amount += 2000
            piece = text[m.start() - 1] + piece
        values.append(Value(amount, unit, piece))
    return values


def same_value(a: Value, b: Value) -> bool:
    """같은 값인가. 단위가 같거나, 한쪽에만 단위가 없으면 값만 본다 ("250억" = "250억원", #120 리뷰).
    단위가 둘 다 있는데 다르면 다른 값이다 (3.5% ≠ 3.5배). m0 rule.fact_in과 같은 규칙."""
    return a.amount == b.amount and (a.unit == b.unit or not a.unit or not b.unit)


def missing_values(gold: str, answer: str) -> list[Value]:
    """정답(gold)에는 있는데 봇 답(answer)에는 없는 값. grep 경고의 재료.

    같은 값이 정답에 두 번 나오면 한 번만, 정답에 나온 순서대로 돌려준다.
    비교는 same_value로 한다 ("1,000억원"과 "1천억 원"은 같고, "250억"과 "250억원"도 같다).
    """
    in_answer = extract_values(answer)
    missing: list[Value] = []
    for v in extract_values(gold):
        if any(same_value(v, o) for o in in_answer) or any(
            same_value(v, o) for o in missing
        ):
            continue
        missing.append(v)
    return missing


def _to_decimal(amount_text: str) -> Decimal:
    """'3조 2천억' 같은 수량 글자를 Decimal 하나로 계산한다.

    글자를 숫자 · 천 · 만 · 억 · 조 토막으로 나눠 앞에서부터 읽는다.
      cur     지금 읽은 숫자            (3조 2천억: 2)
      section 만 아래 자리의 합(천 단위)  (3조 2천억: 2 × 1000 = 2000)
      total   만 · 억 · 조로 마감한 합    (3조 2천억: 3조 + 2000억)
    """
    total = section = cur = Decimal(0)
    has_cur = False
    for tok in _TOKEN_RE.findall(amount_text):
        if tok == "천":
            section += (cur if has_cur else 1) * 1000  # 숫자 없이 "천"이면 1천
            cur, has_cur = Decimal(0), False
        elif tok in _BIG:
            total += (section + cur) * _BIG[tok]
            section, cur, has_cur = Decimal(0), Decimal(0), False
        else:
            cur, has_cur = Decimal(tok.replace(",", "")), True
    return total + section + cur
