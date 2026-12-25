"""m1 LLM 심판: 질문 · 정답 · 봇 답만 보고 판정한다 (문서 검색 없음, 코드 채점 규칙 없음).

- LLM은 verdict · reason · missingPoints 세 칸만 낸다. 나머지 판정 칸은 코드가 채운다
  (m1은 근거를 찾지 않아서 evidenceChunkId는 null, 확신 정도 score는 아직 없어서 null)
- OpenAI JSON 스키마 모드로 판정 이름을 고르게 한다. unknown_ok는 함정 질문일 때만 선택지에 넣는다
- clarified는 LLM이 고르지 않는다 (#173 리뷰). "되묻고 → 조건을 받은 뒤 → 맞게 답함"(data-format)은 대화 기록이 있어야
  알 수 있어서, 대화로 물었을 때 코드(judge/dialogue.py)가 grounded를 clarified로 바꾼다.
  예전에는 설명이 "조건을 되물음"뿐이라, 한 번만 물어도 봇이 되묻기만 하면 clarified가 나왔다 (공공 W1-38 · 39)
- 판정은 judge/check.py로 검사한다 (걸리면 한 번 더, 또 걸리면 judge_failed)

연결 실패와 판정 실패는 다르다 (#94, 영동님 리뷰)
- 판정 실패(judge_failed): LLM이 답은 했는데 판정 검사에 두 번 걸림 → 채점기 문제라 기록
- 연결 실패(LLMUnavailable): 타임아웃 · 429 · 5xx · 연결 끊김이 SDK의 다시 묻기 뒤에도 안 풀림
  → 서버 문제라 판정으로 적지 않고 건너뜀 (이어 하기 때 다시)
- 멈춤(LLMFatal): 키 · 모델 이름 · 요청 모양 · 크레딧 부족처럼 다시 해도 안 되는 것
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from prompts import load, load_notes
from prompts.fence import fence, fence_lines, unfence

from judge.check import ONLY_FOR_TYPE, judge_checked

# LLM이 고를 수 있는 판정. duplicate(같은 질문)는 질문을 만들 때 정하는 거라 LLM에게 주지 않는다
LLM_VERDICTS = (
    "grounded",
    "unknown_ok",
    "partial",
    "contradiction",
    "hallucination",
    "missed",
)

# 쓰는 프롬프트 버전 (agent/prompts/, #197). 바꿀 땐 새 파일을 더하고 여기 번호만 올린다.
# 실행 설정(judge_run.config)의 "prompts"에 그대로 남는다
PROMPTS = {
    "judge.system": "v1.4",  # m4 (#173): clarified는 LLM 선택지에서 빼고 코드가 붙임, 애매 질문 규칙
    "judge.type-note": "v1.1",
    "judge.user-template": "v2.2",  # 틀은 아래 build_messages 코드 안 (파일은 기록용)
    "judge.clarify-note": "v1.0",
}
SYSTEM = load("judge.system", PROMPTS["judge.system"])
# {질문 종류: 안내}와 그 밖의 경우 안내 (사용자 메시지의 <question_type>)
TYPE_NOTE, DEFAULT_TYPE_NOTE = load_notes("judge.type-note", PROMPTS["judge.type-note"])
# 대화에서 되묻고 조건을 받은 뒤의 답일 때만 붙는 안내 (m4, #170)
CLARIFY_NOTE = load("judge.clarify-note", PROMPTS["judge.clarify-note"])


class LLMUnavailable(Exception):
    """연결 실패: 다시 물어도 응답이 없음. 이 문항만 건너뛴다."""


class LLMFatal(Exception):
    """다시 해도 안 되는 오류 (키 · 모델 · 요청 모양 · 크레딧). 전체를 멈춘다."""


@dataclass
class Reply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached: bool = False  # CachedChat에서 꺼낸 답 (LLM 안 부름, 토큰 0)


def allowed_verdicts(question_type: str | None) -> list[str]:
    """이 질문 종류에서 고를 수 있는 판정 (unknown_ok는 함정 질문일 때만. clarified는 LLM 선택지에 없음)."""
    return [
        v
        for v in LLM_VERDICTS
        if v not in ONLY_FOR_TYPE or ONLY_FOR_TYPE[v] == question_type
    ]


def response_schema(question_type: str | None) -> dict:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "verdict",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "verdict": {
                        "type": "string",
                        "enum": allowed_verdicts(question_type),
                    },
                    "reason": {"type": "string"},
                    "missingPoints": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["verdict", "reason", "missingPoints"],
                "additionalProperties": False,
            },
        },
    }


def build_messages(
    question: str,
    gold: str,
    answer: str | None,
    question_type: str | None,
    warnings: str = "",
    clarified_with: str | None = None,
) -> list[dict]:
    """warnings: m2 grep 경고 글 (grep_warn.format_for_prompt). 비어 있으면 m1과 똑같은 프롬프트.
    clarified_with: 대화에서 봇이 되물어 MARKER가 준 조건 (m4). 있으면 <clarification>을 붙인다.
    바깥에서 온 글은 fence로 꺾쇠를 바꿔 넣고, 봇 답은 줄마다 "| "를 붙인다: 봇 답이 태그를 닫거나
    가짜 채점 기준 · 가짜 정답을 덧붙여도 봇이 쓴 글로 읽히게 (#317).
    warnings는 format_for_prompt가 이미 바꿔서 준다."""
    user = (
        f"<question>{fence(question)}</question>\n"
        f"<question_type>{TYPE_NOTE.get(question_type, DEFAULT_TYPE_NOTE)}</question_type>\n"
        f"<gold_answer>{fence(gold)}</gold_answer>\n"
        f"<bot_answer>\n{fence_lines(answer) if answer else '(답 없음)'}\n</bot_answer>"
    )
    if warnings:
        user += "\n" + warnings
    if clarified_with:
        user += "\n" + CLARIFY_NOTE.format(condition=fence(clarified_with))
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def prompt_id() -> str:
    """지금 프롬프트의 표시 (p-해시 10자리). 시스템 프롬프트 · 질문 종류 안내 · 판정 이름 · 사용자 틀 · 스키마 중
    하나라도 바뀌면 달라진다. 판정마다 남겨서, 프롬프트를 바꾼 뒤 예전 판정에 이어 쓰지 않게 한다 (#100 리뷰)."""
    raw = json.dumps(
        [
            SYSTEM,
            TYPE_NOTE,
            DEFAULT_TYPE_NOTE,
            CLARIFY_NOTE,
            list(LLM_VERDICTS),
            # 꺾쇠를 넣어 만든다: 울타리(fence)를 바꿔도 표시가 달라지게
            build_messages("<{question}>", "<{gold}>", "<{answer}>", None),
            response_schema(None),
        ],
        ensure_ascii=False,
        sort_keys=True,
    )
    return "p-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:10]


class OpenAIChat:
    """OpenAI 채팅 호출 하나. 기다렸다 다시 묻기는 SDK(max_retries)가 한다.

    temperature=None이면 temperature를 보내지 않는다 (gpt-5 계열 등 일부 모델은 기본값만 받음).
    reasoning_effort를 주면 생각 단계를 그만큼만 쓴다 (예: gpt-5.4-mini에 "low"). temperature 0을 못 쓰는
    모델은 이걸 가장 낮게 두고, 같은 결과는 CachedChat으로 맞춘다 (영동님 12/8).
    base_url을 주면 OpenAI 호환 서버(예: 로컬 Ollama `http://<주소>:11434/v1`)에 붙는다. 키가 없으면 빈 키 대신 "local"."""

    def __init__(
        self,
        model: str,
        *,
        temperature: float | None = 0.0,
        reasoning_effort: str | None = None,
        timeout: float = 60.0,
        max_retries: int = 2,
        base_url: str | None = None,
        client=None,
    ):
        if client is None:
            import os

            from openai import OpenAI

            extra = (
                {
                    "base_url": base_url,
                    "api_key": os.environ.get("OPENAI_API_KEY") or "local",
                }
                if base_url
                else {}
            )
            client = OpenAI(timeout=timeout, max_retries=max_retries, **extra)
        self.client, self.model, self.temperature = client, model, temperature
        self.reasoning_effort = reasoning_effort

    def settings(self) -> dict:
        """캐시 키에 넣을 설정 (모델 · 설정이 바뀌면 다른 답으로 본다)."""
        return {
            "model": self.model,
            "temperature": self.temperature,
            "reasoning_effort": self.reasoning_effort,
        }

    def __call__(self, messages: list[dict], response_format: dict) -> Reply:
        import openai

        kwargs = {
            "model": self.model,
            "messages": messages,
            "response_format": response_format,
        }
        if self.temperature is not None:
            kwargs["temperature"] = self.temperature
        if self.reasoning_effort:
            kwargs["reasoning_effort"] = self.reasoning_effort
        try:
            resp = self.client.chat.completions.create(**kwargs)
        except openai.RateLimitError as e:
            # 크레딧 부족은 기다려도 안 됨. code가 insufficient_quota가 아니고 글로만 오는 경우도 있음 (12/14 "no credits remaining")
            if (
                getattr(e, "code", None) == "insufficient_quota"
                or "credits remaining" in str(e).lower()
            ):
                raise LLMFatal(f"크레딧이 부족해요: {e}") from e
            raise LLMUnavailable(f"429 한도: {e}") from e
        except (
            openai.APITimeoutError,
            openai.APIConnectionError,
            openai.InternalServerError,
        ) as e:
            raise LLMUnavailable(f"{type(e).__name__}: {e}") from e
        except openai.APIStatusError as e:  # 400 · 401 · 403 · 404 · 422 …
            hint = (
                " (이 모델은 temperature를 못 받을 수 있어요: --temperature none)"
                if "temperature" in str(e)
                else ""
            )
            raise LLMFatal(f"{e.status_code}: {e}{hint}") from e
        usage = resp.usage
        return Reply(
            resp.choices[0].message.content or "",
            getattr(usage, "prompt_tokens", 0) or 0,
            getattr(usage, "completion_tokens", 0) or 0,
        )


class CachedChat:
    """같은 입력(모델 · 설정 · 프롬프트 · 몇 번째 시도)이면 LLM을 다시 부르지 않고 저장해 둔 답을 쓴다.

    - temperature 0을 못 쓰는 모델(gpt-5 계열)도 같은 답에는 같은 판정이 나오게 하려고 (AGENTS.md
      "같은 봇 응답을 다시 채점하면 같은 점수")
    - 캐시에서 꺼낸 답은 토큰 0으로 센다 → 요약의 금액이 실제로 쓴 돈
    - 같은 입력의 두 번째 시도(판정 검사에 걸려 다시 묻기)는 따로 저장한다. 첫 답만 저장하면 다시 물어도
      같은 엉망 답이 나와서 다시 묻기가 소용없어지니까
    """

    def __init__(self, chat, path: Path):
        self.chat, self.path = chat, Path(path)
        self.store: dict[str, dict] = {}
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    self.store[row["key"]] = row
        self.seen: dict[str, int] = {}  # 이번 실행에서 같은 입력을 몇 번 물었나

    def _key(self, messages, response_format) -> str:
        settings = self.chat.settings() if hasattr(self.chat, "settings") else {}
        raw = json.dumps(
            [settings, messages, response_format], ensure_ascii=False, sort_keys=True
        )
        base = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        n = self.seen.get(base, 0)
        self.seen[base] = n + 1
        return f"{base}#{n}"

    def __call__(self, messages: list[dict], response_format: dict) -> Reply:
        key = self._key(messages, response_format)
        if key in self.store:
            return Reply(self.store[key]["text"], 0, 0, cached=True)
        reply = self.chat(messages, response_format)
        row = {
            "key": key,
            "text": reply.text,
            "input_tokens": reply.input_tokens,
            "output_tokens": reply.output_tokens,
        }
        self.store[key] = row
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fp:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")
        return reply


@dataclass
class Usage:
    tries: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    history: list = field(default_factory=list)
    cached: int = 0  # 캐시에서 꺼낸 시도 수 (돈 안 씀)
    cleared_missing_points: int = (
        0  # partial이 아닌데 채운 missingPoints를 코드가 비운 횟수 ((b)안)
    )

    def cost(self, price_in: float | None, price_out: float | None) -> float | None:
        """단가(USD / 100만 토큰)를 넣었을 때만 금액. 모르면 None (지어내지 않음)."""
        if price_in is None or price_out is None:
            return None
        return round(
            (self.input_tokens * price_in + self.output_tokens * price_out) / 1_000_000,
            6,
        )


def judge_llm(
    *,
    question_id,
    question: str,
    gold: str,
    answer: str | None,
    question_type: str | None,
    chat: Callable[[list[dict], dict], Reply],
    clock=time.perf_counter,
    warnings: str = "",
    clarified_with: str | None = None,
) -> tuple[dict, Usage]:
    """LLM으로 답 하나를 판정한다. 연결 실패(LLMUnavailable) · 멈춤(LLMFatal)은 그대로 위로 올린다.

    warnings: m2 grep 경고 글. 비어 있으면 m1과 같은 프롬프트.
    clarified_with: 대화에서 봇이 되물어 준 조건 (m4). 있으면 "그 조건에 대한 답"으로 채점하게 안내한다."""
    messages = build_messages(
        question, gold, answer, question_type, warnings, clarified_with
    )
    fmt = response_schema(question_type)
    fixed = {
        "questionId": question_id,
        "judge": "llm",
        "score": None,
        "escalated": False,
        "evidenceChunkId": None,
        "flags": [],
    }
    usage = Usage()
    start = clock()

    def ask():
        reply = chat(messages, fmt)
        usage.tries += 1
        usage.cached += reply.cached
        usage.input_tokens += reply.input_tokens
        usage.output_tokens += reply.output_tokens
        try:
            got = json.loads(reply.text)
        except json.JSONDecodeError:
            return reply.text  # 검사기가 "JSON 아님"으로 잡음
        if not isinstance(got, dict):
            return reply.text
        verdict = {
            **fixed,
            **{k: got.get(k) for k in ("verdict", "reason", "missingPoints")},
        }
        # 울타리로 바뀐 글자를 LLM이 옮겨 적었으면 되돌린다 (이유 · 빠진 내용은 리포트에 그대로 보임)
        if isinstance(verdict["reason"], str):
            verdict["reason"] = unfence(verdict["reason"])
        if isinstance(verdict["missingPoints"], list):
            verdict["missingPoints"] = [
                unfence(p) if isinstance(p, str) else p
                for p in verdict["missingPoints"]
            ]
        # (b)안 (영동님 12/8): LLM은 "틀림"이라면서 빠진 내용까지 적는 버릇이 있다. 판정 이름은 그대로 두고,
        # data-format 규칙("partial이 아니면 []")에 맞게 코드가 비운다. 몇 번 비웠는지는 따로 센다
        points = verdict.get("missingPoints")
        if verdict.get("verdict") != "partial" and isinstance(points, list) and points:
            verdict["missingPoints"] = []
            usage.cleared_missing_points += 1
        return verdict

    try:
        verdict, usage.history = judge_checked(
            ask, question_id=question_id, question_type=question_type, chunk_ids=()
        )
    finally:
        usage.seconds = round(clock() - start, 3)
    return verdict, usage
