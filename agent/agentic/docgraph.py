"""문서 그래프 시제품 (12/24 하윤 제안 "문서가 1장 2장으로 나뉘니까 노드랑 관계 · 예외로 그래프를 만들어 놓기").

왜: 출제 v1.1 검수에서 걸린 것 대부분이 '바로 옆을 다시 안 봄'(M-02 같은 표 다른 행 · M-12 바로 아래 ※ 군 지역)과
'이어지는 규정을 못 이음'(선임 30일 → 신고 14일)이었다. 질문을 만들 때마다 문서 전문을 다시 읽히는 대신,
문서를 한 번 규정 노드 + 관계(예외 · 같은 표 · 이어짐 · 참조 · 조건)로 펴 두면 출제 · 채점 · 약점 지도가 같이 쓸 수 있다.

    ① 절 나누기      코드   여러 단 번호 제목(3.1.1.)으로 절을 가름. 목차 쪽의 같은 제목은 마지막 것(본문)만 씀
    ② 절 안 노드     LLM    agent.graph: 절 몇 개씩 묶어 → 규정 노드 + 절 안 관계. 코드가 ※ · 다만 문장을 예외 후보로 줌
    ③ 인용 확인      코드   노드 인용이 원문에 있나 (없으면 노드 · 그 관계 버림)
    ④ 같은 표 행     코드   같은 쪽 같은 표의 바로 이웃 행끼리 '같은 표' (M-02: 비상경보장치 ↔ 간이소화장치)
    ⑤ 놓친 관계      LLM    agent.graph-link: 노드 목록(인용 없이 짧게)만 보고 다른 절끼리 이어짐 · 참조 · 예외 + 같은 절 이어짐

새 라이브러리 없이 JSON으로 저장. 시제품이라 문서 2개(PUB-D01 · PUB-D05)로 먼저 본다.
"""

from __future__ import annotations

import html
import json
import re

from prompts import load

from agentic.author2 import _locate
from agentic.author3 import CLUE, _norm, _units
from agentic.llm import S, ask_json, obj, schema

PROMPTS = {
    "agent.graph": "v1.0",
    "agent.graph-link": "v1.1",  # v1.1: 같은 절 안의 이어짐도
    "agent.graph-chain": "v1.0",  # 코드가 고른 기한 사슬 후보 쌍만 확인
}
GRAPH = load("agent.graph", PROMPTS["agent.graph"])
LINK = load("agent.graph-link", PROMPTS["agent.graph-link"])
CHAIN = load("agent.graph-chain", PROMPTS["agent.graph-chain"])

KINDS = ["의무", "기준", "절차", "기한", "금액", "제재", "정의", "예외", "안내"]
RELS = ["예외", "이어짐", "참조", "조건"]
INT = {"type": "integer"}
ARR_S = {"type": "array", "items": S}
NODE = obj(
    {
        "id": S,
        "kind": {"type": "string", "enum": KINDS},
        "subject": S,
        "condition": S,
        "result": S,
        "values": ARR_S,
        "unstated": ARR_S,
        "quote": S,
        "page": INT,
    }
)
EDGE = obj({"src": S, "dst": S, "rel": {"type": "string", "enum": RELS}, "note": S})
GRAPH_FMT = schema(
    "graph",
    {
        "nodes": {"type": "array", "items": NODE},
        "edges": {"type": "array", "items": EDGE},
    },
)
LINK_FMT = schema("links", {"edges": {"type": "array", "items": EDGE}})
CHAIN_FMT = schema(
    "chains",
    {
        "items": {
            "type": "array",
            "items": obj({"pair": INT, "linked": {"type": "boolean"}, "note": S}),
        }
    },
)

BATCH_CHARS = 9000  # 한 번에 보낼 절 글자 수 (절 하나가 더 길면 그 절만)
# 같은 표에서 몇 행 안쪽까지 이을지. 12/24 시제품은 4행(관계 174개로 시끄러움) → 바로 이웃만 (Astra 검토).
# 이름도 '대안'에서 '같은 표'로: 같은 표의 행은 서로 대안일 수도, 함께 적용될 수도 있음
TABLE_NEAR = 1
MOST_CLUE_HINTS = 12

