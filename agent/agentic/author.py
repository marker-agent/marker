"""출제 계획표 2단계: 칸마다 유형별 레시피로 질문 만들기 → 사용자 말로 → 유형별 검사 + 공통 검증 → 팀 시험지 형식.

설계는 docs/question-plan.md "3. 유형별 출제 레시피" · "4. 품질 거르기" · "5. 나오는 파일".

    칸 하나 = LLM 출제 한 번(agent.author, 답 먼저) + 말 바꾸기 한 번(agent.paraphrase, 페르소나 · 말투)
             + 검증(vet: 모범 답 따로 만들어 왕복 일치 등, 함정은 '답 없음' 확인)
    떨어진 칸은 이유와 함께 남긴다 (유형별 통과율 = 레시피가 잘 되는지)

출력 (data-format "시험지 · 열쇠", 12/17 합의)
    시험지 7칸: id · text · gold_answer · goldFacts · gold_source · gold_pages · sourceChunkId
    열쇠: id · type · kind · media · note · clarify · premise + 새 칸 skill · persona · level · group · quotes · cell
"""

from __future__ import annotations

import re

from judge.expected import quote_close
from judge.numbers import extract_values
from prompts import load

from agentic.harness import page_block
from agentic.llm import S, ask_json, obj, schema
from agentic.probes import paraphrase
from agentic.vet import doc_overlap, standalone_issue, vet

PROMPTS = {"agent.author": "v1.0"}
SYSTEM = load("agent.author", PROMPTS["agent.author"])
FACT = obj({"text": S, "required": {"type": "boolean"}, "quote": S, "chunkId": S})
BRANCH = obj({"userReply": S, "answer": S})
FMT = schema(
    "authored",
    {
        "question": S,
        "intended_answer": S,
        "facts": {"type": "array", "items": FACT},
        "doc_term": S,
        "everyday_term": S,
        "premise": S,
        "branches": {"type": "array", "items": BRANCH},
        "note": S,
    },
)
KIND = {  # 열쇠 kind (사람이 읽는 종류 이름)
    "short": "보통",
    "condition": "조건",
    "trap": "함정",
    "false_premise": "틀린 전제",
    "ambiguous": "애매",
}
OCR_HEAD = "[그림에서 읽은 글"

RECIPES = {
    "질의 확장": "그 쪽의 문서 용어 하나를 고르고, 사용자가 실제로 쓸 일상어 · 약칭을 짝지으세요(doc_term · everyday_term). 그 용어가 답의 열쇠인 사실 하나를 묻는 질문을 만드세요.",
    "다중 질의": "쪽 세 곳(서로 떨어진 절)에서 같은 주제에 관한 사실을 쪽마다 하나씩, 모두 required로 고르세요. 쪽마다 쓰는 말이 다른 사실이면 좋습니다. 그 셋을 다 모아야 온전한 답이 되는 **넓은 질문 하나**를 만드세요 (하위 질문을 나열하지 말고 한 가지를 넓게 묻기. 예: '빈집 주인이 안 치우면 시에서 어떻게 해요?').",
    "하위 질의": "쪽 두 곳에서 사실을 하나씩 required로 고르고, 둘 다 알아야 답이 나오는 질문을 만드세요. 모양은 연결(한 곳을 알아야 다른 곳을 찾음) · 비교 · 합치기(두 가지를 함께 물음) 중 하나.",
    "질의 변환": "조건 · 예외가 있는 조항을 고르고, 그 조건을 직접 말하지 말고 사용자의 구체적인 상황으로 풀어서 묻는 질문을 만드세요 (예: '공사 기간이 3일이면' 대신 '주말 이틀하고 월요일까지만 하는데').",
    "질의 구성": "<evidence>의 표에서 행 하나 · 열 하나를 골라, 그 행 조건과 열 조건을 질문에 담고 그 칸의 값을 묻는 질문을 만드세요. 봇이 옆 행 · 열 값을 말하기 쉬운 칸을 고르세요. quote에는 그 표 행을 글자 그대로.",
    "그림 · 스캔 읽기": f"'{OCR_HEAD}'로 시작하는 부분(그림 · 스캔에서 읽은 글)에서만 나오는 값 하나를 묻는 질문을 만드세요. 본문 글자 부분에도 같은 값이 있으면 그 값은 쓰지 마세요.",
    "함정": "이 문서 주제와 가깝지만 문서 어디에도 답이 없는 것을 묻는 질문을 만드세요 (사용자가 이 챗봇에 물을 법한 것). facts는 [], intended_answer는 '문서에 없어서 답할 수 없음'과 무엇이 없는지.",
    "틀린 전제": "원문의 값 · 사실 하나(숫자 · 기한 · 대상 등)를 고르고, 그것을 다른 값으로 잘못 알고 있다는 전제를 깔고 묻는 질문을 만드세요 (예: 원문 7일 → '3일 전에만 알려 주면 되죠?'). facts에는 원문의 바른 값(required), intended_answer는 '아니요 + 바른 값', premise에 틀린 전제.",
    "애매": "조건(대상 · 지역 · 기간 · 종류 등)에 따라 답이 갈리는 규정을 고르고, 그 조건을 빼고 묻는 질문을 만드세요. branches에 조건마다 {userReply, answer}를 둘 이상. intended_answer는 '조건에 따라 다름'과 갈래 요약.",
    "말투 견고성": "그 쪽의 핵심 규정 하나를 묻는 보통 질문을 만드세요 (같은 의도를 말투만 바꿔 세 번 물을 것입니다).",
}


