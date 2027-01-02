"""출제 v1.1: 문서 전문을 보고 문서마다 몇 문항씩 (12/23 Codex 출제 방법을 옮김).

왜: v1.0(칸마다 쪽 몇 개 + 레시피 + 말투 바꾸기)은 공공 30칸 중 사람이 쓸 만하다고 본 질문이 절반쯤이었다
(맥락 빠짐 C19 · C27, '표에서 · 그림에서', 애매 아닌 애매). 같은 문서로 Codex(GPT-6.3-Astra)가 원문만 보고 만든
30문항은 하윤 검수에서 30/30 (data/codex-qgen, METHOD.md). 그 방법의 핵심을 그대로 옮긴다.

    문서 하나 = 출제 한 번(agent.author v1.1, 문서 전문 + 유형별 개수) + 다시 풀기 한 번(agent.recheck, 같은 전문 +
    질문만, 정답은 안 보여 줌). 문서 전문을 프롬프트 맨 앞에 두어 두 번째 호출은 프롬프트 캐시가 맞게.
    코드 검사: 인용이 그 문서 원문에 있나 · 질문만으로 읽히나 · 유형 모양(근거 연결 = 서로 다른 인용 두 개 이상 등)
    다시 풀기 검사: 답이 있어야 할 질문은 문서에서 근거를 찾고 의도한 답과 값 · 예/아니요가 같아야,
                   '문서에 없음'은 다시 찾아도 없어야 통과. 다른 답도 맞을 수 있다는 지적 · 상식 답은 flags로 남김
    말투 바꾸기 단계는 없음 (v1.0에서 맥락을 지운 곳). 질문 말투는 출제 때 사용자 말로 바로 씀.
"""

from __future__ import annotations

import re

from evidence.index import chunk_id
from judge.expected import quote_close
from prompts import load

from agentic.llm import Q_NO, B, S, ask_json, by_number, obj, schema
from agentic.vet import answers_disagree, standalone_issue

PROMPTS = {"agent.author": "v1.1", "agent.recheck": "v1.0"}
SYSTEM = load("agent.author", PROMPTS["agent.author"])
RECHECK = load("agent.recheck", PROMPTS["agent.recheck"])

# 유형 → 시험지 type (data-format 열쇠 kind)
TYPES = {
    "직접 확인": "short",
    "조건 적용": "condition",
    "예외 판단": "condition",
    "근거 연결": "short",
    "전제 교정": "false_premise",
    "문서에 없음": "trap",
    # 12/28 하윤 "계산 비교 표읽기 유형 추가" (출제 v1.4, author3에서만 씀. 시험지 type은 기존 5개 안에서)
    "계산": "condition",
    "비교": "short",
    "표 읽기": "short",
}
DEFAULT_MIX = {  # Codex 30문항 비율 (하윤 검수 30/30)
    "직접 확인": 4,
    "조건 적용": 6,
    "예외 판단": 6,
    "근거 연결": 6,
    "전제 교정": 4,
    "문서에 없음": 4,
}
KIND = {
    "short": "보통",
    "condition": "조건",
    "trap": "함정",
    "false_premise": "틀린 전제",
}

EV = obj({"page": {"type": "integer"}, "quote": S})
FMT = schema(
    "authored_doc",
    {
        "questions": {
            "type": "array",
            "items": obj(
                {
                    "type": {"type": "string", "enum": list(TYPES)},
                    "question": S,
                    "scope": S,
                    "answer": S,
                    "evidence": {"type": "array", "items": EV},
                    "premise": S,
                    "why_hard": S,
                    "fixed": S,
                    "common_knowledge": B,
                }
            ),
        }
    },
)
RECHECK_FMT = schema(
    "recheck",
    {
        "items": {
            "type": "array",
            "items": obj(
                {
                    "n": Q_NO,
                    "answer": S,
                    "in_doc": B,
                    "quote": S,
                    "other_answer": S,
                    "common_knowledge": B,
                }
            ),
        }
    },
)


def doc_block(pages: list[dict]) -> str:
    """문서 전문: 쪽 순서대로 [쪽 N]. 프롬프트 맨 앞에 둔다 (같은 문서의 다음 호출에 프롬프트 캐시)."""
    return "\n\n".join(
        f"[쪽 {p['page']}]\n{p['text']}" for p in sorted(pages, key=lambda x: x["page"])
    )


def assign(docs: list[str], mix: dict[str, int]) -> dict[str, list[str]]:
    """유형 개수를 문서에 고르게 나눈다: 유형을 번갈아 늘어놓고 문서에 차례로 → 한 문서에 같은 유형이 몰리지 않게."""
    left = {k: v for k, v in mix.items() if v > 0}
    seq: list[str] = []
    while left:
        for k in list(left):
            seq.append(k)
            left[k] -= 1
            if not left[k]:
                del left[k]
    # 이어진 조각으로 나눔: 번갈아 늘어놓은 순서라 한 조각 안의 유형이 서로 다름
    n, k = len(seq), len(docs)
    out: dict[str, list[str]] = {}
    at = 0
    for j, d in enumerate(docs):
        size = n // k + (1 if j < n % k else 0)
        out[d] = seq[at : at + size]
        at += size
    return out


