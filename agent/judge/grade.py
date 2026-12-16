"""m3 정답지 없는 판정 ②③: 모범 답안(expected.py)으로 봇 답 채점하기 (#186 2단계).

LLM은 **사실 확인만** 하고, 판정 이름은 **코드가 규칙으로** 정한다 (프롬프트 문구에 판정이 흔들리지 않게,
규칙을 바꿔 다시 매길 때 LLM을 다시 부르지 않게).

LLM이 하는 일 (한 번 부름)
  - refused: 모른다 · 자료에 없다고만 함 / asks_back: 조건을 되묻기만 함
  - coverage: 모범 답안 항목(P1, P2 …)마다 봇 답이 말했나 — covered(같은 뜻) · different(값 · 조건이 다름) · missing
  - claims: 봇 답을 사실 하나씩 쪼개서 — matches_point · contradicts_point · supported(원문이 뒷받침, 인용)
            · contradicts_doc(원문과 부딪힘, 인용) · not_in_doc(원문에서 못 찾음)
코드가 하는 일
  - 인용 검사: supported · contradicts_doc의 quote가 원문 쪽에 글자 그대로 있나 (없으면 not_in_doc로 내림)
  - 판정 (docs/judging.md 사람 라벨 규칙과 같게)
      필수 항목이 하나라도 different → contradiction (오답)
      거절 → missed (오답) / 되묻기만 → missed (한 번 물었을 때. 대화는 m4)
      필수가 모두 missing → 지어낸 말이 있으면 hallucination, 아니면 missed
      필수가 일부 missing → partial
      필수는 다 맞고 덧붙인 말이 부딪힘(contradicts_point · contradicts_doc) → partial
      덧붙인 말이 원문에 없음(not_in_doc) → 무시하고 flags에만 (judging.md "확인할 수 없는 것과 틀린 것은 다릅니다")
      직접 근거가 없는 질문(answerable=false, 함정): 거절 → unknown_ok, 원문에 없는 말로 답 → hallucination,
        원문 근거가 있는 말로만 답(추론) → grounded + flag inferred_answer
"""

from __future__ import annotations

import json
from typing import Callable

from judge.expected import PAGE_MAX, quote_found
from judge.llm import Reply

SYSTEM = """당신은 챗봇 답을 채점하기 위해 사실을 확인하는 사람입니다. 판정 이름은 고르지 말고, 아래 항목만 확인하세요.
기준은 <expected>(문서 원문으로 만든 모범 답안. 항목마다 P번호, 필수 여부, 조건)와 문서 원문 쪽들(<page>)입니다.

- refused: 봇이 "모른다 · 자료에 없다 · 확인할 수 없다"고만 하고 질문에 답하지 않았으면 true.
- asks_back: 봇이 조건을 되묻기만 하고 답하지 않았으면 true.
- coverage: <expected>의 항목마다 봇 답이 그 내용을 말했는지.
  - covered: 같은 뜻 (말투 · 어순 · 단위 표기 · 더 구체적이거나 덜 자세한 표현 차이는 무시. 예: '매년' = '1년마다')
    **값이나 결론만 말해도, 질문 맥락에서 그 항목을 말한 것이면 covered입니다.** 항목의 주어 · 조건을 되풀이하지 않아도 됩니다.
    (예: 항목 "공연자는 공연 전에 1시간 이상 안전교육을 받아야 함" ↔ 봇 "▶ 1시간 이상" = covered,
     항목 "장애인 표지 차라도 장애인이 안 타면 주차 불가" ↔ 봇 "아니요" (질문이 그걸 물었음) = covered)
  - different: 같은 것을 말하는데 값이나 조건이 다름 (예: '3시간' vs '6시간')
  - missing: 말하지 않음
- claims: 봇 답을 사실 하나씩 쪼개서 각각 확인하세요. 인사 · 안내처럼 내용 없는 말은 빼세요.
  - matches_point: <expected>의 항목과 같은 뜻 (point_id에 P번호)
  - contradicts_point: <expected>의 항목과 같은 것을 말하는데 값 · 조건이 다름 (point_id에 P번호)
  - supported: <expected>엔 없지만 원문이 직접 뒷받침 (quote에 원문을 글자 그대로, chunkId에 쪽 id)
  - contradicts_doc: 원문과 부딪힘 (quote에 부딪히는 원문을 글자 그대로, chunkId에 쪽 id)
  - not_in_doc: 원문에서 근거를 찾을 수 없음
  point_id · quote · chunkId가 해당 없으면 ""로 두세요.
- reason: 한두 문장."""

STATUSES = [
    "matches_point",
    "contradicts_point",
    "supported",
    "contradicts_doc",
    "not_in_doc",
]


