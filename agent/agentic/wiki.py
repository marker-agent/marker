"""LLM 위키: 문서를 넣으면 MARKER가 스스로 주제 지도를 만든다 (12/28 하윤 "최종구조로", 시제품 data/experiments/wiki).

왜: 출제를 문서 전문 대신 주제 지도로 하면 '무엇을 물을지'와 '빠짐없이 물었나'(범위)를 셀 수 있다.
    12/28 시제품(교보e암·뇌·심장 171쪽): 주제 187 · 문장 1,105, 인용 확인 통과 95.7%, 그날 출제 근거 16/17이 위키에 있음.

    ① 뽑기    LLM   쪽 묶음(약 1만 자)마다 항목 → 한 사실 한 문장 + 종류 + 원문 인용 + 쪽 (wiki.extract)
    ② 확인    코드  인용이 그 쪽 원문에 있나 (표 행을 '...'로 줄였으면 조각마다) · 문장 속 숫자가 인용이나 같은 쪽에 있나
    ③ 묶기    LLM   분류마다 제목 목록만 보고 같은 주제끼리 (wiki.merge, 한 번에 묶으면 225 → 24로 너무 뭉침)
    ④ 쓰기    코드  주제 목록 [{id, title, category, docs, statements[{kind, text, quote, page, doc}]}]
    ⑤ 표      코드  표는 LLM에 맡기지 않고 행째로 옮김 [{id, doc, page, section, title, header, rows}]
              (12/29: LLM이 표의 행을 건너뛰어 질병코드 102개 중 64개가 빠짐. 쪽 단위 점검은 못 잡음)

LLM은 chat(messages, response_format) 주입 (judge.llm 모양). 묶음마다 결과를 cache_dir에 저장해 다시 부르지 않는다.
"""

from __future__ import annotations

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from pathlib import Path

from evidence.table_rows import parse_tables
from prompts import load

from agentic.author2 import _locate
from agentic.author3 import _nums
from agentic.llm import B, S, ask_json, obj, schema

PROMPTS = {"wiki.extract": "v1.0", "wiki.merge": "v1.0"}
EXTRACT = load("wiki.extract", PROMPTS["wiki.extract"])
MERGE = load("wiki.merge", PROMPTS["wiki.merge"])

CATS = [
    "상품 개요",
    "보장 · 지급 금액",
    "지급 제한 · 면책 · 감액",
    "질병 · 용어 정의",
    "가입 조건",
    "보험료 · 납입",
    "할인 · 부가 서비스",
    "해지 · 환급금",
    "계약 성립 · 무효 · 취소 · 부활",
    "알릴 의무",
    "보험금 청구 · 지급 절차",
    "제도성 특약",
    "분쟁 · 기타",
]
KINDS = ["규칙", "조건", "예외", "금액 · 비율", "기한 · 기간", "정의", "절차"]
CHUNK_CHARS = 10000

STMT = obj({"kind": S, "text": S, "quote": S, "page": {"type": "integer"}})
ENTRY = obj(
    {
        "title": S,
        "category": {"type": "string", "enum": CATS},
        "statements": {"type": "array", "items": STMT},
    }
)
EXTRACT_FMT = schema(
    "wiki_entries", {"entries": {"type": "array", "items": ENTRY}, "cut_off": B}
)
GROUP = obj({"title": S, "ids": {"type": "array", "items": S}})
MERGE_FMT = schema("wiki_groups", {"groups": {"type": "array", "items": GROUP}})


def chunks(pages: list[dict], size: int = CHUNK_CHARS) -> list[tuple[str, list[dict]]]:
    """문서마다 쪽 순서대로, 글자 수가 size를 넘기 전에 끊은 묶음."""
    out, by = [], {}
    for p in pages:
        by.setdefault(p["doc_id"], []).append(p)
    for doc in sorted(by):
        cur, n = [], 0
        for p in sorted(by[doc], key=lambda x: x["page"]):
            if cur and n + len(p["text"]) > size:
                out.append((doc, cur))
                cur, n = [], 0
            cur.append(p)
            n += len(p["text"])
        if cur:
            out.append((doc, cur))
    return out