_HEAD = re.compile(
    r"^(\d+(?:\.\d+)+)\.?\s+(\S.{0,45})$"
)  # 3.1.1. 제목 (한 단 '1.'은 목록 항목과 헷갈려 안 씀)
_NOISE = re.compile(r"^(?:찾기 쉬운 생활법령|\d+\s*/\s*\d+|\[표\].*|\|[\s|:-]*\|)$")


def sections(doc: str, pages: list[dict]) -> list[dict]:
    """① 쪽 목록 → 절 [{id, doc, title, pages, text}]. text에는 쪽이 바뀌는 곳마다 [쪽 N]."""
    lines = []  # (쪽, 줄)
    for p in sorted(pages, key=lambda p: p["page"]):
        for line in p["text"].splitlines():
            t = line.strip()
            if t and not _NOISE.match(t):
                lines.append((p["page"], t))
    last = {}  # 제목 번호 → 마지막으로 나온 줄 위치 (앞쪽 목차는 건너뜀)
    for i, (_, t) in enumerate(lines):
        m = _HEAD.match(t)
        if m:
            last[m.group(1)] = i
    starts = sorted((i, num) for num, i in last.items())
    out = []
    for k, (i, num) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        body = lines[i + 1 : end]
        if not body:
            continue
        text, cur = [], None
        for pg, t in body:
            if pg != cur:
                text.append(f"[쪽 {pg}]")
                cur = pg
            text.append(t)
        out.append(
            {
                "id": num,
                "doc": doc,
                "title": _HEAD.match(lines[i][1]).group(2).strip(),
                "pages": sorted({pg for pg, _ in body}),
                "text": "\n".join(text),
            }
        )
    return out


def clue_hints(sec: dict) -> list[str]:
    """절 안의 ※ · 다만 · 제외 … 문장 (예외 후보로 LLM에 줌)."""
    units = _units(re.sub(r"\[쪽 \d+\]", "", sec["text"]))
    got = [u for u in units if not u.startswith("|") and CLUE.search(u)]
    return got[:MOST_CLUE_HINTS]


def batches(secs: list[dict]) -> list[list[dict]]:
    out: list[list[dict]] = []
    size = 0
    for s in secs:
        if not out or size + len(s["text"]) > BATCH_CHARS:
            out.append([])
            size = 0
        out[-1].append(s)
        size += len(s["text"])
    return out


def _user(batch: list[dict]) -> str:
    parts = []
    for s in batch:
        hints = "\n".join(f"- {h}" for h in clue_hints(s))
        parts.append(
            f'<section id="{s["id"]}" title="{s["title"]}">\n{s["text"]}\n</section>\n'
            f'<clues section="{s["id"]}">\n{hints}\n</clues>'
        )
    return "<sections>\n" + "\n".join(parts) + "\n</sections>"


def _table_of(node: dict, pages: list[dict]) -> tuple[int, int, int] | None:
    """노드 인용이 표 행이면 (쪽, 표 번호, 행 번호)."""
    if not node["quote"].lstrip().startswith("|"):
        return None
    p = next((p for p in pages if p["page"] == node["page"]), None)
    if p is None:
        return None
    q = _norm(node["quote"])[:30]
    table, prev_row = -1, False
    for i, u in enumerate(_units(p["text"])):
        row = u.startswith("|")
        if row and not prev_row:
            table += 1
        prev_row = row
        if row and q and q in _norm(u):
            return (p["page"], table, i)
    return None


