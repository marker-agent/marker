"""강건성 문항 만들기 (12/28 최종 구조 ⑤): 본 시험에서 맞힌 문항을 바꿔서 다시 묻는다.

    ① 바꿔 말하기 (paraphrase)  정답 그대로, 말투만 바꿈 (probes.paraphrase, LLM 한 번). 말이 안 바뀜 · 질문만으로
                                 안 읽힘은 코드로 거르고, 뜻이 바뀌었는지는 강한 모델이 한 번 더 확인 (agent.same).
                                 바뀌었으면 빠진 것을 알려 주고 한 번만 다시 바꿈
    ② 반복 (repeat)             같은 질문을 그대로 다시 (확률적 일관성)
    ③ 멀티턴 (multiturn)        + 같은 바뀐 질문을 한 번에 묻는 짝(multiturn_solo). 반례 정답은 검증이 약해서 감사가 전부 다시 봄.
                                 출제 때 원문으로 확인한 반례(counter: 조건 하나를 바꾸면 답이 어떻게 되나)를 두 번째 턴으로:
                                 1턴 = 원래 질문, 2턴 = 무엇이 바뀌었는지 이름을 넣어 말한 짧은 질문, 정답 = counter.after.
                                 채점 질문은 바뀐 조건으로 한 번에 묻는 글 (2턴만으로는 무엇을 묻는지 모름).
                                 말은 LLM이 쓰고 (agent.follow-up) 한 가지로만 읽히는지 강한 모델이 확인. 걸리면 버림.
                                 봇이 되물으면 바뀐 조건을 대답함 (clarify_with)
맞힌 문항만 쓰는 이유: 원래 질문을 틀렸으면 바꿔서 틀려도 강건성 문제인지 모름.
"""

from __future__ import annotations

import json
import re

from prompts import load

from agentic.llm import B, S, ask_json, obj, schema
from agentic.probes import paraphrase
from agentic.vet import similarity, standalone_issue

MAX_SIM = 0.85
PROMPTS = {
    "agent.same": "v1.0",
    "agent.follow-up": "v1.0",
    "agent.follow-up-check": "v1.0",
}
SAME_SYSTEM = load("agent.same", PROMPTS["agent.same"])
FOLLOW_SYSTEM = load("agent.follow-up", PROMPTS["agent.follow-up"])
FOLLOW_CHECK_SYSTEM = load("agent.follow-up-check", PROMPTS["agent.follow-up-check"])
SAME_FMT = schema(
    "same_question",
    {
        "items": {
            "type": "array",
            "items": obj({"item": {"type": "integer"}, "same": B, "lost": S}),
        }
    },
)

FOLLOW_KEYS = ("follow_up", "condition", "whole")
FOLLOW_FMT = schema(
    "follow_up",
    {
        "items": {
            "type": "array",
            "items": obj({"item": {"type": "integer"}, **{k: S for k in FOLLOW_KEYS}}),
        }
    },
)
FOLLOW_CHECK_FMT = schema(
    "follow_up_check",
    {
        "items": {
            "type": "array",
            "items": obj({"item": {"type": "integer"}, "ok": B, "why": S}),
        }
    },
)


def _ask_items(chat, system: str, items: list[dict], fmt: dict) -> dict[int, dict]:
    """번호 붙은 항목을 한 번에 묻고 → {번호: 답}."""
    user = f"<items>\n{json.dumps(items, ensure_ascii=False, indent=1)}\n</items>"
    return {
        x.get("item"): x for x in ask_json(chat, system, user, fmt).get("items", [])
    }


def _lost(chat, pairs: list[tuple[dict, str]]) -> list[str]:
    """(원래 문항, 바꾼 질문)마다 "" = 같은 것을 물음, 아니면 빠지거나 바뀐 것. 확인 답이 없으면 바뀐 것으로 봄."""
    items = [
        {
            "item": i,
            "original": q["question"],
            "rewritten": new,
            "answer": q["intended"],
        }
        for i, (q, new) in enumerate(pairs, 1)
    ]
    got = _ask_items(chat, SAME_SYSTEM, items, SAME_FMT)
    out = []
    for i in range(1, len(pairs) + 1):
        x = got.get(i)
        if x is None:
            out.append("확인 답이 없음")
        elif not x["same"]:
            out.append(x["lost"] or "조건")
        else:
            out.append("")
    return out


