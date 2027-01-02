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


# ── 채점 A 자기모순 (12/22 E2b P010) ──
# A가 이유에 "‘개축·수리는 제외’라는 내용은 없습니다"라고 쓰고, 자기가 인용한 원문에 그 말이 그대로 있는 경우.
# 판정의 근거가 된 사실 확인이 틀렸으니 A의 표는 빼고(B · 코드 검사로) 판정한다.
# 좁게 잡음: 따옴표로 묶은 말 + 바로 뒤 "~라는 내용은 없/나오지 않/언급되지 않 …".
# 공공 80 직접 채점 160개(m3 baselines r1 · r2)에서 0번 걸림 → 기존 판정은 안 바뀜.
_QUOTED = re.compile(r"[‘'\"“「『]([^’'\"”」』]{2,60})[’'\"”」』]")
_DENY = re.compile(
    r"^\s*(?:이?라는|란|같은|와 같은|과 같은)?\s*"
    r"(?:내용|말|문구|표현|규정|조건|부분|문장)?\s*(?:은|는|이|가|도)?\s*"
    r"(?:원문에|문서에|원문에서|문서에서|어디에도|근거에)?\s*(?:는|도)?\s*"
    r"(?:없|나오지|언급되지|찾을 수 없|확인되지|보이지|적혀 있지)"
)
DENY_MIN = 4


def _plain(s: str) -> str:
    return re.sub(r"[\s|]", "", s or "")


def denied_but_present(reason: str, texts: list[str]) -> list[str]:
    """이유에서 '없다'고 한 따옴표 속 말 중, 실제로 texts(A 인용 · 채점 근거 쪽)에 글자 그대로 있는 것."""
    body = [_plain(t) for t in texts if t]
    out = []
    for m in _QUOTED.finditer(reason or ""):
        phrase = m.group(1)
        if (
            len(_plain(phrase)) >= DENY_MIN
            and _DENY.match(reason[m.end() :])
            and any(_plain(phrase) in b for b in body)
        ):
            out.append(phrase)
    return out
