"""감사: MARKER가 낸 질문 · 정답이 틀려서 정상 봇을 오답 처리하지 않았나 (12/28 최종 구조 ⑦, INVALID_TEST_CASE).

출제 때 이미 강한 모델로 다시 풀어 거르지만(author3), 그래도 남는 정답 오류를 채점 뒤에 한 번 더 본다.
    대상: 틀렸다고 나온 문항 전부 + 맞았다고 나온 문항 표본 (봇에게 유리하게만 기울지 않게:
          틀린 문항만 보면 '정답 오류'로 빠지는 건 늘 봇 쪽 이득이라, 맞은 문항에서도 정답 오류율을 따로 잼)
    방법: 강한 모델이 정답을 가린 채 문서 전문으로 다시 풂 (agent.recheck v1.1, author3와 같은 판정 recheck3_verdict)
          → 의도한 답과 다르면 INVALID_TEST_CASE (봇 점수에서 뺌, 리포트에 질문 오류율로)
    문서는 근거 쪽 id(chunk_ids: <문서>-p<쪽>)로 정함. 근거가 두 문서면 둘 다 전문을 보여 줌
    (12/29: 첫 문서만 보면 문서 간 문항이 '질문 오류'로 잘못 빠짐). 같은 문서 묶음마다 한 번 부름.
"""

from __future__ import annotations

import random

from agentic.author2 import doc_block
from agentic.author3 import RECHECK3, RECHECK3_FMT, recheck3_verdict
from agentic.llm import ask_json, by_number
from agentic.metrics import GOOD, is_trap, needs_review

SAMPLE_OK = 5


def docs_of(it: dict) -> tuple[str, ...]:
    """근거가 있는 문서 전부 (문서 간 문항은 둘 이상). chunk_ids가 없는 예전 실행은 chunk_id 하나."""
    ids = it.get("chunk_ids") or [it.get("chunk_id") or ""]
    return tuple(sorted({c.rsplit("-p", 1)[0] for c in ids if "-p" in c}))


def run(
    items: list[dict],
    pages: list[dict],
    chat,
    sample_ok: int = SAMPLE_OK,
    seed: int = 0,
) -> dict:
    """→ {"invalid": {qid: 이유}, "checked": [...], "unanswered": [답이 빠진 qid], "okSample": {"checked", "invalid"}}."""
    wrong = [
        it
        for it in items
        if not it.get("error")
        and (
            (it.get("verdict") or {}).get("verdict") not in GOOD
            # 반례(flip.after)로 만든 정답은 출제 때 다시 풀지 않아서 맞았어도 다 봄 (12/28 Codex 검토)
            or it.get("origin") in ("multiturn", "multiturn_solo")
        )
    ]
    # '확인 필요'는 맞은 문항이 아니라서 맞은 문항 표본에 안 넣음
    ok = [
        it
        for it in items
        if not it.get("error") and it not in wrong and not needs_review(it)
    ]
    rnd = random.Random(seed)
    sample = rnd.sample(ok, min(sample_ok, len(ok)))
    by_docs: dict[tuple[str, ...], list[dict]] = {}
    for it in wrong + sample:
        ds = docs_of(it)
        if ds:
            by_docs.setdefault(ds, []).append(it)
    pages_by: dict[str, list[dict]] = {}
    for p in pages:
        pages_by.setdefault(p["doc_id"], []).append(p)
    invalid, checked, unanswered = {}, [], []
    for ds, its in by_docs.items():
        if any(d not in pages_by for d in ds):
            continue
        lines = "\n".join(
            f"{i + 1}. {it.get('grade_question') or it['question']}"
            for i, it in enumerate(its)
        )
        documents = "".join(
            f'<document id="{d}">\n{doc_block(pages_by[d])}\n</document>\n' for d in ds
        )
        user = f"{documents}<questions>\n{lines}\n</questions>"
        got = ask_json(chat, RECHECK3, user, RECHECK3_FMT).get("items", [])
        for it, rc in zip(its, by_number(got, len(its))):
            if (
                rc is None
            ):  # 다시 푼 답이 없으면 이 문항은 감사 안 함 (무효로 보지 않음)
                unanswered.append(it["qid"])
                continue
            q = {
                "type": "문서에 없음" if is_trap(it) else (it.get("skill") or ""),
                "question": it.get("grade_question") or it["question"],
                "answer": it.get("intended") or "",
                "premise": "",
                "common_knowledge": False,
            }
            why, flags = recheck3_verdict(q, rc)
            bad = bool(why) and not why.startswith("다시 풀기 답이 모자람")
            row = {
                "qid": it["qid"],
                "wasWrong": (it.get("verdict") or {}).get("verdict") not in GOOD,
                "intended": q["answer"][:200],
                "recheck": (rc.get("answer") or "")[:200],
                "why": why,
                "flags": flags,
            }
            checked.append(row)
            if bad:
                invalid[it["qid"]] = why
    ok_checked = [r for r in checked if r["qid"] in {x["qid"] for x in sample}]
    return {
        "invalid": invalid,
        "checked": checked,
        "unanswered": unanswered,
        "okSample": {
            "checked": len(ok_checked),
            "invalid": sum(1 for r in ok_checked if r["qid"] in invalid),
        },
    }
