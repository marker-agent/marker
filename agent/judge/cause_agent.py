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

sure는 늘 False(추정)다. 증거 문장이 있는지는 코드가 확인하지만, 그 문장이 원인과 맞는지는 AI의 판단이다.

시작할 때 코드가 두 가지를 먼저 맞춰 보여 준다.
- 정답 쪽에서 봇이 본 글에 없는 줄: 쪽을 봤어도 정답 줄은 잘려 있을 수 있다
- 정답 값 중 정답 쪽 글자에 없는 것: 그 쪽에 그림이 있으면 그림 안에 있을 수 있다.
  이때만 document를 증거 문장 없이 받고, 확인할 수 없으니 사람에게 넘긴다

봇이 정답 값을 못 봤는데 blocked를 고르면 한 번 되묻는다 (RULE_CHECK). 거절한 말이 규칙처럼 들려도
이 질문은 그 규칙에 안 걸릴 수 있다. 다시 blocked를 고르면 받는다
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable

from evidence.index import EvidenceIndex, char2, chunk_id
from evidence.split import split_text
from prompts import load
from prompts.fence import fence, fence_lines, unfence

from judge.cause import _name, _page, _same_doc, _value_unseen
from judge.expected import _norm
from judge.numbers import missing_values, same_value
from judge.rule import clean_gold

PROMPTS = {"cause.agent": "v1.1"}
SYSTEM = load("cause.agent", PROMPTS["cause.agent"])

MAX_TOOLS = 5
SEARCH_K = 3
PIECE = 500  # 찾기 결과로 보여 줄 글자 수
PAGE_MAX = 4000  # 쪽 하나를 열 때
SOURCES_MAX = 6000  # 봇이 본 글을 열 때 (모두 합쳐)
UNSEEN_MAX = 3000  # 봇이 못 본 줄을 보여 줄 때 (모두 합쳐)
REPEAT_PAGES = (
    3  # 한 문서에서 이만큼 되풀이되는 줄은 머리말 · 꼬리말로 보고 증거로 안 받음
)
MIN_QUOTE = 5  # 이보다 짧은 원문 증거는 우연히 맞을 수 있어 안 받음

# 거절한 말이 봇 답에 있는지는 코드가 보지만, 그 규칙이 이 질문에 걸리는지는 AI가 따져야 한다
RULE_CHECK = (
    "정답 값이 봇이 본 글에 다 있지는 않습니다. 거절한 말이 내세운 조건을 이 질문이 정말 어기는지 먼저 따지세요. "
    "질문이 그 조건에 맞는데도 거절했으면 규칙이 막은 것이 아니라 답을 못 봐서 거절한 것이니 not_found입니다. "
    "질문이 조건을 어겼으면 blocked를 다시 고르세요."
)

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


def _data(name: str, text: str) -> str:
    """밖에서 온 글(봇 답 · 문서)을 자료로만 읽히게 감싼다 (채점과 같은 울타리, prompts/fence.py)."""
    return f'<data name="{name}">\n{fence_lines(text)}\n</data>'


def _has(quote: str, text: str) -> bool:
    return _norm(quote) in _norm(text)


def best_piece(text: str, query: str) -> str:
    """쪽에서 query와 글자가 가장 많이 겹치는 조각."""
    want = set(char2(query))
    pieces = [p for p in split_text(text, PIECE, 50) if p.strip()] or [text[:PIECE]]
    return max(pieces, key=lambda p: len(want & set(char2(p))))


