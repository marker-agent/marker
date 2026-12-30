"""출제 v1.2: Codex가 한 것처럼 단계를 나눠 만든다 (12/24 하윤 결정 "코덱스가 질문 낸 방식으로").

왜: v1.1(문서 전문 → 한 번에 질문 + 다시 풀기)은 공공 30 중 검사 통과 27, 하윤 검수 후 그대로 쓴 것 18.
같은 문서로 Codex는 30/30. 차이는 방법보다 일하는 방식이었다: Codex는 목차 → 절 고르기 → 주변 표 · 단서 읽기 →
코드로 검색 → 답 먼저 · 질문 나중 → 역검토 → 10개 고침. v1.1은 그걸 프롬프트 한 장에 적고 한 번에 하라고 했다.
하윤 검수에서 걸린 것도 대부분 '바로 옆을 다시 안 봄'(M-02 같은 표 다른 행의 연면적 · M-12 바로 아래 ※ 군 지역)과
'없다는 걸 확인 못 함'(함정 · 빠진 조건)이었다. 그래서 단계를 나누고, 모델이 약한 확인은 코드가 한다.

    ① 갈림 지점 찾기   agent.find   문서 전문 → 지점(rule · 조건 · 미끼 · 근거 인용, 함정은 빠진 속성 · 검색어). 예비 SPARE개 더
    ② 주변 확인        코드         지점 인용이 원문에 있나 · 근거 옆 단서(같은 표 다른 행 · ※ · 다만 · 제외)를 붙임 ·
                                    함정 검색어를 문서 전체에서 찾아 있으면 버림
    ③ 답 먼저, 질문    agent.write  지점이 있는 쪽 ±1만 + 지점 목록 → 지점마다 질문 (하윤 검수 규칙: 규정 값을 질문에
                                    미리 쓰지 않기 · 상황 먼저 묻는 말은 끝 · '바로' 같은 애매한 말 금지)
    ④ 코드 검사        v1.1 check   인용 · 질문만으로 읽히나 · 유형 모양
    ⑤ 다시 풀기        agent.recheck 문서 전문 + 질문만 (v1.1과 같음)
    ⑥ 고치기 한 번     agent.fix    ④에서 걸렸거나 ⑤에서 답이 다르거나 '다른 답 가능'이면 이유를 주고 고침 → ④ · ⑤ 다시.
                                    그래도 안 되면 버림 (함정이 문서에 있던 건 고치지 않고 버림)
    고르기             코드         유형별로 필요한 수만큼 (표시 없는 것 먼저), 남는 건 예비

비용 줄이기: ③ · ⑥은 문서 전문 대신 지점이 있는 쪽만, 호출은 문서마다 한 번씩 묶어서.

v1.3 (12/24 하윤 "한 번에 제대로"): 다시 풀기 비교(mini · Claude · Codex, v1.1 27 + Codex 30)에서 배운 것을 넣음
    - 다시 풀기는 출제와 다른 · 더 강한 모델로 (runtime recheck_model). mini는 출제자와 같은 오답을 따라 함(M-09 · M-14),
      강한 풀이자의 '답이 다름'은 두 묶음 8/8 진짜 문제
    - agent.recheck v1.1: 빠진 조건(missing_condition) · 단계 섞임(stage_mix)을 따로 받고, '다른 답 가능'은 좁힘
      (헛표시 대부분이 '만약 ~라면 예외' 가정). 셋 다 ⑥ 고치기로 보냄
    - agent.write v1.2: 한 질문 한 단계 · 부정 질문 네/아니요 · 질문 속 사실만으로 답이 나오나 마지막 확인
    - 코드 검사: 예/아니요 답이 첫머리와 뒷문장에서 어긋남(M-14 '아니요 … 안 해도 됩니다')
    - 최종 처리(disposition): 사용 · 사람 확인 · 제외 · 예비. 시험지에는 '사용'만 (사람 확인은 review로 따로)
    - 세 칸 유형(tags): hop(단일 홉 · 멀티홉) · skill(검사할 능력) · made(출제 방식)

v1.4 (12/28 하윤 "계산 비교 표읽기 유형 추가"): 보험 문서는 지급액 · 비율 · 표가 많아서 유형 셋을 더함
    - 계산: 질문은 사례 값만, 답은 숫자. 출제자가 식(formula)을 같이 내고 코드가 다시 계산해 답의 숫자와 맞춰 봄.
      식의 숫자는 질문 · 근거 원문에 있어야 함 (지어낸 숫자 금지)
    - 비교: 두 대상의 같은 속성. 근거 인용 둘 이상
    - 표 읽기: 행 × 열로 값 하나. 근거가 표가 있는 쪽이어야 하고 질문에 '표'를 쓰지 않음
"""

from __future__ import annotations

import ast
import json
import re
from decimal import Decimal

from judge.numbers import extract_values, same_value
from prompts import load

from agentic import intent_check, tables
from agentic.author2 import (
    EV,
    TYPES,
    _locate,
    check,
    doc_block,
    polarity,
    recheck_verdict,
)
from agentic.llm import Q_NO, B, S, ask_json, by_number, obj, schema

