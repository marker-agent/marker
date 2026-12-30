"""규칙 연결: 위키 문장끼리 '전제 · 한도 · 감액 · 예외 …'로 잇고, 여러 규칙이 함께 걸리는 질문을 만든다 (12/29 하윤).

왜: 위키의 관계(wiki.links)는 같은 용어 · 별표가 나오는 두 곳을 코드로 이은 것이라, 어느 예외 · 한도가 어느 지급
규칙에 걸리는지는 없었음. 보험은 한 사례에 여러 규칙이 겹치는 일이 많은데 문장이 주제별로 나열만 돼 있었음.

뼈대(칸 7개 · 적용 대상 4축)만 정해 두고 내용은 매번 그 문서에서 읽음. 칸은 금융감독원 표준약관(보험업감독업무시행세칙
별표 15, 생명 · 질병상해 · 손해 · 실손)에 공통으로 나오는 조항에서 정함: 지급사유 · 세부규정 · 지급하지 않는 사유 ·
보장개시 · 한도 · 공제 · 보험나이 · 소멸. 상품 하나에만 있는 말은 프롬프트에 넣지 않음 (12/30 하윤, 과적합 막기)

    ⓪ place    코드   문장이 든 조항과 문장이 가리키는 조항("제9조 제2호"). 주계약 · 특약의 같은 번호는 섞지 않음
    ⓪ scope    LLM    rules.scope: 문장마다 적용 대상(유형 · 보장 · 계약 · 원인). 그 쪽에 없는 이름은 코드가 버림
    ① build    LLM    wiki.relate: 문장 목록 → 묶음(기본 규칙 + 걸리는 규칙들). 번호가 없거나 자기 자신이면 버림
    ①a fill    LLM    rules.fill: 묶음마다 칸을 하나씩 확인해 빠진 규칙을 더함. 없는 칸은 empty에 남김
                      (12/30: 임플란트 90일 규칙이 위키엔 있는데 관계에서 빠졌고, 봇이 바로 거기서 틀림)
    ①b verify  LLM    rules.check: 원문 쪽을 보여 주고 관계가 맞는지 다시 확인, 맞는 것만 출제에 씀
                      (12/30: 183개 중 44개를 뺌, 16개는 적용 대상이 다른 규칙). 대상이 어긋나면 LLM 없이 코드가 뺌
    ② combos   코드   묶음마다 서로 다른 종류의 규칙 둘을 골라 '셋이 함께 걸리는 사례' 하나
    ③ focus    코드   출제(author3)에 넘길 글. 출제 · 다시 풀기 · 의도 확인은 기존 그대로
    ④ needed   LLM    "이 규칙이 없었다면 정답이 달라지나"로 정말 걸리는 규칙을 셈 (둘 미만이면 겹치는 질문이 아님).
                      처음엔 규칙 인용만 주고 답이 나오는지 봤는데, 답에 다른 쪽 금액 · 조건도 필요해 8/8이 확인 못 함 (12/29)
"""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from prompts import load

from agentic.llm import B, S, ask_json, obj, schema
from agentic.wiki import _cached, _digest