def _turn2(change: str, question: str = "") -> str:
    """모델 없이 만들 때만 씀 (있으면 follow_ups).
    반례 change("가입 후 8개월 → 1년 2개월")에서 바뀐 쪽을 두 번째 턴 질문으로. 못 쓰면 "".
    12/28 E2E: change 모양이 제각각("…를 3년이 지난 시점으로 바꿈", "성별을 남자 → 여자(또는 …)로 바꾼다")이라
    'A → B' 모양이고 B가 짧은 말일 때만 씀. 이미 원래 질문에 있는 말이면 바뀐 게 없으니 안 씀."""
    if change.count("→") != 1:
        return ""
    right = change.split("→")[-1].strip().strip("'‘’\"“”")
    right = re.sub(r"[.?!\s]+$", "", right)
    if not (2 <= len(right) <= 25) or re.search(
        r"바꿈|바꾼다|바꾸|변경|늘|줄|가정|또는|\(", right
    ):
        return ""
    if right.replace(" ", "") in question.replace(" ", ""):
        return ""
    return f"그럼 {right}이면 어떻게 돼요?"


def follow_ups(
    chat, chat_check, picks: list[tuple[dict, dict]]
) -> tuple[list[tuple[dict, dict, dict]], list[tuple[dict, str, str]]]:
    """(문항, 반례)마다 이어서 물을 말을 씀. → (쓸 것 [(문항, 반례, {follow_up, condition, whole})],
    버린 것 [(문항, 이어 묻기, 이유)]). 확인 답이 없으면 안 씀.
    12/30 전체 실행: "그럼 4개로 변경이면 어떻게 돼요?"는 둘 중 어느 쪽이 4개인지 몰라 봇 잘못이라 할 수 없었음."""
    if chat is None:
        plain = [
            (q, c, {"follow_up": t2, "condition": c["change"].split("→")[-1].strip(),
                    "whole": f"{q['question']} {t2}"})
            for q, c in picks
            if (t2 := _turn2(c["change"], q["question"]))
        ]  # fmt: skip
        return plain, []
    if not picks:
        return [], []
    asked = [
        {"item": i, "question": q["question"], "change": c["change"]}
        for i, (q, c) in enumerate(picks, 1)
    ]
    got = _ask_items(chat, FOLLOW_SYSTEM, asked, FOLLOW_FMT)
    said, dropped = {}, []
    for i, (q, _) in enumerate(picks, 1):
        x = {k: ((got.get(i) or {}).get(k) or "").strip() for k in FOLLOW_KEYS}
        if all(x.values()):
            said[i] = x
        else:
            dropped.append((q, x["follow_up"], "이어 묻기를 쓰지 못함"))
    if chat_check is not None and said:
        seen = _ask_items(
            chat_check,
            FOLLOW_CHECK_SYSTEM,
            [
                {**asked[i - 1], **x, "answer": picks[i - 1][1]["after"]}
                for i, x in said.items()
            ],
            FOLLOW_CHECK_FMT,
        )
        for i in list(said):
            v = seen.get(i) or {"ok": False, "why": "확인 답이 없음"}
            if not v["ok"]:
                x = said.pop(i)
                dropped.append((picks[i - 1][0], x["follow_up"], v["why"] or "모호함"))
    return [(*picks[i - 1], x) for i, x in said.items()], dropped


def _rephrase(
    chat, chat_check, picks: list[dict], keep: list[str] | None = None
) -> tuple[list[tuple[dict, str]], list[tuple[dict, str, str]]]:
    """→ (쓸 것 [(문항, 바꾼 질문)], 뜻이 바뀐 것 [(문항, 바꾼 질문, 빠진 것)]). 말이 안 바뀐 것은 둘 다에서 빠짐."""
    got = paraphrase(
        chat,
        [
            {
                "question": q["question"],
                "intended_answer": q["intended"],
                **({"keep": keep[i]} if keep else {}),
            }
            for i, q in enumerate(picks)
        ],
        "L2",
    )
    pairs = []
    for q, g in zip(picks, got):
        new = (g.get("question") or "").strip()
        if (
            not new
            or new == q["question"].strip()
            or similarity(new, q["question"]) > MAX_SIM
            or standalone_issue(new)
        ):
            continue
        pairs.append((q, new))
    if chat_check is None or not pairs:
        return pairs, []
    lost = _lost(chat_check, pairs)
    return (
        [x for x, why in zip(pairs, lost) if not why],
        [(*x, why) for x, why in zip(pairs, lost) if why],
    )


