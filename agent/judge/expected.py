"""m3 정답지 없는 판정 ①: 원문으로 '모범 답안'(꼭 들어가야 할 것) 만들기 (#186).

정답지(gold) 없이 질문과 근거 찾기로 가져온 원문 쪽만 보고, 이 질문에 맞는 답에 꼭 들어가야 할 내용을 뽑는다.
**봇 답은 보여 주지 않는다** (봇 답을 먼저 보면 모범 답안이 봇 답에 끌려감). 질문마다 한 번 만들어 봇이 여러 개여도 다시 쓴다.

버전: v3 (12/16) — 근거 종류(직접/추론) · 필수/있으면 좋음 · 예/아니요는 예/아니요 질문만 · 답은 필수 항목에 ·
인용에 조건까지 · 애매 질문은 갈래 요약 · 직접 근거 못 찾으면 근거 넓혀 한 번 더 (하윤 채점 결과 data/m3/goldless/RESULT.md)
v3.1 (12/16) — 규정에 질문의 경우를 대입하는 것은 direct (v3이 '서빙 직원'을 추론으로 봐서 답 없음으로 판정한 것 고침)
v3.4 (12/17, MARKER m3.2.4) — point마다 answers_question(질문이 직접 물은 답인가). 채점은 이게 true인 point만 필수로 (짧은 답 봇 헛경보)
v3.3 (12/17) — 애매 질문(needsClarification)이면 근거를 넓혀 갈래를 다시 모음 (BRANCH_NOTE). SYSTEM은 v3.2 그대로
v3.2 (12/16, MARKER m3.2.1) — essential을 하윤 채점 가이드로 좁힘: 질문이 직접 물은 답 + "빠지면 잘못 행동하나" (m3.2 헛경보 원인)

결과 (expected)
    {
      "answerable": true,              # 원문에 '직접' 근거가 있는 답이 있나 (추론만 있거나 없으면 false → 함정 질문)
      "needsClarification": false,     # 조건에 따라 답이 갈려서 되물어야 하나 (애매 질문)
      "answer": "45dB(A) 이하예요.",   # 질문이 묻는 형태로 바로 답 (예/아니요 질문은 예/아니요부터, 값은 값 + 단위)
      "points": [                      # answer를 이루는 필수 사실, 하나에 사실 하나 (질문에 맞는 짧은 말)
        {"text": "공장 야간 생활소음 기준은 45dB(A) 이하",
         "condition": "학교·종합병원 주변 지역",   # 이 값이 성립하는 조건 (없으면 "")
         "quote": "| 공장 | 공장 | 50 이하 | 55 이하 | 45 이하 |",  # 원문 그대로
         "chunkId": "PUB-D08-p21",
         "essential": true,             # 필수(빠지면 잘못 행동 · 답이 안 됨) / false = 있으면 좋음
         "basis": "direct",             # direct = 원문이 직접 말함, inferred = 여러 문장을 합친 추론
         "verified": true}              # 코드 검사: quote가 그 쪽 글에 정말 있나 (" … "로 이은 조각은 모두)
      ],
      "note": "..."                    # 판단 메모 (짧게)
    }

코드 검사 (④의 앞부분): quote를 띄어쓰기 · 줄바꿈 · 표 칸 선(|)을 지우고 그 쪽 글에서 찾는다.
없으면 한 번 다시 물어 고치게 하고, 그래도 없으면 verified=false로 남긴다 (지어낸 근거).
"""

from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from typing import Callable

from prompts import load
from prompts.fence import fence, unfence

from judge.llm import Reply

PAGE_MAX = 6000  # 쪽 하나에서 심판에게 보여 줄 글자 수 (표가 많은 쪽 대비)

PROMPTS = {"expected.system": "v3.4", "expected.branch-note": "v1.0"}
SYSTEM = load("expected.system", PROMPTS["expected.system"])


