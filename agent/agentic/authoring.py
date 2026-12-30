"""호스트 출제: MCP로 연결한 사용자 Agent(강한 모델)가 질문을 내고, MARKER는 검증 · 채점만 (12/27 하윤 결정).

12/27 원인 가르기: 출제 품질은 구조보다 모델이 가름 (Sonnet 38/40, Haiku 10/12). 사용자 Agent가 강한 모델이면
출제는 그쪽이 하고, MARKER는 그 질문을 독립으로 검증한다:
    ① 코드 검사   author2.check (인용이 원문에 있나 · 질문만으로 읽히나 · 유형 모양) + 답 앞뒤 모순
    ② 다시 풀기   MARKER 쪽 모델이 정답을 가린 채 문서로 다시 풂 (agent.recheck v1.1) → 답이 다르면 제외,
                  조건 빠짐 · 다른 답 가능이면 사람 확인. 되묻기 문항은 '조건 빠짐'이 나와야 성공
    ③ 시험지      '사용'만 suite.json에 쌓음 → start_regression으로 봇을 묻고 채점

출제 안내(agent.hostguide)는 Astra 30/30 방법을 도구 이름에 맞춰 옮긴 것.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from prompts import load

from agentic.author2 import check, doc_block
from agentic.author3 import (
    RECHECK3,
    RECHECK3_FMT,
    answer_contradicts,
    finalize,
    recheck3_verdict,
)
from agentic.author4 import clarify_verdict
from agentic.llm import ask_json, by_number

PROMPTS = {"agent.hostguide": "v1.0", "agent.recheck": "v1.1"}
GUIDE = load("agent.hostguide", PROMPTS["agent.hostguide"])
TYPES = {
    "직접 확인",
    "조건 적용",
    "예외 판단",
    "근거 연결",
    "전제 교정",
    "문서에 없음",
    "되묻기",
}
PAGES_MAX = 5
SNIPPET = 600


def list_documents(lib) -> list[dict]:
    by: dict[str, list[int]] = {}
    for p in lib.pages:
        by.setdefault(p["doc_id"], []).append(p["page"])
    return [
        {"doc": d, "pages": len(ps), "first": min(ps), "last": max(ps)}
        for d, ps in sorted(by.items())
    ]


def read_pages(lib, doc: str, start: int, end: int) -> dict:
    end = min(end, start + PAGES_MAX - 1)
    got = sorted(
        (p for p in lib.pages if p["doc_id"] == doc and start <= p["page"] <= end),
        key=lambda p: p["page"],
    )
    return {
        "doc": doc,
        "pages": [{"page": p["page"], "text": p["text"]} for p in got],
        "note": f"한 번에 {PAGES_MAX}쪽까지" if not got else "",
    }


def search_docs(lib, query: str, k: int = 5) -> list[dict]:
    return [
        {
            "doc": h["doc_id"],
            "page": h["page"],
            "score": h.get("score"),
            "text": h["text"][:SNIPPET],
        }
        for h in lib.hybrid(query, min(k, 10))
    ]


def _normalize(raw: dict) -> dict:
    t = (raw.get("type") or "").strip()
    q = {
        "doc": (raw.get("doc") or "").strip(),
        "type": t,
        "question": (raw.get("question") or "").strip(),
        "answer": (raw.get("answer") or "").strip(),
        "evidence": [
            {"page": int(e.get("page") or 0), "quote": (e.get("quote") or "").strip()}
            for e in raw.get("evidence") or []
        ],
        "why_hard": raw.get("why_hard") or "",
        "premise": (raw.get("premise") or "").strip(),
        "clarify_with": (raw.get("clarify_with") or "").strip(),
        "scope": raw.get("scope") or "",
        "fixed": "",
        "common_knowledge": False,
    }
    # 전제 교정의 틀린 전제는 질문 안에 있음: 비어 있으면 질문으로 채움 (호스트 출제에선 칸을 자주 비움)
    if t == "전제 교정" and not q["premise"]:
        q["premise"] = q["question"]
    return q


def code_issue(q: dict, pages_by_doc: dict[str, list[dict]]) -> str:
    if q["type"] not in TYPES:
        return f"유형이 목록에 없음: {q['type']}"
    pages = pages_by_doc.get(q["doc"])
    if pages is None:
        return f"문서가 없음: {q['doc']}"
    if q["type"] == "되묻기" and not q["clarify_with"]:
        return "되묻기인데 clarify_with(빠뜨린 조건)가 비어 있음"
    shape = dict(q, type="조건 적용") if q["type"] == "되묻기" else q
    why = check(shape, pages)
    if not why:  # check가 채운 chunkId · 고친 쪽을 원래 문항에도
        q["evidence"] = shape["evidence"]
    return why or answer_contradicts(q)


def vet_questions(lib, questions: list[dict], chat_recheck) -> list[dict]:
    """→ 문항마다 {i, doc, type, question, disposition, why, flags, recheck, q}."""
    pages_by_doc: dict[str, list[dict]] = {}
    for p in lib.pages:
        pages_by_doc.setdefault(p["doc_id"], []).append(p)
    recs = []
    for i, raw in enumerate(questions, 1):
        q = _normalize(raw)
        why = code_issue(q, pages_by_doc)
        recs.append({"i": i, "q": q, "ok": not why, "why": why, "flags": []})
    for doc in sorted({r["q"]["doc"] for r in recs if r["ok"]}):
        live = [r for r in recs if r["ok"] and r["q"]["doc"] == doc]
        lines = "\n".join(f"{n + 1}. {r['q']['question']}" for n, r in enumerate(live))
        text = doc_block(pages_by_doc[doc])
        items = ask_json(
            chat_recheck,
            RECHECK3,
            f'<document id="{doc}">\n{text}\n</document>\n<questions>\n{lines}\n</questions>',
            RECHECK3_FMT,
        ).get("items", [])
        for r, rc in zip(live, by_number(items, len(live))):
            if rc is None:
                r.update(ok=False, why="다시 풀기 답이 모자람")
                continue
            r["recheck"] = rc
            why, flags = (
                clarify_verdict(rc)
                if r["q"]["type"] == "되묻기"
                else recheck3_verdict(r["q"], rc)
            )
            r.update(ok=not why, why=why, flags=flags)
    for r in recs:
        finalize(r)
    return recs


def to_questions(recs: list[dict]) -> list[dict]:
    """'사용' 문항 → suite questions (agentic Item 칸). qid는 add_to_suite가 다시 매김."""
    out = []
    for r in recs:
        if r["disposition"] != "사용":
            continue
        q = r["q"]
        ev = q["evidence"][0] if q["evidence"] else {}
        out.append(
            {
                "qid": "",
                "question": q["question"],
                "clarify_with": q["clarify_with"],
                "origin": "host-author",
                "intended": q["answer"],
                "intended_quote": " / ".join(e["quote"] for e in q["evidence"]),
                "chunk_id": ev.get("chunkId") or "",
                "level": "",
                "persona": "",
                "skill": q["type"],
                "doc": q["doc"],
                "parent": None,
                "finding": None,
            }
        )
    return out


def add_to_suite(path: Path, title: str, new: list[dict]) -> dict:
    """같은 경로의 suite에 쌓음 (질문 글이 같으면 건너뜀)."""
    s = (
        json.loads(path.read_text(encoding="utf-8"))
        if path.exists()
        else {
            "suite_id": f"host-{path.stem}",
            "from_run": None,
            "title": title,
            "personas": [],
            "questions": [],
        }
    )
    have = {q["question"] for q in s["questions"]}
    n = len(s["questions"])
    for q in new:
        if q["question"] in have:
            continue
        n += 1
        s["questions"].append({**q, "qid": f"H{n:03d}"})
        have.add(q["question"])
    s["hash"] = hashlib.sha256(
        json.dumps(s["questions"], ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:16]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    return s


def brief(r: dict) -> dict:
    """호스트에 돌려줄 한 줄 결과 (다시 풀기 답 · 이유 포함, 고쳐 다시 낼 수 있게)."""
    rc = r.get("recheck") or {}
    return {
        "i": r["i"],
        "doc": r["q"]["doc"],
        "type": r["q"]["type"],
        "question": r["q"]["question"],
        "disposition": r["disposition"],
        "why": r["why"],
        "flags": r["flags"],
        "recheckAnswer": (rc.get("answer") or "")[:300],
    }
