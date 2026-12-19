"""탐색 질문 만들기: 약점 근처를 찌르는 질문 + 원문 기준 의도한 답.

- LLM은 근거 쪽만 보고 질문 · 의도한 답 · 원문 인용을 낸다 (agent.probe)
- 인용이 원문에 글자 그대로 없으면 버린다 (judge.expected.quote_found, 지어낸 근거로 만든 질문 막기)
- 이미 물은 질문과 같으면 버린다
- 의도한 답은 채점에 쓰지 않는다: 채점은 Harness가 질문만 보고 따로 한다 (같은 눈 편향 막기).
  의도한 답과 채점 모범 답이 다르면 리포트에서 '확인 필요'로 보여 줌
"""

from __future__ import annotations

import re

from judge.expected import quote_found
from prompts import load

from marker_agent.harness import page_block
from marker_agent.llm import S, ask_json, obj, schema

PROMPTS = {"agent.probe": "v1.0"}
SYSTEM = load("agent.probe", PROMPTS["agent.probe"])
KINDS = ["boundary", "exception", "similar", "basic"]
FMT = schema(
    "probes",
    {
        "probes": {
            "type": "array",
            "items": obj(
                {
                    "question": S,
                    "kind": {"type": "string", "enum": KINDS},
                    "intended_answer": S,
                    "quote": S,
                    "chunkId": S,
                }
            ),
        }
    },
)


def _key(q: str) -> str:
    return re.sub(r"[\s?.!,·]", "", q)


def make_probes(
    chat, pages: list[dict], focus: str, kind: str, asked: list[str], n: int = 3
) -> tuple[list[dict], list[dict]]:
    """→ (쓸 질문들, 버린 것들과 이유). pages는 {chunk_id, text}."""
    user = (
        f"<focus>{focus}\n원하는 kind: {kind}, 많아도 {n}개</focus>\n"
        f"<asked>\n"
        + "\n".join(f"- {q}" for q in asked[-30:])
        + "\n</asked>\n<evidence>\n"
        + page_block(pages)
        + "\n</evidence>"
    )
    got = ask_json(chat, SYSTEM, user, FMT).get("probes", [])
    by = {p["chunk_id"]: p["text"] for p in pages}
    seen = {_key(q) for q in asked}
    keep, drop = [], []
    for p in got:
        if not p["question"].strip():
            continue
        ok_quote = quote_found(p["quote"], by.get(p["chunkId"], "")) or any(
            quote_found(p["quote"], t) for t in by.values()
        )
        if not ok_quote:
            drop.append({**p, "why": "인용이 원문에 없음"})
        elif _key(p["question"]) in seen:
            drop.append({**p, "why": "이미 물은 질문"})
        else:
            if p["chunkId"] not in by:  # 인용이 있는 쪽으로 바로잡기
                p["chunkId"] = next(
                    c for c, t in by.items() if quote_found(p["quote"], t)
                )
            seen.add(_key(p["question"]))
            keep.append(p)
    return keep[:n], drop