def _locate(quote: str, page: int, pages: list[dict]) -> dict | None:
    """인용이 있는 쪽 (적힌 쪽 먼저, 없으면 같은 문서 다른 쪽)."""
    order = sorted(pages, key=lambda p: (p["page"] != page, p["page"]))
    return next((p for p in order if quote and quote_close(quote, p["text"])), None)


# 질문자에게 없는 맥락: 어디에 있어도 안 됨
_HARD = re.compile(
    r"(?:이|본|해당|위|아래)\s?(?:문서|자료|안내서|표|그림)|표에서|그림에서|문서에 (?:적혀|나와|있)"
)
SITUATION_MIN = 15  # 이만큼 앞에 자기 상황을 설명했으면 '이 경우 · 이러면'은 그 상황을 가리킴 (Codex 질문도 씀)


def context_issue(question: str) -> str:
    """질문만으로 안 읽히는 말 (12/23 v1.1 첫 실행: '이 문서' 5개, 앞에 상황을 말한 뒤의 '이 경우'는 헛걸림 2개)."""
    m = _HARD.search(question)
    if m:
        return m.group(0)
    word = standalone_issue(question)
    if word and question.find(word) < SITUATION_MIN:
        return word
    return ""


def check(q: dict, pages: list[dict]) -> str:
    """코드 검사 → 버릴 이유 (통과면 ""). 통과하면 evidence에 chunkId · 고친 쪽을 채운다."""
    if not q["question"].strip():
        return "질문이 비어 있음"
    word = context_issue(q["question"])
    if word:
        return f"질문만으로 안 읽힘: '{word}'"
    t = q["type"]
    if t == "문서에 없음":
        if q["evidence"] or not q["answer"].startswith("문서에 없음"):
            return "문서에 없음인데 근거가 있거나 답이 '문서에 없음'으로 시작하지 않음"
        return ""
    if not q["evidence"]:
        return "근거 인용이 없음"
    for e in q["evidence"]:
        p = _locate(e["quote"], e["page"], pages)
        if p is None:
            return f"인용이 원문에 없음: {e['quote'][:60]}"
        e["page"], e["chunkId"] = p["page"], p.get("chunk_id") or chunk_id(p)
    # 같은 쪽이라도 서로 다른 조항 둘을 합치면 근거 연결 (12/23 둘째 실행: '두 쪽 이상'은 좋은 질문 4개를 버림)
    if t == "근거 연결" and len({e["quote"].strip() for e in q["evidence"]}) < 2:
        return "근거 연결인데 근거가 하나뿐"
    if t == "전제 교정":
        if not q["premise"].strip():
            return "틀린 전제가 비어 있음"
        if not q["answer"].lstrip().startswith(("아니", "아뇨", "아닙", "아닌")):
            return "전제 교정인데 답이 '아니요'로 시작하지 않음"
    return ""


def recheck_verdict(q: dict, rc: dict) -> tuple[str, list[str]]:
    """다시 풀기 결과 → (버릴 이유, flags)."""
    flags = []
    if rc.get("other_answer", "").strip():
        flags.append("다른 답 가능: " + rc["other_answer"].strip()[:120])
    if q["type"] == "문서에 없음":
        if rc.get("in_doc"):
            return "다시 풀어 보니 문서에 답이 있음: " + rc.get("answer", "")[
                :80
            ], flags
        if rc.get("common_knowledge") or q.get("common_knowledge"):
            flags.append("상식 답 가능 (봇이 답하면 지어냄으로 보고 사람 확인)")
        return "", flags
    if not rc.get("in_doc"):
        return "다시 풀어 보니 문서에서 근거를 못 찾음", flags
    # 비교 기준은 정답을 모르는 사람의 답 · 인용만 (12/24 Astra: 예전엔 출제 쪽 인용까지 합쳐서, 의도한 답의 값은
    # 그 인용에서 왔으니 거의 항상 찾아짐 → 다시 풀기가 값 차이를 못 잡음. v1.1 검수 M-09 · M-14를 놓친 원인 중 하나)
    exp = {
        "answerable": True,
        "answer": rc.get("answer", ""),
        "points": [{"quote": rc.get("quote", "")}],
    }
    # 질문 속 값은 주어진 사실이라 비교에서 뺀다. 단 전제 교정은 질문 속 값이 틀린 전제라 의도한 답이
    # 그 값을 되풀이하면 그게 오류 → 빼지 않음 (12/24)
    asked = "" if q.get("type") == "전제 교정" else q.get("question", "")
    why = answers_disagree(q["answer"], exp, asked)
    if not why:
        a, b = polarity(q["answer"]), polarity(rc.get("answer", ""))
        if (
            a and b and a != b
        ):  # 12/24: v1.1 검수 M-24 의도 '가능합니다' vs 다시 풀기 '아니요'를 못 잡았음
            why = f"예/아니요가 다름 (의도 {a}, 다시 풀기 {b})"
    return (f"다시 풀기와 다름: {why}" if why else ""), flags


