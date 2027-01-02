"""다음 행동 고르기: 빠른 결정(Decider, Jev 자리) → 확신이 낮으면 LLM Planner.

    Decider  보기가 정해진 선택 "다음 행동: probe_boundary · probe_exception · follow_reference · search_evidence · finish"를
             확률과 함께 고름. Jev(Decision API)가 들어갈 자리 (jev.py). 없으면 바로 LLM.
    LLM      행동 + 대상(target) + 찌를 점(focus) + 이유(why)를 냄. Decider가 확신하면 그 행동으로 고정하고 대상만 채움.

판정(채점)은 여기서 하지 않는다 (판단은 Agent, 채점은 고정 Harness).
"""

from __future__ import annotations

from prompts import load

from agentic.llm import S, ask_json, schema

PROMPTS = {"agent.planner": "v1.1"}
SYSTEM = load("agent.planner", PROMPTS["agent.planner"])
ACTIONS = {
    "probe_boundary": "숫자 · 기한 경계를 찌르는 질문 만들기",
    "probe_exception": "같은 조항의 다른 조건 · 예외를 찌르는 질문 만들기",
    "follow_reference": "근거가 가리키는 다른 조항(제N조 · 별표 N)을 찾아 근거로 더하기",
    "search_evidence": "검색어를 바꿔 근거를 다시 찾기",
    "probe_similar": "같은 원인의 약점이 다른 조항 · 다른 쪽에도 있는지 찌르는 질문 만들기",
    "probe_paraphrase": "틀린 질문을 내용은 그대로, 말투만 바꿔 다시 묻기 (약점 확인)",
    "probe_table_row": "같은 표의 다른 행 · 열 조건을 묻는 질문 만들기",
    "finish": "검증 끝내기",
}


def fmt(actions: list[str]) -> dict:
    return schema(
        "next_action",
        {
            "action": {"type": "string", "enum": actions},
            "target": S,
            "focus": S,
            "why": S,
        },
    )


class Planner:
    def __init__(self, chat, decider=None, threshold: float = 0.7):
        self.chat, self.decider, self.threshold = chat, decider, threshold

    def next(self, state_text: str, exclude: set[str] | None = None) -> dict:
        """→ {action, target, focus, why, by: llm|decider+llm, confidence}.
        exclude: 이번엔 못 고르는 행동 (같은 행동 · 같은 대상을 또 골랐을 때 다시 고르게, Runner.plan)"""
        allowed = {a: d for a, d in ACTIONS.items() if a not in (exclude or set())}
        forced, conf = None, None
        if self.decider is not None:
            try:
                choice, conf = self.decider.choose(state_text, allowed)
                if choice in allowed and conf is not None and conf >= self.threshold:
                    forced = choice
            except Exception as e:  # Decider가 죽어도 LLM으로 계속
                conf = None
                state_text += f"\n(빠른 결정 실패: {type(e).__name__})"
        actions = [forced] if forced else list(allowed)
        got = ask_json(
            self.chat, SYSTEM, f"<state>\n{state_text}\n</state>", fmt(actions)
        )
        got["by"] = "decider+llm" if forced else "llm"
        got["confidence"] = conf
        return got