PROMPTS = {
    "rules.scope": "v1.0",
    "wiki.relate": "v1.1",
    "rules.fill": "v1.0",
    "rules.check": "v1.1",
    "rules.needed": "v1.0",
}
SCOPE = load("rules.scope", PROMPTS["rules.scope"])
FILL = load("rules.fill", PROMPTS["rules.fill"])
RELATE = load("wiki.relate", PROMPTS["wiki.relate"])
CHECK = load("rules.check", PROMPTS["rules.check"])
NEEDED = load("rules.needed", PROMPTS["rules.needed"])
NEEDED_FMT = schema(
    "rule_needed",
    {
        "items": {
            "type": "array",
            "items": obj({"item": {"type": "integer"}, "changes": B, "why": S}),
        }
    },
)
CHECK_FMT = schema(
    "rule_check",
    {
        "items": {
            "type": "array",
            "items": obj(
                {
                    "id": S,
                    "result": {
                        "type": "string",
                        "enum": ["ok", "wrong_type", "unrelated", "unclear"],
                    },
                    "why": S,
                }
            ),
        }
    },
)
TYPES = [
    "감액",
    "한도",
    "예외",
    "전제",
    "기간",
    "기준",
    "우선",
]  # 고를 때 앞이 먼저
AXES = ["유형", "보장", "계약", "원인"]
L = {"type": "array", "items": S}
SCOPE_FMT = schema(
    "rule_scope",
    {"items": {"type": "array", "items": obj({"id": S, **{a: L for a in AXES}})}},
)
FILL_FMT = schema(
    "rule_fill",
    {
        "items": {
            "type": "array",
            "items": obj(
                {
                    "base": S,
                    "found": {
                        "type": "array",
                        "items": obj(
                            {
                                "id": S,
                                "type": {"type": "string", "enum": TYPES},
                                "effect": S,
                            }
                        ),
                    },
                    "empty": {
                        "type": "array",
                        "items": {"type": "string", "enum": TYPES},
                    },
                }
            ),
        }
    },
)
FMT = schema(
    "relations",
    {
        "bundles": {
            "type": "array",
            "items": obj(
                {
                    "title": S,
                    "base": S,
                    "modifiers": {
                        "type": "array",
                        "items": obj(
                            {
                                "id": S,
                                "type": {"type": "string", "enum": TYPES},
                                "effect": S,
                            }
                        ),
                    },
                }
            ),
        }
    },
)
SKIP_KINDS = {"절차"}
MAX_CHARS = 60000  # 한 번에 보여 줄 문장 목록 글자 수


def claims(wiki: dict) -> list[dict]:
    """위키 문장을 번호 붙여 한 줄씩 (절차 · 점검에 걸린 것 · 같은 인용은 뺌)."""
    out, seen = [], set()
    for t in wiki.get("topics", []):
        for s in t.get("statements", []):
            key = (s.get("doc"), "".join((s.get("quote") or "").split()))
            if s.get("kind") in SKIP_KINDS or s.get("lint") or key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "id": f"C{len(out) + 1:03d}",
                    **{k: s.get(k, "") for k in ("kind", "text", "quote", "doc")},
                    "page": s["page"],
                }
            )
    return out


def _tight(s: str) -> str:
    return re.sub(r"[\s|·\-_()\[\]]", "", s or "")


# 제목은 괄호가 겹치거나(납입최고(독촉)) 다음 줄 · 다음 쪽으로 넘어가기도 함
_HEAD = re.compile(
    r"^[ \t]*제\s*(\d+)\s*조\s*[(\[【]"
    r"((?:[^()\[\]【】]|[(\[][^()\[\]]*[)\]]){1,80})(?:[)\]】](.?)|\Z)",
    re.M,
)
# 줄에 별표 이름만 있을 때만 (문장 속 '(별표3) “분류표”에서 정한'은 아님)
_APPENDIX = re.compile(
    r"^[ \t]*[(【\[<]\s*(?:별표|부표|별지)\s*\d*\s*[)】\]>][ \t]*"
    r"(?:“[^”\n]{1,40}”|[^“”\n]{0,30})[ \t]*$",
    re.M,
)
# 앞이 '…법 · …령 · …규칙'이면 약관이 아니라 법의 조항 (의료법 제3조)
_REF = re.compile(
    r"(?<![법령률칙」])(?<![법령률칙」]\s)제\s*(\d+)\s*조(?!\s*의\s*\d)"
    r"(?:\s*[(\[]([^()\[\]]{2,60}))?"
)


def _title(s: str, keep: int = 0) -> str:
    """조항 이름 견주기용: 따옴표 · 빈칸을 뺌. keep=1이면 '제N조 ' 뒤만."""
    head, body = s.split(" ", 1) if keep and " " in s else ("", s)
    return (f"{head} " if head else "") + re.sub(r"[“”\"'‘’]", "", _tight(body))


