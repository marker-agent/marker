"""LLM 호출 공통: JSON 스키마로 묻고, 쓴 토큰 · 돈을 세고, 예산을 넘으면 멈춘다.

chat은 judge.llm의 OpenAIChat · CachedChat처럼 (messages, response_format) -> Reply.
"""

from __future__ import annotations

import json
import threading

# USD / 100만 토큰 (입력, 출력). 표에 없는 모델은 가장 비싼 값으로 잡는다 (한도를 모르고 넘지 않게)
PRICES = {
    "gpt-5.4-mini": (0.75, 4.5),
    "gpt-5.4-nano": (0.2, 1.25),
    "gpt-5.4": (2.5, 15.0),
    "gpt-6.2-sol": (2.0, 10.0),  # 출제 v1.3 다시 풀기 기본 (12/24 가격 확인)
}


def price(model: str) -> tuple[float, float]:
    if model in PRICES:
        return PRICES[model]
    return max(p[0] for p in PRICES.values()), max(p[1] for p in PRICES.values())


class BudgetExceeded(Exception):
    """예산(돈)을 다 써서 더 부르면 안 됨."""


class Stopped(BaseException):
    """밖에서 멈추라고 함. 단계마다 있는 `except Exception`(하나 실패해도 계속)에 먹히지 않게 BaseException.
    사이클 밖으로는 CycleStopped로 바꿔 내보냄."""


class CycleStopped(Exception):
    """should_stop이 True라 한 사이클을 멈춤. cost_usd = 멈출 때까지 쓴 돈."""

    cost_usd = 0.0


class Meter:
    """여러 부품이 같이 쓰는 돈 계산기. 스레드에서 같이 써도 안전.
    stopping: 부르면 멈춰야 하는지 알려 주는 함수 (Ledger.stopping)."""

    def __init__(self, max_usd: float | None = None, stopping=None):
        self.max_usd = max_usd
        self.stopping = stopping or (lambda: False)
        self.usd = 0.0
        self.calls = 0
        self.by_part: dict[str, float] = {}
        self._lock = threading.Lock()

    def add(self, part: str, model: str, input_tokens: int, output_tokens: int):
        pin, pout = price(model)
        self.add_usd(part, (input_tokens * pin + output_tokens * pout) / 1e6)

    def add_usd(self, part: str, usd: float):
        with self._lock:
            self.usd += usd
            self.calls += 1
            self.by_part[part] = self.by_part.get(part, 0.0) + usd

    def check(self):
        if self.stopping():
            raise Stopped
        if self.max_usd is not None and self.usd >= self.max_usd:
            raise BudgetExceeded(f"예산 ${self.max_usd:.2f}을 다 씀 (${self.usd:.3f})")

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "usd": round(self.usd, 4),
                "calls": self.calls,
                "byPart": {k: round(v, 4) for k, v in self.by_part.items()},
            }


class Ledger:
    """한 사이클의 장부: 단계마다 쓴 돈을 모두 더하고, 멈추라는 말을 모든 단계에 전함."""

    def __init__(self, should_stop=None):
        self.should_stop, self.stopped = should_stop, False
        self.meters: list[Meter] = []

    def meter(self, max_usd: float) -> Meter:
        self.meters.append(Meter(max_usd, self.stopping))
        return self.meters[-1]

    def usd(self) -> float:
        return round(sum(m.usd for m in self.meters), 4)

    def stopping(self) -> bool:
        if not self.stopped and self.should_stop is not None:
            try:
                self.stopped = bool(self.should_stop())
            except Exception:  # noqa: BLE001  확인이 안 되면(DB 끊김 등) 시험은 계속. 돈은 max_usd가 막음
                return False
        return self.stopped

    def check(self):
        if self.stopping():
            raise Stopped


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
Q_NO = {
    "type": "integer",
    "description": "<questions>에 적힌 질문 번호 그대로 (1부터)",
}
B = {"type": "boolean"}


class Metered:
    """chat을 감싸서 부를 때마다 돈을 세고, 예산을 넘었으면 부르기 전에 멈춘다.
    기존 부품(make_expected · grade_answer · LLMClassifier)에 그대로 넘길 수 있다."""

    def __init__(self, chat, meter: Meter, part: str):
        self.chat, self.meter, self.part = chat, meter, part
        inner = getattr(chat, "chat", chat)  # CachedChat이면 안쪽 OpenAIChat
        self.model = getattr(inner, "model", "")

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


def by_number(items: list[dict], count: int) -> list[dict | None]:
    """LLM이 여러 질문에 한꺼번에 준 답을 질문 번호(n)로 맞춤 → 1번부터 count개, 답이 없거나 번호가 겹치면 None.
    순서로 맞추면 답 하나가 빠질 때 뒤 질문이 모두 남의 답과 비교됨 (12/29 영동 #364 리뷰 4).
    번호가 하나라도 1~count 밖이면(0부터 셈 등) 어느 답도 믿지 않음. 번호가 아예 없으면 개수가 충분할 때만 순서대로."""
    if not any("n" in x for x in items):
        return list(items[:count]) if len(items) >= count else [None] * count
    ns = [x.get("n") for x in items]
    if any(n not in range(1, count + 1) for n in ns):
        return [None] * count
    return [
        items[ns.index(n)] if ns.count(n) == 1 else None for n in range(1, count + 1)
    ]
