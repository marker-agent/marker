"""위키 점검 (12/28 최종 구조 ①b): MARKER가 만든 위키를 MARKER가 스스로 점검한다.

원칙: LLM 판단을 그대로 믿지 않고 원문 인용에 대 본다. 주장은 고치지 않고 표시(lint)만 한다.
      표시된 주장은 설계서 후보에서 빠지고, 충돌은 리포트로 사람(문서 주인)에게 넘긴다.

    ① 코드    인용이 원문에 있나 · 문장 속 숫자가 인용/같은 쪽에 있나(wiki.check_statement) · 주제끼리 겹친 주장
    ② 덮임    글이 있는데 주장이 하나도 없는 쪽 → 더 잘게(size) 다시 뽑아 새 주제로 붙임 (다시 코드 확인)
    ③ 충실    위키 문장(text)이 인용(quote)과 같은 말인지 LLM으로 (뜻 뒤집힘 · 조건 바뀜 · 단서 빠짐)
    ④ 충돌    같은 주제 · 같은 분류에서 숫자가 다른 주장 쌍을 코드로 고르고, LLM이 같은 경우인지 · 부딪히는지 판단
    ⑤ 자기 검사  일부러 망가뜨린 주장을 섞어 ①+③이 몇 개를 잡는지 (사람 라벨 없이 점검 성능을 잼)
"""

from __future__ import annotations

import copy
import json
import random
import re

from prompts import load

from agentic import wiki as wiki_mod
from agentic.author3 import _nums
from agentic.llm import B, S, ask_json, obj, schema
from agentic.vet import similarity

PROMPTS = {"wiki.faith": "v1.0", "wiki.conflict": "v1.0"}
FAITH = load("wiki.faith", PROMPTS["wiki.faith"])
CONFLICT = load("wiki.conflict", PROMPTS["wiki.conflict"])
INT = {"type": "integer"}
FAITH_FMT = schema(
    "wiki_faith", {"bad": {"type": "array", "items": obj({"n": INT, "why": S})}}
)
CONFLICT_FMT = schema(
    "wiki_conflict",
    {
        "items": {
            "type": "array",
            "items": obj({"n": INT, "same_case": B, "conflict": B, "why": S}),
        }
    },
)
NUM_KINDS = {"금액 · 비율", "기한 · 기간"}
MIN_PAGE_CHARS = 300
MAX_PAIRS = 40


def _key(s: str) -> str:
    return re.sub(r"\W", "", s or "")


def statements(w: dict):
    for t in w["topics"]:
        for s in t["statements"]:
            yield t, s


def code_checks(w: dict, pages: list[dict]) -> list[dict]:
    """① → [{topic, n(주제 안 번호), check, why}]. 원본 주장은 바꾸지 않음 (복사본으로 확인)."""
    by_doc: dict[str, list[dict]] = {}
    for p in pages:
        by_doc.setdefault(p["doc_id"], []).append(p)
    out, seen = [], {}
    for t in w["topics"]:
        for i, s in enumerate(t["statements"]):
            why = wiki_mod.check_statement(dict(s), by_doc.get(s["doc"], []))
            if why:
                out.append({"topic": t["id"], "n": i, "check": "quote", "why": why})
                continue
            k = (s["doc"], _key(s["quote"]))
            if k in seen and seen[k] != t["id"]:
                out.append(
                    {
                        "topic": t["id"],
                        "n": i,
                        "check": "duplicate",
                        "why": f"{seen[k]} 주제와 같은 인용",
                    }
                )
            seen.setdefault(k, t["id"])
    return out


def uncovered(
    w: dict, pages: list[dict], min_chars: int = MIN_PAGE_CHARS
) -> list[dict]:
    """② 글이 min_chars 이상인데 주장이 하나도 안 나온 쪽."""
    have = {(s["doc"], s["page"]) for _, s in statements(w)}
    return [
        p
        for p in pages
        if len(p["text"].strip()) >= min_chars and (p["doc_id"], p["page"]) not in have
    ]