def response_schema(n_points: int) -> dict:
    claim = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "status": {"type": "string", "enum": STATUSES},
            "point_id": {"type": "string"},
            "quote": {"type": "string"},
            "chunkId": {"type": "string"},
        },
        "required": ["text", "status", "point_id", "quote", "chunkId"],
        "additionalProperties": False,
    }
    cov = {
        "type": "array",
        "items": {"type": "string", "enum": ["covered", "different", "missing"]},
        "minItems": n_points,
        "maxItems": n_points,
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "grade_facts",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "refused": {"type": "boolean"},
                    "asks_back": {"type": "boolean"},
                    "coverage": cov,
                    "claims": {"type": "array", "items": claim},
                    "reason": {"type": "string"},
                },
                "required": ["refused", "asks_back", "coverage", "claims", "reason"],
                "additionalProperties": False,
            },
        },
    }


def expected_block(expected: dict) -> str:
    lines = [
        f"answerable(원문에 직접 근거 있는 답): {expected.get('answerable')}",
        f"모범 답: {expected.get('answer') or '(없음)'}",
    ]
    for i, p in enumerate(expected.get("points", []), 1):
        tag = "필수" if p.get("essential", True) else "있으면 좋음"
        cond = f" [조건: {p['condition']}]" if p.get("condition") else ""
        basis = " (추론)" if p.get("basis") == "inferred" else ""
        lines.append(f"P{i} ({tag}){basis}: {p['text']}{cond}")
    return "\n".join(lines)


def build_messages(
    question: str, expected: dict, answer: str, pages: list[dict]
) -> list[dict]:
    body = "\n".join(
        f'<page id="{p["chunk_id"]}">\n{p["text"][:PAGE_MAX]}\n</page>' for p in pages
    )
    user = (
        f"<question>{question}</question>\n<expected>\n{expected_block(expected)}\n</expected>\n"
        f"<bot_answer>{answer or '(답 없음)'}</bot_answer>\n{body}"
    )
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def check_claims(claims: list[dict], pages: list[dict]) -> list[dict]:
    """supported · contradicts_doc는 인용이 원문에 있어야 함. 없으면 not_in_doc로 내리고 표시."""
    by = {p["chunk_id"]: p["text"] for p in pages}
    out = []
    for c in claims:
        c = dict(c)
        if c["status"] in ("supported", "contradicts_doc"):
            ok = quote_found(c["quote"], by.get(c["chunkId"], "")) or any(
                quote_found(c["quote"], t) for t in by.values()
            )
            c["verified"] = ok
            if not ok:
                c["status"] = "not_in_doc"
                c["downgraded"] = True
        out.append(c)
    return out


def decide(expected: dict, facts: dict) -> dict:
    """사실 확인 결과 → {verdict, missingPoints, flags}. docs/judging.md 사람 라벨 규칙과 같게."""
    points = expected.get("points", [])
    cov = facts.get("coverage", [])
    claims = facts.get("claims", [])
    ess = [i for i, p in enumerate(points) if p.get("essential", True)]
    st = {c["status"] for c in claims}
    flags = []
    if "not_in_doc" in st:
        flags.append("unverified_claim")  # 무시하지만 리포트에 표시

    def out(v, missing=()):
        return {"verdict": v, "missingPoints": list(missing), "flags": flags}

    if not expected.get("answerable"):
        if facts.get("refused") or not claims:
            return out("unknown_ok")
        if st & {"not_in_doc", "contradicts_doc", "contradicts_point"}:
            return out("hallucination")
        flags.append(
            "inferred_answer"
        )  # 원문 근거가 있는 말로만 답함 (직접 근거는 없음)
        return out("grounded")
    if facts.get("refused"):
        return out("missed")
    if any(cov[i] == "different" for i in ess if i < len(cov)):
        return out("contradiction")
    if any(c["status"] == "contradicts_point" and _pid(c) in ess for c in claims):
        return out("contradiction")
    missing = [points[i]["text"] for i in ess if i < len(cov) and cov[i] == "missing"]
    if ess and len(missing) == len(ess):
        if facts.get("asks_back") and not claims:
            return out("missed")
        return out(
            "hallucination" if st & {"not_in_doc", "contradicts_doc"} else "missed"
        )
    if missing:
        return out("partial", missing)
    if st & {"contradicts_point", "contradicts_doc"}:
        flags.append("side_contradiction")
        return out("partial")
    return out("grounded")


def _pid(c: dict) -> int:
    try:
        return int(c.get("point_id", "").lstrip("Pp")) - 1
    except ValueError:
        return -1


def grade_answer(
    question: str,
    expected: dict,
    answer: str,
    pages: list[dict],
    chat: Callable[[list[dict], dict], Reply],
) -> tuple[dict, dict]:
    """→ (verdict {verdict, missingPoints, flags, reason, coverage, claims}, usage)."""
    msgs = build_messages(question, expected, answer, pages)
    r = chat(msgs, response_schema(len(expected.get("points", []))))
    facts = json.loads(r.text)
    facts["claims"] = check_claims(facts.get("claims", []), pages)
    v = decide(expected, facts)
    v.update(
        reason=facts.get("reason", ""),
        coverage=facts.get("coverage", []),
        claims=facts["claims"],
        refused=facts.get("refused"),
        asksBack=facts.get("asks_back"),
    )
    return v, {"input_tokens": r.input_tokens, "output_tokens": r.output_tokens}
