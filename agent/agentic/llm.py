"""LLM 호출 공통: JSON 스키마로 묻고, 쓴 토큰 · 돈을 세고, 예산을 넘으면 멈춘다.

chat은 judge.llm의 OpenAIChat · CachedChat처럼 (messages, response_format) -> Reply.
"""

from __future__ import annotations

import json
import threading

# USD / 100만 토큰 (입력, 출력). 모르는 모델은 mini 값으로 크게 잡는다
PRICES = {
    "gpt-5.4-mini": (0.75, 4.5),
    "gpt-5.4-nano": (0.2, 1.25),
    "gpt-5.4": (2.5, 15.0),
    "gpt-6.2-sol": (2.0, 10.0),  # 출제 v1.3 다시 풀기 기본 (12/24 가격 확인)
}


class BudgetExceeded(Exception):
    """예산(돈)을 다 써서 더 부르면 안 됨."""


class Meter:
    """여러 부품이 같이 쓰는 돈 계산기. 스레드에서 같이 써도 안전."""

    def __init__(self, max_usd: float | None = None):
        self.max_usd = max_usd
        self.usd = 0.0
        self.calls = 0
        self.by_part: dict[str, float] = {}
        self._lock = threading.Lock()

    def add(self, part: str, model: str, input_tokens: int, output_tokens: int):
        pin, pout = PRICES.get(model, PRICES["gpt-5.4-mini"])
        usd = (input_tokens * pin + output_tokens * pout) / 1e6
        with self._lock:
            self.usd += usd
            self.calls += 1
            self.by_part[part] = self.by_part.get(part, 0.0) + usd

    def check(self):
        if self.max_usd is not None and self.usd >= self.max_usd:
            raise BudgetExceeded(f"예산 ${self.max_usd:.2f}을 다 씀 (${self.usd:.3f})")

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "usd": round(self.usd, 4),
                "calls": self.calls,
                "byPart": {k: round(v, 4) for k, v in self.by_part.items()},
            }


def schema(name: str, properties: dict, required: list[str] | None = None) -> dict:
    """OpenAI strict JSON 스키마 한 덩어리."""
    return {
        "type": "json_schema",
        "json_schema": {
            "name": name,
            "strict": True,
            "schema": {
                "type": "object",
                "properties": properties,
                "required": required or list(properties),
                "additionalProperties": False,
            },
        },
    }


def obj(properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


S = {"type": "string"}
B = {"type": "boolean"}


class Metered:
    """chat을 감싸서 부를 때마다 돈을 세고, 예산을 넘었으면 부르기 전에 멈춘다.
    기존 부품(make_expected · grade_answer · LLMClassifier)에 그대로 넘길 수 있다."""

    def __init__(self, chat, meter: Meter, part: str):
        self.chat, self.meter, self.part = chat, meter, part
        inner = getattr(chat, "chat", chat)  # CachedChat이면 안쪽 OpenAIChat
        self.model = getattr(inner, "model", "gpt-5.4-mini")

    def __call__(self, messages, response_format):
        self.meter.check()
        r = self.chat(messages, response_format)
        self.meter.add(self.part, self.model, r.input_tokens, r.output_tokens)
        return r


def ask_json(chat, system: str, user, fmt: dict) -> dict:
    """한 번 묻고 JSON으로 읽는다. user는 글 또는 content 목록."""
    r = chat(
        [{"role": "system", "content": system}, {"role": "user", "content": user}], fmt
    )
    return json.loads(r.text)