def response_schema() -> dict:
    point = {
        "type": "object",
        "properties": {
            "text": {"type": "string"},
            "condition": {"type": "string"},
            "quote": {"type": "string"},
            "chunkId": {"type": "string"},
            "essential": {"type": "boolean"},
            "answers_question": {"type": "boolean"},
            "basis": {"type": "string", "enum": ["direct", "inferred"]},
        },
        "required": [
            "text",
            "condition",
            "quote",
            "chunkId",
            "essential",
            "answers_question",
            "basis",
        ],
        "additionalProperties": False,
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "expected_answer",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "answerable": {"type": "boolean"},
                    "needsClarification": {"type": "boolean"},
                    "answer": {"type": "string"},
                    "points": {"type": "array", "items": point},
                    "note": {"type": "string"},
                },
                "required": [
                    "answerable",
                    "needsClarification",
                    "answer",
                    "points",
                    "note",
                ],
                "additionalProperties": False,
            },
        },
    }


# 애매 질문에서 갈래를 다시 모을 때 사용자 메시지 끝에 붙이는 안내 (v3.3)
BRANCH_NOTE = load("expected.branch-note", PROMPTS["expected.branch-note"])


def build_messages(question: str, pages: list[dict]) -> list[dict]:
    """pages: [{chunk_id, text}] (근거 찾기 결과). 봇 답은 받지 않는다.
    올린 문서에 닫는 태그가 있어도 <page> 밖으로 못 나가게 fence로 꺾쇠를 바꾼다 (#317)."""
    body = "\n".join(
        f'<page id="{fence(p["chunk_id"])}">\n{fence(p["text"][:PAGE_MAX])}\n</page>'
        for p in pages
    )
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"<question>{fence(question)}</question>\n{body}"},
    ]


def _unfence_all(x):
    """LLM이 준 JSON 안의 글을 모두 되돌린다 (answer · note · points의 text · quote · chunkId …)."""
    if isinstance(x, str):
        return unfence(x)
    if isinstance(x, list):
        return [_unfence_all(v) for v in x]
    if isinstance(x, dict):
        return {k: _unfence_all(v) for k, v in x.items()}
    return x


def _norm(s: str) -> str:
    """띄어쓰기 · 줄바꿈 · 표 칸 선(|)을 지움 (PDF 줄바꿈 · 마크다운 표 모양 차이를 넘어서 찾기).
    울타리로 바뀐 글자도 되돌려, 원문에 원래 &lt;가 적혀 있어도 찾는다 (#317)."""
    return re.sub(r"[\s|]", "", unfence(s))


def quote_found(quote: str, page_text: str) -> bool:
    """quote가 쪽 글에 글자 그대로 있나. " … "로 이은 여러 원문이면 조각마다 모두 있어야 함."""
    parts = [_norm(x) for x in re.split(r"\s*(?:…|\.\.\.)\s*", quote)]
    parts = [x for x in parts if x]
    page = _norm(page_text)
    return bool(parts) and all(x in page for x in parts)


# 거의 그대로 인용 (12/22 E2b P010): LLM이 원문을 옮기며 머리에 말을 조금 붙이거나 바꾸는 경우
# ("특정빈집에 대한 조치 명령(개축·수리는 제외)…" ↔ 원문 "위에 따른 조치 명령(개축·수리는 제외)…").
# 가장 긴 한 덩이가 인용의 85% 이상이고, 안 맞는 머리 · 꼬리에 숫자 · 방향 · 부정 말이 없을 때만 인정.
# 가운데가 바뀌면 덩이가 갈려서 85%를 못 넘고, "7일 전까지" → "7일 이내"처럼 값 · 방향이 바뀌면 막힘.
NEAR_SHARE = 0.85
NEAR_MIN = 20
_NEAR_KEY = re.compile(
    r"\d|이내|이전|전까지|이후|부터|까지|이상|이하|미만|초과|제외|포함|않|없|불가|금지|아니"
)


def quote_close(quote: str, page_text: str) -> bool:
    """quote_found 또는 거의 그대로 (위 규칙). 판정을 바꾸는 인용 확인(check_claims · A 인용)에만 씀."""
    if quote_found(quote, page_text):
        return True
    q, t = _norm(quote), _norm(page_text)
    if len(q) < NEAR_MIN or not t:
        return False
    m = SequenceMatcher(None, q, t, autojunk=False).find_longest_match(
        0, len(q), 0, len(t)
    )
    if m.size < NEAR_SHARE * len(q):
        return False
    rest = q[: m.a] + "|" + q[m.a + m.size :]
    return not _NEAR_KEY.search(rest)


