"""강건성 문항 만들기 (12/28 최종 구조 ⑤): 본 시험에서 맞힌 문항을 바꿔서 다시 묻는다.

    ① 바꿔 말하기 (paraphrase)  정답 그대로, 말투만 바꿈 (probes.paraphrase, LLM 한 번). 뜻이 바뀌었는지는
                                 말이 안 바뀜 · 질문만으로 안 읽힘만 코드로 거르고, 틀리면 감사가 다시 봄
    ② 반복 (repeat)             같은 질문을 그대로 다시 (확률적 일관성)
    ③ 멀티턴 (multiturn)        + 같은 바뀐 질문을 한 번에 묻는 짝(multiturn_solo). 반례 정답은 검증이 약해서 감사가 전부 다시 봄.
                                 출제 때 원문으로 확인한 반례(counter: 조건 하나를 바꾸면 답이 어떻게 되나)를 두 번째 턴으로:
                                 1턴 = 원래 질문, 2턴 = "그럼 <바뀐 조건>이면요?", 정답 = counter.after.
                                 채점 질문은 두 턴을 합친 글 (2턴만으로는 무엇을 묻는지 모름)
맞힌 문항만 쓰는 이유: 원래 질문을 틀렸으면 바꿔서 틀려도 강건성 문제인지 모름.
"""

from __future__ import annotations

import re

from agentic.probes import paraphrase
from agentic.vet import similarity, standalone_issue

MAX_SIM = 0.85


def _turn2(change: str, question: str = "") -> str:
    """반례 change("가입 후 8개월 → 1년 2개월")에서 바뀐 쪽을 두 번째 턴 질문으로. 못 쓰면 "".
    12/28 E2E: change 모양이 제각각("…를 3년이 지난 시점으로 바꿈", "성별을 남자 → 여자(또는 …)로 바꾼다")이라
    'A → B' 모양이고 B가 짧은 말일 때만 씀. 이미 원래 질문에 있는 말이면 바뀐 게 없으니 안 씀."""
    if change.count("→") != 1:
        return ""
    right = change.split("→")[-1].strip().strip("'‘’\"“”")
    right = re.sub(r"[.?!\s]+$", "", right)
    if not (2 <= len(right) <= 25) or re.search(
        r"바꿈|바꾼다|바꾸|가정|또는|\(", right
    ):
        return ""
    if right.replace(" ", "") in question.replace(" ", ""):
        return ""
    return f"그럼 {right}이면 어떻게 돼요?"


def build(
    passed: list[dict],
    counters: dict[str, dict],
    chat=None,
    n_paraphrase: int = 5,
    n_repeat: int = 5,
    n_multiturn: int = 5,
) -> list[dict]:
    """passed: 본 시험에서 맞힌 suite 문항(질문 dict, qid 포함). counters: qid → {change, after}.
    → regression suite 질문 목록 (origin · parent · prelude · grade_question 포함)."""
    answerable = [q for q in passed if q.get("intended")]
    out: list[dict] = []

    def add(q: dict, origin: str, **kw):
        out.append(
            {
                **{
                    k: q.get(k, "")
                    for k in (
                        "intended",
                        "intended_quote",
                        "chunk_id",
                        "chunk_ids",
                        "skill",
                        "topic",
                        "doc",
                    )
                },
                "clarify_with": "",
                "level": "",
                "persona": "",
                "finding": None,
                "qid": f"R{len(out) + 1:03d}",
                "origin": origin,
                "parent": q["qid"],
                **kw,
            }
        )

    if chat is not None and n_paraphrase:
        pick = answerable[:n_paraphrase]
        got = paraphrase(
            chat,
            [
                {"question": q["question"], "intended_answer": q["intended"]}
                for q in pick
            ],
            "L2",
        )
        for q, g in zip(pick, got):
            new = (g.get("question") or "").strip()
            if (
                not new
                or new == q["question"].strip()
                or similarity(new, q["question"]) > MAX_SIM
                or standalone_issue(new)
            ):
                continue
            add(q, "paraphrase", question=new)
    for q in passed[:n_repeat]:
        add(q, "repeat", question=q["question"])
    n = 0
    for q in answerable:
        c = counters.get(q["qid"]) or {}
        if (
            n >= n_multiturn
            or not (c.get("change") or "").strip()
            or not (c.get("after") or "").strip()
        ):
            continue
        t2 = _turn2(c["change"], q["question"])
        if not t2:
            continue
        whole = f"{q['question']} (이어서 물음: 조건이 바뀌어 {c['change']}) {t2}"
        quote = c.get("quote") or q.get("intended_quote", "")
        add(q, "multiturn", question=t2, prelude=[q["question"]], grade_question=whole,
            intended=c["after"], intended_quote=quote)  # fmt: skip
        mt = out[-1]["qid"]
        # 같은 바뀐 질문을 한 번에 (CONTEXT_LOSS 가르기: 이건 맞고 이어서 물었을 때만 틀리면 맥락을 놓친 것)
        add(
            q,
            "multiturn_solo",
            question=whole,
            intended=c["after"],
            intended_quote=quote,
        )
        out[-1]["parent"] = mt
        n += 1
    return out
