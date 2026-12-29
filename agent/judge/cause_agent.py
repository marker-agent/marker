"""왜 틀렸나 2단계 (#358): 1단계(judge/cause.py)가 next="agent"로 넘긴 답만 에이전트가 조사한다.

LLM이 행동 하나를 고르고 → 코드가 해 주고 → 결과를 보고 다시 고른다. 도구는 답 하나에 MAX_TOOLS번까지다.
에이전트가 원인을 정하면 코드가 증거 문장을 확인한다. 증거가 있어야 할 자리에 없으면 받지 않는다.

    investigate(답, 판정, 1단계 결과, chat=..., index=...) → 1단계 결과와 같은 칸 + 아래 칸
    by            "agent"
    firstCause    1단계 추정
    quote         증거 문장 (unknown이면 "")
    verdictDoubt  판정이 이상해 보이나 (판정은 안 바꾸고 next만 human)
    steps         [{action, input, why, result}]  무엇을 왜 했고 어떻게 됐나
    usage         {calls, tools, inputTokens, outputTokens}

next는 done(끝) 또는 human(원인을 못 찾음 · 판정이 이상함)이다.

sure는 봇이 본 글을 전부 주는 봇(full_sources)의 not_found · misused이고, 증거 문장이 정답 쪽에 있을 때만 True다.
not_found는 본 글이 빠진 근거가 없고 정답 값이 본 글에 안 보여야 한다. 거절(missed)은 1단계처럼 늘 추정이고,
나머지 원인은 "없다"를 증명할 수 없어 늘 추정이다.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from evidence.index import EvidenceIndex, char2, chunk_id
from evidence.split import split_text
from prompts import load

from judge.cause import _name, _page, _same_doc, _values_seen
from judge.expected import _norm

PROMPTS = {"cause.agent": "v1.0"}
SYSTEM = load("cause.agent", PROMPTS["cause.agent"])

MAX_TOOLS = 5
SEARCH_K = 3
PIECE = 500  # 찾기 결과로 보여 줄 글자 수
PAGE_MAX = 4000  # 쪽 하나를 열 때
SOURCES_MAX = 6000  # 봇이 본 글을 열 때 (모두 합쳐)
MIN_QUOTE = 5  # 이보다 짧은 원문 증거는 우연히 맞을 수 있어 안 받음

CAUSES = ("not_found", "misused", "made_up", "document", "blocked", "unknown")


def response_schema(actions: list[str]) -> dict:
    text = {"type": "string"}
    fields = {
        "why": text,
        "action": {"type": "string", "enum": actions},
        "query": text,
        "page": text,
        "cause": {"type": "string", "enum": ["", *CAUSES]},
        "quote": text,
        "verdict_doubt": {"type": "boolean"},
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "cause_step",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": fields,
                "required": list(fields),
                "additionalProperties": False,
            },
        },
    }


def _safe(text) -> str:
    return str(text or "").replace("<", "&lt;").replace(">", "&gt;")


def _data(name: str, text: str) -> str:
    """밖에서 온 글(봇 답 · 문서)을 자료로만 읽히게 감싼다. 안에서 태그를 닫고 나오지 못하게 꺾쇠를 바꾼다."""
    body = "\n".join(f"| {line}" for line in _safe(text).splitlines())
    return f'<data name="{name}">\n{body}\n</data>'


def _has(quote: str, text: str) -> bool:
    return _norm(quote) in _norm(text)


def best_piece(text: str, query: str) -> str:
    """쪽에서 query와 글자가 가장 많이 겹치는 조각."""
    want = set(char2(query))
    pieces = [p for p in split_text(text, PIECE, 50) if p.strip()] or [text[:PIECE]]
    return max(pieces, key=lambda p: len(want & set(char2(p))))


class _Case:
    """답 하나를 조사하는 동안의 상황."""

    def __init__(self, answer, verdict, first, index, ask_bot, full_sources):
        self.answer, self.verdict, self.first = answer, verdict, first
        self.index, self.ask_bot, self.full = index, ask_bot, full_sources
        self.by_id = {chunk_id(p): p for p in index.pages}
        doc = _name(answer.get("gold_source"))
        wanted = set(first["goldPages"])
        self.gold = [
            p
            for p in index.pages
            if _same_doc(_name(p["source"]), doc) and p["page"] in wanted
        ]
        self.seen = "\n".join(s.get("text") or "" for s in answer.get("sources") or [])
        self.opened: list[str] = []  # 에이전트에게 실제로 보여 준 원문
        self.done: set[tuple] = set()
        self.steps: list[dict] = []
        self.log: list[str] = []  # 다음 번에 보여 줄 지난 결과

    def actions(self) -> list[str]:
        out = ["search_source", "open_page"]
        if self.seen.strip():
            out.append("view_bot_sources")
        if self.ask_bot and self.gold and ("reask_with_gold", "") not in self.done:
            out.append("reask_with_gold")
        return [*out, "finish"]

    def messages(self, left: int) -> list[dict]:
        a = self.answer
        pages = ", ".join(chunk_id(p) for p in self.gold) or "모름"
        gold = a.get("gold_answer") or "(안 적혀 있음)"
        if a.get("type") == "trap":
            pages, gold = (
                "없음",
                "(문서에 답이 없는 질문) " + (a.get("gold_answer") or ""),
            )
        parts = [
            _data("question", a.get("question")),
            _data("gold_answer", gold),
            _data("bot_answer", a.get("answer") or "(답 없음)"),
            _data(
                "verdict", f"{self.verdict['verdict']}: {self.verdict.get('reason')}"
            ),
            f"<gold_pages>{pages}</gold_pages>",
            f"<first_check>{self.first['cause']}: {self.first['reason']}</first_check>",
            *self.log,
            f"<tools_left>{left}</tools_left>",
        ]
        return [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n".join(parts)},
        ]

    # ── 도구 ──
    def _open(self, page: dict, text: str) -> str:
        self.opened.append(text)
        return _data(chunk_id(page), text)

    def use(self, action: str, value: str) -> tuple[str, str]:
        """(기록에 남길 짧은 결과, LLM에게 보여 줄 글)"""
        if (action, value) in self.done:
            return "이미 한 행동", "이미 한 행동입니다. 다른 행동을 고르세요."
        self.done.add((action, value))
        if action == "search_source":
            hits = self.index.search(value, SEARCH_K) if value else []
            shown = [self._open(h, best_piece(h["text"], value)) for h in hits]
            return ", ".join(chunk_id(h) for h in hits) or "없음", "\n".join(
                shown
            ) or "찾은 쪽이 없습니다."
        if action == "open_page":
            page = self.by_id.get(value)
            if page is None:
                return "없는 쪽", "그런 쪽이 없습니다. 쪽 이름을 그대로 적으세요."
            return value, self._open(page, page["text"][:PAGE_MAX])
        if action == "view_bot_sources":
            sources = self.answer.get("sources") or []
            shown, room = [], SOURCES_MAX
            for s in sources:
                text = (s.get("text") or "")[:room]
                room -= len(text)
                if text:
                    where = f"{_name(s.get('source'))} {_page(s.get('page')) or '?'}쪽"
                    shown.append(f"[{where}] {text}")
            return f"{len(shown)}개", _data("bot_sources", "\n".join(shown))
        return self._reask()

    def _reask(self) -> tuple[str, str]:
        gold = self.answer.get("gold_answer") or ""
        passage = "\n\n".join(best_piece(p["text"], gold) for p in self.gold)
        reply = self.ask_bot(
            f"아래 글을 보고 답해 주세요.\n\n{passage}\n\n질문: {self.answer.get('question')}"
        )
        if reply is None:
            return "봇이 답하지 않음", "봇이 답하지 않았습니다."
        return reply[:200], _data("bot_reply_with_gold", reply)

    # ── 증거 확인 ──
    def check(self, cause: str, quote: str) -> str | None:
        """받을 수 없는 이유. 받아도 되면 None."""
        if cause == "unknown":
            return None
        if cause not in CAUSES:
            return "cause를 고르세요."
        reply = self.answer.get("answer") or ""
        if cause in ("made_up", "blocked"):
            if not _norm(quote) or not _has(quote, reply):
                return "quote가 봇 답에 없습니다."
            if cause == "blocked" and self.verdict["verdict"] != "missed":
                return "거절한 답이 아니라 blocked를 고를 수 없습니다."
            if cause == "made_up" and any(
                _has(quote, p["text"]) for p in self.index.pages
            ):
                return "quote가 원문에 있어 지어낸 말이 아닙니다."
            return None
        if len(_norm(quote)) < MIN_QUOTE:
            return "quote가 너무 짧습니다. 원문 문장을 그대로 옮기세요."
        if cause == "misused":
            return None if _has(quote, self.seen) else "quote가 봇이 본 글에 없습니다."
        if not any(_has(quote, t) for t in self.opened):
            return "quote가 연 원문에 없습니다."
        if cause == "not_found" and _has(quote, self.seen):
            return "quote가 봇이 본 글에 있어 못 찾은 것이 아닙니다."
        return None

    def _sure(self, cause: str, quote: str) -> bool:
        """확실이라고 할 수 있나. 하나라도 확인이 안 되면 추정."""
        if not self.full or self.verdict["verdict"] == "missed":
            return False
        if not any(_has(quote, p["text"]) for p in self.gold):
            return False
        if cause == "misused":
            return True
        sources = self.answer.get("sources") or []
        values = _values_seen(
            self.answer.get("gold_answer") or "",
            self.answer.get("question") or "",
            self.seen,
        )
        return (
            cause == "not_found"
            and bool(sources)
            and all((s.get("text") or "").strip() for s in sources)
            and values not in ("all", "some")
        )

    def result(self, cause: str, quote: str, why: str, doubt: bool) -> dict:
        return {
            **self.first,
            "cause": cause,
            "sure": self._sure(cause, quote),
            "next": "human" if doubt or cause == "unknown" else "done",
            "reason": why,
            "by": "agent",
            "firstCause": self.first["cause"],
            "quote": quote,
            "verdictDoubt": doubt,
            "steps": self.steps,
        }


def investigate(
    answer: dict,
    verdict: dict,
    first: dict,
    *,
    chat: Callable,
    index: EvidenceIndex,
    ask_bot: Callable[[str], str | None] | None = None,
    full_sources: bool = False,
    max_tools: int = MAX_TOOLS,
) -> dict:
    """chat: judge.llm.OpenAIChat 모양 (messages, response_format) → Reply. 연결 실패는 그대로 위로 올린다.
    ask_bot: 봇에게 글을 보내고 답을 받는 함수 (실패하면 None). 없으면 다시 묻기는 안 한다."""
    case = _Case(answer, verdict, first, index, ask_bot, full_sources)
    usage = {"calls": 0, "tools": 0, "inputTokens": 0, "outputTokens": 0}
    end = None
    # 도구를 다 쓰면 finish만 고를 수 있는 마지막 한 번. 받지 못한 finish도 한 번으로 세어 끝없이 돌지 않는다
    for left in range(max_tools, -1, -1):
        allowed = case.actions() if left else ["finish"]
        reply = chat(case.messages(left), response_schema(allowed))
        usage["calls"] += 1
        usage["inputTokens"] += reply.input_tokens
        usage["outputTokens"] += reply.output_tokens
        try:
            got = json.loads(reply.text)
            action, why = got["action"], got["why"].strip()
        except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
            case.steps.append(
                {"action": "", "input": "", "why": "", "result": "읽을 수 없는 답"}
            )
            continue
        if action == "finish":
            cause = got.get("cause") or ""
            quote = (got.get("quote") or "").replace("&lt;", "<").replace("&gt;", ">")
            problem = case.check(cause, quote)
            case.steps.append(
                {
                    "action": action,
                    "input": cause,
                    "why": why,
                    "result": problem or "받음",
                }
            )
            if problem is None:
                quote = "" if cause == "unknown" else quote
                end = case.result(cause, quote, why, bool(got.get("verdict_doubt")))
                break
            case.log.append(f"<rejected>{_safe(cause)}: {problem}</rejected>")
            continue
        if action not in allowed:  # 형식을 안 지키는 모델이 한도를 넘지 못하게
            case.steps.append(
                {
                    "action": action,
                    "input": "",
                    "why": why,
                    "result": "고를 수 없는 행동",
                }
            )
            continue
        field = {"search_source": "query", "open_page": "page"}.get(action)
        value = (got.get(field) or "").strip() if field else ""
        short, shown = case.use(action, value)
        usage["tools"] += 1
        case.steps.append(
            {"action": action, "input": value, "why": why, "result": short}
        )
        case.log.append(f"<result>\n{action} {_safe(value)}\n{shown}\n</result>")
    if end is None:
        end = case.result("unknown", "", "정해진 횟수 안에 증거를 못 찾음", False)
    return {**end, "usage": usage}
