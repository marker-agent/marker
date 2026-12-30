"""질문 하나가 끝날 때마다 서버에 넘기는 결과 (12/30, 웹에서 실시간으로 보여 주기).

    Runtime.cycle(..., on_result=f) · Runtime.start(..., on_result=f)  →  질문이 끝날 때마다 f(결과)

answer · verdict는 docs/data-format.md의 "답" · "판정" 모양 그대로라 서버가 파일로 받던 것과 같은 함수로 저장한다.
모양 설명은 docs/data-format.md "에이전트가 보내는 결과". 봇 주소 · 헤더 · 키는 넣지 않는다.
"""

from __future__ import annotations

import re

from agentic import intent
from agentic.metrics import grading
from agentic.state import BAD, Item

MOST_EVIDENCE = 5
TYPE = {"전제 교정": "false_premise", "조건 적용": "condition", "예외 판단": "condition"}  # fmt: skip


NOT_IN_DOC = "문서에 없는 내용이에요. 없다고 안내해야 맞아요."


def _expected(item: Item) -> str | None:
    """화면의 "정답". 함정은 출제 때 정답 글을 비워 두기도 해서 무엇이 맞는 답인지 적어 줌."""
    trap = item.skill in intent.TRAP_SKILLS
    return (item.intended or "").strip() or (NOT_IN_DOC if trap else None)


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s or "")


def _type(item: Item) -> str:
    """출제 유형 → 질문 종류 (data-format.md "질문"의 type). 나머지는 short."""
    return "trap" if item.skill in intent.TRAP_SKILLS else TYPE.get(item.skill, "short")


def _evidence(item: Item, v: dict, get) -> list[dict]:
    """정답 근거 → 채점이 인용한 원문 순. 그 쪽에 글자 그대로 있는 문장만 (띄어쓰기 · 줄바꿈은 무시)."""
    a, b = v.get("a") or (v.get("llm") or {}).get("a") or {}, grading(v)
    home = item.chunk_ids or ([item.chunk_id] if item.chunk_id else [])
    asked = [(q, cid) for q in (item.intended_quote or "").split(" / ") for cid in home]
    cited = [(a.get("evidence"), a.get("chunkId"))]
    cited += [(c.get("quote"), c.get("chunkId")) for c in b.get("claims") or []]
    out, seen = [], set()
    for quote, cid in asked + cited:
        flat = _flat(quote)
        if not flat or not cid or flat in seen:
            continue
        page = get(cid)
        if not page or flat not in _flat(page.get("text", "")):
            continue
        seen.add(flat)
        out.append(
            {
                "chunkId": cid,
                "doc": page.get("doc_id", ""),
                "filename": page.get("source", ""),
                "page": page.get("page"),
                "quote": quote.strip(),
            }
        )
    return out[:MOST_EVIDENCE]


def _reason(v: dict) -> str:
    """사람에게 보여 줄 이유 한 덩어리: 표 확인 → 의도한 답과 비교 → 독립 채점."""
    if v.get("tableReasons"):
        return " / ".join(v["tableReasons"])
    if v.get("intentFailed"):
        return "채점 하나가 실패해서 사람이 확인해야 해요."
    if v.get("judge") == "jev":
        return "정답과 맞는 답으로 확인했어요."
    a, b, i = v.get("a") or {}, v.get("b") or {}, v.get("intent") or {}
    parts = [i, a, b]
    if v.get("verdict") in BAD:  # 틀렸다고 한 채점의 이유를 먼저
        parts.sort(key=lambda x: x.get("verdict") not in BAD)
    return next((x["reason"] for x in parts if x.get("reason")), v.get("cause") or "")