def check_statement(st: dict, doc_pages: list[dict]) -> str:
    """② 코드 확인 → 버릴 이유 ("" = 통과). 통과하면 page를 찾은 쪽으로 고치고,
    숫자를 인용 밖 같은 쪽(표 머리 '기준: 가입금액 1,000만원' 등)에서 찾았으면 num_from_page 표시."""
    if not st.get("quote", "").strip() or not st.get("text", "").strip():
        return "빈 문장"
    parts = [x.strip(" |") for x in re.split(r"\.{3}|…", st["quote"])]
    parts = [x for x in parts if len(re.sub(r"\W", "", x)) >= 2]
    if not parts:
        return "빈 문장"
    found = _locate(parts[0], st.get("page", 0), doc_pages)
    if found is None:
        return "인용이 원문에 없음"
    for x in parts[1:]:
        if _locate(x, found["page"], [found]) is None:
            return "인용 조각이 같은 쪽에 없음"
    st["page"] = found["page"]
    q, pg = _nums(st["quote"]), _nums(found["text"])
    for v in _nums(st["text"]):
        if v in q or v == 1:
            continue
        if v in pg:
            st["num_from_page"] = True
            continue
        return f"문장 속 숫자 {v}가 인용 · 같은 쪽에 없음"
    return ""


_KIND_ALIAS = {
    "금액": "금액 · 비율",
    "비율": "금액 · 비율",
    "금액·비율": "금액 · 비율",
    "기간": "기한 · 기간",
    "기한": "기한 · 기간",
    "기한·기간": "기한 · 기간",
    "기준": "조건",
    "적용대상": "조건",
    "예시": "규칙",
    "목적": "정의",
}


def norm_kind(k: str) -> str:
    """문장 종류를 KINDS 7개로 (프롬프트가 enum이 아니라 '금액' · '기간'처럼 줄여 쓰는 일이 있음, 12/28 시제품)."""
    k = (k or "").strip()
    return (
        k
        if k in KINDS
        else _KIND_ALIAS.get(k.replace(" ", ""), _KIND_ALIAS.get(k, "규칙"))
    )


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _cat(c: str) -> str:
    if c in CATS:
        return c
    for full in CATS:
        if any(part and part in c for part in full.split(" · ")):
            return full
    return "분쟁 · 기타"


def _digest(*parts: str) -> str:
    """캐시 이름에 넣는 내용 지문. 문서나 지시가 바뀌면 옛 결과를 다시 쓰지 않게."""
    return hashlib.sha256("\x00".join(parts).encode("utf-8")).hexdigest()[:16]


def _cached(cache_dir: Path | None, name: str, make):
    if cache_dir is None:
        return make()
    f = cache_dir / name
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    got = make()
    f.write_text(json.dumps(got, ensure_ascii=False, indent=1), encoding="utf-8")
    return got


