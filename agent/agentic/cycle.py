"""한 사이클 조립 부품 (12/28 최종 구조, LLM은 넘겨받은 함수만 부름).

① 색인      wiki.build / load_wiki (+ 혼합 검색은 Runtime.load_docs)
② 설계서    design.plan → 주제마다 유형
③ 출제      주제마다 author3.author_doc (그 주제 쪽 ±PAD쪽만 보여 주고, 함정 확인은 등록 문서 전체)
④ 시험지    '사용'만 → regression suite (to_suite) + 반례 표(counters)
⑤ 본 시험   Runner.regression
⑥ 강건성    맞힌 문항 → robust.build → regression 한 번 더
⑦ 탐색      틀린 문항을 씨앗으로 Runner.explore (vet가 묻기 전에 거름). 본 점수와 따로
⑧ 감사      audit.run (틀린 문항 + 반례 문항 + 맞힌 문항 표본을 강한 모델로 다시 풀기)
⑨ 지표      metrics.compute → report_html.render
"""

from __future__ import annotations

import hashlib
import json
import re

from agentic.design import by_topic
from agentic.vet import similarity

DUP_SIM = 0.6  # 질문 글자 2-gram 겹침이 이 이상이면 같은 질문으로 봄
PAD = 1  # 주제 쪽 앞뒤로 몇 쪽 더 보여 줄지 (표 머리 · 단서 조항이 옆 쪽에 있는 일이 많음)


def window(doc_pages: list[dict], pages: list[int], pad: int = PAD) -> list[dict]:
    """문서 쪽 목록에서 pages ±pad 쪽만 (순서 유지). 못 찾으면 문서 전체."""
    want = {p + d for p in pages for d in range(-pad, pad + 1)}
    got = [p for p in doc_pages if p["page"] in want]
    return got or doc_pages


MAX_FOCUS_CLAIMS = 15


def topic_focus(topic: dict, doc: str) -> str:
    """출제자에게 넘길 초점: 위키 주제 제목 + 그 문서의 주장 (점검 표시 없는 것, 쪽 번호와 함께)."""
    st = [
        s
        for s in topic.get("statements", [])
        if s.get("doc") == doc and not s.get("lint")
    ]
    lines = [
        f"- ({s['page']}쪽, {s.get('kind', '')}) {s['text']}"
        for s in st[:MAX_FOCUS_CLAIMS]
    ]
    return (
        f"위키 주제: {topic.get('title', '')} ({topic.get('category', '')})\n이 주제의 주장:\n"
        + "\n".join(lines)
    )


def author_topics(
    rows: list[dict],
    by_doc: dict[str, list[dict]],
    run_one,
    on_error=None,
    wiki: dict | None = None,
) -> list[dict]:
    """설계서 행 → 주제마다 run_one(doc, pages, types, focus) 결과(author3 결과 목록). 결과마다 topic · topicTitle을 붙임.
    wiki가 있으면 그 주제의 주장을 초점(focus)으로 넘김 (12/28: 옆 쪽 다른 주제로 빠지는 것 막기), 없으면 "".
    on_error(e) → 계속할지 (False면 멈춤, 예산 소진 등). 주제 하나가 실패해도 나머지는 계속."""
    tmap = {t["id"]: t for t in (wiki or {}).get("topics", [])}
    out: list[dict] = []
    for g in by_topic(rows):
        doc_pages = by_doc.get(g["doc"]) or []
        focus = topic_focus(tmap[g["topic"]], g["doc"]) if g["topic"] in tmap else ""
        try:
            got = run_one(g["doc"], window(doc_pages, g["pages"]), g["types"], focus)
        except Exception as e:  # noqa: BLE001
            out.append(
                {
                    "ok": False,
                    "doc": g["doc"],
                    "q": None,
                    "why": f"{type(e).__name__}: {e}"[:200],
                    "flags": [],
                }
            )
            out[-1].update(topic=g["topic"], topicTitle=g["title"])
            if on_error and not on_error(e):
                break
            continue
        for r in got:
            r["topic"], r["topicTitle"], r["focused"] = (
                g["topic"],
                g["title"],
                bool(focus),
            )
        out += got
    return out


