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
- 단위 이름 통일: 퍼센트 → %
- 보도자료의 △(감소 · 손실 표시)는 음수
- 값이 같아도 단위가 다르면 다른 값 (3.5% ≠ 3.5배)
"""

from __future__ import annotations

import re  # noqa: F401  (정규식을 쓸 거라 미리 넣어 둠)
from dataclasses import dataclass, field
from decimal import Decimal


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


def extract_values(text: str) -> list[Value]:
    """글에서 숫자 값을 순서대로 뽑는다. 숫자가 없으면 빈 목록.

    TODO(하윤): 여기를 채워 주세요. 순서 추천
      1. 숫자 + (큰 단위) + (단위)를 찾는 정규식 만들기 — rule.py의 NUM_RE · UNIT 참고
      2. 찾은 조각에서 쉼표 · 띄어쓰기 빼고 Decimal로 바꾸기
      3. 만 · 억 · 조를 곱하기 ("3조 2천억"처럼 이어지면 더하기)
      4. 단위 이름 맞추기 (퍼센트 → %), △면 음수
    """
    raise NotImplementedError("하윤님이 채울 부분이에요 (#115)")


def missing_values(gold: str, answer: str) -> list[Value]:
    """정답(gold)에는 있는데 봇 답(answer)에는 없는 값. grep 경고의 재료.

    TODO(하윤): extract_values를 다 만든 뒤에 채워 주세요.
      힌트: 두 글에서 값을 뽑고, Value는 amount와 unit만 비교하니까(text는 안 봄) 집합처럼 비교할 수 있어요.
      같은 값이 정답에 두 번 나오면 한 번만 돌려주세요.
    """
    raise NotImplementedError("하윤님이 채울 부분이에요 (#115)")
