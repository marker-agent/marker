"""출제 의도 확인: 질문에 붙인 의도(단일 확인 · 다중홉)가 진짜인지 근거 한 곳씩만 보여 주고 확인 (12/29 하윤).

왜: '다중홉'이라고 만든 질문도 한 곳만 읽으면 답이 나오는 일이 있음. 쪽 번호가 둘인지만 세면 못 거름.
    다중홉     = 어느 한 곳만으로도 답이 안 나옴
    단일 확인  = 적어도 한 곳만으로 답이 나옴
'곳'은 근거 쪽이 둘 이상이면 쪽 전문, 한 쪽뿐이면 그 쪽의 인용(조항) 하나씩 (12/23: '두 쪽 이상'만 세면 좋은 질문을 버림).
같은 문항의 곳들은 서로 다른 호출에 넣음 (옆에 있는 다른 곳을 보고 답하지 않게).
어긋나면 ok=False + why → 고치기(author3 ⑥)가 이 글을 문제로 받음. 유형 모양(계산 · 비교 · 표 읽기)은 코드 검사가 따로 함.

필요 없는 근거 빼기 (12/29 위키 비교: 다중홉인데 없어도 답이 나오는 쪽이 근거에 붙음): 통과한 다중홉의 근거가 세 쪽
이상이면 한 쪽씩 빼 보고, 빼도 답이 나오는 쪽을 근거에서 뺌. 겹치는 두 쪽을 둘 다 빼지 않게 한 번에 한 쪽만 빼고
다시 봄. 계산 · 표 읽기는 식의 숫자 · 표가 그 쪽에 있을 수 있어 건드리지 않음.
"""

from __future__ import annotations

import json

from prompts import load

from agentic.llm import B, S, ask_json, obj, schema

PROMPTS = {"agent.intent": "v1.0"}
SYSTEM = load("agent.intent", PROMPTS["agent.intent"])
INTENTS = ("단일 확인", "다중홉")
FMT = schema(
    "intent_check",
    {
        "items": {
            "type": "array",
            "items": obj({"item": {"type": "integer"}, "ok": B, "missing": S}),
        }
    },
)
SHORT = "의도 확인 답이 모자람"


def places(q: dict, pages: list[dict]) -> list[tuple[str, str]]:
    """근거가 있는 곳 → [(이름, 보여 줄 글)]. 직접 묻는 인용(asked)만, 없으면 전부."""
    ev = (
        [e for e in q.get("evidence") or [] if e.get("asked", True)]
        or q.get("evidence")
        or []
    )
    nums = list(dict.fromkeys(e["page"] for e in ev))
    if len(nums) >= 2:
        text = {p["page"]: p["text"] for p in pages}
        return [(f"{n % 10000}쪽", text.get(n, "")) for n in nums]
    quotes = list(dict.fromkeys(e["quote"] for e in ev))
    return [(f"{i}번 인용", x) for i, x in enumerate(quotes, 1)]


def _ask(chat, rows: list[tuple[dict, list[str]]]) -> list[bool | None]:
    """(문항, 보여 줄 글들)마다 그 글만으로 답이 나오나. 답이 없으면 None."""
    items = [
        {
            "item": n,
            "question": r["q"]["question"],
            "answer": r["q"]["answer"],
            "sources": sources,
        }
        for n, (r, sources) in enumerate(rows, 1)
    ]
    user = f"<items>\n{json.dumps(items, ensure_ascii=False, indent=1)}\n</items>"
    got = {x.get("item"): x for x in ask_json(chat, SYSTEM, user, FMT).get("items", [])}
    return [got[n]["ok"] if n in got else None for n in range(1, len(rows) + 1)]


def prune(recs: list[dict], pages: list[dict], chat) -> None:
    """통과한 다중홉에서 없어도 답이 나오는 쪽을 근거에서 빼고 intentCheck["pruned"]에 적음."""
    todo = [
        r
        for r in recs
        if r["ok"]
        and r["q"].get("intent") == "다중홉"
        and r["q"].get("type") not in ("계산", "표 읽기")
    ]
    text = {p["page"]: p["text"] for p in pages}
    while todo:
        nums = {
            id(r): list(dict.fromkeys(e["page"] for e in r["q"]["evidence"]))
            for r in todo
        }
        todo = [r for r in todo if len(nums[id(r)]) >= 3]
        drop: dict[int, int] = {}
        for k in range(max((len(nums[id(r)]) for r in todo), default=0)):
            batch = [r for r in todo if k < len(nums[id(r)]) and id(r) not in drop]
            if not batch:
                continue
            rows = [
                (r, [text.get(n, "") for i, n in enumerate(nums[id(r)]) if i != k])
                for r in batch
            ]
            for r, ok in zip(batch, _ask(chat, rows)):
                if ok:
                    drop[id(r)] = nums[id(r)][k]
        todo = [r for r in todo if id(r) in drop]
        for r in todo:
            n = drop[id(r)]
            r["q"]["evidence"] = [e for e in r["q"]["evidence"] if e["page"] != n]
            r["intentCheck"].setdefault("pruned", []).append(f"{n % 10000}쪽")


def apply(recs: list[dict], pages: list[dict], chat) -> None:
    """recs(통과한 문항)에 intentCheck를 채우고, 의도와 다르면 ok=False · why. '문서에 없음'은 근거가 없어 뺌."""
    todo = []
    for r in recs:
        q = r["q"]
        intent = q.get("intent")
        if intent not in INTENTS or q.get("type") == "문서에 없음":
            continue
        at = places(q, pages)
        if len(at) >= 2:
            todo.append((r, intent, at))
            continue
        ok = intent == "단일 확인"
        r["intentCheck"] = {"intent": intent, "ok": ok, "alone": []}
        if not ok:
            r.update(
                ok=False,
                why="의도 불일치: 다중홉인데 근거가 한 곳뿐. 서로 다른 두 곳이 있어야 답이 나오게 묻기",
            )
    alone: dict[int, list] = {i: [None] * len(at) for i, (_, _, at) in enumerate(todo)}
    for k in range(max((len(at) for _, _, at in todo), default=0)):
        batch = [(i, r, at[k]) for i, (r, _, at) in enumerate(todo) if k < len(at)]
        rows = [(r, [text]) for _, r, (_, text) in batch]
        for (i, _, _), ok in zip(batch, _ask(chat, rows)):
            alone[i][k] = ok
    for i, (r, intent, at) in enumerate(todo):
        if None in alone[i]:
            r.update(ok=False, why=SHORT)
            continue
        enough = [name for (name, _), ok in zip(at, alone[i]) if ok]
        ok = not enough if intent == "다중홉" else bool(enough)
        r["intentCheck"] = {"intent": intent, "ok": ok, "alone": enough}
        if ok:
            continue
        why = (
            f"의도 불일치: 다중홉인데 {', '.join(enough)}만 보고도 답이 나옴. 다른 곳의 조건 · 예외가 있어야 답이 갈리게 묻고, 안 되면 포기"
            if intent == "다중홉"
            else "의도 불일치: 단일 확인인데 한 곳만으로는 답이 안 나옴. 한 곳에서 답이 나오는 것만 묻기"
        )
        r.update(ok=False, why=why)
    prune([r for r, _, _ in todo], pages, chat)
