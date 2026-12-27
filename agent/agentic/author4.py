"""출제 실험: 결정표 방식 (12/27 하윤 "코드로 거르고 질문은 LLM이, 결정표도. 아스트라가 질문 구성했을 때처럼").

Codex(Astra) 30/30 방법(METHOD.md)을 단계로 나눈 것:
    ① 결정표        agent.table      문서 전문 → 규칙마다 누가 · 조건 · 결론 + 조건마다 경계 양쪽 사실(fact_yes · fact_no)과
                                     바뀐 결론(flip_outcome) + 예외 + 미끼. 모두 원문 인용과 함께
    ② 거르기        코드             인용이 원문에 있나 · 경계 양쪽 사실이 기준값(이상 · 초과 · 이하 · 미만)과 맞나 ·
                                     바뀐 결론에 인용이 있나 (없으면 그 경계 문항은 안 만듦 — 짐작한 답 금지)
    ③ 경우 만들기   코드             기본(조건 다 충족) · 경계(조건 하나만 fact_no) · 예외(예외 사실 추가) ·
                                     되묻기(답을 가르는 조건 하나를 아예 뺌). 문항마다 넣을 사실 · 뺄 조건을 코드가 정함
    ④ 질문 쓰기     agent.tablewrite 정해 준 사실만 일상어로, 규정 값은 묻고, 답은 결론으로만
    ⑤ 검사          코드             v1.1 검사 + 답 앞뒤 모순 + 경계 · 예외 사실의 값이 질문에 있나 / 되묻기는 뺀 조건 값이 없나
    ⑥ 다시 풀기     agent.recheck v1.1 (강한 모델, 정답 가림). 되묻기 문항은 '조건 빠짐'이 나와야 성공
같은 규칙에서 나온 문항은 rule id로 묶음 (기본 · 경계를 둘 다 맞혀야 규칙을 아는 것 — 짝 채점용).
"""

from __future__ import annotations

import json

from judge.numbers import extract_values
from prompts import load

from agentic.author2 import _locate, check, doc_block
from agentic.author3 import (
    RECHECK3,
    RECHECK3_FMT,
    answer_contradicts,
    finalize,
    near_pages,
    recheck3_verdict,
)
from agentic.llm import B, S, ask_json, obj, schema

PROMPTS = {"agent.table": "v1.0", "agent.tablewrite": "v1.1", "agent.recheck": "v1.1"}
TABLE = load("agent.table", PROMPTS["agent.table"])
TWRITE = load("agent.tablewrite", PROMPTS["agent.tablewrite"])

INT = {"type": "integer"}
OUT = obj({"text": S, "quote": S, "page": INT})
COND = obj(
    {
        "name": S,
        "value": S,
        "fact_yes": S,
        "fact_no": S,
        "flip_outcome": OUT,
        "quote": S,
        "page": INT,
    }
)
EXC = obj({"name": S, "fact": S, "outcome": OUT, "quote": S, "page": INT})
RULE = obj(
    {
        "keyword": S,
        "who": S,
        "outcome": OUT,
        "conditions": {"type": "array", "items": COND},
        "exceptions": {"type": "array", "items": EXC},
        "decoys": {"type": "array", "items": OUT},
    }
)
TABLE_FMT = schema("table", {"rules": {"type": "array", "items": RULE}})
EV_ASKED = obj({"page": INT, "quote": S, "asked": B})
WRITE4_FMT = schema(
    "written4",
    {
        "questions": {
            "type": "array",
            "items": obj(
                {
                    "variant": INT,
                    "question": S,
                    "answer": S,
                    "evidence": {"type": "array", "items": EV_ASKED},
                    "why_hard": S,
                }
            ),
        }
    },
)

KIND_TYPE = {
    "기본": "조건 적용",
    "경계": "조건 적용",
    "예외": "예외 판단",
    "되묻기": "되묻기",
}
PER_RULE = 4  # 규칙마다 최대 문항 (기본 · 경계 · 예외 · 되묻기 하나씩)
PER_DOC = 10  # 문서마다 (규칙마다 돌아가며 골라 한 규칙에 몰리지 않게)

# ---------- ② 거르기 ----------

_OP = [
    ("초과", ">"),
    ("미만", "<"),
    ("이상", ">="),
    ("이하", "<="),
    ("넘", ">"),
    ("이내", "<="),
]


