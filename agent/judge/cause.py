"""왜 틀렸나 1단계 (#358): 봇이 본 글과 정답 쪽을 코드로만 맞춰 본다. AI도 봇도 안 부른다.

판정(무엇이 틀렸나)은 이미 끝난 것을 받는다. 여기서 판정을 바꾸지 않는다.

    find_cause(답, 판정) → {"cause", "sure", "next", "reason", "goldPages", "seenPages", "missingPages"}
    분석할 답이 아니면(맞음 · 맞는 거절 · 봇 호출 실패) None
    find_causes(답들, 판정들) → 같은 순서의 목록. 똑같은 거절이 되풀이되는지까지 본다

cause   not_found 못 찾음 · misused 봤는데 잘못 씀 · made_up 지어냄 · document 문서 문제 ·
        blocked 봇 규칙이 막음 · unknown 모름
sure    True면 확실, False면 추정
next    done 여기서 끝 · agent 에이전트가 더 봐야 함 · human 판정이 이상해 사람이 봐야 함

full_sources: 봇이 근거로 본 글을 **전부, 자르지 않고** 주는 봇이면 True. 일부만 주는 봇은 "목록에 없음"이
"안 봤음"이 아니라서 기본은 False이고, 그때 못 찾음은 늘 추정이다.

확실이라고 하면 에이전트가 다시 보지 않는다. 그래서 하나라도 확인이 안 되면 추정으로 두고 넘긴다.
- 근거 조각에 문서 이름 · 쪽 번호 · 글 중 빠진 것이 있음
- 정답에 맞춰 볼 숫자가 없음, 또는 정답 값 일부가 본 글에 있음
- 정답이 기간인데 본 글에 다른 단위로 적은 기간이 있음 (90일 ↔ 3개월)
- 정답 숫자 가까이에 질문에 나온 말이 없음 (같은 쪽의 다른 조항일 수 있음)

문서에 답이 없는 질문(함정)인지는 답의 type으로만 안다. gold_pages는 안 적을 수도 있는 칸이라 비었다고 함정은 아니다.

거절(missed)은 늘 추정이다. 봇 지시문을 보지 않고는 규칙이 막았는지 확실히 알 수 없다. 단서는 둘이다.
- 거절한 말이 규칙처럼 들림: "숫자로 답할 수 있는 질문만 받습니다" ("문서에서 찾을 수 없습니다"는 규칙이 아님)
- 서로 다른 질문에 똑같은 말로 REPEAT번 넘게 거절함
둘 다 있으면 더 봐도 얻을 게 적어 추정인 채로 끝낸다. 다만 정답 값이 본 글에 다 보이지 않으면 못 찾아서
같은 말로 거절했을 수 있어 에이전트에 넘긴다 (정답에 숫자가 없으면 확인할 수 없어 그대로 끝낸다). 일부러 막은 것인지는 개발자가 정한다.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

from judge.numbers import VALUE_RE, extract_values, missing_values, same_value
from judge.rule import clean_gold, strip_list_marks

TARGETS = {"partial", "contradiction", "hallucination", "missed"}
_BROKEN_RE = re.compile("[\ufffd\ue000-\uf8ff]")
_BROKEN_RATE = 0.03  # 글자 100개 중 3개 넘게 깨졌으면 문서 문제 후보

REPEAT = 3  # 똑같은 거절이 이만큼 되풀이되면 봇 규칙으로 본다
# "질문만 받습니다"처럼 받는 질문을 정해 둔 말. "하지만 답변" · "고객만 가능"은 아니다
_RULE_RE = re.compile(
    r"(?:질문|문의|주제)[가-힣]{0,4}만\s*(?:받|답|안내|상담|도와|처리|제공)"
    r"|(?:답변|안내|상담)하지\s*않(?:습|아|도록)"
)
_CANNOT = r"수\s*(?:가|는|도)?\s*없"
_NOT_FOUND_RE = re.compile(
    rf"찾(?:을|아\s*볼)\s*{_CANNOT}|찾지\s*못|(?:확인할|알)\s*{_CANNOT}|모르겠"
    r"|(?:문서|자료|내용|정보)[가-힣]*\s*(?:없|(?:나와|포함되어|명시되어)\s*있지\s*않|확인되지\s*않|확인이\s*어렵)"
)
# 물음표 없이 되묻는 말: "어떤 상품인지 알려 주세요."
_ASK_RE = re.compile(
    r"(?:알려|말씀해|골라|선택해|입력해)\s*주(?:세요|십시오|시겠어요|시겠습니까)[\s.!?？]*$"
)
_FILE_RE = re.compile(r"\.(?:pdf|hwpx?|docx?|xlsx?|pptx?|txt|md|html?|csv)$", re.I)

# 기간을 적은 말. 네 자리 연도(2026년)는 기간이 아니다
_SPAN_RE = re.compile(r"(?<![\d.,])\d{1,3}\s*(일|주|개월|달|년|시간|분)")
_SPAN_WORD_RE = re.compile(
    r"하루|이틀|사흘|나흘|열흘|보름|일주일|반년|(?:한|두|석|세|넉|네|다섯|여섯)\s?달"
    r"|[일이삼사오육칠팔구십]+\s?개월"
)
# 정답 숫자의 앞뒤 이만큼에서 질문에 나온 말을 찾는다. 조항 제목이 앞에 있어 앞을 더 본다
_BEFORE, _AFTER = 150, 80
MIN_WORDS = 2  # 질문에 나온 말이 이만큼은 있어야 같은 이야기로 본다
_ASKING = {"얼마", "언제", "며칠", "무엇", "어떤", "어떻", "어디", "누가", "몇살"}


def _name(source) -> str:
    # 맥에서 온 한글 파일 이름은 자모가 풀려 있어 맞춰 준다. 폴더는 떼고 파일 이름만 본다
    name = unicodedata.normalize("NFC", str(source or "")).strip()
    return re.split(r"[\\/]", name)[-1]


def _same_doc(name: str, doc: str) -> bool | None:
    """같은 문서인가. 이름이 없거나 파일 이름이 아니면(제목 · 주소) 다른 문서라고 할 수 없어 None."""
    if not name or not doc:
        return None
    if _FILE_RE.sub("", name).lower() == _FILE_RE.sub("", doc).lower():
        return True
    return False if _FILE_RE.search(name) and _FILE_RE.search(doc) else None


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


def _values_seen(gold: str, question: str, text: str) -> str | None:
    """정답의 숫자 값이 글에 있나: all 다 있음 · some 일부 · none 없음. 확인할 숫자나 글이 없으면 None (모름).
    질문에 이미 나온 값은 정답을 봤다는 증거가 아니라서 뺀다 ("1,000만원을 빌렸는데 …").
    정답지의 "(context 2)"와 목록 번호 "2."는 값이 아니라서 채점 때처럼 먼저 지운다."""
    gold, text = clean_gold(gold), strip_list_marks(text)
    values = missing_values(gold, question)
    if not values or not text.strip():
        return None
    absent = missing_values(gold, text)
    lost = sum(any(same_value(v, a) for a in absent) for v in values)
    return "all" if not lost else "none" if lost == len(values) else "some"


def _value_unseen(gold: str, question: str, text: str) -> bool:
    """정답의 숫자 값 중 글에 없는 것이 있나. 단위까지 같아야 있는 것으로 본다 (글의 "5"는 "5년"이 아님).
    확인할 숫자나 글이 없으면 False (모름)."""
    values = missing_values(clean_gold(gold), question)
    if not values or not text.strip():
        return False
    shown = {(v.amount, v.unit) for v in extract_values(strip_list_marks(text))}
    return any((v.amount, v.unit) not in shown for v in values)


def _span_reworded(gold: str, text: str) -> bool:
    """정답이 기간이고, 글에 다른 단위로 적은 기간이 있나. 같은 기간인지는 따지지 않는다 (모르면 추정)."""
    units = set(_SPAN_RE.findall(clean_gold(gold)))
    return bool(units) and bool(
        set(_SPAN_RE.findall(text)) - units or _SPAN_WORD_RE.search(text)
    )


def _about_question(gold: str, question: str, text: str) -> bool:
    """정답 값마다, 그 값이 적힌 곳 가까이에 질문에 나온 말이 MIN_WORDS개 이상 있나."""
    text = re.sub(r"\s+", " ", strip_list_marks(text))
    # 조사가 달라도 맞게 앞 두 글자로 본다 ("환급금은" ↔ "환급금을")
    words = {w[:2] for w in re.findall(r"[가-힣]{2,}", question)} - _ASKING
    places = [(m, extract_values(m.group())) for m in VALUE_RE.finditer(text)]
    return all(
        any(
            sum(
                w in text[max(0, m.start() - _BEFORE) : m.end() + _AFTER] for w in words
            )
            >= MIN_WORDS
            for m, values in places
            if any(same_value(v, value) for v in values)
        )
        for value in missing_values(clean_gold(gold), question)
    )


def _refusal_key(text) -> str:
    return re.sub(r"[\W_]+", "", str(text or ""))


def _asked_back(answer: dict) -> bool:
    """마지막까지 되묻기만 했나 (되묻기 칸은 docs/data-format.md)."""
    said = [t for t in answer.get("turns") or [] if t.get("role") == "bot"]
    return bool(answer.get("clarifyExhausted") or (said and said[-1].get("clarify")))


def _blocked(answer: dict, repeated: int) -> tuple[bool, bool]:
    """(거절한 말이 규칙처럼 들리나, 똑같은 거절이 되풀이되나). 못 찾았다는 말과 되묻는 말은 규칙이 아니다."""
    text = (answer.get("answer") or "").strip()
    if (
        not text
        or _asked_back(answer)
        or _NOT_FOUND_RE.search(text)
        or text.endswith(("?", "？"))
    ):
        return False, False
    rule = bool(_RULE_RE.search(text))
    return rule, repeated >= REPEAT and (rule or not _ASK_RE.search(text))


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
    gold_pages = sorted(
        {p for p in map(_page, answer.get("gold_pages") or []) if p is not None}
    )
    gold = answer.get("gold_answer") or ""
    question = answer.get("question") or ""
    seen = [  # (정답 문서인가, 쪽, 글). 모르는 칸은 None · ""
        (
            _same_doc(_name(s.get("source")), doc),
            _page(s.get("page")),
            s.get("text") or "",
        )
        for s in answer.get("sources") or []
    ]
    seen_pages = sorted({p for same, p, _ in seen if same and p is not None})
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

    if answer.get("type") == "trap":  # 문서에 답이 없는 질문
        if kind == "missed":
            return out(
                "unknown",
                False,
                "human",
                "문서에 답이 없는 질문이라 거절이 맞을 수 있음",
            )
        return out("made_up", False, "agent", "문서에 답이 없는 질문에 답함")
    if kind == "missed":
        rule, again = _blocked(answer, repeated)
        if rule and again:
            # 정답 값을 못 본 답은 규칙 탓이 아니라 못 찾아서 같은 말로 거절했을 수 있다
            everything = "\n".join(t for _, _, t in seen)
            if _value_unseen(gold, question, everything):
                return out(
                    "blocked",
                    False,
                    "agent",
                    f"규칙처럼 들리는 같은 말로 {repeated}번 거절했지만 "
                    "본 글에 정답 값이 다 보이지는 않음",
                )
            return out(
                "blocked", False, "done", f"규칙처럼 들리는 같은 말로 {repeated}번 거절"
            )
        if rule or again:
            why = (
                "거절한 말이 규칙처럼 들림" if rule else f"같은 말로 {repeated}번 거절"
            )
            return out("blocked", False, "agent", why)
    if not gold_pages:
        return out("unknown", False, "agent", "정답 쪽이 적혀 있지 않아 비교할 수 없음")
    # 다른 문서인 것이 분명한 조각은 쪽 번호가 없어도 정답 쪽이 아니다
    placed = [same is False or (same and p is not None) for same, p, _ in seen]
    if not any(placed):
        return out("unknown", False, "agent", "봇이 어느 쪽을 봤는지 알 수 없음")

    if missing:
        if len(missing) < len(gold_pages):
            return out("not_found", False, "agent", "정답 쪽 중 일부만 봄")
        everything = "\n".join(t for _, _, t in seen)
        has = _values_seen(gold, question, everything)
        if has in ("all", "some"):
            return out(
                "not_found",
                False,
                "agent",
                "정답 쪽은 안 봤지만 본 글에 정답 값이 있음",
            )
        if not all(placed) or not all(t.strip() for _, _, t in seen):
            return out(
                "not_found",
                False,
                "agent",
                "정답 쪽이 안 보이지만 이름 · 쪽 · 글이 빠진 근거가 있음",
            )
        if has is None:
            return out(
                "not_found",
                False,
                "agent",
                "정답 쪽을 안 봤지만 다른 쪽에서 봤는지는 숫자로 확인할 수 없음",
            )
        if _span_reworded(gold, everything):
            return out(
                "not_found",
                False,
                "agent",
                "정답 쪽은 안 봤지만 본 글에 다른 단위로 적은 기간이 있음",
            )
        sure = full_sources and kind != "missed"
        return out("not_found", sure, "done" if sure else "agent", "정답 쪽을 안 봄")

    text = "\n".join(t for same, p, t in seen if same and p in gold_pages)
    if not text.strip():
        return out(
            "unknown", False, "agent", "정답 쪽은 봤지만 어떤 글인지 알려 주지 않음"
        )
    if _broken(text):
        return out("document", False, "agent", "정답 쪽 글자가 깨져 있음")
    if kind == "hallucination":
        return out("made_up", False, "agent", "정답 쪽을 봤는데 문서에 없는 말을 함")
    has = _values_seen(gold, question, text)
    if has in ("some", "none"):
        return out(
            "unknown", False, "agent", "정답 쪽은 봤지만 정답 값이 다 보이지는 않음"
        )
    if has == "all" and kind == "missed":
        return out("misused", False, "agent", "정답 값이 든 글을 보고도 거절함")
    if has == "all" and kind != "partial":
        if not _about_question(gold, question, text):
            return out(
                "misused",
                False,
                "agent",
                "정답 값은 봤지만 다른 조항의 숫자일 수 있음",
            )
        return out("misused", True, "done", "정답 값이 든 글을 보고도 다르게 답함")
    # 숫자로 확인할 수 없거나, 부분: 빠뜨린 내용이 본 글에 있었는지는 숫자만으로 알 수 없음
    return out("misused", False, "agent", "정답 쪽을 봤지만 그 글을 봤는지는 확인 필요")