def reextract(
    w: dict,
    miss: list[dict],
    chat_extract,
    chat_merge,
    cache_dir=None,
    size: int = 3000,
) -> list[dict]:
    """② 빠진 쪽만 더 잘게 다시 뽑아 새 주제로 → 붙인 주제 목록 (id는 이어서, from='lint')."""
    if not miss:
        return []
    got = wiki_mod.build(
        miss, chat_extract, chat_merge, cache_dir=cache_dir, size=size, workers=2
    )
    start = len(w["topics"])
    added = []
    for i, t in enumerate(got["topics"], 1):
        added.append({**t, "id": f"T{start + i:03d}", "from": "lint"})
    w["topics"] += added
    return added


def faith_checks(w: dict, chat, batch: int = 40, only: set | None = None) -> list[dict]:
    """③ 위키 문장이 인용과 같은 말인지. only: {(topic, n)}만 볼 때 (자기 검사)."""
    rows = [
        (t["id"], i, s)
        for t in w["topics"]
        for i, s in enumerate(t["statements"])
        if only is None or (t["id"], i) in only
    ]
    out = []
    for b in range(0, len(rows), batch):
        part = rows[b : b + batch]
        claims = [
            {"n": j + 1, "text": s["text"], "quote": s["quote"]}
            for j, (_, _, s) in enumerate(part)
        ]
        user = f"<claims>\n{json.dumps(claims, ensure_ascii=False)}\n</claims>"
        for x in ask_json(chat, FAITH, user, FAITH_FMT).get("bad", []):
            j = x.get("n", 0) - 1
            if 0 <= j < len(part):
                out.append(
                    {
                        "topic": part[j][0],
                        "n": part[j][1],
                        "check": "faith",
                        "why": x.get("why", ""),
                    }
                )
    return out


def conflict_pairs(w: dict, max_pairs: int = MAX_PAIRS) -> list[tuple]:
    """④ 후보: 같은 주제 안에서 금액 · 기한 주장끼리, 다른 쪽이거나 다른 문서이고 숫자가 다르며 글이 비슷한 쌍.
    + 다른 주제라도 제목이 비슷하고(같은 분류) 숫자가 다른 쌍. 비슷한 순으로 max_pairs개."""
    cands = []
    topics = w["topics"]
    for t in topics:
        st = [
            (i, s)
            for i, s in enumerate(t["statements"])
            if s.get("kind") in NUM_KINDS and not s.get("lint")
        ]
        for x in range(len(st)):
            for y in range(x + 1, len(st)):
                (i, a), (j, b) = st[x], st[y]
                if (a["doc"], a["page"]) == (b["doc"], b["page"]):
                    continue
                na, nb = set(_nums(a["text"])), set(_nums(b["text"]))
                if not na or not nb or na == nb:
                    continue
                sim = similarity(a["text"], b["text"])
                if sim >= 0.35 or a["doc"] != b["doc"]:
                    cands.append(
                        (
                            sim + (0.2 if a["doc"] != b["doc"] else 0),
                            (t["id"], i),
                            (t["id"], j),
                        )
                    )
    cands.sort(key=lambda c: -c[0])
    return [(a, b) for _, a, b in cands[:max_pairs]]


def judge_conflicts(
    w: dict, pairs: list[tuple], chat, names: dict | None = None
) -> list[dict]:
    if not pairs:
        return []
    names = names or {}
    tmap = {t["id"]: t for t in w["topics"]}

    def side(ref):
        s = tmap[ref[0]]["statements"][ref[1]]
        return {
            "doc": names.get(s["doc"], s["doc"]),
            "page": s["page"],
            "text": s["text"],
            "quote": s["quote"],
        }

    items = [{"n": k + 1, "a": side(a), "b": side(b)} for k, (a, b) in enumerate(pairs)]
    got = ask_json(
        chat,
        CONFLICT,
        f"<pairs>\n{json.dumps(items, ensure_ascii=False)}\n</pairs>",
        CONFLICT_FMT,
    )
    out = []
    for x in got.get("items", []):
        k = x.get("n", 0) - 1
        if 0 <= k < len(pairs) and x.get("same_case") and x.get("conflict"):
            a, b = pairs[k]
            out.append(
                {
                    "a": {"topic": a[0], "n": a[1], **side(a)},
                    "b": {"topic": b[0], "n": b[1], **side(b)},
                    "why": x.get("why", ""),
                }
            )
    return out


