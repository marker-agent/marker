"""탐색 질문 검증: MARKER가 만든 질문이 '답할 수 있는 질문'인지 봇에게 묻기 전에 거른다 (12/21 하윤).

왜: 출제(probes.py)와 채점용 모범 답(harness.expected)은 이미 따로 만든다 (같은 눈 편향 막기).
그런데 두 답을 서로 비교하지 않아서, 나쁜 질문(맥락이 빠진 질문 · 문서에서 못 찾는 질문 · 출제자와
모범 답이 다른 질문)도 봇에게 그대로 가고, 봇이 '틀린' 것으로 오류 수에 섞였다.
나쁜 질문에 봇이 틀리면 그건 봇 잘못이 아니라 MARKER 잘못이다.

검사 순서 (싼 것부터, 하나라도 걸리면 버림)
  ① 혼자 읽히나: "이 경우 · 위 조건 · 해당 시설"처럼 질문자에게 없는 맥락을 가리키는 말 (코드, 0원)
  ①' 문서 말 그대로인가: 질문과 출제 인용의 글자 2개 조각 겹침이 DOC_COPY(0.6) 이상이면 버림 (level L0은 비교용이라 통과)
      기준선: 사람 시험지 질문 ↔ 정답 쪽 가장 비슷한 문장 겹침 중앙 0.32, 0.6 이상은 144개 중 4개 (12/21)
  ② 찾을 수 있나: 질문만으로 출제 근거 쪽을 찾나. 기본 검색(hybrid top-k)에 없으면 넓힌 검색(검색어 바꾸기 +
     반복 검색, rag.iterative)으로 한 번 더 (12/21: 기본 검색만 보면 일상어 질문이 다 떨어져 문서 말 질문만 남음.
     MARKER는 봇보다 검색을 더 해도 되니, MARKER가 넓혀서라도 찾으면 '답할 수 있는 질문')
  ③ 다시 답해도 같나 (왕복 일치): 질문만 보고 따로 만든 모범 답이
       - answerable=true 이고 (지금 탐색 질문 종류는 모두 '답이 있는' 질문)
       - 의도한 답의 숫자 값이 모범 답 · 그 인용에 다 있고
       - 예/아니요가 서로 반대가 아닌가
     (LLM 1번이지만 추가 비용 0: 채점 때 어차피 만드는 모범 답을 앞당겨 만들고 저장해 다시 씀)

함정 질문(문서에 없는 걸 묻기)은 지금 탐색 종류에 없음. 넣게 되면 ③을 반대로(answerable=false여야 통과) 검사할 것.
"""

from __future__ import annotations

import re

from evidence.index import char2
from judge.numbers import extract_values, same_value

DOC_COPY = 0.6  # 질문 ↔ 인용 글자 겹침 이 이상이면 '문서 말 그대로'

# ① 질문자에게 없는 맥락을 가리키는 말. 일부러 좁게: 헛걸림보다 놓침이 덜 해롭다 (버린 질문은 다시 만들면 됨)
_DEICTIC = re.compile(
    r"(?:^|[\s(\"'])"
    r"(?:(?:위|앞|상기|해당|이|그|본)\s?(?:경우|조건|규정|조항|기준|표|그림|문서|내용|사항|시설|사업장|항목|대상|법)"
    r"|위에서|앞에서|앞서|표에서|그림에서|다음 중)"
)
_YES = re.compile(r"^\s*(?:네|예)\b|가능(?:합니다|해요|함|$)|할 수 있")
_NO = re.compile(r"^\s*(?:아니요|아니오|아뇨)\b|불가|할 수 없|안 ?(?:됩니다|돼요|됨)")


NEAR_DUP = 0.7  # 이미 물은 질문과 글자 2개 조각 겹침(자카드) 이 이상이면 같은 질문 (12/22 E2: P004 ≈ P007)


def similarity(a: str, b: str) -> float:
    """두 질문의 글자 2개 조각 자카드 유사도 (0~1)."""
    x, y = set(char2(a or "")), set(char2(b or ""))
    return len(x & y) / max(len(x | y), 1)


def _vals(text: str) -> set:
    return {(v.amount, v.unit) for v in extract_values(text or "")}