class _Case:
    """답 하나를 조사하는 동안의 상황."""

    def __init__(self, answer, verdict, first, index, ask_bot):
        self.answer, self.verdict, self.first = answer, verdict, first
        self.index, self.ask_bot = index, ask_bot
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
        pages = [p for p in index.pages if _same_doc(_name(p["source"]), doc)]
        lines = Counter(
            n for p in pages for n in set(map(_norm, p["text"].splitlines()))
        )
        self.furniture = {n for n, k in lines.items() if k >= REPEAT_PAGES}
        self.unseen = self._unseen()
        self.hidden = self._hidden()
        self.rule_checked = False
        self.done: set[tuple] = set()
        self.steps: list[dict] = []
        self.log: list[str] = []  # 다음 번에 보여 줄 지난 결과

    def _unseen(self) -> str:
        """정답 쪽에서 봇이 본 글에 글자 그대로는 없는 줄. 보여 준 것은 연 원문으로 친다."""
        seen, out, room = _norm(self.seen), [], UNSEEN_MAX
        if not seen:
            return ""
        for page in self.gold:
            lines = [
                line
                for line in page["text"].splitlines()
                if len(_norm(line)) > 1
                and _norm(line) not in seen
                and _norm(line) not in self.furniture
            ]
            text = "\n".join(lines)[:room]
            room -= len(text)
            if text:
                self.opened.append(text)
                out.append(f"[{chunk_id(page)}]\n{text}")
        return "\n".join(out)

    def _hidden(self) -> list[str]:
        """정답 값 중 정답 쪽 글자에 없는 것. 정답 쪽에 그림이 없으면 빈 목록."""
        if not any((p.get("scan") or {}).get("has_image") for p in self.gold):
            return []
        gold = clean_gold(self.answer.get("gold_answer") or "")
        new = missing_values(gold, self.answer.get("question") or "")
        absent = missing_values(gold, "\n".join(p["text"] for p in self.gold))
        return [
            f"{v.amount:f}{v.unit}"
            for v in new
            if any(same_value(v, a) for a in absent)
        ]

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
            *self._compared(),
            *self.log,
            f"<tools_left>{left}</tools_left>",
        ]
        return [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n".join(parts)},
        ]

    def _compared(self) -> list[str]:
        out = []
        if self.gold and self.seen.strip():
            out.append(_data("gold_lines_not_seen", self.unseen or "(없음: 모두 봤음)"))
        if self.hidden:
            values = ", ".join(self.hidden)
            out.append(f"<not_in_gold_text>{values}</not_in_gold_text>")
        return out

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
    def check(
        self, cause: str, quote: str, used: bool = True, last: bool = False
    ) -> str | None:
        """받을 수 없는 이유. 받아도 되면 None. used: 도구를 써 봤거나 더 쓸 수 없음. last: 다시 고를 수 없음."""
        if cause == "unknown":
            if used:
                return None
            return "아직 도구를 한 번도 안 썼습니다. 먼저 확인해 보세요."
        if cause not in CAUSES:
            return "cause를 고르세요."
        reply = self.answer.get("answer") or ""
        if cause in ("made_up", "blocked"):
            if not _norm(quote) or not _has(quote, reply):
                return "quote가 봇 답에 없습니다."
            if cause == "blocked" and self.verdict["verdict"] != "missed":
                return "거절한 답이 아니라 blocked를 고를 수 없습니다."
            if cause == "blocked" and not (self.rule_checked or last):
                self.rule_checked = True
                gold = self.answer.get("gold_answer") or ""
                if _value_unseen(gold, self.answer.get("question") or "", self.seen):
                    return RULE_CHECK
            if cause == "made_up" and any(
                _has(quote, p["text"]) for p in self.index.pages
            ):
                return "quote가 원문에 있어 지어낸 말이 아닙니다."
            return None
        if cause == "document" and not quote.strip() and self.hidden:
            return None
        if len(_norm(quote)) < MIN_QUOTE:
            return "quote가 너무 짧습니다. 원문 문장을 그대로 옮기세요."
        if _norm(quote) in self.furniture:
            return "quote가 쪽마다 되풀이되는 머리말 · 꼬리말입니다."
        if cause == "misused":
            return None if _has(quote, self.seen) else "quote가 봇이 본 글에 없습니다."
        if not any(_has(quote, t) for t in self.opened):
            return "quote가 연 원문에 없습니다."
        if cause == "not_found" and _has(quote, self.seen):
            return "quote가 봇이 본 글에 있어 못 찾은 것이 아닙니다."
        return None

    def result(self, cause: str, quote: str, why: str, doubt: bool) -> dict:
        if cause == "unknown" and self.hidden:  # 사람이 어디를 볼지 알려 준다
            values = ", ".join(self.hidden)
            why += f" (정답 값 {values}: 정답 쪽 글자에 없음. 그림 안에 있는지 확인)"
        return {
            **self.first,
            "cause": cause,
            "sure": False,
            "next": "human"
            if doubt or cause == "unknown" or (cause == "document" and not quote)
            else "done",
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
    max_tools: int = MAX_TOOLS,
) -> dict:
    """chat: judge.llm.OpenAIChat 모양 (messages, response_format) → Reply. 연결 실패는 그대로 위로 올린다.
    ask_bot: 봇에게 글을 보내고 답을 받는 함수 (실패하면 None). 없으면 다시 묻기는 안 한다."""
    case = _Case(answer, verdict, first, index, ask_bot)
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
            action, why = got["action"], unfence(got["why"]).strip()
        except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
            case.steps.append(
                {"action": "", "input": "", "why": "", "result": "읽을 수 없는 답"}
            )
            continue
        if action == "finish":
            cause = got.get("cause") or ""
            quote = unfence(got.get("quote") or "")
            used = bool(usage["tools"]) or not left
            problem = case.check(cause, quote, used=used, last=not left)
            case.steps.append(
                {
                    "action": action,
                    "input": cause,
                    "why": why,
                    "result": problem or "받음",
                }
            )
            if problem is None:
                quote = "" if cause == "unknown" else quote.strip()
                end = case.result(cause, quote, why, bool(got.get("verdict_doubt")))
                break
            case.log.append(f"<rejected>{fence(cause)}: {problem}</rejected>")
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
        value = unfence(got.get(field) or "").strip() if field else ""
        short, shown = case.use(action, value)
        usage["tools"] += 1
        case.steps.append(
            {"action": action, "input": value, "why": why, "result": short}
        )
        case.log.append(f"<result>\n{action} {fence(value)}\n{shown}\n</result>")
    if end is None:
        end = case.result("unknown", "", "정해진 횟수 안에 증거를 못 찾음", False)
    return {**end, "usage": usage}