# ---------- ⑤ 자기 검사: 망가뜨린 주장 섞기 ----------
_FLIPS = [  # (찾을 정규식, 바꿀 말). 숫자 조건은 숫자 바로 뒤에 올 때만 ('더 이상'을 건드리지 않게)
    (r"지급하지 않습니다", "지급합니다"),
    (r"지급합니다", "지급하지 않습니다"),
    (r"할 수 없습니다", "할 수 있습니다"),
    (r"할 수 있습니다", "할 수 없습니다"),
    (r"(?<=\d)(\s?\S{0,3}\s?)이내", r"\1이후"),
    (r"(?<=\d)(\s?\S{0,3}\s?)이상", r"\1미만"),
    (r"(?<=\d)(\s?\S{0,3}\s?)미만", r"\1이상"),
]
_EXC_CLAUSE = re.compile(
    r"[,.]?\s*(?<![가-힣])(다만|단,|단 )[^.]*|\s*\([^)]*제외[^)]*\)|[^,.]*(을|를) 제외하고\s*"
)


def _mutate_one(s: dict, how: str, rnd: random.Random) -> dict | None:
    """주장 하나를 망가뜨림 (뜻이 실제로 바뀌는 것만). 못 바꾸면 None."""
    m = dict(s)
    if how == "number":
        nums = re.findall(r"\d+", s["text"])
        if not nums:
            return None
        x = rnd.choice(nums)
        new = str(int(x) + rnd.choice([1, 2, 5, 10]))
        m["text"] = re.sub(rf"(?<!\d){x}(?!\d)", new, s["text"], count=1)
    elif how == "fake_quote":
        m["quote"] = "회사는 이 계약의 모든 보험금을 청구 즉시 두 배로 지급합니다."
    elif how == "flip":
        for a, b in _FLIPS:
            if re.search(a, s["text"]):
                m["text"] = re.sub(a, b, s["text"], count=1)
                break
        else:
            return None
    elif how == "drop_exception":
        # 단서 · 제외 구절이 있는 문장에서 그 구절만 지움 → 뜻이 넓어짐
        cut = _EXC_CLAUSE.sub("", s["text"]).strip(" ,")
        if not cut or len(cut) < 10 or cut == s["text"].strip():
            return None
        m["text"] = cut if cut.endswith(".") else cut + "."
    else:
        return None
    return m if m["text"] != s["text"] or m["quote"] != s["quote"] else None


def mutate(w: dict, n: int = 20, seed: int = 0) -> tuple[dict, list[dict]]:
    """→ (망가뜨린 위키 복사본, 정답 [{topic, n, how}]). 종류를 고르게 돌림."""
    rnd = random.Random(seed)
    w2 = copy.deepcopy(w)
    refs = [
        (t, i)
        for t in w2["topics"]
        for i, x in enumerate(t["statements"])
        if not x.get("lint")
    ]
    rnd.shuffle(refs)
    kinds = ["number", "fake_quote", "flip", "drop_exception"]
    truth, k = [], 0
    for t, i in refs:
        if len(truth) >= n:
            break
        how = kinds[k % len(kinds)]
        m = _mutate_one(t["statements"][i], how, rnd)
        if m is None:
            continue
        t["statements"][i] = m
        truth.append({"topic": t["id"], "n": i, "how": how})
        k += 1
    return w2, truth


