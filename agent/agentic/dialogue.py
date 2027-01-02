"""되묻기 판정 (m4, 12/22): 채점(Harness)이 낸 판정에 대화 결과를 덧입힌다. LLM 안 부름.

judge/dialogue.py(#173, 시험지 type으로 판단)와 같은 규칙을 Agent 탐색에 맞춘 것:
탐색 질문엔 type이 없으니 "MARKER가 실제로 조건을 줬는지"로 애매한 질문인지 본다.

    되묻지 않음                        → 그대로 (clarified로 나왔으면 grounded)
    되물음 + 조건을 줌 + 맞게 답함       → clarified (맞음, data-format "verdict 종류")
    되물음 + 조건을 줌 + 틀림           → 그대로 (되물은 것만으로는 맞음이 아님)
    되물음 + 줄 조건 없음("조건이 다 있어요")
        모범 답도 조건이 필요하다고 봄    → clarifyNote = ambiguous_question: 질문이 애매했을 수 있음 → 사람 확인, 약점 확정에서 뺌
        모범 답은 조건이 필요 없다고 봄   → clarifyNote = needless_clarify: 봇이 괜히 되물음
            그 뒤 거절 · 되묻기만(missed) → 원인 "조건이 다 있는데 되묻고 답 안 함" (봇 약점으로 따로 묶음)
    되묻기 3번이 지나도 답 없음은 agent.ask_and_grade가 missed("되묻기만 계속함")로 이미 정함 → clarifyCount만 붙임
"""

from __future__ import annotations

from connect.clarify import NO_CONDITION

from agentic.review import BAD

AMBIGUOUS = "ambiguous_question"
NEEDLESS = "needless_clarify"
NEEDLESS_CAUSE = "조건이 다 있는데 되묻고 답 안 함"
# 조항과 상관없는 봇 버릇: 약점을 근거 쪽 대신 원인만으로 묶음 (agent.update_findings)
BEHAVIOR_CAUSES = {NEEDLESS_CAUSE, "되묻기만 계속함"}


def apply(v: dict, count: int, clarified: str | None, expected: dict | None) -> dict:
    v = {**v, "clarifyCount": count}
    if not count:
        if v.get("verdict") == "clarified":
            v["verdict"] = "grounded"
        return v
    if clarified:
        if v.get("verdict") == "grounded":
            v["verdict"] = "clarified"
        return v
    if (expected or {}).get("needsClarification"):
        v["clarifyNote"] = AMBIGUOUS
    else:
        v["clarifyNote"] = NEEDLESS
        if v.get("verdict") == "missed":
            v["cause"] = NEEDLESS_CAUSE
    return v


def from_turns(turns: list) -> tuple[int, str]:
    """예전 실행(칸 없음)에서 되묻기 횟수 · 준 조건 되살리기: 첫 질문 뒤 MARKER 말 수 = 되묻기에 답한 수."""
    replies = [
        (t.get("text") or "").strip() for t in turns[1:] if t.get("role") == "marker"
    ]
    given = next((r for r in replies if r and r != NO_CONDITION), "")
    return len(replies), given


def summary(items: list[dict]) -> dict:
    """리포트용: 봇이 되물은 질문 수와 결과 (봇 비교용)."""
    vs = [i["verdict"] for i in items if i.get("verdict")]
    asked = [v for v in vs if v.get("clarifyCount")]
    return {
        "askedBack": len(asked),
        "clarified": sum(v.get("verdict") == "clarified" for v in asked),
        "wrongAfterCondition": sum(
            v.get("verdict") in BAD and not v.get("clarifyNote") for v in asked
        ),
        "needless": sum(v.get("clarifyNote") == NEEDLESS for v in asked),
        "needlessThenNoAnswer": sum(v.get("cause") == NEEDLESS_CAUSE for v in asked),
        "ambiguousQuestion": sum(v.get("clarifyNote") == AMBIGUOUS for v in asked),
        "exhausted": sum(v.get("cause") == "되묻기만 계속함" for v in vs),
    }