PROMPTS = {
    "agent.find": "v1.3",  # v1.1: 반례(flip) · 함정 대상어 / v1.2: 반례 예시 바로잡음 (12/24 Astra 검토 2) / v1.3: 계산 · 비교 · 표 읽기 (12/28)
    "agent.write": "v1.3",  # v1.1: 반례로 질문 사실 정하기 · 인용마다 asked / v1.2: 한 단계 · 부정 질문 · 조건만으로 답 (12/24) / v1.3: 계산 식 · 비교 · 표 읽기 모양 (12/28)
    "agent.fix": "v1.3",  # v1.1: 반례를 같이 주고 고친 뒤에도 맞게 (12/24 Astra 검토 2) / v1.2: 계산 식도 고침 (12/28) / v1.3: 답에는 물은 것만 (12/30)
    "agent.recheck": "v1.1",  # v1.1: 빠진 조건 · 단계 섞임 칸, 다른 답 가능 좁힘 (12/24 다시 풀기 비교)
}
FIND = load("agent.find", PROMPTS["agent.find"])
# 초점이 있을 때만 쓰는 지점 찾기 (12/28 최종 구조: 설계서 주제 · 추가 질문 신호). 초점이 없으면 위 FIND 그대로
FOCUS_PROMPT = ("agent.find", "v1.4")
FIND_FOCUS = load(*FOCUS_PROMPT)
WRITE = load("agent.write", PROMPTS["agent.write"])
FIX = load("agent.fix", PROMPTS["agent.fix"])
RECHECK3 = load("agent.recheck", PROMPTS["agent.recheck"])
RECHECK3_FMT = schema(
    "recheck",
    {
        "items": {
            "type": "array",
            "items": obj(
                {
                    "n": Q_NO,
                    "answer": S,
                    "in_doc": B,
                    "quote": S,
                    "missing_condition": S,
                    "stage_mix": S,
                    "other_answer": S,
                    "common_knowledge": B,
                }
            ),
        }
    },
)
# 의도 확인을 켰을 때만 쓰는 질문 쓰기 (12/29): v1.3 + intent 칸, v1.5: 묻지 않은 말은 extra로 (12/30). 끄면 위 WRITE 그대로
INTENT_PROMPT = ("agent.write", "v1.5")
WRITE_INTENT = load(*INTENT_PROMPT)
# 고치기로 보내는 표시 (사람 확인으로 남는 것도 이것들). 상식 확인은 '문서에 없음' 설계상 붙는 표시라 고치지 않음
FIXABLE_FLAGS = ("다른 답 가능", "조건 빠짐", "단계 섞임")

SPARE = 1  # 문서마다 예비 지점 수 (버려지면 이걸로 채움)
INT = {"type": "integer"}
ARR_S = {"type": "array", "items": S}
TYPE = {"type": "string", "enum": list(TYPES)}

# 반례: 조건 하나를 바꾸면 답이 어떻게 되나 (12/24 Astra: 30/30의 핵심은 CX-05처럼 2,999명 · 3,000명을 둘 다 따져 본 것,
# v1.1 검수의 M-09는 조건 하나가 빠져 의도한 답이 틀림)
FLIP = obj({"change": S, "after": S, "evidence": {"type": "array", "items": EV}})
FLIP_NEEDED = {"조건 적용", "예외 판단"}  # 이 유형은 반례가 없으면 버림
POINT = obj(
    {
        "type": TYPE,
        "rule": S,
        "conditions": ARR_S,
        "flip": FLIP,
        "decoy": S,
        "decoy_page": INT,
        "missing": S,
        "subject_terms": ARR_S,
        "search_terms": ARR_S,
        "evidence": {"type": "array", "items": EV},
    }
)
FIND_FMT = schema("points", {"points": {"type": "array", "items": POINT}})
# asked: 질문이 직접 묻는 답의 인용인지 (true만 채점 필수, 12/24 Astra: 인용 전부를 필수로 넣으면 m3.2.4 규칙과 어긋남)
EV_ASKED = obj({"page": INT, "quote": S, "asked": B})
QFIELDS = {
    "type": TYPE,
    "question": S,
    "scope": S,
    "answer": S,
    "evidence": {"type": "array", "items": EV_ASKED},
    "premise": S,
    "why_hard": S,
    "fixed": S,
    "common_knowledge": B,
    "formula": S,  # 계산 유형만: 답의 숫자를 내는 식 (코드가 다시 계산), 나머지는 ""
}
WRITE_FMT = schema(
    "written",
    {"questions": {"type": "array", "items": obj({"point": INT, **QFIELDS})}},
)
FIX_FMT = schema(
    "fixed", {"items": {"type": "array", "items": obj({**QFIELDS, "give_up": B})}}
)

# 근거 옆에서 답을 바꿀 수 있는 문장 표시 (M-12 '※ … 군 지역은 따르지 않을 수 있습니다')
CLUE = re.compile(
    r"※|다만|제외|않을 수|아니한|불구하고|한정|한하여|경우에는|경우만|예외|단서"
)
WINDOW = 600  # 근거 앞뒤 글자 수
TABLE_NEAR = 4  # 근거가 표 행이면 위아래 몇 행까지 (M-02 바로 위 행의 연면적 기준)
MOST_CLUES = 8
TERM_MIN = 3  # 함정 검색어 최소 글자 (공백 뺀 길이, 너무 짧으면 아무 데나 걸림)
TRAP_NEAR = 300  # 속성어(search_terms)가 대상어(subject_terms)에서 이 글자 안이면 '문서에 있을 수 있음' (공백 뺀 글자)


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


