"""m4 되묻기 (#170): 봇과 대화를 이어 가며, 봇이 조건을 되물으면 시험지의 조건(clarifyWith)을 준다.

규칙은 data-format.md "대화 · 되묻기" (12/9 영동 · 하윤 합의) 그대로.
- 질문 하나 = 대화 하나. 같은 session_id로 이어 보낸다. 대화의 모든 줄을 turns에 남긴다 (seq = 몇 번째 말)
- 봇이 되물으면 clarifyWith를 한 번에 다 준다. 조건 칸이 없는 질문이면 "질문에 조건이 다 있어요"
- 되묻기는 최대 3번. 4번째도 되물으면 멈추고 clarifyExhausted (채점에서 missed)
- 되물었는지는 **MARKER가 판단**한다 (작은 LLM 분류). 외부 봇은 답 종류 표시를 안 주니까 그 기준으로 만든다.
  봇이 스스로 주는 표시(공공 봇 meta.status 등)는 turns에 botStatus로 기록만 하고 판단에는 안 쓴다 (하윤 12/14)

LLM 분류기는 judge.llm의 채팅 호출(OpenAIChat · CachedChat)을 그대로 쓴다. 테스트에서는 가짜 분류기를 넣는다.
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections.abc import Callable

from prompts import load

from connect.http_bot import BotError, ask

MAX_CLARIFY = 3
NO_CONDITION = "질문에 조건이 다 있어요"

# 되묻기 판단 프롬프트 (agent/prompts/, #197). 봇에게 줄 "조건 없음" 말(NO_CONDITION)은 코드
PROMPTS = {"clarify.classifier": "v1.0"}
CLASSIFY_SYSTEM = load("clarify.classifier", PROMPTS["clarify.classifier"])

CLASSIFY_SCHEMA = {
    "type": "json_schema",
    "json_schema": {
        "name": "clarify_check",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "asks_condition": {"type": "boolean"},
                "reason": {"type": "string"},
            },
            "required": ["asks_condition", "reason"],
            "additionalProperties": False,
        },
    },
}


def classify_messages(question: str, reply: str) -> list[dict]:
    return [
        {"role": "system", "content": CLASSIFY_SYSTEM},
        {
            "role": "user",
            "content": f"<question>{question}</question>\n<bot_reply>{reply}</bot_reply>",
        },
    ]


def classifier_id() -> str:
    """되묻기 판단 프롬프트의 표시 (c-해시). 답 파일에 남겨서 판단 기준이 바뀐 걸 알 수 있게."""
    raw = json.dumps(
        [CLASSIFY_SYSTEM, classify_messages("{q}", "{r}"), CLASSIFY_SCHEMA],
        ensure_ascii=False,
    )
    return "c-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]


class LLMClassifier:
    """chat(messages, response_format) -> Reply (judge.llm.OpenAIChat · CachedChat)로 되묻기인지 판단한다.

    답을 못 읽으면(JSON 아님) 되묻기가 아닌 걸로 본다: 대화를 더 끌지 않고 그 답을 채점하는 쪽이 안전하다."""

    def __init__(self, chat):
        self.chat = chat
        self.input_tokens = self.output_tokens = 0

    def __call__(self, question: str, reply: str) -> tuple[bool, str]:
        if not (reply or "").strip():
            return False, "빈 답"
        r = self.chat(classify_messages(question, reply), CLASSIFY_SCHEMA)
        self.input_tokens += r.input_tokens
        self.output_tokens += r.output_tokens
        try:
            got = json.loads(r.text)
            return bool(got["asks_condition"]), str(got.get("reason", ""))
        except (json.JSONDecodeError, KeyError, TypeError):
            return False, f"판단 실패: {r.text[:80]}"


def converse(
    bot: dict,
    question: dict,
    *,
    classify: Callable[[str, str], tuple[bool, str]],
    sleep=time.sleep,
    new_session=lambda: uuid.uuid4().hex,
    ask_fn=ask,
    condition_for: Callable[[dict], str | None] | None = None,
    followup: str | None = None,
) -> dict:
    """질문 하나로 대화를 하고, 마지막 봇 답(채점할 답)과 대화 기록을 돌려준다.

    결과: ask()와 같은 칸(answer · llm · sources · botStatus) + sessionId · turns · clarifyCount · clarifyExhausted
          · clarifiedWith(봇에게 준 조건, 없으면 null) · clarifySource("exam" 시험지 / "marker" MARKER가 고름)
          latency_ms · attempts는 대화 전체 합
    condition_for: 시험지에 clarifyWith가 없을 때 줄 조건을 고르는 함수 (정답지 없는 판정, 12/17).
          예: 원문으로 만든 모범 답(m3.1)의 갈래 중 하나 → judge.grade.pick_condition. None이면 "조건이 다 있어요"
    followup: 꼬리질문 (m4, #282). 주면 마지막 답을 받은 뒤 같은 대화에서 한 번 더 묻고 결과의 followup에 남긴다.
          채점할 답(answer)은 꼬리질문 전 답 그대로. 되묻기만 계속해서 멈췄으면 묻지 않음.
          꼬리질문에서 봇이 실패해도 앞 답은 살리고 followup.error에만 적는다
    봇 오류(BotError)는 그대로 올린다 (run_ask가 그 질문을 실패로 적음). 올리기 전에 실패한 봇 줄(error)까지의
    turns와 sessionId를 예외의 turns · session_id에 붙인다.
    봇 줄마다 latency_ms · sources를 남긴다 (봇을 한 번 부른 값. 맨 위 latency_ms는 대화 전체 합, sources는 마지막 답).
    """
    exam = (question.get("clarifyWith") or "").strip()
    chosen, source = exam, ("exam" if exam else None)
    picked = bool(exam)  # MARKER가 조건을 고르는 건 봇이 처음 되물을 때 한 번만
    text = question.get("text") or question.get("question") or ""
    sid = new_session()
    turns = [{"seq": 1, "role": "marker", "text": text}]

    def call(msg):
        """봇을 한 번 부른다. 실패하면 그 봇 줄에 error를 남기고, 여기까지의 turns를 예외에 붙여 올린다
        (run_ask가 실패한 질문에도 대화 기록을 남기게. DB turn 한 줄 = MARKER 말 + 봇 답, #219)."""
        try:
            return ask_fn(bot, msg, sleep=sleep, session_id=sid)
        except BotError as e:
            turns.append(
                {
                    "seq": len(turns) + 1,
                    "role": "bot",
                    "text": None,
                    "error": str(e)[:300],
                }
            )
            e.turns, e.session_id = turns, sid
            raise

    got = call(text)
    latency, attempts = got.get("latency_ms", 0), got.get("attempts", 1)
    count, exhausted = 0, False
    while True:
        asks, reason = classify(text, got["answer"])
        turns.append(
            {
                "seq": len(turns) + 1,
                "role": "bot",
                "text": got["answer"],
                "clarify": asks,
                "clarifyReason": reason,
                **({"botStatus": got["botStatus"]} if "botStatus" in got else {}),
                # 봇을 한 번 부른 값은 그 봇 줄에 (DB turn 한 줄마다 latency_ms · turn_source, #219)
                "latency_ms": got.get("latency_ms", 0),
                "sources": got.get("sources", []),
            }
        )
        if not asks:
            break
        if count == MAX_CLARIFY:  # 4번째 되묻기: 더 답하지 않고 멈춤 → 채점에서 missed
            exhausted = True
            break
        count += 1
        if not picked:
            picked = True
            chosen = ((condition_for(question) or "") if condition_for else "").strip()
            source = "marker" if chosen else None
        reply = chosen or NO_CONDITION
        turns.append({"seq": len(turns) + 1, "role": "marker", "text": reply})
        got = call(reply)
        latency += got.get("latency_ms", 0)
        attempts += got.get("attempts", 1)
    fu = None
    if followup and not exhausted:
        turns.append(
            {
                "seq": len(turns) + 1,
                "role": "marker",
                "text": followup,
                "kind": "followup",
            }
        )
        try:
            fgot = ask_fn(bot, followup, sleep=sleep, session_id=sid)
            turns.append(
                {
                    "seq": len(turns) + 1,
                    "role": "bot",
                    "text": fgot["answer"],
                    "kind": "followup",
                    "latency_ms": fgot.get("latency_ms", 0),
                    "sources": fgot.get("sources", []),
                }
            )
            latency += fgot.get("latency_ms", 0)
            attempts += fgot.get("attempts", 1)
            fu = {"question": followup, "answer": fgot["answer"]}
        except BotError as e:
            turns.append(
                {
                    "seq": len(turns) + 1,
                    "role": "bot",
                    "text": None,
                    "kind": "followup",
                    "error": str(e)[:300],
                }
            )
            fu = {"question": followup, "answer": None, "error": str(e)[:300]}
    return {
        **got,
        **({"followup": fu} if fu else {}),
        "latency_ms": latency,
        "attempts": attempts,
        "sessionId": sid,
        "turns": turns,
        "clarifyCount": count,
        "clarifyExhausted": exhausted,
        # 실제로 조건을 줬을 때만 (되묻지 않았으면 null) → 채점에서 그 갈래만 필수로
        "clarifiedWith": chosen if count and chosen else None,
        "clarifySource": source if count and chosen else None,
    }
