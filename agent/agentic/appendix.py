"""약관 끝의 '인용 법령' 부록을 위키에서 뺌 (12/29). 검색 색인에는 그대로 둠 (LLM 없음).

부록은 상품과 상관없는 법 조문 모음이라 위키로 뽑으면 돈만 들고 엉뚱한 주제가 생김.
교보 약관에서 본 모양: '▪아래 법령은 약관에서 인용된 …' 쪽에서 시작해 [보험용어해설] 앞(없으면 문서 끝)까지.
이 문장으로 시작하는 쪽이 없는 문서는 아무것도 빼지 않음 (다른 회사 · 다른 업종 문서는 그대로).
"""

from __future__ import annotations

import re

START = "아래법령은약관에서인용된"
# 부록이 끝나고 다시 읽어야 하는 쪽. 잘못 멈추면 더 읽을 뿐이라 넉넉하게 잡음
END = re.compile(r"\[보험용어해설\]|무배당|특약약관|특별약관|보험금지급사유|제1관목적")
START_WITHIN = 200  # 쪽 첫머리에서만 시작 (앞에 약관 글이 있는 쪽은 안 뺌)
END_WITHIN = 120


def split(pages: list[dict]) -> tuple[list[dict], dict[str, list[int]]]:
    """→ (위키에 읽힐 쪽, {문서 id: 뺀 쪽 번호}). 쪽 순서는 그대로."""
    dropped: dict[str, list[int]] = {}
    inside: set[str] = set()
    for p in sorted(pages, key=lambda p: (p["doc_id"], p["page"])):
        doc, text = p["doc_id"], re.sub(r"\s", "", p["text"])
        if START in text[:START_WITHIN]:
            inside.add(doc)
        elif doc in inside and END.search(text[:END_WITHIN]):
            inside.discard(doc)
        if doc in inside:
            dropped.setdefault(doc, []).append(p["page"])
    if not dropped:
        return pages, {}
    return [p for p in pages if p["page"] not in dropped.get(p["doc_id"], ())], dropped
