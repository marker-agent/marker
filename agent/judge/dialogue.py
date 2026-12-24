"""m4 되묻기 (#170): 대화로 받은 답(connect/clarify.py)의 판정을 data-format "verdict 종류" 규칙에 맞춘다.

채점기(m0 규칙 · m1 LLM)는 마지막 봇 답만 보고 판정한다. 그 판정에 대화 결과를 덧입힌다 (채점기 프롬프트는 그대로).
- clarifyCount: 봇이 되물은 횟수를 판정에 적는다 (0~3, 봇 비교용, 채점에는 안 씀)
- 되묻기 3번이 지나도 답이 없음(clarifyExhausted) → missed (답이 있는데 안 함)
- 애매한 질문에 되물은 뒤 조건을 받고 맞게 답함 (판정 grounded) → clarified
  (일부만 맞음 · 틀림은 그대로 partial · contradiction · hallucination: 되물은 것만으로는 맞음이 아님)
- 대화로 받은 답인데 되묻지 않았는데 clarified로 나오면 → grounded (clarified는 되물었을 때만)
대화 없이 받은 예전 답(turns 칸 없음)은 clarifyCount만 0으로 적고 판정은 건드리지 않는다.
"""

from __future__ import annotations

EXHAUSTED_REASON = "봇이 되묻기 3번이 지나도 답하지 않음"


def apply_clarify(verdict: dict, answer: dict) -> dict:
    v = dict(verdict)
    count = int(answer.get("clarifyCount") or 0)
    v["clarifyCount"] = count
    if "turns" not in answer:
        return v
    if answer.get("clarifyExhausted"):
        v.update({"verdict": "missed", "reason": EXHAUSTED_REASON, "missingPoints": []})
        if "grade" in v:
            v["grade"] = "오답"
    elif (
        answer.get("type") == "ambiguous"
        and count > 0
        and v.get("verdict") == "grounded"
    ):
        v["verdict"] = "clarified"
    elif count == 0 and v.get("verdict") == "clarified":
        v["verdict"] = "grounded"
    return v
