"""리포트 · 실행 비교 · 실패 근거 (MCP get_report · compare_runs · explain_failure)."""

from __future__ import annotations

from collections import Counter

from judge.numbers import extract_values, same_value

from agentic import dialogue
from agentic.review import review_reasons, solid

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
        # ③ 채점 결론 (agentic.intent): 맞음 · 틀림 · 확인 필요(출제 의도와 다름, 오답에 안 셈)
        "decisions": dict(Counter(i["verdict"].get("decision", "") for i in graded)),
        # 질의 유형(출제 의도 카드의 skill)별: 물은 수 · 틀림 · 확인 필요
        "bySkill": {
            s: {
                "asked": n,
                "wrong": sum(
                    i.get("skill", "") == s and i["verdict"].get("verdict") in BAD
                    for i in graded
                ),
                "review": sum(
                    i.get("skill", "") == s
                    and i["verdict"].get("decision") == "확인 필요"
                    for i in graded
                ),
            }
            for s, n in Counter(i.get("skill", "") for i in items).items()
        },
        # 봇이 되물은 질문 수와 결과 (agentic.dialogue, 봇 비교용)
        "clarify": dialogue.summary(items),
        # 누가 묻는 질문에서 틀렸나 (페르소나 없는 사람 시드는 "")
        "personas": st.get("personas", []),
        "byPersona": {
            p: {
                "asked": n,
                "wrong": sum(i.get("persona", "") == p for i in wrong),
            }
            for p, n in Counter(i.get("persona", "") for i in items).items()
        },
        "needsReview": _review(graded, st["findings"]),
        "findings": [
            {
                "id": f["fid"],
                "weakness": f["kind"],
                "status": f.get("status", "candidate"),  # confirmed(확인됨) 먼저
                "notes": f.get("notes", []),
                "questions": len(f["items"]),
                "evidence": f["chunk_ids"],
                "examples": [_brief(i) for i in items if i["qid"] in f["items"]][:3],
            }
            for f in sorted(
                st["findings"],
                key=lambda f: f.get("status", "candidate") != "confirmed",
            )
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


def _review(graded: list[dict], findings: list[dict]) -> list[dict]:
    """사람 확인 목록: 심판이 갈린 틀림 · 다시 묻기에서 원인이 바뀐 틀림 · 확인됨 약점을 정한 문항.
    (12/22 Claude · Astra 합의. 예전에는 A · B 엇갈림만 → 둘 다 틀렸다고 한 헛경보(E2b P010)가 빠졌음)"""
    by = {i["qid"]: i for i in graded}
    why: dict[str, list[str]] = {}
    for i in graded:
        v = i["verdict"]
        r = review_reasons(v)
        p = by.get(i.get("parent") or "")
        if (
            i.get("origin") == "paraphrase"
            and p
            and v.get("verdict") in BAD
            and p["verdict"].get("verdict") in BAD
            and v.get("cause") != p["verdict"].get("cause")
        ):
            r.append(
                f"다시 묻기에서 원인 바뀜 ({p['verdict'].get('cause')} → {v.get('cause')})"
            )
        if r:
            why[i["qid"]] = r
    for f in findings:
        if f.get("status") == "confirmed":
            for q in [q for q in f["items"] if q in by and solid(by[q]["verdict"])][:2]:
                why.setdefault(q, []).append(f"확인됨 약점 {f['fid']}의 근거")
    return [{"qid": q, "why": w} for q, w in why.items()]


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


def _wrong_values(item: dict) -> list:
    """채점 B가 '어긋남'으로 본 주장에 든 값 = 봇이 틀리게 단정한 값. 질문에 있던 값은 뺌."""
    asked = extract_values(item.get("question") or "")
    out = []
    for c in ((item.get("verdict") or {}).get("b") or {}).get("claims") or []:
        if str(c.get("status", "")).startswith("contradicts"):
            out += [
                v
                for v in extract_values(c.get("text") or "")
                if not any(same_value(v, q) for q in asked)
            ]
    return out


def compare(a: dict, b: dict) -> dict:
    """이전 실행 a → 새 실행 b. 같은 질문(qid)끼리 맞음 · 틀림 변화."""
    comparable = (
        bool(a.get("suite_hash")) and a.get("suite_hash") == b.get("suite_hash")
    ) or b.get("regraded_from") == a.get("run_id")  # 다시 채점: 같은 봇 답
    va = {i["qid"]: i["verdict"].get("verdict") for i in a["items"] if i["verdict"]}
    vb = {i["qid"]: i["verdict"].get("verdict") for i in b["items"] if i["verdict"]}
    both = sorted(set(va) & set(vb))
    resolved = [q for q in both if va[q] in BAD and vb[q] not in BAD]
    kept = [q for q in both if va[q] in BAD and vb[q] in BAD]
    new = [q for q in both if va[q] not in BAD and vb[q] in BAD]
    ia = {i["qid"]: i for i in a["items"]}
    ib = {i["qid"]: i for i in b["items"]}
    # 둘 다 틀림인데 전에는 없던 틀린 값을 이번에 말함 ('모른다' → 지어냄이 '그대로'에 묻히지 않게)
    worse = [q for q in kept if _wrong_values(ib[q]) and not _wrong_values(ia[q])]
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
        "newWrongValue": worse,
        "excluded": sorted(set(va) ^ set(vb)),
        "changed": {q: f"{va[q]} → {vb[q]}" for q in both if va[q] != vb[q]},
        "wrongBefore": sum(v in BAD for v in va.values()),
        "wrongAfter": sum(v in BAD for v in vb.values()),
    }


def summarize(rep: dict, paths: dict) -> dict:
    """호스트에 돌려줄 짧은 리포트 (12/21, Code Mode 대비).

    전체 리포트는 파일(report.json)로 남기고, 대화에는 숫자 · 약점 이름 · 문항 id · 파일 경로만 넣는다.
    자세한 건 호스트가 explain_failure(문항 하나)로 보거나, 코드로 파일을 읽어 필요한 것만 거른다.
    """
    return {
        k: rep.get(k)
        for k in (
            "runId",
            "mode",
            "status",
            "questions",
            "graded",
            "wrong",
            "verdicts",
            "byOrigin",
            "needsReview",
            "cost",
        )
    } | {
        "failedToGrade": len(rep.get("failedToGrade", [])),
        "findings": [
            {
                "id": f["id"],
                "weakness": f["weakness"],
                "status": f.get("status", "candidate"),
                "questions": f["questions"],
                "exampleQids": [e["qid"] for e in f["examples"]],
            }
            for f in rep.get("findings", [])
        ],
        "agentSteps": len(rep.get("agentSteps", [])),
        "files": paths,
        "next": "문항 하나는 explain_failure, 전체는 files.report(JSON)를 코드로 읽어 거르기",
    }
