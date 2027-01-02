"""동의어 확장: 검색어에 같은 뜻의 다른 말을 덧붙여 어휘 차이를 줄인다 (12/21).

왜: 사람 질문은 문서 말과 꽤 다르다 (week1 144문항, 질문 ↔ 정답 쪽 문장 글자 겹침 중앙 0.32).
예: 질문 "수능" ↔ 문서 "대학수학능력시험", "포크레인" ↔ "굴착기". BM25는 글자가 겹쳐야 찾는다.

사전 출처 (LLM 0번)
  1. 문서의 약칭 정의: `대학수학능력시험(이하 "수능"이라 함)` → 수능 ↔ 대학수학능력시험
  2. 문서의 괄호 영문 약어: `안전관리인증기준(HACCP)` → HACCP ↔ 안전관리인증기준
  3. 밖에서 주는 용어집(JSON {"일상어": ["문서 용어", ...]}): 호스트 · 사용자가 주거나, 나중에 문서마다 한 번 LLM으로 만들어 저장
     (문서 전처리 단계라 한 번만, 버전 고정)

쓰는 곳: 검색(Library.hybrid)에 켜고 끌 수 있게만 둔다. 기본은 꺼짐 — 채점 근거가 바뀌면 채점 기준이 바뀌는 것이라
켜기 전에 같은 평가셋으로 차등 비교(AGENTS.md).
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

_Q = "\"'“”‘’"
_IHA = re.compile(
    r"([가-힣A-Za-z0-9·ㆍ]{2,}(?:\s[가-힣A-Za-z0-9·ㆍ]+){0,2})\s*\(\s*이하\s*["
    + _Q
    + r"]([^"
    + _Q
    + r"]{1,20})["
    + _Q
    + r"]\s*(?:이)?라\s*(?:함|한다|합니다|하며|하고)"
)
_ACRO = re.compile(r"([가-힣]{2,}(?:\s[가-힣]+){0,2})\s*\(([A-Z][A-Za-z]{1,9})\)")
MAX_ADD = 6
# 약칭 정의 앞말이 문장 중간부터 잡히면 "따른 청소년" · "또는 설치"처럼 앞에 이런 말이 붙음 → 떼어 냄
_LEAD = re.compile(
    r"^(?:(?:에\s)?따른|따라|또는|및|그|이|위|해당|각|같은|의한|관한|대한|정하는|으로|하는|되는|있는|없는)\s+"
)


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip(" ·ㆍ")


def from_pages(pages: list[dict]) -> dict[str, set[str]]:
    """문서 쪽들에서 {말: {같은 뜻의 말}} (양쪽 방향)."""
    syn: dict[str, set[str]] = defaultdict(set)
    for p in pages:
        t = p.get("text", "")
        for long, short in [m.groups() for m in _IHA.finditer(t)] + [
            m.groups() for m in _ACRO.finditer(t)
        ]:
            long, short = _clean(long), _clean(short)
            # 약칭 정의 앞말은 문장 중간부터 잡힐 수 있어 마지막 두 어절까지만
            long = " ".join(long.split()[-2:])
            while _LEAD.match(long):
                long = _LEAD.sub("", long, count=1)
            if (
                re.search(r"[^가-힣A-Za-z0-9·ㆍ\s]", long)
                or len(long.split()) > 1
                and len(long.split()[0]) == 1
            ):
                continue
            if len(short) < 2 or len(long) < 2 or long == short:
                continue
            syn[short].add(long)
            syn[long].add(short)
    return dict(syn)


def load_glossary(path: str | Path) -> dict[str, set[str]]:
    """{"일상어": ["문서 용어", ...]} → 양쪽 방향 사전."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    syn: dict[str, set[str]] = defaultdict(set)
    for k, vs in raw.items():
        for v in [vs] if isinstance(vs, str) else vs:
            syn[k].add(v)
            syn[v].add(k)
    return dict(syn)


def merge(*dicts: dict[str, set[str]]) -> dict[str, set[str]]:
    out: dict[str, set[str]] = defaultdict(set)
    for d in dicts:
        for k, vs in d.items():
            out[k] |= set(vs)
    return dict(out)


def expand(query: str, syn: dict[str, set[str]] | None) -> str:
    """검색어에 들어 있는 말의 동의어를 뒤에 덧붙인다 (이미 있으면 안 붙임, 많아도 MAX_ADD개)."""
    if not syn or not query:
        return query
    add = []
    for k in sorted(syn, key=len, reverse=True):  # 긴 말 먼저
        if k in query:
            for v in sorted(syn[k]):
                if v not in query and v not in add:
                    add.append(v)
    return query if not add else query + " " + " ".join(add[:MAX_ADD])