def _articles(pages: list[dict]) -> dict[str, list[dict]]:
    """문서 → 조항 [{part, no, name, page, at}]. 번호가 차례로 커질 때만 제목으로 봄 (줄 머리에 온 '제38조(…)에 따라'
    는 제목이 아님). 다시 제1조가 나오면 새 부분(특약). 별표가 시작되면 조항이 끝난 것."""
    out: dict[str, list[dict]] = {}
    for p in sorted(pages, key=lambda p: (p["doc_id"], p["page"])):
        heads = out.setdefault(p["doc_id"], [])
        marks = [*_HEAD.finditer(p["text"]), *_APPENDIX.finditer(p["text"])]
        for m in sorted(marks, key=lambda m: m.start()):
            last = heads[-1] if heads else {"no": 0, "part": 0}
            part, no, name = last["part"], 0, ""
            if m.re is _HEAD:
                no = int(m[1])
                # 한두 조는 글자가 깨져 못 읽을 수 있어 셋까지 건너뜀
                if no != 1 and not last["no"] < no <= last["no"] + 3:
                    continue
                if m[3] and m[3] in "에의을를은는이가과와":
                    continue
                part += no == 1
                name = f"제{no}조 " + _tight(m[2])
            at = len(_tight(p["text"][: m.start()]))
            heads.append(
                {"part": part, "no": no, "name": name, "page": p["page"], "at": at}
            )
    return out


def place(rows: list[dict], pages: list[dict]) -> list[dict]:
    """문장마다 article(들어 있는 조항)과 refs(가리키는 조항 이름들). 어느 조인지 하나로 안 정해지면 비워 둠."""
    arts = _articles(pages)
    flat = {(p["doc_id"], p["page"]): _tight(p["text"]) for p in pages}
    every = [h for heads in arts.values() for h in heads]
    for r in rows:
        at = flat.get((r["doc"], r["page"]), "").find(_tight(r["quote"]))
        here = None
        for h in arts.get(r["doc"], []):
            if (h["page"], h["at"]) <= (r["page"], max(at, 0)):
                here = h
        r["article"], r["refs"] = here["name"] if here else "", []
        inside = here and here["name"]
        pool = [h for h in every if h["name"]]
        if inside:
            pool = [
                h for h in arts[r["doc"]] if h["name"] and h["part"] == here["part"]
            ]
        for no, title in dict.fromkeys(_REF.findall(r["quote"])):
            # 이름까지 적혀 있으면 이름도 맞아야 함 (다른 법 · 다른 특약의 같은 번호를 거름)
            want = f"제{no}조 " + _title(title)[:8]
            names = {h["name"] for h in pool if _title(h["name"], 1).startswith(want)}
            if len(names) == 1 and not names & {r["article"], *r["refs"]}:
                r["refs"] += names
    return rows


def _line(r: dict) -> str:
    """LLM에 보여 줄 문장 한 줄: 번호 [문서 쪽 · 종류 · 조항] 문장 (가리키는 조항)."""
    where = f"{r['doc']} {r['page']}쪽 · {r['kind']}"
    if r.get("article"):
        where += f" · {r['article']}"
    more = f" (가리키는 조항: {', '.join(r['refs'])})" if r.get("refs") else ""
    return f"{r['id']} [{where}] {r['text']}{more}"


def scope(
    rows: list[dict],
    pages: list[dict],
    chat,
    cache_dir: str | Path | None = None,
    size: int = 4,
) -> list[dict]:
    """문장마다 scope = {유형, 보장, 계약, 원인: [이름]}. 앞 쪽까지 보여 줌 (제목이 앞 쪽에 있을 수 있음)."""
    cache = _dir(cache_dir)
    text = {(p["doc_id"], p["page"]): p["text"] for p in pages}
    where = sorted({(r["doc"], r["page"]) for r in rows})
    groups: list[list[tuple]] = []
    for w in where:
        g = groups[-1] if groups else None
        if g and g[0][0] == w[0] and len(g) < size and w[1] - g[-1][1] <= 1:
            g.append(w)
        else:
            groups.append([w])
    for g in groups:
        doc, first = g[0]
        shown = [(doc, first - 1), *g] if (doc, first - 1) in text else g
        mine = [r for r in rows if (r["doc"], r["page"]) in g]
        body = "\n\n".join(f"[{d} {p}쪽]\n{text.get((d, p), '')}" for d, p in shown)
        items = [{"id": r["id"], "쪽": r["page"], "문장": r["text"]} for r in mine]
        user = (
            f"<pages>\n{body}\n</pages>\n"
            f"<items>\n{json.dumps(items, ensure_ascii=False, indent=1)}\n</items>"
        )
        got = _cached(
            cache,
            f"scope-{_digest(SCOPE, user)}.json",
            lambda user=user: ask_json(chat, SCOPE, user, SCOPE_FMT),
        )
        by = {x.get("id"): x for x in got.get("items", [])}
        flat = _tight(body)
        for r in mine:
            x = by.get(r["id"]) or {}
            r["scope"] = {
                a: [v for v in x.get(a) or [] if _tight(v) and _tight(v) in flat]
                for a in AXES
            }
    return rows