_START = re.compile(r"\s*(?:\d+\.\s|[①-⑳]|※|[￭•ㆍ·▪-]\s?|\|)")
_END = re.compile(r"(?:다|함|됨|것|음)\.$|\)\.$")
_SEP = re.compile(r"^\|[\s|:-]*\|$")  # 표 구분 줄 | --- | --- |


def _units(text: str) -> list[str]:
    """쪽 글 → 문장 · 표 행 · 항목 단위. PDF 줄바꿈은 문장 중간에도 있어서, 표 행 · 번호 · ※ · 글머리로 시작하거나
    앞 줄이 문장 끝(다. · ).)이면 새 단위, 아니면 앞 단위에 이어 붙임."""
    out: list[str] = []
    for line in text.splitlines():
        t = line.strip()
        if not t or _SEP.match(t):
            continue
        if (
            not out
            or t.startswith("|")
            or out[-1].startswith("|")
            or _START.match(t)
            or _END.search(out[-1])
        ):
            out.append(t)
        else:
            out[-1] += " " + t
    return out


def clues(evidence: list[dict], pages: list[dict]) -> list[dict]:
    """근거 문장 옆의 단서: 같은 표의 다른 행 + 앞뒤 WINDOW 글자 안의 ※ · 다만 · 제외 … 문장."""
    by = {p["page"]: p["text"] for p in pages}
    seen = {_norm(e["quote"]) for e in evidence}
    out: list[dict] = []

    def add(page: int, text: str, kind: str) -> bool:
        k = _norm(text)
        if len(k) < 8 or any(k in s or s in k for s in seen):
            return False
        seen.add(k)
        out.append({"page": page, "kind": kind, "text": text[:300]})
        return len(out) >= MOST_CLUES

    for e in evidence:
        units = _units(by.get(e["page"], ""))
        starts, n = [], 0
        for u in units:  # 단위마다 공백 뺀 글에서의 시작 위치
            starts.append(n)
            n += len(_norm(u))
        pos = "".join(_norm(u) for u in units).find(_norm(e["quote"])[:20])
        if pos < 0:
            continue
        at = max(i for i, st in enumerate(starts) if st <= pos)
        header = next((i for i, u in enumerate(units) if u.startswith("|")), None)
        if units[at].startswith("|"):
            for j in range(
                max(0, at - TABLE_NEAR), min(len(units), at + TABLE_NEAR + 1)
            ):
                if j in (at, header) or not units[j].startswith("|"):
                    continue
                if add(e["page"], units[j], "같은 표"):
                    return out
        for j, u in enumerate(units):
            if (
                abs(starts[j] - pos) <= WINDOW
                and not u.startswith("|")
                and CLUE.search(u)
            ):
                if add(e["page"], u, "단서"):
                    return out
    return out


def _terms(terms: list[str]) -> list[str]:
    return [t for t in terms if len(_norm(t)) >= TERM_MIN]


def trap_hits(
    subjects: list[str], terms: list[str], pages: list[dict]
) -> tuple[list[dict], list[dict]]:
    """함정 확인 (공백 무시) → (hits, loose).

    hits: 속성어가 대상어 TRAP_NEAR 글자 안에 나옴 → 답이 문서에 있을 수 있으니 버림.
    loose: 속성어만 다른 맥락에 나옴 → 버리지 않고 사람이 보게 남김 (12/24 Astra: CX-15처럼 다른 문의 전화번호가
    문서에 있다고 '전화번호' 질문을 버리면 안 됨). pages는 등록된 문서 전체 (봇은 모든 문서를 가짐)."""
    hits, loose = [], []
    subs = [_norm(t) for t in _terms(subjects)]

    def where(word: str, text: str) -> list[int]:
        return [m.start() for m in re.finditer(re.escape(word), text)]

    for term in _terms(terms):
        k = _norm(term)
        first_loose = None
        for p in pages:
            t = _norm(p["text"])
            at = where(k, t)
            if not at:
                continue
            anchors = [j for sub in subs for j in where(sub, t)]
            near = [i for i in at if any(abs(j - i) <= TRAP_NEAR for j in anchors)]
            i = (near or at)[0]
            row = {
                "term": term,
                "doc": p.get("doc_id", ""),
                "page": p["page"],
                "near": t[max(0, i - 40) : i + 60],
            }
            if near:
                hits.append(row)
                break
            first_loose = first_loose or row
        else:
            if first_loose:
                loose.append(first_loose)
    return hits, loose


def check_flip(p: dict, pages: list[dict]) -> str:
    """반례 확인 → 버릴 이유 ("" 이면 통과). 반례 인용은 원문에 있어야 하고, 조건 · 예외 유형은 반례가 꼭 있어야 함."""
    f = p.get("flip") or {}
    if not (f.get("change") or "").strip():
        return (
            "반례 없음 (조건을 바꾼 결과를 못 적음)" if p["type"] in FLIP_NEEDED else ""
        )
    if not (f.get("after") or "").strip():
        return "반례의 바뀐 결과가 비어 있음"
    for e in f.get("evidence") or []:
        found = _locate(e["quote"], e["page"], pages)
        if found is None:
            return f"반례 인용이 원문에 없음: {e['quote'][:60]}"
        e["page"] = found["page"]
    return ""