# 표가 어느 별표 · 조항 아래인지 (다음 쪽으로 이어진 표는 제목이 비어 있어 이것이 없으면 뜻을 모름)
_APPENDIX = re.compile(r"^[(【\[]\s*별표\s*\d*\s*[)】\]]")
_ARTICLE = re.compile(r"^제\s*\d+\s*조(?:의\s*\d+)?\s*[(【].*[)】]$")
_TABLE_SEP = re.compile(r"^\|\s*:?-{3,}")
_CODE = re.compile(r"(?<![A-Za-z0-9])[A-Z]+\d{2,}(?:\.\d+)?")  # D47.1 같은 식별자


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def tables(pages: list[dict]) -> list[dict]:
    """쪽 글의 마크다운 표를 행째로 (LLM 0번). section = 표 앞에 마지막으로 나온 별표 · 조 제목."""
    out: list[dict] = []
    doc, section = None, ""
    for p in sorted(pages, key=lambda x: (x["doc_id"], x["page"])):
        if p["doc_id"] != doc:
            doc, section = p["doc_id"], ""
        lines = p["text"].splitlines()
        i = 0
        while i < len(lines):
            s = lines[i].strip()
            if s.startswith("|"):
                j = i
                while j < len(lines) and lines[j].lstrip().startswith("|"):
                    j += 1
                head = (
                    lines[i - 1 : i]
                    if i and lines[i - 1].strip().startswith("[표]")
                    else []
                )
                for t in parse_tables("\n".join(head + lines[i:j]), min_lines=1):
                    out.append(
                        {
                            "id": f"B{len(out) + 1:03d}",
                            "doc": doc,
                            "page": p["page"],
                            "section": section,
                            **t,
                        }
                    )
                i = j
                continue
            m = _APPENDIX.match(s)
            if m and len(s) < 80:
                section = s
                if m.end() == len(s):  # 표시만 있는 줄 → 다음 줄이 이름
                    name = next((x.strip() for x in lines[i + 1 :] if x.strip()), "")
                    section = f"{s} {name[:60]}".strip()
            elif _ARTICLE.match(s) and len(s) < 80:
                section = s
            i += 1
    return out


def coverage(wiki: dict, pages: list[dict]) -> dict:
    """쪽이 아니라 표의 행 · 식별자 단위로 무엇이 담겼나 (쪽에 문장이 하나라도 있으면 '덮음'으로 세면 누락이 안 보임)."""
    ts = wiki.get("tables", [])
    kept = {
        (t["doc"], t["page"], tuple(r)) for t in ts for r in [t["header"], *t["rows"]]
    }
    rows = [
        (p["doc_id"], p["page"], tuple(_cells(ln)))
        for p in pages
        for ln in p["text"].splitlines()
        if ln.lstrip().startswith("|") and not _TABLE_SEP.match(ln.strip())
    ]
    in_docs = {c for p in pages for c in _CODE.findall(p["text"])}
    held = [
        s["text"] + " " + s["quote"] for t in wiki["topics"] for s in t["statements"]
    ]
    held += [
        " ".join(
            [t["section"], t["title"], *t["header"], *(c for r in t["rows"] for c in r)]
        )
        for t in ts
    ]
    have = {c for x in held for c in _CODE.findall(x)}
    return {
        "tables": len(ts),
        "tableRows": len(rows),
        "tableRowsKept": sum(r in kept for r in rows),
        "codes": len(in_docs),
        "codesCovered": len(in_docs & have),
        "codesMissing": sorted(in_docs - have),
    }


_ENTITIES = {
    "코드": re.compile(r"(?<![A-Za-z0-9])([A-Z]\d{2}(?:\.\d)?)(?!\d)"),
    "용어": re.compile(r"[“\"「]([가-힣A-Za-z0-9]{3,20})[”\"」]"),
    "별표": re.compile(r"(별표\d{1,2})"),
}
_CONTRAST = re.compile(r"제외|않|아니|다만|단,")
MAX_ENTITY_PAGES = 8  # 이보다 많은 쪽에 나오는 말은 연결 고리가 못 됨 (어디에나 있음)
SNIPPET = 120
COPIED = 80  # 두 곳의 주변 글이 이만큼 이어서 같으면 옮겨 적은 곳 (다중홉이 아님)


