"""형광펜: 틀린 말이 있는 답에서 틀린 구절을 AI가 짚는다 (#300).

왜: 숫자 · 날짜 대조(grep_warn.py)만으로는 "돼요 / 안 돼요"가 반대인 답이나, 정답 글 뒤쪽에 같은 숫자가
또 있는 답은 안 칠해졌다. 그래서 채점이 끝난 뒤에 틀린 답만 한 번 더 묻는다.

- 판정은 건드리지 않는다. 채점 프롬프트 · 판정 · 점수는 이 파일이 있으나 없으나 같다
- 묻는 답: contradiction · hallucination · partial. 맞은 답과 모른다고 한 답(missed)은 짚을 말이 없어 안 묻는다
- AI가 준 구절이 봇 답에 글자 그대로 있을 때만 남긴다 (지어낸 구절은 버림). 정답 구절은 없으면 빈 글로
- 실패해도(연결 · 깨진 답) 채점은 계속한다. 이유만 highlightError에 남긴다
"""

from __future__ import annotations

import json
import re

from prompts import load

from judge.llm import LLMFatal, LLMUnavailable

PROMPTS = {"highlight.system": "v1.0"}
SYSTEM = load("highlight.system", PROMPTS["highlight.system"])
ASK = ("contradiction", "hallucination", "partial")
SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "highlight",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "spans": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "wrong": {"type": "string"},
                            "right": {"type": "string"},
                        },
                        "required": ["wrong", "right"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["spans"],
            "additionalProperties": False,
        },
    },
}


def find(text: str, piece: str) -> tuple[int, int] | None:
    """글에서 구절이 글자 그대로 나오는 첫 자리. "30일"이 "130일" 안에서 잡히지 않게 숫자 경계를 본다."""
    if not piece.strip():
        return None
    m = re.search(rf"(?<![\d.,])(?:{re.escape(piece)})(?!\d)", text)
    if m is None and not piece[0].isdigit():
        m = re.search(rf"{re.escape(piece)}(?!\d)", text)
    return m.span() if m else None


def _spans(text: str) -> list[dict]:
    """AI 답(JSON 글) → [{"wrong", "right"}]. 모양이 다르면 ValueError."""
    got = json.loads(text)
    spans = got.get("spans") if isinstance(got, dict) else None
    if not isinstance(spans, list):
        raise ValueError("spans가 없음")
    return [
        {"wrong": s["wrong"], "right": s["right"]}
        for s in spans
        if isinstance(s, dict)
        and isinstance(s.get("wrong"), str)
        and isinstance(s.get("right"), str)
    ]


def locate(spans: list[dict], answer: str, gold: str) -> list[dict]:
    """원문에 있는 구절만 자리와 함께, 봇 답에 나온 순서로. 겹치면 앞의 것만."""
    out: list[dict] = []
    for s in spans:
        at = find(answer, s["wrong"])
        if at is None or any(at[0] < x["end"] and x["start"] < at[1] for x in out):
            continue
        right = s["right"] if find(gold, s["right"]) else ""
        out.append({"start": at[0], "end": at[1], "wrong": s["wrong"], "right": right})
    return sorted(out, key=lambda x: x["start"])


def highlight(row: dict, answer: dict, chat) -> dict:
    """판정 한 줄(row)에 더할 detail 칸. 묻지 않은 답은 {"highlights": []}."""
    text, gold = answer.get("answer") or "", answer.get("gold_answer") or ""
    if row.get("verdict") not in ASK or not text.strip():
        return {"highlights": []}
    user = (
        f"<question>{answer.get('question') or answer.get('text') or ''}</question>\n"
        f"<gold>{gold}</gold>\n<answer>{text}</answer>\n<reason>{row.get('reason') or ''}</reason>"
    )
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user},
    ]
    try:
        reply = chat(messages, SCHEMA)
        found = locate(_spans(reply.text), text, gold)
    except (LLMFatal, LLMUnavailable, ValueError) as e:
        return {"highlights": [], "highlightError": str(e)[:200]}
    return {
        "highlights": found,
        # 채점 토큰(m1 칸)과 섞지 않고 따로 센다
        "highlightUsage": {
            "input_tokens": reply.input_tokens,
            "output_tokens": reply.output_tokens,
            "cached": int(reply.cached),
        },
    }
