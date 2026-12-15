"""m3 정답지 없는 판정 ①: 원문으로 '모범 답안'(꼭 들어가야 할 것) 만들기 (#186).

정답지(gold) 없이 질문과 근거 찾기로 가져온 원문 쪽만 보고, 이 질문에 맞는 답에 꼭 들어가야 할 내용을 뽑는다.
**봇 답은 보여 주지 않는다** (봇 답을 먼저 보면 모범 답안이 봇 답에 끌려감). 질문마다 한 번 만들어 봇이 여러 개여도 다시 쓴다.

결과 (expected)
    {
      "answerable": true,              # 원문에 답이 있나 (없으면 points는 빈 목록 → 함정 질문)
      "needsClarification": false,     # 조건에 따라 답이 갈려서 되물어야 하나 (애매 질문)
      "points": [                      # 답에 꼭 들어가야 할 것, 하나에 사실 하나
        {"text": "공장 야간 생활소음 기준은 45dB(A) 이하",
         "condition": "학교·종합병원 주변 지역",   # 이 값이 성립하는 조건 (없으면 "")
         "quote": "| 공장 | 공장 | 50 이하 | 55 이하 | 45 이하 |",  # 원문 그대로
         "chunkId": "PUB-D08-p21",
         "verified": true}              # 코드 검사: quote가 그 쪽 글에 정말 있나
      ],
      "note": "..."                    # 판단 메모 (짧게)
    }

코드 검사 (④의 앞부분): quote를 띄어쓰기 · 줄바꿈 · 표 칸 선(|)을 지우고 그 쪽 글에서 찾는다.
없으면 한 번 다시 물어 고치게 하고, 그래도 없으면 verified=false로 남긴다 (지어낸 근거).
"""

from __future__ import annotations

import json
import re
from typing import Callable

from judge.llm import Reply

PAGE_MAX = 6000  # 쪽 하나에서 심판에게 보여 줄 글자 수 (표가 많은 쪽 대비)

SYSTEM = """당신은 챗봇 답을 채점하기 전에 '모범 답안'을 만드는 사람입니다.
<question>과 근거 문서 쪽들(<page>)만 보고, 이 질문에 맞는 답에 꼭 들어가야 할 내용을 뽑으세요.

규칙
- 문서에 있는 내용만 쓰세요. 상식이나 추측으로 채우지 마세요.
- points에는 질문에 답하는 데 꼭 필요한 사실만, 하나에 사실 하나씩 넣으세요. 질문이 묻지 않은 곁가지는 넣지 마세요.
  - 값이 특정 조건에서만 성립하면(지역 · 시간대 · 대상 · 기간 · 예외) condition에 그 조건을 쓰세요.
  - 질문의 답을 바꾸는 예외나 단서(다만 ~이면 ~)가 문서에 있으면 그것도 point로 넣으세요.
- quote에는 그 사실의 근거가 되는 원문을 **글자 그대로** 복사하세요 (표면 그 행 한 줄). chunkId에는 그 쪽의 id를 쓰세요.
- 문서 쪽들에 질문의 답이 없으면 answerable=false, points=[]로 하세요.
- 질문에 조건이 빠져서 문서 안에서 답이 여러 갈래로 나뉘면 needsClarification=true로 하고, 갈래마다 condition을 달아 points에 넣으세요.
- note에는 판단 이유를 한두 문장으로 쓰세요."""


def response_schema() -> dict:
    point = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "condition": {"type": "string"},
            "quote": {"type": "string"},
            "chunkId": {"type": "string"},
        },
        "required": ["text", "condition", "quote", "chunkId"],
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "expected_answer",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "answerable": {"type": "boolean"},
                    "needsClarification": {"type": "boolean"},
                    "points": {"type": "array", "items": point},
                    "note": {"type": "string"},
                },
                "required": ["answerable", "needsClarification", "points", "note"],
                "additionalProperties": False,
            },
        },
    }


def build_messages(question: str, pages: list[dict]) -> list[dict]:
    """pages: [{chunk_id, text}] (근거 찾기 결과). 봇 답은 받지 않는다."""
    body = "\n".join(
        f'<page id="{p["chunk_id"]}">\n{p["text"][:PAGE_MAX]}\n</page>' for p in pages
    )
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"<question>{question}</question>\n{body}"},
    ]


def _norm(s: str) -> str:
    """띄어쓰기 · 줄바꿈 · 표 칸 선(|)을 지움 (PDF 줄바꿈 · 마크다운 표 모양 차이를 넘어서 찾기)."""
    return re.sub(r"[\s|]", "", s)


def quote_found(quote: str, page_text: str) -> bool:
    q = _norm(quote)
    return bool(q) and q in _norm(page_text)


def check_quotes(points: list[dict], pages: list[dict]) -> list[dict]:
    """point마다 verified (quote가 chunkId 쪽 글에 정말 있나). 쪽 id가 틀려도 다른 쪽에 있으면 그 쪽으로 고침."""
    by_id = {p["chunk_id"]: p["text"] for p in pages}
    out = []
    for pt in points:
        pt = dict(pt)
        if quote_found(pt["quote"], by_id.get(pt["chunkId"], "")):
            pt["verified"] = True
        else:
            other = next(
                (cid for cid, t in by_id.items() if quote_found(pt["quote"], t)), None
            )
            pt["verified"] = other is not None
            if other:
                pt["chunkId"] = other
        out.append(pt)
    return out


def make_expected(
    question: str,
    pages: list[dict],
    chat: Callable[[list[dict], dict], Reply],
) -> tuple[dict, dict]:
    """→ (expected, usage {tries, input_tokens, output_tokens, retried}).
    인용이 원문에 없는 point가 있으면 한 번 다시 묻는다 (어떤 인용이 없는지 알려 줌)."""
    messages = build_messages(question, pages)
    fmt = response_schema()
    usage = {"tries": 0, "input_tokens": 0, "output_tokens": 0, "retried": False}

    def ask(msgs):
        r = chat(msgs, fmt)
        usage["tries"] += 1
        usage["input_tokens"] += r.input_tokens
        usage["output_tokens"] += r.output_tokens
        got = json.loads(r.text)
        got["points"] = check_quotes(got.get("points", []), pages)
        return r.text, got

    text, got = ask(messages)
    bad = [p["quote"] for p in got["points"] if not p["verified"]]
    if bad:
        usage["retried"] = True
        fix = (
            "아래 quote는 문서 쪽에서 글자 그대로 찾을 수 없어요. 원문을 글자 그대로 복사해서 다시 답하세요. "
            "원문에서 근거를 찾을 수 없는 point는 빼세요.\n"
            + "\n".join(f"- {q}" for q in bad)
        )
        _, got = ask(
            messages
            + [{"role": "assistant", "content": text}, {"role": "user", "content": fix}]
        )
    if not got.get("answerable"):
        got["points"] = []
    return got, usage
