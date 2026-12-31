"""가짜 MARKER 에이전트: data-format.md "에이전트가 보내는 결과 (실시간)" 모양을 그대로 보낸다 (LLM · 봇 없음)."""


def result(
    qid="Q001",
    verdict="grounded",
    *,
    done=1,
    total=3,
    fixed=False,
    stage="regression",
    review=False,
    text=None,
    quote="계약일부터 90일 이내의 입원은 지급하지 않습니다.",
    doc="doc1",
    page=9,
    expected="아니요. 가입 후 90일 이내 입원은 지급하지 않아요.",
    cost=None,
    **answer,
):
    text = text or f"{qid} 질문이에요?"
    flags = ["judge_failed"] if verdict is None else []
    # 봇 오류: 에이전트가 이렇게 보낸다. 답이 비어도 verdict=None이면 MARKER가 채점을 못 한 것
    if answer.get("answer", "") is None and verdict is not None:
        verdict, flags = "missed", ["no_answer"]
    evidence = []
    if quote:
        evidence = [
            {
                "chunkId": f"{doc}-p{page}",
                "doc": doc,
                "filename": f"{doc} 약관.pdf",
                "page": page,
                "quote": quote,
            }
        ]
    return {
        "event": "result",
        "runId": "reg-0104-101500-1a2b",
        "stage": stage,
        "progress": {"done": done, "total": total, "totalFixed": fixed},
        "question": {
            "id": qid,
            "type": "condition",
            "text": text,
            "expectedAnswer": expected,
            "sourceChunkId": f"{doc}-p{page}",
            "origin": "suite",
            "parentId": None,
        },
        "answer": {
            "questionId": qid,
            "question": text,
            "botName": "bot",
            "botVersion": "1",
            "answer": "네, 하루 3만 원이 나와요.",
            "sources": [{"source": "약관.pdf", "page": 9, "chunk_id": "c1"}],
            "latency_ms": 1800,
            "clarifyCount": 0,
            "clarifiedWith": None,
            "turns": [],
            "error": None,
            **answer,
        },
        "verdict": {
            "questionId": qid,
            "verdict": verdict,
            "judge": "llm",
            "score": None,
            "escalated": False,
            "reason": "이유",
            "evidenceChunkId": evidence[0]["chunkId"] if evidence else None,
            "missingPoints": [],
            "flags": flags,
            "clarifyCount": 0,
        },
        "needsReview": review,
        "evidence": evidence,
        "cause": None,
        "costUsd": cost,
    }


def excluded(qid, reason="다시 풀어 보니 정답이 달라요", cost=None):
    return {"event": "excluded", "questionId": qid, "reason": reason, "costUsd": cost}


class CycleStopped(Exception):
    """agentic.llm.CycleStopped와 같은 이름 · 같은 칸 (서버는 이름으로 알아본다)."""

    cost_usd = 0.0


# 봇이 한 번 되물은 대화
CLARIFY_TURNS = [
    {"seq": 1, "role": "marker", "text": "중도해지하면 이자가 얼마예요?"},
    {
        "seq": 2,
        "role": "bot",
        "text": "어떤 상품이세요?",
        "clarify": True,
        "latency_ms": 700,
        "sources": [],
    },
    {"seq": 3, "role": "marker", "text": "청년도약적금이요"},
    {
        "seq": 4,
        "role": "bot",
        "text": "기본 이율의 절반이에요.",
        "clarify": False,
        "latency_ms": 900,
        "sources": [{"source": "상품.pdf", "page": 3, "chunk_id": "c9"}],
    },
]


def metrics(why="", planned=3, graded=3, cost=0.42, audit="", later=()):
    """audit: 감사를 못 한 이유 (했으면 progress에 줄이 없다).
    later: 본 시험 뒤 단계의 progress 줄들 (stage, planned, graded, why)."""
    stages = [{"stage": "본 시험", "planned": planned, "graded": graded, "why": why}]
    stages += [
        dict(zip(("stage", "planned", "graded", "why"), row, strict=True))
        for row in later
    ]
    if audit:
        stages.append({"stage": "감사", "planned": None, "graded": None, "why": audit})
    return {
        "progress": stages,
        "cost": {"regression": cost, "total": cost},
    }


def fake_agent(events, *, end=None, boom=None, stop_cost=0.3):
    """진짜 에이전트처럼 질문마다 should_stop을 묻고, on_result의 에러는 삼키고 계속한다."""

    def run(bot, docs_dir, out_dir, on_result, should_stop):
        run.docs = sorted(p.name for p in docs_dir.iterdir())
        for e in events:
            if should_stop():
                stopped = CycleStopped("멈추라고 해서 끝냄")
                stopped.cost_usd = stop_cost
                raise stopped
            try:
                on_result(e)
            except Exception:
                pass
        if boom:
            raise boom
        return end or metrics()

    return run