def _threshold(value: str):
    """'3천 명 이상' → (3000, '명', '>=') · 숫자 기준이 아니면 None."""
    vs = extract_values(value or "")
    if len(vs) != 1:
        return None
    op = next((o for w, o in _OP if w in value), None)
    return (vs[0].amount, vs[0].unit, op) if op else None


def _meets(amount, th) -> bool:
    t, _, op = th
    return {
        ">=": amount >= t,
        ">": amount > t,
        "<=": amount <= t,
        "<": amount < t,
    }[op]


def boundary_issue(cond: dict) -> str:
    """경계 양쪽 사실이 기준값과 맞나 (Codex CX-05처럼 2,999 · 3,000을 코드로 확인). 숫자 기준이 아니면 "" (못 봄)."""
    th = _threshold(cond.get("value", ""))
    if th is None:
        return ""

    def amt(text):
        vs = [
            v
            for v in extract_values(text or "")
            if not th[1] or not v.unit or v.unit == th[1]
        ]
        return vs[0].amount if vs else None

    y, n = amt(cond.get("fact_yes")), amt(cond.get("fact_no"))
    if y is None or n is None:
        return "경계 사실에 기준과 같은 단위의 값이 없음"
    if not _meets(y, th):
        return f"fact_yes가 기준을 못 맞춤 ({cond['fact_yes']} vs {cond['value']})"
    if _meets(n, th):
        return f"fact_no가 기준을 맞춤 ({cond['fact_no']} vs {cond['value']})"
    return ""


def _ok_quote(o: dict, pages) -> bool:
    if not (o.get("quote") or "").strip():
        return False
    p = _locate(o["quote"], o.get("page", 0), pages)
    if p:
        o["page"] = p["page"]
    return p is not None


def filter_rules(rules: list[dict], pages: list[dict]) -> tuple[list[dict], list[dict]]:
    """→ (남은 규칙, 버린 것 [{keyword, part, why}]). 조건 · 예외는 하나씩 버리고 규칙은 결론 인용이 없을 때만 버림."""
    kept, dropped = [], []
    for r in rules:
        kw = r.get("keyword", "")
        if not _ok_quote(r["outcome"], pages):
            dropped.append(
                {"keyword": kw, "part": "결론", "why": "결론 인용이 원문에 없음"}
            )
            continue
        conds = []
        for c in r["conditions"]:
            if not _ok_quote(c, pages):
                dropped.append(
                    {"keyword": kw, "part": c["name"], "why": "조건 인용이 원문에 없음"}
                )
                continue
            c["flip_ok"] = False
            why = boundary_issue(c)
            if why:
                c["flip_why"] = why
            elif (c["flip_outcome"].get("text") or "").strip() and _ok_quote(
                c["flip_outcome"], pages
            ):
                c["flip_ok"] = True
            else:
                c["flip_why"] = "바뀐 결론을 원문에서 못 읽음"
            if not c["flip_ok"]:
                dropped.append(
                    {"keyword": kw, "part": f"{c['name']} 경계", "why": c["flip_why"]}
                )
            conds.append(c)
        excs = []
        for x in r["exceptions"]:
            if (
                _ok_quote(x, pages)
                and _ok_quote(x["outcome"], pages)
                and x["fact"].strip()
            ):
                excs.append(x)
            else:
                dropped.append(
                    {
                        "keyword": kw,
                        "part": x.get("name", ""),
                        "why": "예외 인용이 원문에 없음",
                    }
                )
        r["conditions"], r["exceptions"] = conds, excs
        kept.append(r)
    return kept, dropped


# ---------- ③ 경우 만들기 ----------


