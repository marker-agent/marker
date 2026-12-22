"""탐색 질문 만들기: 약점 근처를 찌르는 질문 + 원문 기준 의도한 답.

- LLM은 근거 쪽만 보고 질문 · 의도한 답 · 원문 인용을 낸다 (agent.probe)
- 인용이 원문에 (거의) 글자 그대로 없으면 버린다 (judge.expected.quote_close, 지어낸 근거로 만든 질문 막기.
  끝 마침표 같은 머리 · 꼬리 차이는 봐주고 숫자 · 방향 말이 바뀌면 버림 — 12/22 E2p: '있습니다.' 마침표 하나로 3개 다 버려짐)
- 이미 물은 질문과 같으면 버린다
- 의도한 답은 채점에 쓰지 않는다: 채점은 Harness가 질문만 보고 따로 한다 (같은 눈 편향 막기).
- 봇에게 묻기 전에 vet.py가 한 번 더 거른다: 혼자 읽히나 · 질문만으로 근거 쪽을 찾나 · 따로 만든 모범 답과
  의도한 답이 맞나 (왕복 일치). 걸리면 묻지 않고 버림 (예전 설명의 '리포트에서 확인 필요'는 구현돼 있지 않았음, 12/21)
- 2단계 (12/21): 근거를 보며 만든 질문은 문서 말이 섞이므로 paraphrase()가 사용자 말(L1~L3)로 한 번 더 바꾼다
  (agent.paraphrase). 의도한 답 · 인용 · 쪽은 그대로, 원래 질문은 doc_question에 남긴다.
  기준선: 사람 시험지 질문 ↔ 정답 쪽 문장 글자 겹침 중앙 0.32 (week1 144문항, data/m3/rerank/lexgap-week1.json)
"""

from __future__ import annotations

import re

from judge.expected import quote_close
from prompts import load

from agentic.harness import page_block
from agentic.llm import S, ask_json, obj, schema
from agentic.personas import block

PROMPTS = {"agent.probe": "v1.3", "agent.paraphrase": "v1.1"}
SYSTEM = load("agent.probe", PROMPTS["agent.probe"])
PARA_SYSTEM = load("agent.paraphrase", PROMPTS["agent.paraphrase"])
LEVELS = ("L0", "L1", "L2", "L3")  # L0 = 바꾸지 않음 (문서 말 그대로, 비교용)
KINDS = ["boundary", "exception", "similar", "basic", "table_row"]
FMT = schema(
    "probes",
    {
        "probes": {
            "type": "array",
            "items": obj(
                {
                    "question": S,
                    "kind": {"type": "string", "enum": KINDS},
                    "intended_answer": S,
                    "quote": S,
                    "chunkId": S,
                    "persona": S,  # 누가 묻는 질문인지 (<personas>를 줬을 때, 없으면 "")
                    # 시험할 능력 (출제 의도 카드, agentic.intent.SKILLS)
                    "skill": {
                        "type": "string",
                        "enum": [
                            "질의 확장",
                            "다중 질의",
                            "하위 질의",
                            "질의 변환",
                            "질의 구성",
                        ],
                    },
                }
            ),
        }
    },
)


def _key(q: str) -> str:
    return re.sub(r"[\s?.!,·]", "", q)


def make_probes(
    chat,
    pages: list[dict],
    focus: str,
    kind: str,
    asked: list[str],
    n: int = 3,
    personas: list[dict] | None = None,
) -> tuple[list[dict], list[dict]]:
    """→ (쓸 질문들, 버린 것들과 이유). pages는 {chunk_id, text}.
    personas(i번째 질문을 물을 사람, 길이 n)를 주면 그 사람이 궁금해할 내용으로 고르게 하고(agent.probe v1.2),
    돌아온 persona 이름이 목록에 있으면 p["persona"]에 그 사람(dict)을 붙인다 (없으면 안 붙임 → 나중에 차례로)."""
    who = ""
    if personas:
        who = (
            "<personas>\n"
            + "\n".join(f"{i + 1}. {block(p)}" for i, p in enumerate(personas))
            + "\n</personas>\n"
        )
    user = (
        f"<focus>{focus}\n원하는 kind: {kind}, 많아도 {n}개</focus>\n"
        + who
        + "<asked>\n"
        + "\n".join(f"- {q}" for q in asked[-30:])
        + "\n</asked>\n<evidence>\n"
        + page_block(pages)
        + "\n</evidence>"
    )
    got = ask_json(chat, SYSTEM, user, FMT).get("probes", [])
    by = {p["chunk_id"]: p["text"] for p in pages}
    seen = {_key(q) for q in asked}
    keep, drop = [], []
    for p in got:
        if not p["question"].strip():
            continue
        ok_quote = quote_close(p["quote"], by.get(p["chunkId"], "")) or any(
            quote_close(p["quote"], t) for t in by.values()
        )
        if not ok_quote:
            drop.append({**p, "why": "인용이 원문에 없음"})
        elif _key(p["question"]) in seen:
            drop.append({**p, "why": "이미 물은 질문"})
        else:
            if p["chunkId"] not in by:  # 인용이 있는 쪽으로 바로잡기
                p["chunkId"] = next(
                    c for c, t in by.items() if quote_close(p["quote"], t)
                )
            seen.add(_key(p["question"]))
            named = {x["name"]: x for x in personas or []}
            if p.get("persona") in named:
                p["persona"] = named[p["persona"]]
            else:
                p.pop("persona", None)
            keep.append(p)
    return keep[:n], drop


PARA_FMT = schema("paraphrase", {"questions": {"type": "array", "items": S}})


def paraphrase(chat, probes: list[dict], level: str = "L2") -> list[dict]:
    """2단계: 질문만 사용자 말로 바꾼다. 의도한 답 · 인용 · 쪽은 그대로. level L0이면 LLM을 부르지 않음.
    개수가 안 맞거나 빈 답이면 그 질문은 원래대로 둔다 (뜻이 바뀌었는지는 vet의 왕복 일치가 본다)."""
    if level not in LEVELS:
        raise ValueError(f"level은 {LEVELS} 중 하나")
    out = [{**p, "doc_question": p["question"], "level": level} for p in probes]
    if level == "L0" or not probes:
        return out
    lines = [f"<level>{level}</level>", "<probes>"]
    for p in probes:
        lines += [
            f"- question: {p['question']}",
            f"  intended_answer: {p['intended_answer']}",
        ]
        if p.get("persona"):  # 누가 묻는지 (personas.block, 데이터로만)
            lines.append(f"  persona: {block(p['persona'])}")
    user = "\n".join(lines + ["</probes>"])
    got = ask_json(chat, PARA_SYSTEM, user, PARA_FMT).get("questions", [])
    if len(got) != len(probes):
        return out
    for p, q in zip(out, got):
        if q.strip():
            p["question"] = q.strip()
    return out