def duplicate_of(probe: dict, asked: list) -> str:
    """이미 물은 질문(Item 목록) 중 같은 내용이면 그 qid. 표현이 달라도
    ① 근거 쪽이 같고 의도한 답의 값이 같거나, ② 글자 겹침이 NEAR_DUP 이상이면 같은 질문으로 봄."""
    pv = _vals(probe.get("intended_answer", ""))
    for it in asked:
        if (
            pv
            and probe.get("chunkId")
            and probe.get("chunkId") == getattr(it, "chunk_id", "")
            and pv == _vals(getattr(it, "intended", ""))
        ):
            return it.qid
        if similarity(probe["question"], it.question) >= NEAR_DUP:
            return it.qid
    return ""


def standalone_issue(question: str) -> str:
    """① 걸린 말을 돌려준다 (없으면 "")."""
    m = _DEICTIC.search(question or "")
    return m.group(0).strip(" (\"'") if m else ""


def doc_overlap(question: str, quote: str) -> float:
    """질문의 글자 2개 조각 중 인용에도 있는 비율 (lexgap 기준선과 같은 방식)."""
    a = set(char2(question or ""))
    return round(len(a & set(char2(quote or ""))) / max(len(a), 1), 2)


def polarity(text: str) -> str:
    """'yes' · 'no' · '' (둘 다 보이거나 안 보이면 '')."""
    y, n = bool(_YES.search(text or "")), bool(_NO.search(text or ""))
    return "yes" if y and not n else "no" if n and not y else ""


def answers_disagree(intended: str, expected: dict, question: str = "") -> str:
    """③ 의도한 답 vs 모범 답. 다르면 이유, 같으면 "".
    question을 주면 질문 글에 이미 있는 값은 비교에서 뺀다: 의도한 답이 질문의 값을 되풀이했을 뿐인데
    다시 푼 답이 그 값을 안 쓰면 '값이 다름'으로 잡히던 오판 (12/24 Codex 30 다시 풀기 Q-20 '40석' · Q-28 '1년')."""
    if not expected.get("answerable"):
        return "모범 답이 문서에서 직접 근거를 못 찾음"
    basis = " ".join(
        [expected.get("answer", "")]
        + [
            p.get("quote", "")
            for p in expected.get("points", [])
            if p.get("verified", True)
        ]
    )
    have = extract_values(basis)
    asked = extract_values(question or "")
    miss = [
        v.text
        for v in extract_values(intended)
        if not any(same_value(v, h) for h in have)
        and not any(same_value(v, x) for x in asked)
    ]
    if miss:
        return "의도한 답의 값이 모범 답에 없음: " + ", ".join(miss)
    a, b = polarity(intended), polarity(expected.get("answer", ""))
    if a and b and a != b:
        return f"예/아니요가 반대 (의도 {a} · 모범 답 {b})"
    return ""


def vet(probe: dict, library, harness, k: int | None = None) -> str:
    """→ 버릴 이유 (통과면 ""). probe = make_probes(+ paraphrase) 결과 하나 {question, intended_answer, quote, chunkId, level?}.
    probe["overlap"] · probe["found_by"]에 잰 값을 남긴다 (리포트 · 기준선 비교용)."""
    q = probe["question"]
    word = standalone_issue(q)
    if word:
        return f"질문만으로 안 읽힘: '{word}'"
    probe["overlap"] = doc_overlap(q, probe.get("quote", ""))
    if probe.get("level", "L2") != "L0" and probe["overlap"] >= DOC_COPY:
        return f"문서 말 그대로 (인용과 겹침 {probe['overlap']})"
    k = k or harness.kq
    exp = harness.expected(q)  # 채점 때 다시 씀 (질문마다 한 번)
    target = probe.get("chunkId")
    verified = {
        p.get("chunkId") for p in exp.get("points", []) if p.get("verified", True)
    }
    if target in {h["chunk_id"] for h in library.hybrid(q, k)} | verified:
        probe["found_by"] = "basic"
    elif target in {h["chunk_id"] for h in library.iterative(q, k)}:
        probe["found_by"] = "widened"
    else:
        return f"넓혀 찾아도 근거 쪽({target})을 못 찾음"
    return answers_disagree(probe.get("intended_answer", ""), exp)