def links(pages: list[dict], limit: int = 200) -> list[dict]:
    """같은 코드 · 정의어 · 별표가 나오는 떨어진 두 곳 (코드만, LLM 0번) → [{id, kind, name, cross, contrast, a, b}].
    a · b = {doc, page, text}. 붙은 쪽 · 옮겨 적은 글(요약서가 약관을 옮긴 곳)은 잇지 않음.
    순서: 한쪽만 예외 · 제외인 것 → 코드(D47.1) → 문서가 다른 것.
    후보일 뿐이라 진짜 두 곳이 필요한지는 출제 뒤 의도 확인(intent_check)이 거름."""
    where: dict[tuple, dict] = {}
    for p in pages:
        flat = re.sub(r"\s+", "", p["text"])
        for kind, rx in _ENTITIES.items():
            for m in rx.finditer(flat):
                around = flat[max(0, m.start() - SNIPPET) : m.end() + SNIPPET]
                where.setdefault((kind, m.group(1)), {}).setdefault(
                    (p["doc_id"], p["page"]), around
                )
    found, used = [], set()
    for (kind, name), at in sorted(where.items()):
        if not 2 <= len(at) <= MAX_ENTITY_PAGES:
            continue
        best = None
        keys = sorted(at)
        for i, a in enumerate(keys):
            for b in keys[i + 1 :]:
                cross = a[0] != b[0]
                if not cross and abs(a[1] - b[1]) <= 1:
                    continue
                same = SequenceMatcher(None, at[a], at[b], autojunk=False)
                if same.find_longest_match().size >= COPIED:
                    continue
                contrast = bool(_CONTRAST.search(at[a])) != bool(
                    _CONTRAST.search(at[b])
                )
                score = (cross, contrast, min(abs(a[1] - b[1]), 50))
                if (a, b) not in used and (best is None or score > best[0]):
                    best = (score, a, b)
        if not best:
            continue
        (cross, contrast, _), a, b = best
        used.add((a, b))
        side = {k: {"doc": k[0], "page": k[1], "text": at[k]} for k in (a, b)}
        found.append(
            {
                "kind": kind,
                "name": name,
                "cross": cross,
                "contrast": contrast,
                "a": side[a],
                "b": side[b],
            }
        )
    found.sort(
        key=lambda x: (
            not x["contrast"],
            x["kind"] != "코드",
            not x["cross"],
            x["name"],
        )
    )
    return [{"id": f"L{i:03d}", **x} for i, x in enumerate(found[:limit], 1)]


def add_structure(wiki: dict, pages: list[dict]) -> dict:
    """위키에 표 · 문서 간 관계를 붙이고 덮임을 stats에 적음. 이미 만든 위키에도 LLM 없이 붙일 수 있음."""
    wiki["links"] = links(pages)
    wiki["tables"] = tables(pages)
    wiki.setdefault("stats", {})["coverage"] = coverage(wiki, pages)
    return wiki


def table_lines(t: dict) -> list[str]:
    """표 하나를 글 줄로 (합친 칸을 채우며 생긴 옆 칸 반복은 한 번만)."""

    def row(cells):
        return " / ".join(
            c for i, c in enumerate(cells) if c and (i == 0 or c != cells[i - 1])
        )

    where = " · ".join(x for x in (f"{t['page']}쪽", t["section"]) if x)
    return [f"표 ({where}) {row(t['header'])}", *(f"  - {row(r)}" for r in t["rows"])]