def _flip(r: dict) -> dict:
    f = (r.get("point") or {}).get("flip") or {}
    ev = f.get("evidence") or []
    quote = " / ".join(
        e.get("quote", "") for e in ev if isinstance(e, dict) and e.get("quote")
    )
    return {"change": f.get("change", ""), "after": f.get("after", ""), "quote": quote}


def to_suite(results: list[dict], suite_id: str, title: str = "") -> tuple[dict, dict]:
    """author3 결과의 '사용' 문항 → (regression suite, {qid: 반례}). qid는 Q001부터."""
    qs, counters, skipped = [], {}, []
    for r in results:
        if r.get("disposition") != "사용" or not r.get("q"):
            continue
        q = r["q"]
        ev = q.get("evidence") or []
        # 주제가 달라도 출제자가 같은 옆 쪽에서 같은 질문을 낼 수 있음 (12/28 E2E: T001 · T127 둘 다 '해지 3년 부활')
        dup = next(
            (
                x["qid"]
                for x in qs
                if similarity(x["question"], q["question"]) >= DUP_SIM
                or x["answer_key"] == _key(q)
            ),
            "",
        )
        if dup:
            skipped.append(
                {
                    "question": q["question"],
                    "duplicateOf": dup,
                    "topic": r.get("topic", ""),
                }
            )
            continue
        qid = f"Q{len(qs) + 1:03d}"
        qs.append(
            {
                "qid": qid,
                "question": q["question"],
                "clarify_with": "",
                "origin": "suite",
                "intended": "" if q["type"] == "문서에 없음" else q["answer"],
                "intended_quote": " / ".join(e.get("quote", "") for e in ev),
                "chunk_id": (ev[0].get("chunkId") if ev else "") or "",
                "level": "",
                "persona": "",
                "skill": q["type"],
                "doc": r["doc"],
                "topic": r.get("topic", ""),
                "parent": None,
                "finding": None,
                "answer_key": _key(q),
            }
        )
        f = _flip(r)
        if f["change"].strip() and f["after"].strip():
            counters[qid] = f
    for x in qs:
        x.pop("answer_key")
    s = {
        "suite_id": suite_id,
        "from_run": None,
        "title": title,
        "personas": [],
        "questions": qs,
    }
    s["hash"] = suite_hash(qs)
    s["skippedDuplicates"] = skipped
    return s, counters


def _key(q: dict) -> tuple:
    """같은 근거 인용 + 같은 답이면 같은 문항."""
    quotes = tuple(
        sorted(re.sub(r"\s+", "", e.get("quote", "")) for e in q.get("evidence") or [])
    )
    return (quotes, re.sub(r"\s+", "", q.get("answer", "")))


def suite_hash(qs: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps(qs, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()[:16]


GOOD = {"grounded", "unknown_ok", "clarified"}


def passed(items: list[dict], questions: list[dict]) -> list[dict]:
    """본 시험에서 맞힌 문항의 시험지 질문 (강건성 출발점)."""
    ok = {
        it["qid"]
        for it in items
        if not it.get("error") and (it.get("verdict") or {}).get("verdict") in GOOD
    }
    return [q for q in questions if q["qid"] in ok]


def seeds_from_wrong(items: list[dict], n: int) -> list[dict]:
    """틀린 문항 → 탐색 씨앗 (explore seeds 모양). 함정 문항은 빼고, 앞에서부터 n개."""
    out = []
    for it in items:
        v = (it.get("verdict") or {}).get("verdict")
        if it.get("error") or v in GOOD or not it.get("intended"):
            continue
        out.append(
            {
                "id": f"S{len(out) + 1:03d}",
                "text": it["question"],
                "intended": it["intended"],
                "intended_quote": it.get("intended_quote", ""),
                "chunk_id": it.get("chunk_id", ""),
                "skill": it.get("skill", ""),
            }
        )
        if len(out) >= n:
            break
    return out
