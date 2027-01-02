"""사람 확인 목록 · 약점 확정에 쓸 '믿을 만한 틀림' 기준 (12/22 Claude · Codex Astra 합의).

판정(Fusion)은 재현 쪽: 셋 중 하나라도 틀렸다고 하면 틀림 (틀린 답을 놓치지 않게).
약점 '확인됨'은 정밀 쪽: 두 심판이 모두 틀렸다고 한 문항(solid)만 센다.
나머지 틀림은 사람 확인 목록(review_reasons)으로 보낸다.

근거 (공공 80, m3 baselines 직접 채점 r1 · r2 × B m3.2.4, 사람 최종 라벨):
  둘 다 틀림 · 같은 종류 → 사람도 틀림 10/10 · 11/11
  둘 다 틀림 · 종류 다름 → 사람도 틀림 2/2 · 2/2   (그래서 종류가 달라도 셈. 대신 사람 확인 목록에는 올림)
  한쪽만 틀림           → 사람도 틀림 5/8 · 4/6   (확정 근거에서 뺌)
"""

from __future__ import annotations

BAD = {"partial", "contradiction", "hallucination", "missed"}


def solid(v: dict) -> bool:
    """약점 확정에 셀 수 있는 틀림인가.

    - 대화에서 정해진 판정(되묻기만 계속, 채점기 안 거침): 예
    - A · B가 둘 다 틀림 (종류는 달라도 됨): 예
    - 코드 방향 검사가 걸리고 A · B 중 하나 이상도 틀림: 예 (코드 검사는 흔들리지 않음)
    - A가 자기모순으로 빠짐, A · B 엇갈림, 같은 답 복사(sameAnswerAs): 아니오
    - 봇이 되물었는데 줄 조건이 없고 모범 답도 조건이 필요하다고 봄(질문이 애매했을 수 있음): 아니오
    """
    if v.get("verdict") not in BAD or v.get("sameAnswerAs"):
        return False  # 같은 답을 복사한 판정은 독립 근거가 아님
    if v.get("clarifyNote") == "ambiguous_question":
        return False
    a = (v.get("a") or {}).get("verdict")
    b = (v.get("b") or {}).get("verdict")
    if a is None and b is None:
        return True
    if v.get("aDropped"):
        return False
    if a in BAD and b in BAD:
        return True
    return bool(v.get("clash")) and (a in BAD or b in BAD)


def review_reasons(v: dict) -> list[str]:
    """이 판정을 사람이 봐야 하는 이유들 (없으면 [])."""
    a = (v.get("a") or {}).get("verdict")
    b = (v.get("b") or {}).get("verdict")
    out = []
    if v.get("disagree"):
        out.append(f"A · B 엇갈림 (A {a} · B {b})")
    elif a in BAD and b in BAD and a != b:
        out.append(f"A · B 틀린 종류 다름 (A {a} · B {b})")
    if v.get("aDropped"):
        out.append("A 이유가 원문과 부딪혀 A 판정을 뺌")
    if v.get("clash") and a not in BAD and b not in BAD:
        out.append("코드 방향 검사만 틀렸다고 함")
    if v.get("intentMismatch"):
        out.append(
            "출제 의도와 다름 · 독립 채점은 맞음 → 의도가 틀렸거나 다른 해석일 수 있음"
        )
    ind = (v.get("independent") or {}).get("verdict")
    if v.get("intentOverride") and a in BAD and b in BAD:
        out.append(f"출제 의도엔 맞지만 독립 채점 둘 다 틀림 (원래 {ind})")
    out += v.get("tableReasons") or []
    if v.get("keyConflict"):
        out.append(
            f"출제는 '문서에 답이 없다'인데 채점기는 답이 있다고 함 → 질문이 잘못됐을 수 있음 (원래 {ind})"
        )
    if v.get("clarifyNote") == "ambiguous_question" and v.get("verdict") in BAD:
        out.append(
            "봇이 되물었는데 줄 조건이 없음 · 모범 답도 조건이 필요하다고 봄 → 질문이 애매했을 수 있음"
        )
    return out