def prepare(
    points: list[dict], pages: list[dict], all_pages: list[dict] | None = None
) -> list[dict]:
    """② 주변 확인 → 지점마다 {point, why, clues, hits, loose}. why가 있으면 질문을 만들지 않음.
    all_pages: 함정을 찾을 등록 문서 전체 (없으면 이 문서만)."""
    out = []
    for p in points:
        r = {"point": p, "why": "", "clues": [], "hits": [], "loose": []}
        if p["type"] == "문서에 없음":
            if not _terms(p.get("search_terms") or []) or not _terms(
                p.get("subject_terms") or []
            ):
                r["why"] = "함정 검색어가 없어 '문서에 없음'을 확인 못 함"
            else:
                r["hits"], r["loose"] = trap_hits(
                    p["subject_terms"], p["search_terms"], all_pages or pages
                )
                if r["hits"]:
                    h = r["hits"][0]
                    r["why"] = (
                        f"함정 검색어가 대상 근처에 있음: '{h['term']}' ({h['doc']} 쪽 {h['page']})"
                    )
        elif not p["evidence"]:
            r["why"] = "지점에 근거 인용이 없음"
        else:
            for e in p["evidence"]:
                found = _locate(e["quote"], e["page"], pages)
                if found is None:
                    r["why"] = f"지점 인용이 원문에 없음: {e['quote'][:60]}"
                    break
                e["page"] = found["page"]
            if not r["why"]:
                r["why"] = check_flip(p, pages)
            if not r["why"]:
                r["clues"] = clues(p["evidence"], pages)
        out.append(r)
    return out


def near_pages(pages: list[dict], wanted: set[int], around: int = 1) -> list[dict]:
    """쪽 번호 ±around만 (③ · ⑥은 문서 전문 대신 이것만 보여 줌)."""
    keep = {n + d for n in wanted if n > 0 for d in range(-around, around + 1)}
    return [p for p in pages if p["page"] in keep]


def _point_card(i: int, r: dict) -> dict:
    p = r["point"]
    card = {
        "point": i,
        "type": p["type"],
        "rule": p["rule"],
        "conditions": p["conditions"],
        "clues": [f"[쪽 {c['page']} · {c['kind']}] {c['text']}" for c in r["clues"]],
        "decoy": f"{p['decoy']} (쪽 {p['decoy_page']})" if p["decoy"] else "",
        "evidence": p["evidence"],
    }
    f = p.get("flip") or {}
    if (f.get("change") or "").strip():
        card["flip"] = {
            "change": f["change"],
            "after": f["after"],
            "evidence": f.get("evidence") or [],
        }
    if p["type"] == "문서에 없음":
        card["missing"] = p["missing"]
    return card


def _write_fmt(intents: bool) -> dict:
    if not intents:
        return WRITE_FMT
    intent = {"type": "string", "enum": list(intent_check.INTENTS)}
    item = obj({"point": INT, **QFIELDS, "intent": intent, "extra": S})
    return schema("written", {"questions": {"type": "array", "items": item}})


def _recheck(doc: str, text: str, recs: list[dict], chat_check) -> None:
    """⑤ 다시 풀기 (agent.recheck v1.1) → recs에 ok · why · flags · recheck를 채움."""
    if not recs:
        return
    lines = "\n".join(f"{i + 1}. {r['q']['question']}" for i, r in enumerate(recs))
    user = f'<document id="{doc}">\n{text}\n</document>\n<questions>\n{lines}\n</questions>'
    items = ask_json(chat_check, RECHECK3, user, RECHECK3_FMT).get("items", [])
    for r, rc in zip(recs, by_number(items, len(recs))):
        if rc is None:
            r.update(ok=False, why="다시 풀기 답이 모자람")
            continue
        r["recheck"] = rc
        why, flags = recheck3_verdict(r["q"], rc)
        r["flags"] = flags
        r.update(ok=not why, why=why)


def value_conflict(intended: str, answer: str, question: str = "") -> str:
    """다시 푼 답이 의도한 답과 같은 단위의 '다른 값'을 말했으면 그 짝 (예: '30일 → 14일'), 아니면 "".
    의도한 답의 값을 말하지 않은 것만으로는 다르다고 보지 않음 (12/24: 값이 빠져서 붙은 '답이 다름' 4번이 모두 헛표시 —
    Codex 30 Q-20 '50석 미만' · Q-28 '3회 이상'처럼 설명용 문서 값. 진짜 4개는 전부 예/아니요 차이)."""
    want, got = extract_values(intended or ""), extract_values(answer or "")
    # 다시 푼 답이 질문 속 사실을 되풀이한 값도 빼고 봄 (12/27 R-36: '49층이어도 특급' vs 의도 '50층 미만이어도')
    asked = extract_values(question or "")
    got_new = [r for r in got if not any(same_value(r, a) for a in asked)]
    # 다시 푼 답이 이미 말한 의도 값은 빼고 (계산 중간값 '8개 중 6개'와 맞대지 않게), 빠진 의도 값만 봄
    lost = [w for w in want if not any(same_value(w, x) for x in got)]
    for r in got_new:
        if not r.unit or any(same_value(r, w) for w in want):
            continue
        for w in lost:
            if w.unit == r.unit and w.amount != r.amount:
                return f"{w.text} → {r.text}"
    return ""


