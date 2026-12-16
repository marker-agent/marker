"""글을 정해진 길이의 조각으로 자르기 (임베딩용 500자 조각).

langchain `RecursiveCharacterTextSplitter`(기본 설정)와 같은 결과를 내도록 옮겨 적었어요.
근거 검색 실험(12/13)이 그 라이브러리로 잘랐기 때문에, 같은 조각이 나와야 실험 점수가 그대로 재현돼요.
라이브러리 하나 때문에 langchain 전체를 들이지 않으려고 직접 씁니다.

자르는 순서: 빈 줄("\\n\\n") → 줄바꿈("\\n") → 띄어쓰기(" ") → 글자 하나("").
큰 단위로 먼저 나눠 보고, 그래도 긴 덩어리만 더 작은 단위로 다시 나눠요.
"""

from __future__ import annotations

import re

SEPARATORS = ["\n\n", "\n", " ", ""]


def _split_keep(text: str, sep: str) -> list[str]:
    """sep으로 나누되, sep을 뒤 조각의 앞에 붙여 둠 (langchain keep_separator=True)."""
    if not sep:
        return [c for c in text if c]
    parts = re.split(f"({re.escape(sep)})", text)
    out = [parts[i] + parts[i + 1] for i in range(1, len(parts), 2)]
    if len(parts) % 2 == 0:
        out += parts[-1:]
    out = [parts[0], *out]
    return [s for s in out if s]


def _join(docs: list[str]) -> str | None:
    text = "".join(docs).strip()
    return text or None


def _merge(splits: list[str], size: int, overlap: int) -> list[str]:
    """작은 조각을 size 넘지 않게 이어 붙이고, 다음 조각은 앞 조각 끝 overlap 글자 정도를 다시 품음."""
    docs, cur, total = [], [], 0
    for d in splits:
        n = len(d)
        if total + n > size:
            if cur:
                doc = _join(cur)
                if doc is not None:
                    docs.append(doc)
                while total > overlap or (total + n > size and total > 0):
                    total -= len(cur[0])
                    cur = cur[1:]
        cur.append(d)
        total += n
    doc = _join(cur)
    if doc is not None:
        docs.append(doc)
    return docs


def split_text(
    text: str, size: int = 500, overlap: int = 50, separators: list[str] = SEPARATORS
) -> list[str]:
    sep, rest = separators[-1], []
    for i, s in enumerate(separators):
        if not s:
            sep = s
            break
        if s in text:
            sep, rest = s, separators[i + 1 :]
            break
    out, good = [], []
    for s in _split_keep(text, sep):
        if len(s) < size:
            good.append(s)
            continue
        if good:
            out += _merge(good, size, overlap)
            good = []
        out += split_text(s, size, overlap, rest) if rest else [s]
    if good:
        out += _merge(good, size, overlap)
    return out