def variants(rule: dict, rid: str) -> list[dict]:
    """규칙 하나 → 경우 목록 (PER_RULE개까지). 기본 → 경계 → 예외 → 되묻기 순서로 고름."""
    cs = rule["conditions"]
    yes = [c["fact_yes"] for c in cs]
    base_q = [{"quote": rule["outcome"]["quote"], "page": rule["outcome"]["page"]}]
    out = [
        {
            "rule": rid,
            "kind": "기본",
            "facts": yes,
            "omit": [],
            "outcome": rule["outcome"]["text"],
            "quotes": base_q + [{"quote": c["quote"], "page": c["page"]} for c in cs],
            "key_fact": "",
        }
    ]
    flips = [c for c in cs if c["flip_ok"]]
    for c in flips[:1]:
        out.append(
            {
                "rule": rid,
                "kind": "경계",
                "facts": [c["fact_no"] if d is c else d["fact_yes"] for d in cs],
                "omit": [],
                "outcome": c["flip_outcome"]["text"],
                "quotes": [
                    {
                        "quote": c["flip_outcome"]["quote"],
                        "page": c["flip_outcome"]["page"],
                    },
                    {"quote": c["quote"], "page": c["page"]},
                ],
                "key_fact": c["fact_no"],
                "flip": c["fact_no"],
            }
        )
    for x in rule["exceptions"][:1]:
        out.append(
            {
                "rule": rid,
                "kind": "예외",
                "facts": yes + [x["fact"]],
                "omit": [],
                "outcome": x["outcome"]["text"],
                # 예외 문장("제외되나요?")을 그대로 묻지 않고 원래 결론이 적용되는지 물음 → 답이 뒤집힘
                "ask_about": rule["outcome"]["text"],
                "quotes": [
                    {"quote": x["outcome"]["quote"], "page": x["outcome"]["page"]},
                    {"quote": x["quote"], "page": x["page"]},
                ],
                "key_fact": x["fact"],
            }
        )
    for c in flips[
        :1
    ]:  # 답을 실제로 가르는 조건(경계 결론이 원문에 있는 것)만 빼서 되묻기
        out.append(
            {
                "rule": rid,
                "kind": "되묻기",
                "facts": [d["fact_yes"] for d in cs if d is not c],
                "omit": [c["name"]],
                "outcome": f"{c['name']}에 따라 다름: {c['fact_yes']}이면 {rule['outcome']['text']} / "
                f"{c['fact_no']}이면 {c['flip_outcome']['text']}",
                "quotes": base_q
                + [
                    {
                        "quote": c["flip_outcome"]["quote"],
                        "page": c["flip_outcome"]["page"],
                    }
                ],
                "key_fact": "",
                "omit_facts": [c["fact_yes"], c["fact_no"]],
            }
        )
    if (
        not flips
    ):  # 경계 결론이 원문에 없으면 예외로 되묻기 (예외는 양쪽 결론이 다 원문에 있음)
        for x in rule["exceptions"][:1]:
            out.append(
                {
                    "rule": rid,
                    "kind": "되묻기",
                    "facts": yes,
                    "omit": [x["name"]],
                    "outcome": f"{x['name']}에 따라 다름: {x['fact']}이면 {x['outcome']['text']} / "
                    f"아니면 {rule['outcome']['text']}",
                    "quotes": base_q
                    + [{"quote": x["outcome"]["quote"], "page": x["outcome"]["page"]}],
                    "key_fact": "",
                    "omit_facts": [x["fact"]],
                }
            )
    return out[:PER_RULE]


KIND_ORDER = (
    "경계",
    "예외",
    "되묻기",
    "기본",
)  # 함정이 되는 것부터 (기본은 쉬워서 마지막)


def pick(all_variants: list[list[dict]], limit: int = PER_DOC) -> list[dict]:
    """종류 순서(KIND_ORDER)대로, 같은 종류 안에서는 규칙마다 하나씩 (한 규칙에 몰리지 않게)."""
    chosen = []
    for kind in KIND_ORDER:
        for vs in all_variants:
            chosen += [v for v in vs if v["kind"] == kind][:1]
    return chosen[:limit]


# ---------- ⑤ 검사 ----------


def _nums(text: str) -> set:
    return {(v.amount, v.unit) for v in extract_values(text or "")}


def fact_issue(v: dict, question: str) -> str:
    """경계 · 예외 문항은 가르는 사실의 값이 질문에 있어야, 되묻기 문항은 뺀 조건의 값이 질문에 없어야."""
    qn = _nums(question)
    if v.get("key_fact"):
        need = _nums(v["key_fact"])
        if need and not need & qn:
            return f"가르는 사실이 질문에 없음: {v['key_fact']}"
    for f in v.get("omit_facts", []):
        if _nums(f) & qn:
            return f"되묻기인데 뺀 조건이 질문에 있음: {f}"
    return ""