def recheck3_verdict(q: dict, rc: dict) -> tuple[str, list[str]]:
    """v1.0 판정(recheck_verdict) + 빠진 조건 · 단계 섞임 표시. 문서에 없음 문항엔 두 칸을 보지 않음.
    값 비교는 value_conflict로 바꿈 (다른 값을 말했을 때만 '답이 다름')."""
    why, flags = recheck_verdict(q, rc)
    if why.startswith("다시 풀기와 다름: 예/아니요가 반대"):
        # vet.answers_disagree는 예전 예/아니요 판정('할 수 있습니다'를 예로 읽음)이라 첫머리만 읽는 판정으로 다시 봄
        # (12/24 Codex 30 Q-28: 의도한 답에 네/아니요가 없는데 '지정할 수 있습니다'를 예로 읽음)
        a, b = polarity(q.get("answer", "")), polarity(rc.get("answer", ""))
        why = (
            f"다시 풀기와 다름: 예/아니요가 다름 (의도 {a}, 다시 풀기 {b})"
            if a and b and a != b
            else ""
        )
    if why.startswith("다시 풀기와 다름: 의도한 답의 값이"):
        c = value_conflict(
            q.get("answer", ""),
            rc.get("answer", ""),
            "" if q.get("type") == "전제 교정" else q.get("question", ""),
        )
        if c:
            why = f"다시 풀기와 다름: 값이 다름 ({c})"
        else:
            a, b = polarity(q.get("answer", "")), polarity(rc.get("answer", ""))
            why = (
                f"다시 풀기와 다름: 예/아니요가 다름 (의도 {a}, 다시 풀기 {b})"
                if a and b and a != b
                else ""
            )
    if q.get("type") != "문서에 없음":
        if (rc.get("missing_condition") or "").strip():
            flags.append("조건 빠짐: " + rc["missing_condition"].strip()[:120])
        if (rc.get("stage_mix") or "").strip():
            flags.append("단계 섞임: " + rc["stage_mix"].strip()[:120])
    return why, flags


# 예/아니요 첫머리와 뒷문장이 어긋남: "아니요 … 안 해도 됩니다" (M-14) · "네 … 할 수 없습니다"
_NO_HEAD = re.compile(r"^\s*(?:아니요|아니오|아뇨|아닙니다)")
_YES_HEAD = re.compile(r"^\s*(?:네|예)(?:[,.!\s]|$)")
_FREE = re.compile(
    r"(?:않아도|안 해도|없어도|안 내도|안 받아도) ?(?:됩니다|돼요|됨|된다)"
)
_FREE_Q = re.compile(
    r"(?:않아도|안 해도|없어도|안 내도|안 받아도) ?(?:되나요|돼요|될까요|되죠|되는지|됩니까)"
)
_CANT = re.compile(r"할 수 없|안 됩니다|불가능합니다|해서는 안")


def answer_contradicts(q: dict) -> str:
    """④ 코드 검사에 더함: 부정으로 물은 예/아니요 질문에서 답 첫머리와 내용이 어긋나면 이유."""
    a = q.get("answer") or ""
    if (
        _NO_HEAD.search(a)
        and _FREE.search(a)
        and _FREE_Q.search(q.get("question") or "")
    ):
        return "답 앞뒤 모순: '안 해도 되나요?'에 '아니요 … 안 해도 됨'"
    if (
        _YES_HEAD.search(a)
        and _CANT.search(a)
        and not _CANT.search(q.get("question") or "")
    ):
        return "답 앞뒤 모순: '네'로 시작하고 '할 수 없음'"
    return ""


_CALL_OK = {"round"}
_SMALL = {Decimal(x) for x in ("0", "1", "2", "10", "12", "100", "1000", "10000")}


def safe_eval(formula: str) -> Decimal:
    """숫자와 + - * / ( ) round()만 있는 식을 계산 (그 밖이 있으면 ValueError)."""

    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return Decimal(str(n.value))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)):
            v = go(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp) and isinstance(
            n.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)
        ):
            a, b = go(n.left), go(n.right)
            if isinstance(n.op, ast.Add):
                return a + b
            if isinstance(n.op, ast.Sub):
                return a - b
            if isinstance(n.op, ast.Mult):
                return a * b
            return a / b
        if (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in _CALL_OK
            and not n.keywords
            and 1 <= len(n.args) <= 2
        ):
            v = go(n.args[0])
            nd = int(go(n.args[1])) if len(n.args) == 2 else 0
            # 원 미만 반올림: 사사오입 (파이썬 round의 짝수 반올림이 아님)
            return v.quantize(Decimal(1).scaleb(-nd), rounding="ROUND_HALF_UP")
        raise ValueError("허용되지 않는 식")

    return go(ast.parse(formula.replace(",", ""), mode="eval"))