def check_quotes(points: list[dict], pages: list[dict]) -> list[dict]:
    """point마다 verified (quote가 chunkId 쪽 글에 정말 있나). 쪽 id가 틀려도 다른 쪽에 있으면 그 쪽으로 고침."""
    by_id = {p["chunk_id"]: p["text"] for p in pages}
    out = []
    for pt in points:
        pt = dict(pt)
        if quote_found(pt["quote"], by_id.get(pt["chunkId"], "")):
            pt["verified"] = True
        else:
            other = next(
                (cid for cid, t in by_id.items() if quote_found(pt["quote"], t)), None
            )
            pt["verified"] = other is not None
            if other:
                pt["chunkId"] = other
        out.append(pt)
    return out


def make_expected(
    question: str,
    pages: list[dict],
    chat: Callable[[list[dict], dict], Reply],
    widen: Callable[[str, list[dict]], list[dict]] | None = None,
) -> tuple[dict, dict]:
    """→ (expected, usage {tries, input_tokens, output_tokens, retried, widened}).
    - 인용이 원문에 없는 point가 있으면 한 번 다시 묻는다 (어떤 인용이 없는지 알려 줌).
    - 직접 근거를 못 찾았고(answerable=false) widen이 있으면, 근거 쪽을 넓혀(widen(question, pages) → 더할 쪽)
      한 번 더 만든다. 검색이 정답 쪽을 놓친 것을 '문서에 답 없음'으로 잘못 보지 않으려고 (12/16 T-FIN-W1-05)."""
    usage = {
        "tries": 0,
        "input_tokens": 0,
        "output_tokens": 0,
        "retried": False,
        "widened": False,
    }
    fmt = response_schema()

    def ask(msgs, pg):
        r = chat(msgs, fmt)
        usage["tries"] += 1
        usage["input_tokens"] += r.input_tokens
        usage["output_tokens"] += r.output_tokens
        got = _unfence_all(json.loads(r.text))  # 인용을 원문에서 찾기 전에 되돌림
        got["points"] = check_quotes(got.get("points", []), pg)
        return r.text, got

    def build(pg, note=""):
        messages = build_messages(question, pg)
        if note:
            messages[-1]["content"] += "\n" + note
        text, got = ask(messages, pg)
        bad = [p["quote"] for p in got["points"] if not p["verified"]]
        if bad:
            usage["retried"] = True
            fix = (
                "아래 quote는 문서 쪽에서 글자 그대로 찾을 수 없어요. 원문을 글자 그대로 복사해서 다시 답하세요. "
                "원문에서 근거를 찾을 수 없는 point는 빼세요.\n"
                + "\n".join(f"- {fence(q)}" for q in bad)
            )
            _, got = ask(
                messages
                + [
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": fix},
                ],
                pg,
            )
        return got

    got = build(pages)
    if not got.get("answerable") and widen is not None:
        extra = [
            p
            for p in widen(question, pages)
            if p["chunk_id"] not in {x["chunk_id"] for x in pages}
        ]
        if extra:
            usage["widened"] = True
            got = build(pages + extra)
    elif got.get("needsClarification") and widen is not None:
        # v3.3 (12/17 영동 T-PUB-W1-39): 애매 질문은 갈래가 여러 쪽에 흩어져 있어서, 직접 근거가 일부 있어도
        # 처음 찾은 쪽에 없는 갈래가 빠짐 → 넓혀서 갈래를 다시 모음. 보통 질문은 그대로라 캐시 · 비용 그대로
        extra = [
            p
            for p in widen(question, pages)
            if p["chunk_id"] not in {x["chunk_id"] for x in pages}
        ]
        if extra:
            usage["widened"] = True
            usage["branches"] = True
            got = build(pages + extra, BRANCH_NOTE)
    if not got.get("answerable"):
        # 직접 근거가 없으면 추론 point만 남김 (추론은 버리지 않고 '추론'으로 표시해 둠, 12/16 하윤)
        got["points"] = [p for p in got["points"] if p.get("basis") == "inferred"]
        if not got["points"]:
            got["answer"] = ""
    return got, usage
