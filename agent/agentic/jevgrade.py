"""Jev 채점 (1단계): 출제 의도 카드(검증된 기대 답 + 근거 인용)가 있는 질문을 Jev가 먼저 판정.

    shadow=True (기본)  늘 LLM 채점이 최종. Jev 판정은 jev 칸에 기록하고 LLM과 같은지(jevAgree)만 남김
                        (12/29 영동 #364 리뷰: 1/4에 켤 기준을 정할 때까지 기록만)
    shadow=False        Jev가 확신(문턱 기본 0.8)한 '맞음'은 judge="jev"로 확정,
                        아니면 기존 LLM 채점(Harness + ③)을 씀 (judge="llm", escalated)

문턱 · 보기 설명은 사람 라벨과 비교한 뒤 정할 값이라 지금은 시험용 (docs/jev.md "아직 정하지 않은 것").
기대 답이 없는 질문(사람이 준 시드 등)은 Jev를 건너뛰고 LLM만.
"""

from __future__ import annotations

import itertools

from prompts.fence import fence_lines

from agentic.intent import OK, WRONG

THRESHOLD = 0.8
SAMPLE = 5
INSTRUCTIONS = (
    "챗봇 답을 기대 답과 비교해 판정. 말투 · 길이 · 네/아니요 표현은 보지 말고 "
    "핵심 값 · 조건 · 결론이 같은지만 본다."
)
OPTIONS = {
    "맞음": "봇 답의 핵심 값 · 조건 · 결론이 기대 답과 같다 (표현이 달라도 됨). "
    "기대 답이 '문서에 없다'이고 봇도 모른다 · 없다고 하면 맞음",
    "일부 빠짐": "틀린 말은 없지만 기대 답의 핵심 조건 · 값 일부가 빠졌다",
    "틀림": "기대 답과 다른 값 · 결론을 말하거나, 문서에 없는 내용을 지어냈다",
    "모름": "기대 답은 문서에 있는데 봇이 답을 못 하거나 모른다 · 없다고 했다",
}
VERDICT = {
    "맞음": "grounded",
    "일부 빠짐": "partial",
    "틀림": "contradiction",
    "모름": "missed",
}


def state_text(question: str, c: dict, answer: str, clarified: str | None) -> str:
    lines = [
        f"질문: {question}",
        f"기대 답: {c.get('intended', '')}",
        f"문서 근거: {c.get('quote', '') or '(없음)'}",
    ]
    if clarified:
        lines.append(f"되묻기에 준 조건: {clarified}")
    # 봇 답에 "기대 답: …" 같은 줄을 넣어도 봇이 쓴 글로 읽히게 (#317)
    lines.append(f"봇 답:\n{fence_lines(answer) if answer else '(빈 답)'}")
    return "\n".join(lines)


class JevGrader:
    def __init__(
        self,
        decider=None,
        threshold: float = THRESHOLD,
        shadow: bool = True,
        trust_wrong: bool = False,
        sample: int = SAMPLE,
    ):
        """trust_wrong=False(기본): Jev가 확신해도 '틀림'은 LLM으로 넘김 (12/28 보험 사이클: 확신 0.9 이상 '틀림' 2개가
        모두 맞은 답이었음 — 의도한 답보다 자세하거나 문서 속 다른 사실을 덧붙인 답). '맞음'만 바로 확정 (12/29 기본값).
        sample=N: LLM을 건너뛰는 확정 답 중 N개에 1개는 LLM 채점도 돌려 주장을 확인 (0이면 안 함, 12/29:
        Jev는 답 전체 한 덩어리만 봐서 맞는 답에 덧붙인 근거 없는 말을 놓칠 수 있음)."""
        if decider is None:
            from agentic.jev import JevDecider

            decider = JevDecider()
        self.decider, self.threshold, self.shadow = decider, threshold, shadow
        self.trust_wrong = trust_wrong
        self.sample, self._confident = sample, itertools.count()

    def take_sample(self) -> bool:
        """이번 확정 답을 표본으로 LLM에도 보낼지 (1번째, N+1번째, …)."""
        n = next(self._confident)
        return self.sample > 0 and n % self.sample == 0

    def judge(self, question: str, c: dict, answer: str, clarified: str | None) -> dict:
        """→ {choice, confidence, verdict, decision, confident} 또는 실패 시 {error}."""
        try:
            choice, conf = self.decider.choose(
                state_text(question, c, answer, clarified), OPTIONS, INSTRUCTIONS
            )
        except Exception as e:  # 네트워크 · 키 문제는 LLM으로 넘김
            return {"error": f"{type(e).__name__}: {e}"[:200], "confident": False}
        verdict = VERDICT.get(choice)
        return {
            "choice": choice,
            "confidence": round(conf, 4),
            "verdict": verdict,
            "decision": OK if verdict == "grounded" else WRONG,
            "confident": verdict is not None
            and conf >= self.threshold
            and (self.trust_wrong or verdict == "grounded"),
        }


def record(jv: dict, llm_v: dict) -> dict:
    """shadow: LLM 판정이 최종, Jev는 기록만. jevAgree는 LLM이 맞음 · 틀림을 정한 답에서만 (확인 필요는 비교할 정답이 없음)."""
    out = {**llm_v, "judge": "llm", "jev": jv}
    if not jv.get("error") and llm_v.get("decision") in (OK, WRONG):
        out["jevAgree"] = llm_v["decision"] == jv["decision"]
    return out


def apply(jv: dict, llm_v: dict | None) -> dict:
    """Jev 결과 + (있으면) LLM 판정 → 최종 판정. judge · escalated 칸을 채움."""
    if jv.get("confident"):
        out = {
            "verdict": jv["verdict"],
            "decision": jv["decision"],
            "cause": f"Jev {jv['choice']} ({jv['confidence']:.2f})",
            "judge": "jev",
            "escalated": False,
            "jev": jv,
        }
        if llm_v is not None:
            # a · b(주장 단위 claims) · clash도 남김: 근거 충실성 · 완전성 지표가 Jev 판정 문항에서도 계산되게 (12/28)
            out["llm"] = {
                k: llm_v.get(k)
                for k in ("verdict", "decision", "cause", "intent", "a", "b", "clash")
            }
            out["jevAgree"] = (llm_v.get("decision") == OK) == (jv["decision"] == OK)
        return out
    if llm_v is None:
        raise ValueError("Jev가 확신하지 못하면 LLM 판정이 필요해요")
    return {**llm_v, "judge": "llm", "escalated": True, "jev": jv}