def build(
    pages: list[dict],
    chat_extract,
    chat_merge,
    cache_dir: str | Path | None = None,
    names: dict[str, str] | None = None,
    workers: int = 4,
    size: int = CHUNK_CHARS,
) -> dict:
    """문서 쪽 목록 → {"topics", "dropped", "stats"}. names: 문서 id → 사람이 읽는 이름 (프롬프트 · 출처 표시)."""
    cache = Path(cache_dir) if cache_dir else None
    if cache:
        cache.mkdir(parents=True, exist_ok=True)
    names = names or {}
    by_doc: dict[str, list[dict]] = {}
    for p in pages:
        by_doc.setdefault(p["doc_id"], []).append(p)
    cs = chunks(pages, size)

    def one(chunk):
        doc, ps = chunk
        body = "\n\n".join(f"[쪽 {p['page']}]\n{p['text']}" for p in ps)
        user = f'<pages doc="{names.get(doc, doc)}">\n{body}\n</pages>'
        got = _cached(
            cache,
            f"extract-{doc}-p{ps[0]['page']}-{ps[-1]['page']}-{_digest(EXTRACT, user)}.json",
            lambda: ask_json(chat_extract, EXTRACT, user, EXTRACT_FMT),
        )
        return doc, got

    with ThreadPoolExecutor(max(1, workers)) as ex:
        raws = list(ex.map(one, cs))

    entries, dropped = [], []
    for doc, got in raws:
        for e in got.get("entries", []):
            good = []
            for st in e.get("statements", []):
                st = dict(st)
                st["kind"] = norm_kind(st.get("kind", ""))
                why = check_statement(st, by_doc[doc])
                if why:
                    dropped.append({"doc": doc, "title": e["title"], **st, "why": why})
                else:
                    good.append({**st, "doc": doc})
            if good:
                entries.append(
                    {
                        "id": f"E{len(entries) + 1:03d}",
                        "doc": doc,
                        "title": e["title"],
                        "category": _cat(e.get("category", "")),
                        "statements": good,
                    }
                )

    groups = []
    for ci, cat in enumerate(CATS):
        mine = [e for e in entries if e["category"] == cat]
        if len(mine) <= 1:
            groups += [
                {"title": e["title"], "category": cat, "ids": [e["id"]]} for e in mine
            ]
            continue
        listing = [
            {
                "id": e["id"],
                "doc": names.get(e["doc"], e["doc"]),
                "title": e["title"],
                "first": e["statements"][0]["text"][:80],
            }
            for e in mine
        ]
        user = f"<entries>\n{json.dumps(listing, ensure_ascii=False)}\n</entries>"
        got = _cached(
            cache,
            f"merge-{ci:02d}-{_digest(MERGE, user)}.json",
            lambda: ask_json(chat_merge, MERGE, user, MERGE_FMT),
        )
        groups += [{**g, "category": cat} for g in got.get("groups", [])]

    by_id = {e["id"]: e for e in entries}
    used: set[str] = set()
    topics_raw = []
    for g in groups:
        members = [by_id[i] for i in g["ids"] if i in by_id and i not in used]
        used |= {e["id"] for e in members}
        if members:
            topics_raw.append(
                {"title": g["title"], "category": g["category"], "members": members}
            )
    for e in entries:  # 묶기에서 빠진 항목은 혼자 한 주제
        if e["id"] not in used:
            topics_raw.append(
                {"title": e["title"], "category": e["category"], "members": [e]}
            )

    topics = []
    order = sorted(topics_raw, key=lambda t: (CATS.index(t["category"]), t["title"]))
    for i, t in enumerate(order, 1):
        seen, stmts = set(), []
        for e in t["members"]:
            for st in e["statements"]:
                k = _norm(st["quote"])
                if k not in seen:
                    seen.add(k)
                    stmts.append(st)
        topics.append(
            {
                "id": f"T{i:03d}",
                "title": t["title"],
                "category": t["category"],
                "docs": sorted({s["doc"] for s in stmts}),
                "statements": stmts,
            }
        )
    kept = sum(len(e["statements"]) for e in entries)
    total = kept + len(dropped)
    stats = {
        "chunks": len(cs),
        "entries": len(entries),
        "topics": len(topics),
        "statements": sum(len(t["statements"]) for t in topics),
        "quote_pass_rate": round(kept / total, 3) if total else None,
        "dropped": len(dropped),
    }
    return add_structure(
        {"topics": topics, "dropped": dropped, "stats": stats, "prompts": PROMPTS},
        pages,
    )


def save(wiki: dict, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(
        json.dumps(wiki, ensure_ascii=False, indent=1), encoding="utf-8"
    )


def load_wiki(path: str | Path) -> dict:
    """위키 파일 → {"topics", ...}. 시제품의 index.json(주제 목록만 있는 파일)도 읽는다."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(d, list):
        d = {"topics": d, "dropped": [], "stats": {}}
    for t in d["topics"]:
        t.setdefault("docs", sorted({s["doc"] for s in t["statements"]}))
        for s in t["statements"]:
            s["kind"] = norm_kind(s.get("kind", ""))
    return d


def topic_pages(topic: dict) -> dict[str, set[int]]:
    """주제의 문장이 나온 쪽: {문서: {쪽}}."""
    out: dict[str, set[int]] = {}
    for s in topic["statements"]:
        out.setdefault(s["doc"], set()).add(s["page"])
    return out