def extract(doc: str, pages: list[dict], chat) -> dict:
    """② · ③ · ④: 절마다 노드 + 절 안 관계, 인용 확인, 같은 표 이웃 행. → {sections, nodes, edges, dropped}"""
    secs = sections(doc, pages)
    nodes: list[dict] = []
    edges: list[dict] = []
    dropped: list[dict] = []
    for batch in batches(secs):
        got = ask_json(chat, GRAPH, _user(batch), GRAPH_FMT)
        ids = {s["id"] for s in batch}
        rename = {}  # LLM id → 우리 id (절 번호 + 순번, 코드가 다시 매김)
        count: dict[str, int] = {}
        for n in got.get("nodes", []):
            sec = n["id"].split("#")[0]
            if sec not in ids:  # 절 번호가 틀리면 쪽으로 찾음
                sec = next(
                    (s["id"] for s in batch if n["page"] in s["pages"]), batch[0]["id"]
                )
            found = _locate(n["quote"], n["page"], pages)
            if found is None:
                dropped.append(
                    {"why": "인용이 원문에 없음", "quote": n["quote"][:80], "sec": sec}
                )
                continue
            count[sec] = count.get(sec, 0) + 1
            nid = f"{doc}:{sec}#{count[sec]}"
            rename[n["id"]] = nid
            nodes.append(
                {**n, "id": nid, "doc": doc, "section": sec, "page": found["page"]}
            )
        for e in got.get("edges", []):
            src, dst = rename.get(e["src"]), rename.get(e["dst"])
            if src and dst and src != dst:
                edges.append({**e, "src": src, "dst": dst, "by": "절 안"})
            else:
                dropped.append({"why": "관계 끝 노드가 없음", "edge": e})
    edges += table_edges(nodes, pages)
    return {"sections": secs, "nodes": nodes, "edges": edges, "dropped": dropped}


def table_edges(nodes: list[dict], pages: list[dict]) -> list[dict]:
    """④ 같은 쪽 같은 표에서 TABLE_NEAR행 안쪽의 행 노드끼리 '같은 표' (옆 행이 답을 바꾸는지 봐야 함, M-02)."""
    rows = [(n, _table_of(n, pages)) for n in nodes]
    rows = [(n, t) for n, t in rows if t]
    out = []
    for i, (a, ta) in enumerate(rows):
        for b, tb in rows[i + 1 :]:
            if ta[:2] == tb[:2] and 0 < abs(ta[2] - tb[2]) <= TABLE_NEAR:
                out.append(
                    {
                        "src": a["id"],
                        "dst": b["id"],
                        "rel": "같은 표",
                        "note": "같은 표의 이웃 행",
                        "by": "코드",
                    }
                )
    return out


def _brief(n: dict) -> dict:
    return {
        "id": n["id"],
        "section": n["section"],
        "kind": n["kind"],
        "subject": n["subject"],
        "condition": n["condition"],
        "result": n["result"],
        "values": n["values"],
    }


def link(graph: dict, chat) -> None:
    """⑤ 놓친 관계: 노드 목록만 보고 (문서 전문 없이) 절 사이 관계 + 같은 절 이어짐 → graph['edges']에 더함."""
    nodes = graph["nodes"]
    if len(nodes) < 2:
        return
    by = {n["id"]: n for n in nodes}
    brief = "\n".join(json.dumps(_brief(n), ensure_ascii=False) for n in nodes)
    got = ask_json(chat, LINK, f"<nodes>\n{brief}\n</nodes>", LINK_FMT)
    have = {(e["src"], e["dst"]) for e in graph["edges"]}
    for e in got.get("edges", []):
        a, b = by.get(e["src"]), by.get(e["dst"])
        same = bool(a and b) and a["section"] == b["section"]
        # 같은 절은 이어짐만 받음 (절 단계가 같은 절 안의 먼 기한끼리를 놓침: CX-01 퇴직 30일 선임 → 14일 신고)
        if not a or not b or e["src"] == e["dst"] or (same and e["rel"] != "이어짐"):
            graph["dropped"].append({"why": "놓친 관계로 받을 수 없음", "edge": e})
            continue
        if (e["src"], e["dst"]) not in have:
            graph["edges"].append({**e, "by": "같은 절 이어짐" if same else "절 사이"})
            have.add((e["src"], e["dst"]))


