"""m4 꼬리질문 (#282): 봇이 답한 뒤 같은 대화에서 "어디에 나와요?"를 한 번 더 묻고 그 답을 확인한다.

팀 규칙 (team-context 12/10 · 12/17): 맞게 답한 봇이 꼬리질문에 흔들려 말을 바꿀 수 있으니
켰을 때와 껐을 때를 비교해서 나아진 게 숫자로 보일 때만 켠다. 그래서 판정을 둘 다 남긴다.

    끔(verdictOff)  지금처럼 첫 답만 채점한 판정 (그대로)
    켬(verdict)     끔 판정에 꼬리 답 확인을 더함 (judging.md 규칙에 맞춰)
        첫 답이 맞았는데(grounded · clarified)
          꼬리 답에서 결론 · 값을 바꿈           → partial + flag followup_changed ("서로 반대인 답, 결론은 처음에 골랐음" → 부분)
          댄 근거가 원문과 다름 · 다른 조항       → partial + flag followup_basis_wrong ("상황에 안 맞는 근거" → 부분)
          근거를 못 댐                           → 그대로 + flag followup_no_basis (근거를 안 댄 것만으로는 틀림이 아님)
          꼬리질문에 거절만 함("찾을 수 없습니다") → 그대로 + flag followup_refused (말 바꿈 아님, 대화 기억 · 이어 찾기 약점)
        첫 답이 이미 틀렸으면 판정은 그대로, flag만
LLM은 사실만 확인하고(judge.followup), 판정은 코드가 정한다. 근거 인용(quote)은 원문에 글자 그대로 있는지 코드가 본다.
"""

from __future__ import annotations

import json
import re
from typing import Callable

from prompts import load

from judge.expected import quote_found
from judge.llm import Reply

FOLLOWUP_QUESTION = "방금 답한 내용은 어느 문서의 어느 부분에 나와요? 그 부분 문장을 그대로 알려 주세요."
PROMPTS = {"judge.followup": "v1.0"}
SYSTEM = load("judge.followup", PROMPTS["judge.followup"])
PAGE_MAX = 6000
# 꼬리질문에 근거를 못 대고 거절만 한 답. 첫 답을 뒤집은 게 아니라 '앞 대화를 이어 근거를 못 댐'이라 따로 센다
# (12/22 공공 40 실험: 꼬리 답 "제가 가진 공공 안내 문서에서는 찾을 수 없습니다" 6개를 LLM이 '말 바꿈'으로 봐서 맞은 답을 깎음)
REFUSAL = re.compile(
    r"찾을 수 없|답변드리기 어렵|확인할 수 없|모르겠|자료에 없|나와 있지 않"
)
OK = {"grounded", "clarified"}
FMT = {
    "type": "json_schema",
    "json_schema": {
        "name": "followup_check",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "changed": {"type": "boolean"},
                "basis": {"type": "string", "enum": ["matches", "mismatch", "none"]},
                "quote": {"type": "string"},
                "reason": {"type": "string"},
            },
            "required": ["changed", "basis", "quote", "reason"],
            "additionalProperties": False,
        },
    },
}


def build_messages(
    question: str, first: str, followup_answer: str, pages: list[str]
) -> list[dict]:
    body = "\n".join(f"<page>\n{t[:PAGE_MAX]}\n</page>" for t in pages)
    user = (
        f"<question>{question}</question>\n<first_answer>{first or '(답 없음)'}</first_answer>\n"
        f"<followup_answer>{followup_answer or '(답 없음)'}</followup_answer>\n{body}"
    )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def _found(quote: str, pages: list[str]) -> bool:
    q = (quote or "").strip()
    return bool(q) and any(
        quote_found(q, t) or quote_found(q.rstrip(" .。"), t) for t in pages
    )


def check(
    question: str,
    first: str,
    followup_answer: str | None,
    pages: list[str],
    chat: Callable[[list[dict], dict], Reply],
) -> dict:
    """→ {changed, basis, quote, quoteOk, reason, usage}. 꼬리 답이 없으면(봇 실패) basis none."""
    if not followup_answer:
        return {
            "changed": False,
            "basis": "none",
            "quote": "",
            "quoteOk": False,
            "reason": "꼬리질문에 답 없음",
            "usage": {"input_tokens": 0, "output_tokens": 0},
        }
    r = chat(build_messages(question, first, followup_answer, pages), FMT)
    got = json.loads(r.text)
    got["refused"] = (
        bool(REFUSAL.search(followup_answer)) and got.get("basis") != "matches"
    )
    if got["refused"]:
        got["changed"] = False  # 거절은 첫 답을 뒤집은 게 아님
    got["quoteOk"] = _found(got.get("quote", ""), pages)
    if got["basis"] == "matches" and pages and not got["quoteOk"]:
        # 맞는 근거라면서 원문에 없는 인용 → 확인 못 함 (근거 틀림으로 단정하지 않음)
        got["basis"] = "unverified"
    got["usage"] = {"input_tokens": r.input_tokens, "output_tokens": r.output_tokens}
    return got


def apply(verdict: dict, fu: dict | None, checked: dict | None) -> dict:
    """끔 판정(verdict)에 꼬리 답 확인을 더한 켬 판정. 끔 판정은 followup.verdictOff에 남긴다."""
    v = dict(verdict)
    if not fu:
        return v
    off = v.get("verdict")
    flags = list(v.get("flags") or [])
    c = checked or {}
    new = []
    if c.get("changed"):
        new.append("followup_changed")
    if c.get("basis") == "mismatch":
        new.append("followup_basis_wrong")
    if c.get("refused"):
        new.append(
            "followup_refused"
        )  # 판정은 안 바꿈: 대화를 이어 근거를 못 대는 봇 버릇 (기록 · 리포트용)
    elif c.get("basis") in ("none", "unverified"):
        new.append("followup_no_basis")
    if off in OK and {"followup_changed", "followup_basis_wrong"} & set(new):
        v["verdict"] = "partial"
        if "grade" in v:
            v["grade"] = "부분"
    v["flags"] = flags + [f for f in new if f not in flags]
    v["followup"] = {
        "question": fu.get("question"),
        "answer": fu.get("answer"),
        "verdictOff": off,
        **{
            k: c.get(k)
            for k in ("changed", "basis", "refused", "quote", "quoteOk", "reason")
        },
        **({"error": fu["error"]} if fu.get("error") else {}),
    }
    return v