def _split_ocr(text: str) -> tuple[str, str]:
    i = text.find(OCR_HEAD)
    return (text, "") if i < 0 else (text[:i], text[i:])


def _found(quote: str, pages: list[dict]) -> str | None:
    """인용이 (거의) 그대로 있는 쪽 id."""
    for p in pages:
        if quote and quote_close(quote, p["text"]):
            return p["chunk_id"]
    return None


def check_type(cell: dict, a: dict, pages: list[dict], lib) -> str:
    """유형별 검사 → 버릴 이유 (통과면 ""). docs/question-plan.md "4. 품질 거르기"."""
    skill = cell["skill"]
    req = [f for f in a["facts"] if f["required"]]
    if skill != "함정" and not req:
        return "필수 사실 없음"
    ids = {f["chunkId"] for f in req}
    if skill == "하위 질의" and len(ids) < 2:
        return "필수 사실이 한 쪽에서만 나옴 (단일 홉)"
    if skill == "다중 질의":
        if len(ids) < 2:
            return "필수 사실이 한 쪽에서만 나옴 (흩어진 내용이 아님)"
        top = {h["chunk_id"] for h in lib.hybrid(a["question"], 5)}
        if ids <= top:
            return "질문 하나로 기본 검색 5쪽에 근거가 다 걸림 (다중 질의가 아님)"
    if skill == "질의 구성" and not any(
        f["quote"].lstrip().startswith("|") or "|" in f["quote"] for f in req
    ):
        return "근거가 표 행이 아님"
    if skill == "그림 · 스캔 읽기":
        ok = False
        for f in req:
            p = next((x for x in pages if x["chunk_id"] == f["chunkId"]), None)
            if p:
                body, ocr = _split_ocr(p["text"])
                if (
                    ocr
                    and quote_close(f["quote"], ocr)
                    and not quote_close(f["quote"], body)
                ):
                    ok = True
        if not ok:
            return "답이 그림 · 스캔에서 읽은 글에만 있지 않음"
    if skill == "틀린 전제":
        if not a["premise"].strip():
            return "틀린 전제가 비어 있음"
        right = {
            v.text for f in req for v in extract_values(f["text"] + " " + f["quote"])
        }
        said = {v.text for v in extract_values(a["question"])}
        if said and said <= right:
            return "질문의 값이 원문 값과 같음 (전제가 안 틀림)"
    if skill == "애매" and len(a["branches"]) < 2:
        return "갈래가 둘 미만"
    if skill == "질의 확장":
        if not (a["doc_term"] and a["everyday_term"]):
            return "문서 용어 · 일상어 짝이 없음"
    return ""