# 기한 사슬 후보 (12/24 허브 실험 규칙 B): B가 'X한 날부터'로 기한을 세고, A의 결과가 'X해야'로 그 행동을 요구하면 A → B.
# CX-01(퇴직일부터 30일 안에 선임 → 선임한 날부터 14일 안에 신고)처럼 같은 절 안에서 멀리 떨어진 기한을
# 절 단계 · graph-link 둘 다 놓쳤음. 실험(D01): 후보 25 · 맞음 16, 틀린 9는 전부 관리자 선임 ↔ 보조자 신고 엇갈림
_START = re.compile(
    r"([가-힣]{2,6}?)(?:을|를)?\s?(?:한|된|받은|마친|끝난)\s?날\s?(?:부터|로부터)"
)
_DUTY = "(?:해야|하여야|할 것|하고|해 |하며)"
_WORD = re.compile(r"[가-힣]+")
_PARTICLE = re.compile(
    r"(?:으로부터|로부터|에서|에게|으로|부터|까지|이나|에는|은|는|이|가|을|를|의|에|로|와|과|도|만)$"
)


def _words(n: dict) -> set[str]:
    """띄어쓰기 단위 낱말에서 조사를 떼고 3글자 이상만 (허브 실험과 같은 방식)."""
    got = {_PARTICLE.sub("", w) for w in _WORD.findall(_text(n))}
    return {w for w in got if len(w) >= 3}


def _text(n: dict) -> str:
    return f"{n['subject']} {n['condition']} {n['result']}"


def _object(n: dict, act: str) -> str:
    """B에서 그 행동의 대상 ('소방안전관리보조자를 선임한' → 소방안전관리보조자). 없으면 ""."""
    m = re.search(
        r"([가-힣]{2,15})(?:을|를)\s?" + re.escape(act) + r"(?:한|된|받은)", _text(n)
    )
    return m.group(1) if m else ""


def chain_candidates(nodes: list[dict]) -> list[dict]:
    """코드만으로 기한 사슬 후보 A → B. 둘이 3글자 이상 낱말을 하나는 같이 쓰고,
    B가 행동의 대상을 밝혔으면 A에도 그 대상이 있어야 함 (관리자 ↔ 보조자 엇갈림 거르기)."""
    starts = {}
    for n in nodes:
        acts = {m.group(1) for m in _START.finditer(n["condition"] + " " + n["result"])}
        if acts:
            starts[n["id"]] = acts
    words = {n["id"]: _words(n) for n in nodes}
    out = []
    for b in nodes:
        for act in sorted(starts.get(b["id"], ())):
            target = _object(b, act)
            for a in nodes:
                if a["id"] == b["id"]:
                    continue
                if not re.search(re.escape(act) + _DUTY, a["result"] + " "):
                    continue
                if target and _norm(target) not in _norm(_text(a)):
                    continue
                if not words[a["id"]] & words[b["id"]]:
                    continue
                out.append(
                    {"src": a["id"], "dst": b["id"], "act": act, "target": target}
                )
    return out


def chains(graph: dict, chat) -> None:
    """기한 사슬: 코드 후보 쌍만 LLM이 확인 → '이어짐' (by '기한 사슬'). 후보가 없으면 부르지 않음."""
    by = {n["id"]: n for n in graph["nodes"]}
    # 12/24 Astra 검토 2: 다른 관계(조건 등)가 있어도 이어짐은 따로 확인 — 이미 이어짐인 쌍만 뺌
    have = {(e["src"], e["dst"]) for e in graph["edges"] if e["rel"] == "이어짐"}
    cands = [
        c for c in chain_candidates(graph["nodes"]) if (c["src"], c["dst"]) not in have
    ]
    graph["chainCandidates"] = len(cands)
    if not cands:
        return
    pairs = [
        {
            "pair": i,
            "A": _brief(by[c["src"]]),
            "B": _brief(by[c["dst"]]),
            "action": c["act"],
        }
        for i, c in enumerate(cands, 1)
    ]
    user = (
        "<pairs>\n"
        + "\n".join(json.dumps(p, ensure_ascii=False) for p in pairs)
        + "\n</pairs>"
    )
    got = {
        it["pair"]: it for it in ask_json(chat, CHAIN, user, CHAIN_FMT).get("items", [])
    }
    for i, c in enumerate(cands, 1):
        it = got.get(i)
        if it and it["linked"]:
            graph["edges"].append(
                {
                    "src": c["src"],
                    "dst": c["dst"],
                    "rel": "이어짐",
                    "note": it["note"],
                    "by": "기한 사슬",
                }
            )
        else:
            graph["dropped"].append(
                {
                    "why": "기한 사슬 후보를 LLM이 아니라고 함"
                    if it
                    else "기한 사슬 확인 답이 없음",
                    "edge": c,
                }
            )