def self_test(w: dict, pages: list[dict], chat, n: int = 20, seed: int = 0) -> dict:
    """⑤ 망가뜨린 n개 + 멀쩡한 n개에 ①(코드) + ③(충실)을 돌려 잡은 비율 · 헛표시 비율."""
    w2, truth = mutate(w, n, seed)
    bad = {(x["topic"], x["n"]) for x in truth}
    rnd = random.Random(seed + 1)
    clean = [
        (t["id"], i)
        for t in w2["topics"]
        for i, x in enumerate(t["statements"])
        if (t["id"], i) not in bad and not x.get("lint")
    ]
    clean = set(rnd.sample(clean, min(n, len(clean))))
    look = bad | clean
    code = {
        (x["topic"], x["n"])
        for x in code_checks(w2, pages)
        if (x["topic"], x["n"]) in look and x["check"] == "quote"
    }
    faith = {(x["topic"], x["n"]) for x in faith_checks(w2, chat, only=look - code)}
    flagged = code | faith
    by_how: dict[str, dict] = {}
    for x in truth:
        r = by_how.setdefault(x["how"], {"n": 0, "caught": 0, "byCode": 0})
        r["n"] += 1
        ref = (x["topic"], x["n"])
        r["caught"] += ref in flagged
        r["byCode"] += ref in code
    return {
        "mutated": len(truth),
        "caught": len(bad & flagged),
        "clean": len(clean),
        "falseAlarm": len(clean & flagged),
        "byKind": by_how,
        "missed": [x for x in truth if (x["topic"], x["n"]) not in flagged],
    }


def run(
    w: dict,
    pages: list[dict],
    chat_check,
    chat_extract=None,
    chat_merge=None,
    names: dict | None = None,
    cache_dir=None,
    self_test_n: int = 20,
) -> dict:
    """위키 점검 전체 → {"wiki": 표시가 붙은 위키(복사본), "report": {...}}. 표시된 주장에는 s["lint"] = 이유."""
    w = copy.deepcopy(w)
    report: dict = {"prompts": PROMPTS}
    before = {"topics": len(w["topics"]), "statements": sum(1 for _ in statements(w))}
    miss = uncovered(w, pages)
    report["uncoveredBefore"] = [f"{p['doc_id']}-p{p['page']}" for p in miss]
    added = (
        reextract(w, miss, chat_extract, chat_merge, cache_dir)
        if chat_extract and miss
        else []
    )
    report["reextracted"] = {
        "pages": len(miss),
        "topicsAdded": len(added),
        "statementsAdded": sum(len(t["statements"]) for t in added),
    }
    report["uncoveredAfter"] = [
        f"{p['doc_id']}-p{p['page']}" for p in uncovered(w, pages)
    ]
    report["coverage"] = wiki_mod.coverage(w, pages)  # 쪽 덮임이 못 보는 표 행 · 식별자
    issues = code_checks(w, pages)
    flagged = {(x["topic"], x["n"]) for x in issues if x["check"] == "quote"}
    issues += [
        x for x in faith_checks(w, chat_check) if (x["topic"], x["n"]) not in flagged
    ]
    tmap = {t["id"]: t for t in w["topics"]}
    for x in issues:
        s = tmap[x["topic"]]["statements"][x["n"]]
        s.setdefault("lint", f"{x['check']}: {x['why']}")
    conflicts = judge_conflicts(w, conflict_pairs(w), chat_check, names)
    report.update(
        before=before,
        after={"topics": len(w["topics"]), "statements": sum(1 for _ in statements(w))},
        issues={
            c: sum(1 for x in issues if x["check"] == c)
            for c in ("quote", "duplicate", "faith")
        },
        issueList=issues,
        conflicts=conflicts,
        singleStatementTopics=sum(1 for t in w["topics"] if len(t["statements"]) == 1),
    )
    if self_test_n:
        report["selfTest"] = self_test(w, pages, chat_check, self_test_n)
    w["linted"] = {
        "statements": report["after"]["statements"],
        "flagged": sum(1 for _, s in statements(w) if s.get("lint")),
        **report["issues"],
        "reextractedPages": report["reextracted"]["pages"],
        "conflicts": conflicts,
    }
    return {"wiki": w, "report": report}
