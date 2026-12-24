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
"""

from __future__ import annotations

import json
import re

from prompts import load

from agentic.author2 import (
    EV,
    RECHECK,
    RECHECK_FMT,
    TYPES,
    _locate,
    check,
    doc_block,
    recheck_verdict,
)
from agentic.llm import B, S, ask_json, obj, schema

PROMPTS = {
    "agent.find": "v1.2",  # v1.1: 반례(flip) · 함정 대상어 / v1.2: 반례 예시 바로잡음 (12/24 Astra 검토 2)
    "agent.write": "v1.1",  # v1.1: 반례로 질문 사실 정하기 · 인용마다 asked
    "agent.fix": "v1.1",  # v1.1: 반례를 같이 주고 고친 뒤에도 맞게 (12/24 Astra 검토 2)
    "agent.recheck": "v1.0",
}
FIND = load("agent.find", PROMPTS["agent.find"])
WRITE = load("agent.write", PROMPTS["agent.write"])
FIX = load("agent.fix", PROMPTS["agent.fix"])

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


def _recheck(doc: str, text: str, recs: list[dict], chat_check) -> None:
    """⑤ 다시 풀기 (v1.1과 같은 프롬프트 · 형식) → recs에 ok · why · flags · recheck를 채움."""
    if not recs:
        return
    lines = "\n".join(f"{i + 1}. {r['q']['question']}" for i, r in enumerate(recs))
    user = f'<document id="{doc}">\n{text}\n</document>\n<questions>\n{lines}\n</questions>'
    items = ask_json(chat_check, RECHECK, user, RECHECK_FMT).get("items", [])
    for i, r in enumerate(recs):
        if i >= len(items):
            r.update(ok=False, why="다시 풀기 답이 모자람")
            continue
        r["recheck"] = items[i]
        why, flags = recheck_verdict(r["q"], items[i])
        r["flags"] = flags
        r.update(ok=not why, why=why)


def _fixable(r: dict) -> bool:
    if r.get("q") is None or r["why"].startswith(
        ("다시 풀기 답이 모자람", "다시 풀어 보니 문서에 답이 있음")
    ):
        return False
    return (not r["ok"]) or any(f.startswith("다른 답 가능") for f in r["flags"])


def _problem(r: dict) -> str:
    rc = r.get("recheck") or {}
    parts = [r["why"]] if r["why"] else []
    if rc:
        parts.append(f"정답을 모르는 사람의 답: {rc.get('answer', '')}")
        if rc.get("other_answer"):
            parts.append(f"다른 답 가능: {rc['other_answer']}")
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
    doc: str, pages: list[dict], text: str, recs: list[dict], chat_fix, chat_check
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
            "problem": _problem(r),
            "flip": _flip_of(r),
        }
        for i, r in enumerate(recs)
    ]
    wanted = {e["page"] for r in recs for e in r["q"]["evidence"]} | {
        r["point"]["decoy_page"] for r in recs
    }
    user = (
        f'<pages doc="{doc}">\n{doc_block(near_pages(pages, wanted))}\n</pages>\n'
        f"<items>\n{json.dumps(items, ensure_ascii=False, indent=1)}\n</items>"
    )
    got = ask_json(chat_fix, FIX, user, FIX_FMT).get("items", [])
    keep = {
        id(r): {k: r.get(k) for k in ("q", "ok", "why", "flags", "recheck")}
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
        new = {k: new[k] for k in QFIELDS}
        new["type"] = r["q"]["type"]  # 유형은 안 바꿈
        r["fixedFrom"] = {
            "question": r["q"]["question"],
            "answer": r["q"]["answer"],
            "problem": _problem(r),
        }
        r["q"], r["flags"], r["recheck"] = new, [], None
        why = check(new, pages)
        r.update(ok=not why, why=why)
        if r["ok"]:
            again.append(r)
    _recheck(doc, text, again, chat_check)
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
) -> list[dict]:
    """문서 하나 → 지점 · 질문마다 {ok, doc, q, why, flags, point, clues, recheck?, fixedFrom?, spare?}.

    chats: {"find", "write", "recheck", "fix"} → chat (부품별 비용을 따로 세려고 나눔)
    all_pages: 등록 문서 전체 (함정 '문서에 없음' 확인용, 없으면 이 문서만)
    """
    if not types:
        return []
    text = doc_block(pages)
    want = ", ".join(f"{t} {types.count(t)}개" for t in dict.fromkeys(types))
    user = (
        f'<document id="{doc}">\n{text}\n</document>\n'
        f"<task>지점 {len(types) + SPARE}개: {want}, 그리고 예비 {SPARE}개(위 유형 중 아무거나)</task>"
    )
    points = ask_json(chats["find"], FIND, user, FIND_FMT).get("points", [])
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
    written = ask_json(chats["write"], WRITE, user, WRITE_FMT).get("questions", [])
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
            q = {k: w[k] for k in QFIELDS}
            q["type"] = r["point"]["type"]
            rec["q"] = q
            rec["why"] = check(q, pages)
            rec["ok"] = not rec["why"]
        made.append(rec)
    _recheck(doc, text, [r for r in made if r["ok"]], chats["recheck"])
    _fix(
        doc,
        pages,
        text,
        [r for r in made if _fixable(r)],
        chats["fix"],
        chats["recheck"],
    )
    select(made, types)
    return recs + made