def build(doc: str, pages: list[dict], chats: dict) -> dict:
    """문서 하나 → 그래프. chats: {"graph", "link", "chain"} (부품별 비용, chain이 없으면 link로)."""
    g = extract(doc, pages, chats["graph"])
    link(g, chats["link"])
    chains(g, chats.get("chain", chats["link"]))
    return g


def stats(g: dict) -> dict:
    from collections import Counter

    return {
        "sections": len(g["sections"]),
        "nodes": len(g["nodes"]),
        "edges": len(g["edges"]),
        "byKind": dict(Counter(n["kind"] for n in g["nodes"])),
        "byRel": dict(Counter(e["rel"] for e in g["edges"])),
        "dropped": len(g["dropped"]),
        "unstated": sum(len(n["unstated"]) for n in g["nodes"]),
        "chainCandidates": g.get("chainCandidates", 0),
        "chainEdges": sum(1 for e in g["edges"] if e.get("by") == "기한 사슬"),
    }


def to_html(graphs: dict[str, dict]) -> str:
    """검토용 한 장: 절마다 노드 표 + 관계."""
    e_ = html.escape
    out = [
        "<!doctype html><meta charset=utf-8><title>문서 그래프 시제품</title>",
        "<style>body{font:14px/1.5 sans-serif;margin:24px;max-width:1200px}"
        "table{border-collapse:collapse;width:100%;margin:6px 0 18px}"
        "td,th{border:1px solid #ddd;padding:4px 6px;vertical-align:top}"
        "th{background:#f4f4f4}.k{white-space:nowrap}.q{color:#555;font-size:12px}"
        ".rel{display:inline-block;padding:0 6px;border-radius:8px;background:#eef}"
        "h2{margin-top:36px}h3{margin:18px 0 4px}</style>",
        "<h1>문서 그래프 시제품</h1>",
    ]
    for doc, g in graphs.items():
        s = stats(g)
        out.append(
            f"<h2>{e_(doc)}</h2><p>절 {s['sections']} · 노드 {s['nodes']} · 관계 {s['edges']}"
            f" · 버림 {s['dropped']}<br>노드 종류 {e_(json.dumps(s['byKind'], ensure_ascii=False))}"
            f"<br>관계 종류 {e_(json.dumps(s['byRel'], ensure_ascii=False))}</p>"
        )
        by = {n["id"]: n for n in g["nodes"]}
        for sec in g["sections"]:
            ns = [n for n in g["nodes"] if n["section"] == sec["id"]]
            if not ns:
                continue
            out.append(
                f"<h3>{e_(sec['id'])} {e_(sec['title'])} <small>(쪽 {sec['pages'][0]}~{sec['pages'][-1]})</small></h3>"
                "<table><tr><th>id</th><th>종류</th><th>누가 · 조건 → 결과</th><th>값</th><th>안 적힌 것</th><th>관계</th></tr>"
            )
            for n in ns:
                rel = [
                    f"<span class=rel>{e_(x['rel'])}</span> → {e_(x['dst'].split(':')[1])}"
                    f" <small>{e_(by[x['dst']]['subject'][:20])}</small>"
                    for x in g["edges"]
                    if x["src"] == n["id"]
                ] + [
                    f"← <span class=rel>{e_(x['rel'])}</span> {e_(x['src'].split(':')[1])}"
                    for x in g["edges"]
                    if x["dst"] == n["id"]
                ]
                out.append(
                    f"<tr><td class=k>{e_(n['id'].split(':')[1])}</td><td class=k>{e_(n['kind'])}</td>"
                    f"<td><b>{e_(n['subject'])}</b> · {e_(n['condition'])} → {e_(n['result'])}"
                    f"<div class=q>[쪽 {n['page']}] {e_(n['quote'][:200])}</div></td>"
                    f"<td>{e_(', '.join(n['values']))}</td><td>{e_(', '.join(n['unstated']))}</td>"
                    f"<td>{'<br>'.join(rel)}</td></tr>"
                )
            out.append("</table>")
    return "\n".join(out)
