"""m2 grep 경고 (#114): 정답과 봇 답의 숫자 · 날짜 · 시간을 코드로 대조해, 어긋난 것을 경고로 만든다.

왜: m1 오류 분석(#100)에서 LLM이 숫자가 빠진 답을 봐준 경우가 있었다 (예: "14일 기한" 누락).
숫자 대조는 코드가 확실하니, 코드가 먼저 짚고 LLM이 그걸 보고 판정한다. 판정은 여전히 LLM이 낸다.

경고 두 가지
- missing: 정답에 있는데 봇 답에 없음 → 빠뜨렸거나 다른 값을 말함
- extra:   봇 답에만 있음            → missing이 있을 때만 같이 준다 (값이 바뀐 경우: "14일 없고 7일 있음")
  missing 없이 extra만 있으면 맞는 설명을 덧붙인 경우가 많아 주지 않는다
  (금융 120 임시 라벨: extra는 정답 답 42개 중 10개에 떴고, missing은 5개)

가짜 경고 막기 (m0 rule.py에서 겪은 것)
- 정답 끝 "(context 3)" · 줄 앞 목록 번호 "1." 지움 (rule.clean_gold · strip_list_marks)
- 질문에 이미 있는 값은 뺌 (봇이 질문을 되풀이하지 않아도 빠뜨린 게 아님)
- 날짜 · 시간은 숫자로 쪼개지 않고 날짜 · 시간끼리 비교 (rule.extract_facts · fact_in, 날짜는 연도 없어도 같음)
- 숫자는 한쪽에만 단위가 없으면 값만 비교 (183.0% ≈ 183, numbers.same_value)
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from prompts import load
from prompts.fence import fence

from judge.numbers import Value, extract_values, same_value
from judge.rule import (
    DATE_RE,
    TIME_RE,
    clean_gold,
    extract_facts,
    fact_in,
    strip_list_marks,
)

MISSING, EXTRA = "missing", "extra"

# 경고 머리말은 agent/prompts/ 파일에서 (#197). 경고 줄을 붙이는 틀(format_for_prompt) · LABEL은 코드
PROMPTS = {"grep-warning.head": "v1.0"}
PROMPT_HEAD = load("grep-warning.head", PROMPTS["grep-warning.head"])
LABEL = {
    MISSING: "정답에 있는데 봇 답에 없음",
    EXTRA: "봇 답에만 있음",
}


def grep_id() -> str:
    """grep 경고 표시 (g-해시). 프롬프트에 붙는 안내 글이 바뀌면 달라져서, m2 판정이 섞이지 않게 한다."""
    raw = json.dumps([PROMPT_HEAD, LABEL], ensure_ascii=False, sort_keys=True)
    return "g-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]


@dataclass(frozen=True)
class GrepWarning:
    kind: str  # missing · extra
    text: str  # 원래 글 조각 ("250억원", "3월 2일")

    def to_dict(self) -> dict:
        """판정 detail(JSONB)에 넣을 모양."""
        return {"kind": self.kind, "text": self.text}


@dataclass
class _Facts:
    """글 하나에서 뽑은 대조 재료."""

    values: list[Value]  # 숫자 (날짜 · 시간 부분은 빼고)
    dates: list[dict]  # rule.extract_facts의 date · time 항목


def _facts(text: str) -> _Facts:
    dates = [f for f in extract_facts(text) if f["kind"] in ("date", "time")]
    # 날짜 · 시간 자리는 지우고 숫자를 뽑는다 ("2025. 3. 2."가 2025 · 3 · 2로 또 잡히지 않게)
    no_dates = TIME_RE.sub(" ", DATE_RE.sub(" ", text))
    return _Facts(extract_values(no_dates), dates)


def _value_in(v: Value, values: list[Value]) -> bool:
    """같은 값이 있나 (numbers.same_value: 단위가 같거나, 한쪽에만 단위가 없으면 값만 본다)."""
    return any(same_value(v, o) for o in values)


def _date_in(f: dict, text: str, facts: _Facts) -> bool:
    return fact_in(f, text, facts.dates)


def _one_side(
    a_text: str, a: _Facts, b_text: str, b: _Facts, q_text: str, q: _Facts
) -> list[str]:
    """a에는 있는데 b에도 질문에도 없는 값의 글 조각 (a에 나온 순서, 같은 값은 한 번)."""
    out: list[str] = []
    seen: list[Value] = []
    for v in a.values:
        if _value_in(v, b.values) or _value_in(v, q.values) or v in seen:
            continue
        seen.append(v)
        out.append(v.text)
    for f in a.dates:
        if _date_in(f, b_text, b) or _date_in(f, q_text, q) or f["text"] in out:
            continue
        out.append(f["text"])
    return out


def grep_warnings(
    gold: str, answer: str | None, question: str = ""
) -> list[GrepWarning]:
    """정답과 봇 답을 대조한 경고 목록. missing이 먼저, 그다음 extra (missing이 있을 때만)."""
    gold_t = clean_gold(gold or "")
    ans_t = strip_list_marks(answer or "")
    q_t = question or ""
    g, a, q = _facts(gold_t), _facts(ans_t), _facts(q_t)
    missing = [GrepWarning(MISSING, t) for t in _one_side(gold_t, g, ans_t, a, q_t, q)]
    if not missing:
        return []  # 정답 값을 다 말했으면, 봇 답에만 있는 값은 덧붙인 설명으로 보고 경고하지 않음
    extra = [GrepWarning(EXTRA, t) for t in _one_side(ans_t, a, gold_t, g, q_t, q)]
    return missing + extra


def format_for_prompt(warnings: list[GrepWarning]) -> str:
    """LLM 심판 프롬프트에 붙일 글. 경고가 없으면 빈 글 (프롬프트를 m1과 똑같이 둔다).
    값은 봇 답에서 온 글이라 fence로 꺾쇠를 바꾼다 (#317)."""
    if not warnings:
        return ""
    lines = [f"- {LABEL[w.kind]}: {fence(w.text)}" for w in warnings]
    return (
        "<grep_warnings>\n"
        + PROMPT_HEAD
        + "\n"
        + "\n".join(lines)
        + "\n</grep_warnings>"
    )
