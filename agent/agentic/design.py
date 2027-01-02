"""출제 설계서: 위키 주제 → 어떤 주제를 어떤 유형으로 물을지 (12/28 최종 구조 ②, LLM 없음).

왜: 문서 전문을 출제자에게 주면 앞쪽 · 눈에 띄는 절에 몰린다. 위키 주제를 고르게 돌며 유형을 정하면
    '무엇을 물었나'(주제 덮임)를 리포트에 적을 수 있다.

유형은 주제 문장의 종류로 정함 (그 주제로 낼 수 있는 유형만 후보):
    예외 문장 → 예외 판단 / 조건 문장 → 조건 적용 / 금액 · 비율 문장 → 계산 (조건도 있으면 가산), 표 행 인용이면 표 읽기 /
    금액 문장 둘 이상 → 비교 / 서로 다른 쪽 · 문서 → 근거 연결 / 금액 · 기한 → 전제 교정 / 어느 주제나 → 직접 확인 · 문서에 없음
고르기: 유형을 번갈아 돌며, 아직 안 쓴 분류의 주제 → 점수 높은 주제 순. 한 주제에서 최대 MAX_PER_TOPIC문항.
"""

from __future__ import annotations

import re

MIX = {  # 기본 20문항 (12/28 사이클 결과 반영: 새 유형 셋 포함)
    "직접 확인": 2,
    "조건 적용": 3,
    "예외 판단": 3,
    "근거 연결": 2,
    "계산": 2,
    "비교": 2,
    "표 읽기": 2,
    "전제 교정": 2,
    "문서에 없음": 2,
}
MAX_PER_TOPIC = 2
_NUM = re.compile(r"\d")


def candidates(topic: dict) -> dict[str, float]:
    """주제 하나로 낼 수 있는 유형 → 점수 (클수록 그 유형에 알맞음)."""
    st = topic["statements"]
    kinds = [s.get("kind", "") for s in st]
    money = [s for s in st if s.get("kind") == "금액 · 비율" and _NUM.search(s["text"])]
    out = {"직접 확인": 1.0, "문서에 없음": 0.5}
    if "예외" in kinds:
        out["예외 판단"] = 2.0 + kinds.count("예외") * 0.2
    if "조건" in kinds:
        out["조건 적용"] = 2.0 + kinds.count("조건") * 0.2
    if money:
        out["계산"] = 2.0 + (1.0 if "조건" in kinds else 0.0)
        if any("|" in s["quote"] for s in money):
            out["표 읽기"] = 2.5
    if len(money) >= 2:
        out["비교"] = 2.0 + 0.1 * len(money)
    pages = {(s["doc"], s["page"]) for s in st}
    if len(pages) >= 2:
        out["근거 연결"] = 1.5 + (1.0 if len(topic.get("docs", [])) >= 2 else 0.0)
    if money or "기한 · 기간" in kinds:
        out["전제 교정"] = 1.5
    if topic.get("tables"):  # 코드가 옮긴 표 (LLM 문장에 표 행이 없어도 후보)
        out["표 읽기"] = 2.5
    return out


def plan(wiki: dict, mix: dict[str, int] | None = None) -> dict:
    """→ {"rows": [{topic, title, category, doc, pages, type}], "coverage": {...}}.
    doc은 주제 문장이 가장 많은 문서, pages는 그 문서에서 주제 문장이 나온 쪽."""
    mix = dict(mix or MIX)
    # 위키 점검(wiki_lint)이 표시한 주장은 후보에서 뺌 (인용이 원문에 없음 · 인용과 다른 말)
    topics = [
        {**t, "statements": [s for s in t["statements"] if not s.get("lint")]}
        for t in wiki["topics"]
    ]
    topics = [t for t in topics if t["statements"]]
    for t in topics:
        at = {(s["doc"], s["page"]) for s in t["statements"]}
        t["tables"] = [b for b in wiki.get("tables", []) if (b["doc"], b["page"]) in at]
    cand = {t["id"]: candidates(t) for t in topics}
    used_cat: dict[str, int] = {}
    per_topic: dict[str, int] = {}
    rows = []
    left = {k: v for k, v in mix.items() if v > 0}
    while left:
        progressed = False
        for typ in list(left):
            pool = [
                t
                for t in topics
                if typ in cand[t["id"]]
                and per_topic.get(t["id"], 0) < MAX_PER_TOPIC
                # 같은 주제에서 같은 유형은 한 번만
                and not any(r["topic"] == t["id"] and r["type"] == typ for r in rows)
            ]
            if not pool:
                del left[typ]
                continue
            pool.sort(
                key=lambda t: (
                    used_cat.get(t["category"], 0),
                    per_topic.get(t["id"], 0),
                    -cand[t["id"]][typ],
                    t["id"],
                )
            )
            t = pool[0]
            by_doc: dict[str, set[int]] = {}
            for s in t["statements"]:
                by_doc.setdefault(s["doc"], set()).add(s["page"])
            doc = max(by_doc, key=lambda d: (len(by_doc[d]), d))
            rows.append(
                {
                    "topic": t["id"],
                    "title": t["title"],
                    "category": t["category"],
                    "doc": doc,
                    "pages": sorted(by_doc[doc]),
                    "type": typ,
                }
            )
            used_cat[t["category"]] = used_cat.get(t["category"], 0) + 1
            per_topic[t["id"]] = per_topic.get(t["id"], 0) + 1
            left[typ] -= 1
            if not left[typ]:
                del left[typ]
            progressed = True
        if not progressed:
            break
    cats = sorted({t["category"] for t in topics})
    covered = {r["topic"] for r in rows}
    return {
        "rows": rows,
        "coverage": {
            "topics": len(topics),
            "topicsUsed": len(covered),
            "categories": len(cats),
            "categoriesUsed": len({r["category"] for r in rows}),
            "missingCategories": [
                c for c in cats if c not in {r["category"] for r in rows}
            ],
            "shortfall": {
                k: v
                for k, v in mix.items()
                if v > sum(1 for r in rows if r["type"] == k)
            },
        },
    }


def by_topic(rows: list[dict]) -> list[dict]:
    """출제 호출 단위: 주제마다 {topic, doc, pages, types}."""
    out: dict[str, dict] = {}
    for r in rows:
        g = out.setdefault(
            r["topic"],
            {
                "topic": r["topic"],
                "title": r["title"],
                "doc": r["doc"],
                "pages": r["pages"],
                "types": [],
            },
        )
        g["types"].append(r["type"])
    return list(out.values())