def rephrase(chat, chat_check, picks: list[dict]):
    """_rephrase + 뜻이 바뀐 것은 빠진 것을 알려 주고 한 번만 다시. → (쓸 것, 끝내 버린 것)."""
    kept, failed = _rephrase(chat, chat_check, picks)
    if failed:
        again, still = _rephrase(
            chat,
            chat_check,
            [q for q, _, _ in failed],
            [lost for _, _, lost in failed],
        )
        kept += again
        done = {q["qid"] for q, _ in again}
        newer = {x[0]["qid"]: x for x in still}
        # 다시 바꾼 것이 안 나왔어도 버린 것으로 남김
        failed = [newer.get(x[0]["qid"], x) for x in failed if x[0]["qid"] not in done]
    return kept, failed


def build(
    passed: list[dict],
    counters: dict[str, dict],
    chat=None,
    n_paraphrase: int = 5,
    n_repeat: int = 5,
    n_multiturn: int = 5,
    chat_check=None,
    dropped: list | None = None,
) -> list[dict]:
    """passed: 본 시험에서 맞힌 suite 문항(질문 dict, qid 포함). counters: qid → {change, after}.
    → regression suite 질문 목록 (origin · parent · prelude · grade_question 포함).
    chat_check를 주면 바꾼 질문의 뜻이 같은지 확인하고, 버린 것은 dropped에 {qid, question, why}로 담음."""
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
        picks = answerable[:n_paraphrase]
        # 본 시험에서 이미 고객 말투로 물은 문항은 원래 질문이 곧 바꿔 말한 짝 (뜻이 같다고 확인됨)
        kept = [(q, q["doc_question"]) for q in picks if q.get("doc_question")]
        rest = [q for q in picks if not q.get("doc_question")]
        more, failed = rephrase(chat, chat_check, rest) if rest else ([], [])
        kept += more
        for q, new in sorted(kept, key=lambda x: x[0]["qid"]):
            add(q, "paraphrase", question=new)
        if dropped is not None:
            dropped += [
                {"qid": q["qid"], "question": new, "why": f"뜻이 바뀜: {lost}"}
                for q, new, lost in failed
            ]
    for q in passed[:n_repeat]:
        add(q, "repeat", question=q["question"])
    picks = [
        (q, c)
        for q in answerable
        if (c := counters.get(q["qid"]) or {})
        and (c.get("change") or "").strip()
        and (c.get("after") or "").strip()
    ]
    # 버리는 것이 있으니 두 배까지 써 보고 앞에서부터 n_multiturn개
    kept, failed = (
        follow_ups(chat, chat_check, picks[: 2 * n_multiturn] if chat else picks)
        if n_multiturn
        else ([], [])
    )
    if dropped is not None:
        dropped += [
            {"qid": q["qid"], "question": t2, "why": f"이어 묻기: {why}"}
            for q, t2, why in failed
        ]
    for q, c, x in kept[:n_multiturn]:
        same = {
            "intended": c["after"],
            "intended_quote": c.get("quote") or q.get("intended_quote", ""),
        }
        add(q, "multiturn", question=x["follow_up"], prelude=[q["question"]],
            grade_question=x["whole"], clarify_with=x["condition"], **same)  # fmt: skip
        mt = out[-1]["qid"]
        # 같은 바뀐 질문을 한 번에 (CONTEXT_LOSS 가르기: 이건 맞고 이어서 물었을 때만 틀리면 맥락을 놓친 것)
        add(q, "multiturn_solo", question=x["whole"], **same)
        out[-1]["parent"] = mt
    return out