def _nums(text: str) -> set[Decimal]:
    """글 속 숫자: 단위를 푼 값(500만원 → 5000000)과 적힌 숫자 그대로(500) 둘 다."""
    out = set()
    for v in extract_values(text):
        out.add(v.amount)
        raw = re.sub(r"[^\d.]", "", v.text.split("만")[0].split("억")[0])
        if raw.replace(".", "", 1).isdigit():
            out.add(Decimal(raw))
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text):
        out.add(Decimal(m.group(0).replace(",", "")))
    return out


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= max(Decimal("0.5"), abs(b) * Decimal("0.0001"))


def calc_issue(q: dict) -> str:
    """계산 유형: 식이 있나 · 계산되나 · 답 숫자와 같나 · 식의 숫자가 질문이나 근거에 있나."""
    f = (q.get("formula") or "").strip()
    if not f:
        return "계산인데 식(formula)이 없음"
    try:
        got = safe_eval(f)
    except (ValueError, SyntaxError, ZeroDivisionError, ArithmeticError):
        return f"계산 식을 못 읽음: {f[:60]}"
    if not any(_close(got, v) for v in _nums(q.get("answer") or "")):
        return f"식 결과 {got.normalize():f}가 답의 숫자와 다름"
    seen = _nums(q.get("question") or "")
    for e in q.get("evidence") or []:
        seen |= _nums(e.get("quote") or "")
    for node in ast.walk(ast.parse(f.replace(",", ""), mode="eval")):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            n = Decimal(str(node.value))
            if n in _SMALL or any(_close(n, s) for s in seen):
                continue
            if any(_close(n * 100, s) for s in seen):  # 10% → 0.1
                continue
            if any(_close(1 - n, s / 100) for s in seen):  # 10% 할인 → 0.9
                continue
            return f"식의 숫자 {n.normalize():f}가 질문 · 근거에 없음"
    return ""


def type_issue(q: dict, pages: list[dict]) -> str:
    """v1.4 유형 모양 (계산 · 비교 · 표 읽기)."""
    t = q.get("type")
    if t == "계산":
        return calc_issue(q)
    if t == "비교" and len({e["quote"].strip() for e in q.get("evidence") or []}) < 2:
        return "비교인데 근거가 하나뿐"
    if t == "표 읽기":
        if "표" in re.sub(
            r"표시|대표|발표|공표|표준|표기|표현", "", q.get("question") or ""
        ):
            return "표 읽기인데 질문에 '표'가 있음"
        by = {p["page"]: p for p in pages}
        if not any(
            "[표]" in (by.get(e.get("page")) or {}).get("text", "")
            or "|" in (e.get("quote") or "")
            for e in q.get("evidence") or []
        ):
            return "표 읽기인데 근거 쪽에 표가 없음"
    return ""


def _check3(q: dict, pages: list[dict]) -> str:
    return (
        check(q, pages)
        or answer_contradicts(q)
        or type_issue(q, pages)
        or tables.issue(q, pages)
    )


def _fixable(r: dict) -> bool:
    if r.get("q") is None or r["why"].startswith(
        ("다시 풀기 답이 모자람", "다시 풀어 보니 문서에 답이 있음", intent_check.SHORT)
    ):
        return False
    return (not r["ok"]) or any(f.startswith(FIXABLE_FLAGS) for f in r["flags"])


def _problem(r: dict) -> str:
    rc = r.get("recheck") or {}
    parts = [r["why"]] if r["why"] else []
    if rc:
        parts.append(f"정답을 모르는 사람의 답: {rc.get('answer', '')}")
        for k, name in (
            ("missing_condition", "질문에 빠진 조건"),
            ("stage_mix", "단계 섞임"),
            ("other_answer", "다른 답 가능"),
        ):
            if (rc.get(k) or "").strip():
                parts.append(f"{name}: {rc[k]}")
    elif r["why"].startswith("답 앞뒤 모순"):
        parts.append(
            "예/아니요는 질문 말 그대로에 대한 답 ('안 해도 되나요?'에 안 해도 되면 '네')"
        )
    return " / ".join(parts)


def _flip_of(r: dict) -> dict | None:
    """고치기에 넘길 반례 (없으면 None). 12/24 Astra 검토 2: 고치기 입력에 반례가 빠져 고친 뒤 반례가 맞는지 몰랐음."""
    f = (r.get("point") or {}).get("flip") or {}
    if not (f.get("change") or "").strip():
        return None
    return {
        "change": f["change"],
        "after": f.get("after", ""),
        "evidence": f.get("evidence") or [],
    }


