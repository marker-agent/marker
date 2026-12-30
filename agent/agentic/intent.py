"""출제 의도 카드 + ③ 채점 (12/22 하윤 결정).

MARKER는 챗봇이 질문의 의도를 잘 파악하고 알맞게 답하는지를 본다. 그래서 질문마다 출제 의도를 카드로 남기고,
채점을 그 의도에 엮는다. 다만 출제(LLM)도 틀릴 수 있으니 의도와 다르다고 바로 오답으로 하지 않는다.

출제 의도 카드: 시험할 능력(질의 유형) · 의도한 답 · 근거 인용 · 근거 쪽 · 적용 조건
    질의 유형 SKILLS
      질의 확장  일상어 · 약칭으로 물음 → 문서 용어로 넓혀 찾는가
      다중 질의  의도는 하나지만 넓게 물음 → 흩어진 내용을 여러 검색어로 모아 답하는가
      하위 질의  여러 조항 · 조건을 합쳐야 답이 나옴 → 쪼개서 다 답하는가
      질의 변환  상황 묘사 · 간접 질문 → 핵심 규정으로 바꿔 답하는가
      질의 구성  표의 행 · 열 조건 조합 → 맞는 칸을 고르는가
      그림 · 스캔 읽기  그림 · 스캔 쪽에서만 답이 나옴 → 문서 읽기(멀티모달)
    진단용 보조 묶음 (유형 아님)
      말투 견고성  같은 의도를 말투만 바꿔 물음 → 답이 흔들리지 않나 (다시 묻기 · 질의 확장 원인 가리기)

③ 채점 (공공 80 0원 측정: 의도만 재현 95% · 정밀 75%, 독립만 79% · 94%, ③ 94% · 94% + 확인 필요 8개)
    의도 채점   의도한 답을 정답지 자리에 넣고 m2와 같은 LLM 채점 (judge.llm + grep 경고)
    독립 채점   지금 Harness (모범 답 · 직접 채점 · 코드 검사 Fusion), 의도를 안 봄
    의도와 맞음                    → 맞음 (독립 채점이 틀렸다고 하면 기록 · 둘 다 틀렸다고 하면 사람 확인 이유)
    의도와 다름 + 독립도 틀림       → 틀림 (독립 채점의 판정 · 원인)
    의도와 다름 + 독립은 맞음       → 확인 필요 (오답에도 약점에도 안 셈: 출제 의도가 틀렸거나 다른 해석일 수 있음)
    '문서에 없음' 문항은 의도한 답이 비어 있어 카드가 없음 → trap()이 출제(답 없음)와 모범 답(답 있음)이 갈렸는지만 봄
"""

from __future__ import annotations

from judge.grep_warn import format_for_prompt, grep_warnings
from judge.llm import judge_llm

from agentic.review import BAD

SKILLS = [
    "질의 확장",
    "다중 질의",
    "하위 질의",
    "질의 변환",
    "질의 구성",
    "그림 · 스캔 읽기",
]
ROBUSTNESS = "말투 견고성"  # 진단용 보조 묶음 (출제 유형 아님)
TRAP_SKILLS = {"문서에 없음", "함정"}
OK, WRONG, REVIEW = "맞음", "틀림", "확인 필요"


def card(item) -> dict | None:
    """Item → 출제 의도 카드. 의도한 답이 없으면(사람이 준 시드 등) None → ③ 없이 독립 채점만."""
    if not (item.intended or "").strip():
        return None
    return {
        "skill": item.skill,
        "intended": item.intended,
        "quote": item.intended_quote,
        "chunkId": item.chunk_id,
        "condition": item.clarified or item.clarify_with,
    }


def judge_intent(
    question: str, answer: str, c: dict, chat, clarified: str | None
) -> dict:
    """의도한 답을 정답지로 m2와 같게 채점 (LLM 한 번). → {verdict, reason, missingPoints}"""
    warn = format_for_prompt(grep_warnings(c["intended"], answer, question))
    v, _ = judge_llm(
        question_id="intent",
        question=question,
        gold=c["intended"],
        answer=answer,
        question_type="short",
        chat=chat,
        warnings=warn,
        clarified_with=clarified,
    )
    return {k: v.get(k) for k in ("verdict", "reason", "missingPoints")}


def combine(v: dict, c: dict, iv: dict) -> dict:
    """독립 판정 v + 의도 판정 iv → 최종 (③). 독립 판정은 independent에, 결론은 decision에."""
    v = dict(v)
    ind, itv = v.get("verdict"), iv.get("verdict")
    v["intent"] = {"card": c, **iv}
    v["independent"] = {"verdict": ind, "cause": v.get("cause", "")}
    if (
        itv is None
    ):  # 의도 채점이 두 번 다 실패 → 맞음도 틀림도 아님 (12/29 영동 #364 리뷰 1)
        v.update(decision=REVIEW, intentFailed=True)
        if ind in BAD:  # 점수 · 약점에 안 세게 (독립 판정은 independent에 남음)
            v.update(verdict="unknown_ok", cause="")
    elif itv not in BAD:
        v["decision"] = OK
        if ind in BAD:  # 의도엔 맞는데 독립 채점은 틀렸다고 함 → 맞음으로, 기록은 남김
            v["verdict"] = itv if itv in ("unknown_ok", "clarified") else "grounded"
            v["cause"] = ""
            v["intentOverride"] = True
    elif ind in BAD:
        v["decision"] = WRONG
    else:
        v["decision"] = REVIEW
        v["intentMismatch"] = True
    return v


def trap(v: dict, skill: str) -> dict:
    """'문서에 없음' 문항: 출제는 답이 없다는데 채점기의 모범 답은 있다고 하면, 틀림을 확인 필요로.

    12/30 전체 실행: 봇이 "문서에 없다"고 바르게 답한 Q008 · F1-04가 일부 맞음 · 거절로 틀림 처리됨. 어느 쪽이 맞는지는
    사람이 봐야 하므로 점수에서 빼고 독립 판정은 남김. 모범 답도 '답 없음'이면(지어냄 확인) 그대로 틀림."""
    if (
        skill not in TRAP_SKILLS
        or v.get("verdict") not in BAD
        or (v.get("expected") or {}).get("answerable") is not True
    ):
        return v
    return {
        **v,
        "verdict": "unknown_ok",
        "cause": "",
        "decision": REVIEW,
        "keyConflict": True,
        "independent": {"verdict": v["verdict"], "cause": v.get("cause", "")},
    }