def conflict(a: dict, b: dict) -> str:
    """두 문장의 적용 대상이 어긋나는 칸 ("유형: 가형 ↔ 나형"). 한쪽이라도 비어 있으면 어긋난 게 아님."""
    for axis in AXES:
        x, y = ((s.get("scope") or {}).get(axis) or [] for s in (a, b))
        if x and y:
            pairs = [(_tight(i), _tight(j)) for i in x for j in y]
            if not any(i in j or j in i for i, j in pairs):
                return f"{axis}: {', '.join(x)} ↔ {', '.join(y)}"
    return ""


def _dir(cache_dir: str | Path | None) -> Path | None:
    cache = Path(cache_dir) if cache_dir else None
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    return cache


def _batches(rows: list[dict]) -> list[str]:
    out, cur, n = [], [], 0
    for c in sorted(rows, key=lambda c: (c["doc"], c["page"])):
        line = _line(c)
        if cur and n + len(line) > MAX_CHARS:
            out.append("\n".join(cur))
            cur, n = [], 0
        cur.append(line)
        n += len(line)
    if cur:
        out.append("\n".join(cur))
    return out


def build(
    wiki: dict,
    chat,
    cache_dir: str | Path | None = None,
    rows: list[dict] | None = None,
) -> list[dict]:
    """→ [{id, title, base: 문장, modifiers: [문장 + type, effect]}]. rows: scope를 붙인 문장 목록."""
    cache = _dir(cache_dir)
    rows = claims(wiki) if rows is None else rows
    by = {c["id"]: c for c in rows}
    out: list[dict] = []
    for listing in _batches(rows):
        user = f"<claims>\n{listing}\n</claims>"
        got = _cached(
            cache,
            f"relate-{_digest(RELATE, user)}.json",
            lambda: ask_json(chat, RELATE, user, FMT),
        )
        for b in got.get("bundles", []):
            base = by.get(b.get("base"))
            if base is None:
                continue
            mods, used = [], {base["id"]}
            for m in b.get("modifiers", []):
                if m.get("id") in by and m["id"] not in used:
                    used.add(m["id"])
                    mods.append(
                        {**by[m["id"]], "type": m["type"], "effect": m["effect"]}
                    )
            if mods:
                out.append(
                    {
                        "id": f"R{len(out) + 1:03d}",
                        "title": b.get("title", ""),
                        "base": base,
                        "modifiers": mods,
                    }
                )
    return out


def _candidates(b: dict, rows: list[dict], grams: dict, idf: dict, n: int) -> list:
    """기본 규칙에 걸릴 만한 문장 n개: 대상이 어긋나면 빼고, 드문 말이 많이 겹칠수록 ·
    같은 보장이면 · 기본 규칙의 조항을 가리키면 먼저."""
    base = b["base"]
    want = _grams(f"{b.get('title', '')} {base['text']}")
    names = {_tight(v) for v in (base.get("scope") or {}).get("보장") or []}

    def score(r):
        mine = {_tight(v) for v in (r.get("scope") or {}).get("보장") or []}
        same = any(i in j or j in i for i in names for j in mine)
        g = grams[r["id"]]
        hit = sum(idf[x] for x in want & g)
        points = base.get("article") and base["article"] in (r.get("refs") or [])
        return hit / math.sqrt(len(g) or 1) + (5 if same else 0) + (10 if points else 0)

    ok = [r for r in rows if r["id"] != base["id"] and not conflict(base, r)]
    return sorted(ok, key=score, reverse=True)[:n]


def _grams(text: str) -> set[str]:
    t = _tight(text)
    return {t[i : i + 2] for i in range(len(t) - 1)}