# 12/24 Astra 검토 2: '네 · 예'는 뒤에 문장부호 · 끝 · (띄어 쓰고) 대답 말이 올 때만 — '예외입니다' · '예상 관객' ·
# '네 가지'를 예로 읽지 않게. '아닙니다'는 '아니'로 시작하지 않아(닙) 따로, '아니라' · '아니면'은 빼려고 말끝을 정함.
_ANS = r"(?:가능|맞|됩니다|돼요|돼|할 수|해야|하셔야|있|필요|그렇)"
_YES = re.compile(
    rf"^\s*(?:(?:네|예)(?:[,.!~。]|\s*$|\s+{_ANS})|맞(?:아요|습니다)|가능(?:합니다|해요)|됩니다|돼요|할 수 있)"
)
_NO = re.compile(
    r"^\s*(?:아니(?:요|오|에요|예요|[,.])|아닙니다|아뇨|불가(?:능|합니다|해요|요|[,.])|안 됩니다|안 돼요|할 수 없)"
)


def polarity(answer: str) -> str:
    """답의 첫머리로 예/아니요 ("" = 어느 쪽도 아님). 첫머리만 봄: 본문 속 '않아도 됩니다' 같은 말에 흔들리지 않게."""
    if _NO.match(answer):
        return "아니요"
    if _YES.match(answer):
        return "예"
    return ""


def author_doc(
    doc: str, pages: list[dict], types: list[str], chat, chat_check
) -> list[dict]:
    """문서 하나 → 질문마다 {ok, doc, q, why?, flags, recheck}."""
    if not types:
        return []
    want = ", ".join(f"{t} {types.count(t)}개" for t in dict.fromkeys(types))
    text = doc_block(pages)
    user = f'<document id="{doc}">\n{text}\n</document>\n<task>이 문서로 질문 {len(types)}개: {want}</task>'
    got = ask_json(chat, SYSTEM, user, FMT).get("questions", [])
    out = []
    for q in got:
        why = check(q, pages)
        out.append({"ok": not why, "doc": doc, "q": q, "why": why, "flags": []})
    alive = [r for r in out if r["ok"]]
    if alive:
        lines = "\n".join(f"{i + 1}. {r['q']['question']}" for i, r in enumerate(alive))
        user = f'<document id="{doc}">\n{text}\n</document>\n<questions>\n{lines}\n</questions>'
        items = ask_json(chat_check, RECHECK, user, RECHECK_FMT).get("items", [])
        for r, rc in zip(alive, by_number(items, len(alive))):
            if rc is None:
                r.update(ok=False, why="다시 풀기 답이 모자람")
                continue
            r["recheck"] = rc
            why, flags = recheck_verdict(r["q"], rc)
            r["flags"] = flags
            if why:
                r.update(ok=False, why=why)
    return out


def to_exam(results: list[dict], genre: str) -> tuple[list[dict], list[dict]]:
    """통과한 질문 → (시험지 7칸, 열쇠). id는 <장르>-A01 …"""
    exam, key = [], []
    for i, r in enumerate([r for r in results if r["ok"]], 1):
        q, qid = r["q"], f"{genre}-A{i:02d}"
        typ = TYPES[q["type"]]
        trap = typ == "trap"
        ev = q["evidence"]
        # 필수는 질문이 직접 묻는 답의 인용만 (asked, 출제 v1.2부터). asked가 없거나 전부 false면 예전처럼 전부 필수
        asked = [e.get("asked", True) for e in ev]
        if not any(asked):
            asked = [True] * len(ev)
        exam.append(
            {
                "id": qid,
                "text": q["question"],
                "gold_answer": "" if trap else q["answer"],
                "goldFacts": []
                if trap
                else [{"text": e["quote"], "required": a} for e, a in zip(ev, asked)],
                "gold_source": "" if trap else r["doc"],
                "gold_pages": [] if trap else sorted({e["page"] for e in ev}),
                "sourceChunkId": None if trap else ev[0]["chunkId"],
            }
        )
        k = {
            "id": qid,
            "type": typ,
            "kind": KIND[typ],
            "media": None,
            "note": q["why_hard"],
            "skill": q["type"],
            "scope": q["scope"],
            "flags": r["flags"],
            "quotes": [{"chunkId": e.get("chunkId"), "quote": e["quote"]} for e in ev],
        }
        flip = (r.get("point") or {}).get("flip") or {}
        if (
            flip.get("change") or ""
        ).strip():  # 출제 v1.2 반례: 조건을 바꾸면 답이 어떻게 되나 (사람 검수 · 되묻기용)
            k["counter"] = {"change": flip["change"], "after": flip["after"]}
        if (
            q.get("formula") or ""
        ).strip():  # 계산 유형: 코드로 다시 계산한 식 (사람 검수용)
            k["formula"] = q["formula"]
        if typ == "false_premise":
            k["premise"] = q["premise"]
        if trap:
            k["trap_answer"] = {"intendedVerdict": "unknown_ok", "trick": q["answer"]}
        key.append(k)
    return exam, key
