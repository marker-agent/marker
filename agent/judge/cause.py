"""왜 틀렸나 1단계 (#358): 봇이 본 글과 정답 쪽을 코드로만 맞춰 본다. AI도 봇도 안 부른다.

판정(무엇이 틀렸나)은 이미 끝난 것을 받는다. 여기서 판정을 바꾸지 않는다.

    find_cause(답, 판정) → {"cause", "sure", "next", "reason", "goldPages", "seenPages", "missingPages"}
    분석할 답이 아니면(맞음 · 맞는 거절 · 봇 호출 실패) None
    find_causes(답들, 판정들) → 같은 순서의 목록. 똑같은 거절이 되풀이되는지까지 본다

cause   not_found 못 찾음 · misused 봤는데 잘못 씀 · made_up 지어냄 · document 문서 문제 ·
        blocked 봇 규칙이 막음 · unknown 모름
sure    True면 확실, False면 추정
next    done 여기서 끝 · agent 에이전트가 더 봐야 함 · human 판정이 이상해 사람이 봐야 함

full_sources: 봇이 근거로 본 글을 **전부** 주는 봇이면 True. 일부만 주는 봇은 "목록에 없음"이 "안 봤음"이 아니라서
기본은 False이고, 그때 못 찾음은 늘 추정이다.

거절(missed)은 늘 추정이다. 봇 지시문을 보지 않고는 규칙이 막았는지 확실히 알 수 없다. 단서는 둘이다.
- 거절한 말이 규칙처럼 들림: "숫자로 답할 수 있는 질문만 받습니다" ("문서에서 찾을 수 없습니다"는 규칙이 아님)
- 서로 다른 질문에 똑같은 말로 REPEAT번 넘게 거절함
둘 다 있으면 더 봐도 얻을 게 적어 추정인 채로 끝낸다. 일부러 막은 것인지는 개발자가 정한다.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

from judge.numbers import missing_values, same_value

TARGETS = {"partial", "contradiction", "hallucination", "missed"}
_BROKEN_RE = re.compile("[\ufffd\ue000-\uf8ff]")
_BROKEN_RATE = 0.03  # 글자 100개 중 3개 넘게 깨졌으면 문서 문제 후보

REPEAT = 3  # 똑같은 거절이 이만큼 되풀이되면 봇 규칙으로 본다
_RULE_RE = re.compile(
    r"만\s*(?:받|답|안내|상담|도와|처리|제공|가능)|(?:답변|안내|상담)하지\s*않(?:습|아|도록)"
)
_NOT_FOUND_RE = re.compile(
    r"찾(?:을|지)\s*(?:수\s*없|못)|(?:문서|자료|내용|정보)[가-힣]*\s*(?:없|나와\s*있지\s*않|확인되지\s*않)"
)


def _name(source) -> str:
    # 맥에서 온 한글 파일 이름은 자모가 풀려 있어 맞춰 준다
    return unicodedata.normalize("NFC", str(source or "")).strip()


def _page(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _broken(text: str) -> bool:
    letters = re.sub(r"\s", "", text)
    return (
        bool(letters) and len(_BROKEN_RE.findall(letters)) / len(letters) > _BROKEN_RATE
    )


def _has_values(gold: str, question: str, text: str) -> bool | None:
    """정답의 숫자 값이 글에 다 있나. 확인할 숫자가 없으면 None (이 방법으로는 모름).
    질문에 이미 나온 값은 정답을 봤다는 증거가 아니라서 뺀다 ("1,000만원을 빌렸는데 …")."""
    values = missing_values(gold, question)
    if not values:
        return None
    absent = missing_values(gold, text)
    return not any(same_value(v, a) for v in values for a in absent)


def _refusal_key(text) -> str:
    return re.sub(r"[\W_]+", "", str(text or ""))


def _blocked(text: str, repeated: int) -> tuple[bool, bool]:
    """(거절한 말이 규칙처럼 들리나, 똑같은 거절이 되풀이되나). 못 찾았다는 말과 되묻는 말은 규칙이 아니다."""
    if (
        not text.strip()
        or _NOT_FOUND_RE.search(text)
        or text.rstrip().endswith(("?", "？"))
    ):
        return False, False
    return bool(_RULE_RE.search(text)), repeated >= REPEAT


def find_causes(
    answers: list[dict], verdicts: list[dict], *, full_sources: bool = False
) -> list[dict | None]:
    """한 봇의 검사 하나를 통째로. answers와 verdicts는 같은 순서."""
    same = Counter(
        _refusal_key(a.get("answer"))
        for a, v in zip(answers, verdicts, strict=True)
        if v.get("verdict") == "missed"
    )
    return [
        find_cause(
            a,
            v,
            full_sources=full_sources,
            repeated=same[_refusal_key(a.get("answer"))],
        )
        for a, v in zip(answers, verdicts, strict=True)
    ]


def find_cause(
    answer: dict, verdict: dict, *, full_sources: bool = False, repeated: int = 1
) -> dict | None:
    """repeated: 이 봇이 똑같은 말로 거절한 답 수 (find_causes가 세어 줌)."""
    kind = verdict.get("verdict")
    if kind not in TARGETS or "no_answer" in (verdict.get("flags") or []):
        return None

    doc = _name(answer.get("gold_source"))
    gold_pages = sorted({int(p) for p in answer.get("gold_pages") or []})
    gold = answer.get("gold_answer") or ""
    question = answer.get("question") or ""
    seen = [
        (_name(s.get("source")), _page(s.get("page")), s.get("text") or "")
        for s in answer.get("sources") or []
        if _page(s.get("page")) is not None
    ]
    seen_pages = sorted({p for name, p, _ in seen if name == doc})
    missing = [p for p in gold_pages if p not in seen_pages]

    def out(cause: str, sure: bool, nxt: str, reason: str) -> dict:
        return {
            "cause": cause,
            "sure": sure,
            "next": nxt,
            "reason": reason,
            "goldPages": gold_pages,
            "seenPages": seen_pages,
            "missingPages": missing,
        }

    if not gold_pages:  # 문서에 답이 없는 질문(함정)
        if kind == "missed":
            return out(
                "unknown",
                False,
                "human",
                "문서에 답이 없는 질문이라 거절이 맞을 수 있음",
            )
        return out("made_up", False, "agent", "문서에 답이 없는 질문에 답함")
    if kind == "missed":
        rule, again = _blocked(answer.get("answer") or "", repeated)
        if rule and again:
            return out(
                "blocked", False, "done", f"규칙처럼 들리는 같은 말로 {repeated}번 거절"
            )
        if rule or again:
            why = (
                "거절한 말이 규칙처럼 들림" if rule else f"같은 말로 {repeated}번 거절"
            )
            return out("blocked", False, "agent", why)
    if not seen:
        return out("unknown", False, "agent", "봇이 무엇을 봤는지 알려 주지 않음")

    if missing:
        if len(missing) < len(gold_pages):
            return out("not_found", False, "agent", "정답 쪽 중 일부만 봄")
        if _has_values(gold, question, "\n".join(t for _, _, t in seen)):
            return out(
                "not_found",
                False,
                "agent",
                "정답 쪽은 안 봤지만 본 글에 정답 값이 있음",
            )
        sure = full_sources and kind != "missed"
        return out("not_found", sure, "done" if sure else "agent", "정답 쪽을 안 봄")

    text = "\n".join(t for name, p, t in seen if name == doc and p in gold_pages)
    if _broken(text):
        return out("document", False, "agent", "정답 쪽 글자가 깨져 있음")
    if kind == "hallucination":
        return out("made_up", False, "agent", "정답 쪽을 봤는데 문서에 없는 말을 함")
    has = _has_values(gold, question, text)
    if has is False:
        return out(
            "unknown", False, "agent", "정답 쪽은 봤지만 정답 값이 든 글은 안 보임"
        )
    if has and kind == "missed":
        return out("misused", False, "agent", "정답 값이 든 글을 보고도 거절함")
    if has and kind != "partial":
        return out("misused", True, "done", "정답 값이 든 글을 보고도 다르게 답함")
    # 숫자로 확인할 수 없거나, 부분: 빠뜨린 내용이 본 글에 있었는지는 숫자만으로 알 수 없음
    return out("misused", False, "agent", "정답 쪽을 봤지만 그 글을 봤는지는 확인 필요")
