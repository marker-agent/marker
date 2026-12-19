"""코드 검사 (LLM 없음): 값의 방향.

봇 답의 숫자가 원문 근거의 숫자와 같은데, 뒤에 붙은 방향 말이 반대면 틀림.
예: 원문 "공연 개시 14일 전까지" ↔ 봇 "14일 이내" (공공 W1-04 · W1-18, 12/17 실험에서 헛경보 0)
"""

from __future__ import annotations

import re

from judge.numbers import extract_values, same_value

OPS = [
    ("before", r"전까지|전에|일\s*전"),
    ("within", r"이내|안에|내에|안으로"),
    ("gte", r"이상"),
    ("lte", r"이하"),
    ("gt", r"초과|넘"),
    ("lt", r"미만"),
]
CLASH = {
    frozenset(("before", "within")),
    frozenset(("gte", "lte")),
    frozenset(("gt", "lt")),
    frozenset(("gte", "lt")),
    frozenset(("gt", "lte")),
}
UNITS = {"일", "개월", "년", "시간", "주"}


def ops_after(text: str, start: int, end: int) -> set[str]:
    win = text[end : end + 8]
    return {op for op, rx in OPS if re.search(rx, win)}


def _values_with_ops(text: str):
    out, pos = [], 0
    for v in extract_values(text or ""):
        i = text.find(v.text, pos)
        if i < 0:
            continue
        pos = i + len(v.text)
        out.append((v, ops_after(text, i, i + len(v.text))))
    return out


def direction_clash(answer: str, quotes: list[str]) -> list[str]:
    """봇 답과 원문 인용에서 같은 기간 값이 반대 방향으로 쓰인 곳. 같은 방향 말이 하나라도 겹치면 문제없음."""
    if not answer:
        return []
    src = [(v, ops) for q in quotes for v, ops in _values_with_ops(q) if ops]
    out = []
    for b, got in _values_with_ops(answer):
        if not got or b.unit not in UNITS:
            continue
        for v, want in src:
            if (
                same_value(v, b)
                and v.unit == b.unit
                and not (want & got)
                and any(frozenset((w, g)) in CLASH for w in want for g in got)
            ):
                out.append(
                    f"원문 '{v.text}' {'/'.join(sorted(want))} ↔ 봇 '{b.text}' {'/'.join(sorted(got))}"
                )
                break
    return out