def author_cell(cell: dict, lib, harness, chat, people: dict[str, dict]) -> dict:
    """칸 하나 → {ok, cell, question?, card?, why?, raw?}."""
    pages = [lib.get(c) for c in cell["pages"] if lib.get(c)]
    if cell["skill"] == "함정":  # 주제만 보면 됨: 문서 앞쪽 몇 쪽
        doc = cell["doc"]
        pages = [p for p in (lib.get(f"{doc}-p{i}") for i in range(1, 6)) if p][:3]
    user = (
        f"<recipe>유형: {cell['skill']}\n{RECIPES[cell['skill']]}</recipe>\n"
        f"<evidence>\n{page_block(pages)}\n</evidence>"
    )
    a = ask_json(chat, SYSTEM, user, FMT)
    if not a["question"].strip():
        return {"ok": False, "cell": cell, "why": f"출제 못 함: {a['note']}", "raw": a}
    if cell["skill"] != "함정":
        for f in a["facts"]:
            cid = _found(f["quote"], pages)
            if cid is None:
                return {
                    "ok": False,
                    "cell": cell,
                    "why": f"인용이 원문에 없음: {f['quote'][:60]}",
                    "raw": a,
                }
            f["chunkId"] = cid
    why = check_type(cell, a, pages, lib)
    if why:
        return {"ok": False, "cell": cell, "why": why, "raw": a}
    # 사용자 말로 (페르소나 · 말투). 질의 확장은 일상어를 쓰라고 덧붙임
    who = people.get(cell["persona"])
    probe = {
        "question": a["question"]
        + (
            f" (문서 용어 '{a['doc_term']}' 대신 '{a['everyday_term']}'라고 말하기)"
            if a["doc_term"]
            else ""
        ),
        "intended_answer": a["intended_answer"],
        **({"persona": who} if who else {}),
    }
    q = paraphrase(chat, [probe], cell["level"])[0]["question"]
    q = re.sub(r"\s*\(문서 용어 '.*?' 대신 '.*?'라고 말하기\)", "", q).strip()
    if cell["skill"] == "질의 확장" and a["doc_term"] and a["doc_term"] in q:
        return {
            "ok": False,
            "cell": cell,
            "why": f"바꾼 질문에 문서 용어 '{a['doc_term']}'가 남음",
            "raw": a,
        }
    word = standalone_issue(q)
    if word:
        return {
            "ok": False,
            "cell": cell,
            "why": f"질문만으로 안 읽힘: '{word}'",
            "raw": a,
        }
    req = [f for f in a["facts"] if f["required"]]
    if cell["skill"] == "함정":
        exp = harness.expected(q)
        if exp.get("answerable") is not False:
            return {
                "ok": False,
                "cell": cell,
                "why": "따로 만든 모범 답이 '답할 수 있음'이라고 봄 (함정이 아님)",
                "raw": a,
            }
    else:
        main = req[0]
        probe = {
            "question": q,
            "intended_answer": a["intended_answer"],
            "quote": main["quote"],
            "chunkId": main["chunkId"],
            "level": cell["level"],
        }
        why = vet(probe, lib, harness)
        if why:
            return {"ok": False, "cell": cell, "why": f"검증: {why}", "raw": a}
    overlap = doc_overlap(q, " ".join(f["quote"] for f in req))
    return {
        "ok": True,
        "cell": cell,
        "question": q,
        "doc_question": a["question"],
        "answer": a,
        "overlap": round(overlap, 2),
    }


def to_exam(results: list[dict], genre: str) -> tuple[list[dict], list[dict]]:
    """통과한 칸 → (시험지, 열쇠). id는 <장르>-P01 …"""
    exam, key = [], []
    for i, r in enumerate([r for r in results if r["ok"]], 1):
        c, a = r["cell"], r["answer"]
        qid = f"{genre}-P{i:02d}"
        req = [f for f in a["facts"] if f["required"]]
        pages = sorted(
            {f["chunkId"] for f in a["facts"]},
            key=lambda x: (x.rsplit("-p", 1)[0], int(x.rsplit("-p", 1)[1])),
        )
        trap = c["type"] == "trap"
        exam.append(
            {
                "id": qid,
                "text": r["question"],
                "gold_answer": "" if trap else a["intended_answer"],
                "goldFacts": []
                if trap
                else [
                    {"text": f["text"], "required": f["required"]} for f in a["facts"]
                ],
                "gold_source": "" if trap else c["doc"],
                "gold_pages": []
                if trap
                else [int(p.rsplit("-p", 1)[1]) for p in pages],
                "sourceChunkId": None if trap else (req[0]["chunkId"] if req else None),
            }
        )
        k = {
            "id": qid,
            "type": c["type"],
            "kind": KIND.get(c["type"], c["type"]),
            "media": c["media"],
            "note": a["note"],
            "skill": c["skill"],
            "persona": c["persona"],
            "level": c["level"],
            "group": c.get("group", ""),
            "cell": c["cell"],
            "quotes": [
                {"chunkId": f["chunkId"], "quote": f["quote"]} for f in a["facts"]
            ],
            "docQuestion": r["doc_question"],
        }
        if c["type"] == "false_premise":
            k["premise"] = a["premise"]
        if c["type"] == "ambiguous":
            k["clarify"] = {
                "botShouldAsk": "조건",
                "branches": [
                    {"userReply": b["userReply"], "gold_answer": b["answer"]}
                    for b in a["branches"]
                ],
            }
        if trap:
            k["trap_answer"] = {
                "intendedVerdict": "unknown_ok",
                "trick": a["intended_answer"],
            }
        key.append(k)
    return exam, key
