"""리포트 · 실행 비교 · 실패 근거 (MCP get_report · compare_runs · explain_failure)."""

from __future__ import annotations

from collections import Counter

BAD = {"partial", "contradiction", "hallucination", "missed"}


def build_report(st: dict) -> dict:
    items = st["items"]
    graded = [i for i in items if i["verdict"]]
    wrong = [i for i in graded if i["verdict"].get("verdict") in BAD]
    by_origin = Counter(i["origin"] for i in items)
    wrong_by_origin = Counter(i["origin"] for i in wrong)
    return {
        "runId": st["run_id"],
        "mode": st["mode"],
        "status": st["status"],
        "bot": st["bot"],
        "questions": len(items),
        "graded": len(graded),
        "failedToGrade": [
            {"qid": i["qid"], "error": i["error"]} for i in items if i["error"]
        ],
        "verdicts": dict(Counter(i["verdict"].get("verdict") for i in graded)),
        "wrong": len(wrong),
        "byOrigin": {
            o: {"asked": n, "wrong": wrong_by_origin.get(o, 0)}
            for o, n in by_origin.items()
        },
        "needsReview": [i["qid"] for i in graded if i["verdict"].get("disagree")],
        "findings": [
            {
                "id": f["fid"],
                "weakness": f["kind"],
                "questions": len(f["items"]),
                "evidence": f["chunk_ids"],
                "examples": [_brief(i) for i in items if i["qid"] in f["items"]][:3],
            }
            for f in st["findings"]
        ],
        "agentSteps": [
            {
                k: s.get(k)
                for k in (
                    "action",
                    "target",
                    "focus",
                    "why",
                    "by",
                    "confidence",
                    "result",
                )
            }
            for s in st["steps"]
        ],
        "cost": st.get("usage", {}),
        "suiteId": st.get("suite_id", ""),
        "error": st.get("error", ""),
    }


def _brief(i: dict) -> dict:
    v = i["verdict"]
    return {
        "qid": i["qid"],
        "question": i["question"],
        "answer": (i["answer"] or "")[:300],
        "verdict": v.get("verdict"),
        "cause": v.get("cause"),
        "evidence": v.get("evidence", ""),
        "intended": i.get("intended", ""),
    }


def explain(st: dict, qid: str) -> dict:
    i = next((x for x in st["items"] if x["qid"] == qid), None)
    if i is None:
        raise KeyError(f"{qid} 문항이 없어요")
    v = i["verdict"]
    return {
        **_brief(i),
        "origin": i["origin"],
        "parent": i["parent"],
        "turns": i["turns"],
        "direct": {
            k: v.get("a", {}).get(k)
            for k in ("verdict", "reason", "evidence", "chunkId", "quoteOk")
        },
        "expectedBased": v.get("b", {}),
        "directionCheck": v.get("clash", []),
        "disagree": v.get("disagree"),
        "escalated": v.get("escalated"),
        "pages": v.get("pages", []),
        "expectedAnswer": v.get("expected", {}),
        "intendedQuote": i.get("intended_quote", ""),
        "error": i["error"],
    }


def compare(a: dict, b: dict) -> dict:
    """이전 실행 a → 새 실행 b. 같은 질문(qid)끼리 맞음 · 틀림 변화."""
    comparable = bool(a.get("suite_hash")) and a.get("suite_hash") == b.get(
        "suite_hash"
    )
    va = {i["qid"]: i["verdict"].get("verdict") for i in a["items"] if i["verdict"]}
    vb = {i["qid"]: i["verdict"].get("verdict") for i in b["items"] if i["verdict"]}
    both = sorted(set(va) & set(vb))
    resolved = [q for q in both if va[q] in BAD and vb[q] not in BAD]
    kept = [q for q in both if va[q] in BAD and vb[q] in BAD]
    new = [q for q in both if va[q] not in BAD and vb[q] in BAD]
    return {
        "comparable": comparable,
        "note": ""
        if comparable
        else "시험지 확인값이 달라요: 같은 시험지로 돌린 실행끼리만 비교하세요",
        "before": a["run_id"],
        "after": b["run_id"],
        "resolved": resolved,
        "kept": kept,
        "new": new,
        "excluded": sorted(set(va) ^ set(vb)),
        "wrongBefore": sum(v in BAD for v in va.values()),
        "wrongAfter": sum(v in BAD for v in vb.values()),
    }
