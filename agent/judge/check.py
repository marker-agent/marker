"""m1부터: LLM 심판이 낸 판정 JSON을 저장하기 전에 코드로 검사한다 (docs/judging.md "판정 검사").

채점 규칙이 아니라 **채점표 모양 검사**예요. 판정이 맞았는지는 보지 않고, 규칙대로 쓰였는지만 봐요.

검사 항목
- 모양: JSON(dict)이고 data-format 판정 칸이 다 있음, 칸마다 값의 종류가 맞음
- 질문 번호: questionId가 채점하던 질문과 같음
- 판정 이름: verdict가 8가지 중 하나
- 질문 종류와 짝: unknown_ok는 함정(trap)에만, clarified는 애매한 질문(ambiguous)에만
- 이유: reason이 비어 있지 않음
- 근거: evidenceChunkId가 null이거나 MARKER 조각 목록에 실제로 있는 id (지어낸 근거 막기)
- 확신 정도: score가 null이거나 0~1
- 빠진 내용: missingPoints는 partial일 때만 채움 (아니면 [])

걸리면 같은 입력으로 한 번 더 시키고, 또 걸리면 판정 실패(verdict null + flags judge_failed)로 돌려준다.
판정 실패는 재현율 · 정밀도에서 빠지고 뺀 개수가 요약에 남는다 (run_m0.recall_precision).
"""

from __future__ import annotations

import json
from collections.abc import Callable, Collection

VERDICTS = (
    "grounded",
    "unknown_ok",
    "clarified",
    "partial",
    "contradiction",
    "hallucination",
    "missed",
    "duplicate",
)
JUDGES = ("rule", "jev", "llm")
FIELDS = (
    "questionId",
    "verdict",
    "judge",
    "score",
    "escalated",
    "reason",
    "evidenceChunkId",
    "missingPoints",
    "flags",
)
ONLY_FOR_TYPE = {
    "unknown_ok": "trap",
    "clarified": "ambiguous",
}  # 이 판정은 이 질문 종류에만
MAX_TRIES = 2  # 처음 1번 + 다시 1번
JUDGE_FAILED = "judge_failed"


def _is_str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def parse(raw) -> tuple[dict | None, str | None]:
    """LLM 출력(문자열 또는 dict)을 dict로. 실패하면 (None, 이유)."""
    if isinstance(raw, dict):
        return raw, None
    if not isinstance(raw, str):
        return None, f"모양: JSON 문자열이나 dict가 아님 ({type(raw).__name__})"
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as e:
        return None, f"모양: JSON이 아님 ({e.msg})"
    if not isinstance(value, dict):
        return None, "모양: JSON 객체({...})가 아님"
    return value, None


def problems(
    verdict: dict, *, question_id, question_type: str | None, chunk_ids: Collection[str]
) -> list[str]:
    """판정 하나를 검사해서 걸린 이유 목록을 돌려준다. 빈 목록이면 통과."""
    missing = [k for k in FIELDS if k not in verdict]
    if missing:
        return [f"모양: 칸이 없음 {missing}"]

    out = []
    v = verdict["verdict"]
    if str(verdict["questionId"]) != str(question_id):
        out.append(
            f"질문 번호: {verdict['questionId']!r} (채점하던 질문은 {question_id!r})"
        )
    if v not in VERDICTS:
        out.append(f"판정 이름: {v!r}는 8가지에 없음")
    elif v in ONLY_FOR_TYPE and question_type != ONLY_FOR_TYPE[v]:
        out.append(
            f"질문 종류와 짝: {v}는 {ONLY_FOR_TYPE[v]} 질문에만 (이 질문은 {question_type})"
        )
    if verdict["judge"] not in JUDGES:
        out.append(f"채점기: judge {verdict['judge']!r}는 {list(JUDGES)}에 없음")
    if not isinstance(verdict["reason"], str) or not verdict["reason"].strip():
        out.append("이유: reason이 비어 있음")
    ev = verdict["evidenceChunkId"]
    if ev is not None and (not isinstance(ev, str) or ev not in chunk_ids):
        out.append(f"근거: evidenceChunkId {ev!r}는 MARKER 조각 목록에 없음")
    score = verdict["score"]
    if score is not None and not (_is_number(score) and 0 <= score <= 1):
        out.append(f"확신 정도: score {score!r}는 null이나 0~1이어야 함")
    if not isinstance(verdict["escalated"], bool):
        out.append(f"모양: escalated {verdict['escalated']!r}는 true/false여야 함")
    if not _is_str_list(verdict["flags"]):
        out.append("모양: flags는 문자열 목록이어야 함")
    points = verdict["missingPoints"]
    if not _is_str_list(points):
        out.append("모양: missingPoints는 문자열 목록이어야 함")
    elif points and v != "partial":
        out.append(f"빠진 내용: missingPoints는 partial일 때만 채움 (판정은 {v})")
    return out


def failed(question_id, reasons: list[str], judge: str = "llm") -> dict:
    """두 번 다 검사에 걸렸을 때 저장할 판정 실패."""
    return {
        "questionId": question_id,
        "verdict": None,
        "judge": judge,
        "score": None,
        "escalated": False,
        "reason": "판정 검사 실패: " + " / ".join(reasons),
        "evidenceChunkId": None,
        "missingPoints": [],
        "flags": [JUDGE_FAILED],
    }


def judge_checked(
    ask: Callable[[], object],
    *,
    question_id,
    question_type: str | None,
    chunk_ids: Collection[str],
    max_tries: int = MAX_TRIES,
) -> tuple[dict, list[list[str]]]:
    """ask()로 판정을 받아 검사한다. 걸리면 다시 묻고, 끝까지 걸리면 판정 실패.

    돌려주는 것: (판정, 시도마다 걸린 이유 목록). 기록 · 리포트에서 몇 번 만에 통과했는지 볼 수 있게.
    """
    if max_tries < 1:
        raise ValueError(f"max_tries는 1 이상이어야 해요 ({max_tries})")
    history: list[list[str]] = []
    for _ in range(max_tries):
        verdict, err = parse(ask())
        found = (
            [err]
            if err
            else problems(
                verdict,
                question_id=question_id,
                question_type=question_type,
                chunk_ids=chunk_ids,
            )
        )
        history.append(found)
        if not found:
            return verdict, history
    return failed(question_id, history[-1]), history