def _fix(
    doc: str,
    pages: list[dict],
    text: str,
    recs: list[dict],
    chat_fix,
    chat_check,
    chat_intent=None,
) -> None:
    """⑥ 고치기 한 번 → ④ · ⑤ 다시. 고친 질문이 들어가고 원래 질문은 fixedFrom에."""
    if not recs:
        return
    items = [
        {
            "item": i + 1,
            "type": r["q"]["type"],
            "question": r["q"]["question"],
            "answer": r["q"]["answer"],
            "evidence": r["q"]["evidence"],
            "formula": r["q"].get("formula", ""),
            "problem": _problem(r),
            "flip": _flip_of(r),
        }
        for i, r in enumerate(recs)
    ]
    wanted = {e["page"] for r in recs for e in r["q"]["evidence"]} | {
        r["point"]["decoy_page"] for r in recs
    }
    # 지점이 본 곳도 (다중홉이 안 된다고 돌아온 문항이 다른 곳의 조건을 다시 쓸 수 있게)
    wanted |= {e["page"] for r in recs for e in r["point"].get("evidence") or []}
    user = (
        f'<pages doc="{doc}">\n{doc_block(near_pages(pages, wanted))}\n</pages>\n'
        f"<items>\n{json.dumps(items, ensure_ascii=False, indent=1)}\n</items>"
    )
    got = ask_json(chat_fix, FIX, user, FIX_FMT).get("items", [])
    keep = {
        id(r): {
            k: r.get(k) for k in ("q", "ok", "why", "flags", "recheck", "intentCheck")
        }
        for r in recs
    }
    again = []
    for i, r in enumerate(recs):
        new = got[i] if i < len(got) else None
        if new is None or new.get("give_up"):
            r["fixTried"] = "고치기 포기" if new else "고친 답이 모자람"
            if not r["ok"]:
                r["why"] = f"{r['fixTried']} ({r['why']})"
            continue
        new = {k: new.get(k, "") if k == "formula" else new[k] for k in QFIELDS}
        new["type"] = r["q"]["type"]  # 유형은 안 바꿈
        if "intent" in r["q"]:
            new["intent"] = r["q"]["intent"]  # 의도도 안 바꿈 (바꿔서 통과시키지 않게)
        r["fixedFrom"] = {
            "question": r["q"]["question"],
            "answer": r["q"]["answer"],
            "problem": _problem(r),
        }
        r["q"], r["flags"], r["recheck"] = new, [], None
        why = _check3(new, pages)
        r.update(ok=not why, why=why)
        if r["ok"]:
            again.append(r)
    _recheck(doc, text, again, chat_check)
    if chat_intent:
        intent_check.apply([r for r in again if r["ok"]], pages, chat_intent)
    for r in recs:
        if "fixedFrom" not in r or r["ok"]:
            continue
        old = keep[id(r)]
        if old[
            "ok"
        ]:  # '다른 답 가능' 표시만 있던 통과 질문은 고친 게 안 되면 원래대로 (표시는 사람이 봄)
            r["fixTried"] = "고친 뒤 실패해 원래 질문으로: " + r["why"]
            r.update(old)
            del r["fixedFrom"]
        else:
            r["why"] = "고친 뒤에도: " + r["why"]


def select(recs: list[dict], types: list[str]) -> None:
    """유형별로 필요한 수만큼 고르기 (표시 없는 것 먼저). 남는 통과 질문은 예비(spare)로 빼 둠."""
    ok = sorted((r for r in recs if r["ok"]), key=lambda r: bool(r["flags"]))
    chosen: list[dict] = []
    need = list(types)
    for t in list(need):
        r = next((r for r in ok if r["q"]["type"] == t and r not in chosen), None)
        if r:
            chosen.append(r)
            need.remove(t)
    for t in need:  # 유형이 모자라면 다른 유형 통과 질문으로 채움 (수를 맞춤)
        r = next((r for r in ok if r not in chosen), None)
        if r:
            # 12/24 Astra 검토 2: 같은 유형 비교에선 이건 미달로 세야 함 → 표시를 남김
            r["filledFor"] = t
            chosen.append(r)
    for r in ok:
        if r not in chosen:
            r.update(ok=False, spare=True, why="예비 (안 씀)")