def fill(
    bundles: list[dict],
    rows: list[dict],
    chat,
    cache_dir: str | Path | None = None,
    size: int = 3,
    n: int = 40,
) -> list[dict]:
    """묶음마다 칸 7개를 하나씩 확인해 build가 빠뜨린 규칙을 modifiers에 더함 (by="fill"). 없는 칸은 empty."""
    cache = _dir(cache_dir)
    grams = {r["id"]: _grams(r["text"]) for r in rows}
    df = Counter(x for g in grams.values() for x in g)
    idf = Counter({x: math.log(1 + len(rows) / c) for x, c in df.items()})
    by = {r["id"]: r for r in rows}
    for i in range(0, len(bundles), size):
        part = bundles[i : i + size]
        cands = {b["id"]: _candidates(b, rows, grams, idf, n) for b in part}
        blocks = []
        for b in part:
            x = b["base"]
            blocks.append(
                f'<base id="{b["id"]}">{b.get("title", "")}: [{x["doc"]} {x["page"]}쪽] {x["text"]}</base>\n'
                f'<candidates for="{b["id"]}">\n'
                + "\n".join(_line(r) for r in cands[b["id"]])
                + "\n</candidates>"
            )
        user = "<bases>\n" + "\n".join(blocks) + "\n</bases>"
        got = _cached(
            cache,
            f"fill-{_digest(FILL, user)}.json",
            lambda user=user: ask_json(chat, FILL, user, FILL_FMT),
        )
        said = {x.get("base"): x for x in got.get("items", [])}
        for b in part:
            x = said.get(b["id"]) or {}
            shown = {r["id"] for r in cands[b["id"]]}
            have = {m["id"] for m in b["modifiers"]}
            for f in x.get("found", []):
                if f["id"] in shown and f["id"] not in have:
                    have.add(f["id"])
                    b["modifiers"].append(
                        {
                            **by[f["id"]],
                            "type": f["type"],
                            "effect": f["effect"],
                            "by": "fill",
                        }
                    )
            b["empty"] = list(x.get("empty", []))
    return bundles


def verify(
    bundles: list[dict],
    pages: list[dict],
    chat,
    cache_dir: str | Path | None = None,
    size: int = 2,
) -> list[dict]:
    """관계마다 check = {result, why}를 붙임 (지우지 않음: 지도에서 '확인 필요'로 보여 줌). 답이 빠지면 unclear.
    적용 대상이 어긋나면(conflict) LLM에 묻지 않고 unrelated."""
    cache = _dir(cache_dir)
    for b in bundles:
        for m in b["modifiers"]:
            if why := conflict(b["base"], m):
                m["check"] = {
                    "result": "unrelated",
                    "why": f"적용 대상이 다름 ({why})",
                    "by": "code",
                }
    text = {(p["doc_id"], p["page"]): p["text"] for p in pages}
    for i in range(0, len(bundles), size):
        rows = [
            (f"{b['id']}-{m['id']}", b, m)
            for b in bundles[i : i + size]
            for m in b["modifiers"]
            if (m.get("check") or {}).get("by") != "code"
        ]
        if not rows:
            continue
        where = sorted(
            {(x["doc"], x["page"]) for _, b, m in rows for x in (b["base"], m)}
        )
        items = [
            {
                "id": rid,
                "기본": f"[{b['base']['doc']} {b['base']['page']}쪽] {b['base']['text']}",
                "붙은 규칙": f"[{m['doc']} {m['page']}쪽] {m['text']}",
                "type": m["type"],
            }
            for rid, b, m in rows
        ]
        shown = "\n\n".join(f"[{d} {p}쪽]\n{text.get((d, p), '')}" for d, p in where)
        user = (
            f"<pages>\n{shown}\n</pages>\n"
            f"<items>\n{json.dumps(items, ensure_ascii=False, indent=1)}\n</items>"
        )
        got = _cached(
            cache,
            f"check-{_digest(CHECK, user)}.json",
            lambda user=user: ask_json(chat, CHECK, user, CHECK_FMT),
        )
        by = {x.get("id"): x for x in got.get("items", [])}
        for rid, _, m in rows:
            x = by.get(rid) or {"result": "unclear", "why": "확인 답이 없음"}
            m["check"] = {"result": x["result"], "why": x["why"]}
    return bundles