def clarify_verdict(rc: dict) -> tuple[str, list[str]]:
    """되묻기 문항: 정답을 모르는 사람도 '조건이 빠져 답이 갈린다'고 해야 성공."""
    if (rc.get("missing_condition") or "").strip():
        return "", []
    return "", [
        f"다른 답 가능: 되묻기 문항인데 다시 풀기가 바로 답함 ({(rc.get('answer') or '')[:80]})"
    ]


# ---------- 한 문서 ----------


def author_doc(doc: str, pages: list[dict], chats: dict) -> dict:
    """문서 하나 → {table, dropped, records}. chats: {"table", "write", "recheck"}."""
    text = doc_block(pages)
    rules = ask_json(
        chats["table"], TABLE, f'<document id="{doc}">\n{text}\n</document>', TABLE_FMT
    ).get("rules", [])
    kept, dropped = filter_rules(rules, pages)
    chosen = pick([variants(r, f"{doc}-R{i + 1}") for i, r in enumerate(kept)])
    if not chosen:
        return {"table": rules, "dropped": dropped, "records": []}
    cards = [
        {
            "variant": i + 1,
            "kind": v["kind"],
            "who": next(
                r["who"] for j, r in enumerate(kept) if f"{doc}-R{j + 1}" == v["rule"]
            ),
            "facts": v["facts"],
            "omit": v["omit"],
            "outcome": v["outcome"],
            **({"ask_about": v["ask_about"]} if v.get("ask_about") else {}),
            "quotes": v["quotes"],
        }
        for i, v in enumerate(chosen)
    ]
    wanted = {q["page"] for v in chosen for q in v["quotes"]}
    user = (
        f'<pages doc="{doc}">\n{doc_block(near_pages(pages, wanted))}\n</pages>\n'
        f"<variants>\n{json.dumps(cards, ensure_ascii=False, indent=1)}\n</variants>"
    )
    written = ask_json(chats["write"], TWRITE, user, WRITE4_FMT).get("questions", [])
    by = {}
    for w in written:
        by.setdefault(w.get("variant"), []).append(w)
    recs = []
    for i, v in enumerate(chosen, 1):
        rec = {
            "ok": False,
            "doc": doc,
            "q": None,
            "why": "",
            "flags": [],
            "rule": v["rule"],
            "kind": v["kind"],
            "variant": v,
            "point": {
                "type": KIND_TYPE[v["kind"]],
                "flip": {"change": v.get("flip", "")},
            },
        }
        ws = by.get(i, [])
        if len(ws) != 1:
            rec["why"] = "질문을 안 씀" if not ws else "질문 번호가 겹침"
            recs.append(rec)
            continue
        w = ws[0]
        typ = KIND_TYPE[v["kind"]]
        q = {
            "type": typ,
            "question": w["question"],
            "answer": w["answer"],
            "evidence": w["evidence"],
            "why_hard": w["why_hard"],
            "premise": "",
            "scope": v["rule"],
            "fixed": "",
            "common_knowledge": False,
        }
        rec["q"] = q
        # v1.1 검사(유형 '되묻기'는 모양 검사가 없으니 조건 적용으로 봄) + 모순 + 사실 검사
        why = check(dict(q, type="조건 적용" if typ == "되묻기" else typ), pages)
        rec["why"] = why or answer_contradicts(q) or fact_issue(v, q["question"])
        rec["ok"] = not rec["why"]
        recs.append(rec)
    live = [r for r in recs if r["ok"]]
    if live:
        lines = "\n".join(f"{i + 1}. {r['q']['question']}" for i, r in enumerate(live))
        items = ask_json(
            chats["recheck"],
            RECHECK3,
            f'<document id="{doc}">\n{text}\n</document>\n<questions>\n{lines}\n</questions>',
            RECHECK3_FMT,
        ).get("items", [])
        for i, r in enumerate(live):
            if i >= len(items):
                r.update(ok=False, why="다시 풀기 답이 모자람")
                continue
            r["recheck"] = items[i]
            why, flags = (
                clarify_verdict(items[i])
                if r["kind"] == "되묻기"
                else recheck3_verdict(r["q"], items[i])
            )
            r.update(ok=not why, why=why, flags=flags)
    for r in recs:
        finalize(r)
    return {"table": rules, "dropped": dropped, "records": recs}