def author_doc(
    doc: str,
    pages: list[dict],
    types: list[str],
    chats: dict,
    all_pages: list[dict] | None = None,
    focus: str = "",
    intents: bool = False,
) -> list[dict]:
    """문서 하나 → 지점 · 질문마다 {ok, doc, q, why, flags, point, clues, recheck?, fixedFrom?, spare?}.

    intents: 질문마다 의도(단일 확인 · 다중홉)를 붙이고 진짜인지 확인, 다르면 고치기로 (chats["intent"], 없으면 recheck)
    chats: {"find", "write", "recheck", "fix"} → chat (부품별 비용을 따로 세려고 나눔)
    all_pages: 등록 문서 전체 (함정 '문서에 없음' 확인용, 없으면 이 문서만)
    focus: 이 안에서만 지점을 고름 (위키 주제의 주장 목록 · 틀린 질문과 정답 근거). 있으면 find v1.4
    """
    if not types:
        return []
    text = doc_block(pages)
    want = ", ".join(f"{t} {types.count(t)}개" for t in dict.fromkeys(types))
    user = (
        f'<document id="{doc}">\n{text}\n</document>\n'
        f"<task>지점 {len(types) + SPARE}개: {want}, 그리고 예비 {SPARE}개(위 유형 중 아무거나)</task>"
    )
    if focus.strip():
        user += f"\n<focus>\n{focus.strip()}\n</focus>"
    points = ask_json(
        chats["find"], FIND_FOCUS if focus.strip() else FIND, user, FIND_FMT
    ).get("points", [])
    prepared = prepare(points, pages, all_pages)
    recs = [
        {
            "ok": False,
            "doc": doc,
            "q": None,
            "why": r["why"],
            "flags": [],
            "point": r["point"],
            "clues": [],
            "hits": r["hits"],
            "loose": r["loose"],
        }
        for r in prepared
        if r["why"]
    ]
    live = [r for r in prepared if not r["why"]]
    if not live:
        return recs
    cards = [_point_card(i + 1, r) for i, r in enumerate(live)]
    wanted = {e["page"] for r in live for e in r["point"]["evidence"]} | {
        r["point"]["decoy_page"] for r in live
    }
    user = (
        f'<pages doc="{doc}">\n{doc_block(near_pages(pages, wanted))}\n</pages>\n'
        f"<points>\n{json.dumps(cards, ensure_ascii=False, indent=1)}\n</points>"
    )
    written = ask_json(
        chats["write"], WRITE_INTENT if intents else WRITE, user, _write_fmt(intents)
    ).get("questions", [])
    # 지점 번호로만 짝지음 (12/24 Astra: 예전엔 번호가 없으면 순서로 채워서, 2번 질문만 오면 1번에도 같은 질문을 쓰고
    # 유형만 1번 것으로 덮었음). 번호가 겹치면 어느 쪽이 맞는지 모르니 둘 다 버림
    by_point: dict[int, dict] = {}
    twice: set[int] = set()
    for w in written:
        n = w.get("point")
        if n in by_point:
            twice.add(n)
        by_point[n] = w
    made = []
    for i, r in enumerate(live, 1):
        w = None if i in twice else by_point.get(i)
        rec = {
            "ok": False,
            "doc": doc,
            "q": None,
            "why": "",
            "flags": [],
            "point": r["point"],
            "clues": r["clues"],
            "hits": [],
            "loose": r["loose"],
        }
        if w is None:
            rec["why"] = "질문 번호가 겹침" if i in twice else "질문을 안 씀"
        else:
            q = {k: w.get(k, "") if k == "formula" else w[k] for k in QFIELDS}
            q["type"] = r["point"]["type"]
            if intents:  # 근거 연결은 출제 설계가 정한 다중홉
                q["intent"] = (
                    "다중홉"
                    if q["type"] == "근거 연결"
                    else w.get("intent") or "단일 확인"
                )
            rec["q"] = q
            rec["why"] = _check3(q, pages)
            rec["ok"] = not rec["why"]
        made.append(rec)
    _recheck(doc, text, [r for r in made if r["ok"]], chats["recheck"])
    chat_intent = (chats.get("intent") or chats["recheck"]) if intents else None
    if chat_intent:
        intent_check.apply([r for r in made if r["ok"]], pages, chat_intent)
    _fix(
        doc,
        pages,
        text,
        [r for r in made if _fixable(r)],
        chats["fix"],
        chats["recheck"],
        chat_intent,
    )
    select(made, types)
    for r in recs + made:
        finalize(r)
    return recs + made


# 세 칸 유형 (12/24 하윤 · 상담 정리): 지금 6유형은 축이 섞여 있어서 나눠 적음. 전제 교정 · 문서에 없음도 검사할 능력
SKILL = {
    "직접 확인": "기본 규칙",
    "조건 적용": "조건 적용",
    "예외 판단": "예외 적용",
    "근거 연결": "규칙 연결",
    "전제 교정": "전제 교정",
    "문서에 없음": "지어냄 확인",
    "계산": "계산",
    "비교": "비교",
    "표 읽기": "표 읽기",
}


def tags(r: dict) -> dict:
    """{hop, skill, made}. hop은 근거 연결이거나 질문이 직접 묻는(asked) 인용이 서로 다른 쪽 2곳 이상이면 멀티홉.
    조건 적용인데 반례가 경계값(숫자)을 바꾸면 skill은 경계값."""
    q = r.get("q") or {}
    t = q.get("type") or (r.get("point") or {}).get("type") or ""
    asked = {
        (e.get("page"), e.get("quote"))
        for e in q.get("evidence") or []
        if e.get("asked", True)
    }
    multi = t == "근거 연결" or len({p for p, _ in asked}) >= 2
    if q.get("intent"):  # 의도 확인을 켠 출제는 확인한 의도를 따름
        multi = q["intent"] == "다중홉"
    skill = SKILL.get(t, t)
    flip = ((r.get("point") or {}).get("flip") or {}).get("change") or ""
    if t == "조건 적용" and re.search(r"\d", flip):
        skill = "경계값"
    return {
        "hop": "멀티홉" if multi else "단일 홉",
        "skill": skill,
        "made": "독립 문항",
    }


def finalize(r: dict) -> None:
    """최종 처리: 사용 · 사람 확인(통과했지만 질문 쪽 표시가 남음) · 제외 · 예비. 수정 후 재검수는 ⑥에서 이미 한 번 함
    (fixedFrom이 있으면 고쳐서 다시 통과한 것). '상식 답 가능'은 봇 채점 때 지어냄 확인용 표시라 질문은 사용
    (12/23 하윤 결정: 상식 답 함정은 지어냄으로 채점 + 확인 표시)."""
    if r.get("spare"):
        r["disposition"] = "예비"
    elif not r["ok"]:
        r["disposition"] = "제외"
    elif any(f.startswith(FIXABLE_FLAGS) for f in r["flags"]):
        r["disposition"] = "사람 확인"
    else:
        r["disposition"] = "사용"
    r["tags"] = tags(r)