def _verdict(item: Item, v: dict, evidence: list[dict]) -> dict:
    flags = []
    verdict, reason = v.get("verdict"), _reason(v)
    if (
        item.error
    ):  # 봇이 답을 못 줌 ↔ 답은 받았는데 채점이 실패 (data-format.md "판정"의 flags)
        no_answer = item.answer is None
        flags = ["no_answer" if no_answer else "judge_failed"]
        verdict = "missed" if no_answer else None
        reason = "봇이 답하지 못했어요." if no_answer else "채점하지 못했어요."
    jev = v.get("jev") or {}
    return {
        "questionId": item.qid,
        "verdict": verdict,
        "judge": v.get("judge") or "llm",
        "score": jev.get("confidence") if v.get("judge") == "jev" else None,
        "escalated": bool(jev) and not jev.get("confident"),
        "reason": reason,
        "evidenceChunkId": evidence[0]["chunkId"] if evidence else None,
        "missingPoints": (grading(v).get("missingPoints") or [])
        if verdict == "partial"
        else [],
        "flags": flags,
        "clarifyCount": item.clarify_count,
    }


def to_result(
    item: Item,
    bot: dict,
    get,
    run_id: str,
    done: int,
    total: int,
    fixed: bool,
    cost_usd: float = 0.0,
) -> dict:
    """get: chunk_id → 쪽 {doc_id, source, page, text} (Library.get). fixed: total이 더 늘거나 줄지 않나.
    cost_usd: 지금까지 쓴 돈 (한 사이클이면 Progress가 앞 단계까지 더한 값으로 바꿈)."""
    v = item.verdict or {}
    evidence = _evidence(item, v, get)
    turns = [{**t, "seq": n} for n, t in enumerate(item.turns, 1)]
    said = next((t for t in reversed(turns) if t.get("role") == "bot"), {})
    return {
        "event": "result",
        "runId": run_id,
        "stage": "",
        "progress": {"done": done, "total": total, "totalFixed": fixed},
        "question": {
            "id": item.qid,
            "type": _type(item),
            "text": item.question,
            "expectedAnswer": _expected(item),
            "sourceChunkId": item.chunk_id or None,
            "origin": item.origin,
            "parentId": item.parent or None,
        },
        "answer": {
            "questionId": item.qid,
            "question": item.question,
            "botName": bot.get("name", ""),
            "botVersion": bot.get("version", ""),
            "answer": item.answer,
            "sources": said.get("sources") or [],
            "latency_ms": item.latency_ms,
            "clarifyCount": item.clarify_count,
            "clarifiedWith": item.clarified or None,
            "turns": turns,
            "error": item.error or None,
        },
        "verdict": _verdict(item, v, evidence),
        "needsReview": v.get("decision") == intent.REVIEW and not item.error,
        "evidence": evidence,
        "cause": None,
        "costUsd": cost_usd,
    }


class Progress:
    """한 사이클 안의 여러 단계(본 시험 · 강건성 · 추가 질문 · 탐색)를 한 줄로 이어 셈."""

    def __init__(self, on_result, only_exam: bool, spent=lambda: 0.0):
        """spent: 부르면 지금까지 쓴 돈(출제 · 앞 단계 포함)을 주는 함수."""
        self.send, self.only_exam, self.done = on_result, only_exam, 0
        self.spent = spent

    def stage(self, name: str):
        """이 단계에 넘길 on_result. 받을 곳이 없으면 None."""
        if self.send is None:
            return None
        before = self.done

        def on_result(r: dict):
            p = r["progress"]
            self.done = before + p["done"]
            self.send(
                {
                    **r,
                    "stage": name,
                    "costUsd": self.spent(),
                    "progress": {
                        "done": self.done,
                        "total": before + p["total"],
                        "totalFixed": self.only_exam and p["totalFixed"],
                    },
                }
            )

        return on_result

    def excluded(self, invalid: dict):
        """감사에서 정답이 틀린 것으로 나온 질문: 이미 보낸 결과를 점수에서 빼라고 알림."""
        for qid, why in invalid.items() if self.send else ():
            self.send(
                {
                    "event": "excluded",
                    "questionId": qid,
                    "reason": str(why),
                    "costUsd": self.spent(),
                }
            )
