"""문서 전체를 강한 모델에게 보여 주고 출제 (12/30 하윤: "강한 모델 하나한테 지지 않게").

왜: 12/28 비교에서 강한 모델 한 번(전문 + 질문 30개)은 봇 오류 9개, MARKER는 14문항에서 2개를 찾음. MARKER의 출제는
    작은 모델이 주제 하나의 앞뒤 한 쪽만 보고 정해진 유형 수를 채우는 방식이라 "3년이면 몇 개월인가요?" 같은 쉬운 질문이 섞였음.
어떻게: 출제는 강한 모델 한 번에 맡기고(agent.open), 관계를 힌트로 주고, 나온 질문은 기존 검사를 그대로 거침:
    코드 검사(인용 · 모양 · 계산 · 표) → 다시 풀기 → 다중홉 확인. 떨어질 것을 생각해 EXTRA만큼 더 만듦.
문서가 LIMIT 글자를 넘으면 안 씀 → 위키 주제마다 출제(cycle.author_topics).
"""

from __future__ import annotations

import math

from prompts import load

from agentic import intent_check, rules
from agentic.author2 import doc_block
from agentic.author3 import (
    EV_ASKED,
    TYPES,
    _check3,
    _recheck,
    finalize,
)
from agentic.llm import S, ask_json, obj, schema
from agentic.vet import similarity

PROMPTS = {"agent.open": "v1.1"}
OPEN = load("agent.open", PROMPTS["agent.open"])
LIMIT = 300_000  # 글자 (치아보험 3종 110쪽 = 9.9만, 암보험 3종 171쪽 = 11.3만)
EXTRA = 0.3
MAX_HINTS = 60
SAME = 0.6
TRAP = "문서에 없음"  # 함정은 검색 확인이 필요해 주제별 출제(author3)가 맡음
OPEN_TYPES = [t for t in TYPES if t != TRAP]
FMT = schema(
    "open_exam",
    {
        "questions": {
            "type": "array",
            "items": obj(
                {
                    "type": {"type": "string", "enum": OPEN_TYPES},
                    "question": S,
                    "answer": S,
                    "extra": S,  # 묻지 않은 덧붙일 말 (채점에 안 씀)
                    "evidence": {"type": "array", "items": EV_ASKED},
                    "premise": S,
                    "formula": S,
                    "intent": {"type": "string", "enum": list(intent_check.INTENTS)},
                }
            ),
        }
    },
)


def fits(pages: list[dict]) -> bool:
    return sum(len(p["text"]) for p in pages) <= LIMIT


def hints(bundles: list[dict]) -> str:
    """확인된 관계만, 규칙이 많이 걸린 묶음부터."""
    rows = [(b, [m for m in b["modifiers"] if rules.usable(m)]) for b in bundles]
    rows = sorted((r for r in rows if r[1]), key=lambda r: -len(r[1]))
    return "\n".join(
        f"- {b['base']['text']}\n"
        + "\n".join(f"  · [{m['type']}] {m['text']}" for m in mods)
        for b, mods in rows[:MAX_HINTS]
    )


def write(
    doc: str, pages: list[dict], n: int, chats: dict, hint: str = "", differs: str = ""
) -> list:
    """쪽 묶음 하나 → n문항을 목표로 한 결과 목록 (author3.author_doc과 같은 모양).
    chats: {"open", "recheck", "intent"}."""
    if n <= 0:
        return []
    text = doc_block(pages)
    user = f'<document id="{doc}">\n{text}\n</document>\n'
    if hint:
        user += f"<rules>\n{hint}\n</rules>\n"
    if differs:
        user += f"<differs>\n{differs}\n</differs>\n"
    user += f"<task>질문 {n + math.ceil(n * EXTRA)}개</task>"
    recs: list[dict] = []
    for w in ask_json(chats["open"], OPEN, user, FMT).get("questions", []):
        q = {**w, "scope": "", "why_hard": "", "fixed": "", "common_knowledge": False}
        why = ""
        if any(similarity(q["question"], r["q"]["question"]) >= SAME for r in recs):
            why = "같은 질문이 이미 있음"
        why = why or _check3(q, pages)
        recs.append(
            {"ok": not why, "doc": doc, "q": q, "why": why, "flags": [], "whole": True}
        )
    _recheck(doc, text, [r for r in recs if r["ok"]], chats["recheck"])
    # 다중홉이라고 했는데 한 곳만 봐도 답이 나오면 이름표만 고침 (질문은 멀쩡함)
    joint = [r for r in recs if r["ok"] and r["q"]["intent"] == "다중홉"]
    if joint:
        intent_check.apply(joint, pages, chats["intent"])
        for r in joint:
            if not r["ok"]:
                r["q"]["intent"] = "단일 확인"
                r.update(ok=True, why="")
    good = 0
    for r in sorted(recs, key=lambda r: (not r["ok"], bool(r["flags"]))):
        good += r["ok"]
        if r["ok"] and good > n:
            r.update(ok=False, spare=True, why="예비 (안 씀)")
    for r in recs:
        finalize(r)
    return recs