def usable(m: dict) -> bool:
    """확인을 안 한 관계(check 없음)는 예전처럼 쓰고, 확인했으면 맞는 것만."""
    return (m.get("check") or {"result": "ok"})["result"] == "ok"


# 보험 봇이 자주 틀리는 규칙마다 시험지에 적어도 몇 개 (12/30 하윤). 문서에 그런 규칙이 없으면 안 채움
QUOTA = {"감액": 2, "예외": 2, "기간": 2, "한도": 2}
SHARE = 1 / 3  # 규칙 둘 이상 · 두 곳 이상을 함께 봐야 하는 문항의 최소 비율


def combos(
    bundles: list[dict],
    n: int,
    short: dict[str, int] | None = None,
    used: set[str] | None = None,
) -> list[dict]:
    """사례 n개: 기본 규칙 + 걸리는 규칙 둘. 아직 모자란 종류(short)가 많이 든 것부터, 같으면 종류가 다른 둘 ·
    금액이 있는 기본 규칙(답을 계산으로 확인) · 안 쓴 쪽 순. used: 이미 쓴 묶음 id (고른 것을 더함)."""
    left, used = (
        dict(QUOTA if short is None else short),
        set() if used is None else used,
    )
    out, seen = [], set()
    pool = []
    for b in bundles:
        mods = sorted(
            filter(usable, b["modifiers"]), key=lambda m: TYPES.index(m["type"])
        )
        if b["id"] not in used:
            pool += [(b, x, y) for k, x in enumerate(mods) for y in mods[k + 1 :]]
    many = Counter(m["type"] for _, *pair in pool for m in pair)  # 드문 종류 먼저
    while pool and len(out) < n:

        def worth(c):
            b, x, y = c
            kinds = {x["type"], y["type"]}
            return (
                sum(1 + 1 / many[k] for k in kinds if left.get(k, 0) > 0),
                len(kinds),
                b["base"]["kind"] == "금액 · 비율",
                (b["base"]["doc"], b["base"]["page"]) not in seen,
            )

        b, x, y = max(pool, key=worth)
        out.append({**b, "modifiers": [x, y]})
        used.add(b["id"])
        seen.add((b["base"]["doc"], b["base"]["page"]))
        for k in {x["type"], y["type"]}:
            left[k] = left.get(k, 0) - 1
        pool = [c for c in pool if c[0]["id"] != b["id"]]
    return out


def focus(combo: dict, page_of) -> str:
    """출제에 넘길 글. page_of(문장) → 출제자에게 보이는 쪽 번호."""
    base = combo["base"]
    lines = [
        "아래 규칙 셋이 한 사례에 동시에 걸립니다. 셋을 모두 적용해야 답이 나오고, 하나라도 빠뜨리면 답이 달라지는 "
        "고객 사례 하나를 만드세요. 규칙의 값 · 문구를 질문에 미리 쓰지 말고, 사례의 사실(시점 · 개수 · 원인 등)만 쓰세요.",
        f"[기본] ({page_of(base)}쪽) {base['text']}",
    ]
    lines += [
        f"[{m['type']}] ({page_of(m)}쪽) {m['text']} → {m['effect']}"
        for m in combo["modifiers"]
    ]
    return "\n".join(lines)


def needed(q: dict, combo: dict, chat) -> list[str] | None:
    """이 사례에 정말 걸리는 규칙 이름들 (없었다면 정답이 달라지는 것). 확인 답이 모자라면 None."""
    rules = [("기본", combo["base"])] + [(m["type"], m) for m in combo["modifiers"]]
    items = [
        {"item": i, "question": q["question"], "answer": q["answer"], "rule": x["text"]}
        for i, (_, x) in enumerate(rules, 1)
    ]
    user = f"<items>\n{json.dumps(items, ensure_ascii=False, indent=1)}\n</items>"
    got = {
        x.get("item"): x
        for x in ask_json(chat, NEEDED, user, NEEDED_FMT).get("items", [])
    }
    if any(i not in got for i in range(1, len(rules) + 1)):
        return None
    return [name for i, (name, _) in enumerate(rules, 1) if got[i]["changes"]]
