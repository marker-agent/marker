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
from typing import Callable

from judge.llm import Reply

PAGE_MAX = 6000  # 쪽 하나에서 심판에게 보여 줄 글자 수 (표가 많은 쪽 대비)

SYSTEM = """당신은 챗봇 답을 채점하기 전에 '모범 답안'을 만드는 사람입니다.
<question>과 근거 문서 쪽들(<page>)만 보고, 이 질문에 맞는 답에 들어가야 할 내용을 뽑으세요.

규칙
- 문서에 있는 내용만 쓰세요. 상식으로 채우지 마세요.
- points에는 답을 이루는 사실을 하나에 하나씩 넣으세요.
  - text는 질문에 맞춘 짧은 말로 쓰세요 (예: "신고할 업종은 일반음식점영업"). 원문 문장 그대로는 quote에만 쓰세요.
  - **질문의 답 자체(값 · 이름 · 예/아니요)는 반드시 essential=true인 point 하나에 들어가야 합니다.** 이유 · 정의는 별도 point로 쓰세요.
  - essential (하윤 채점 가이드 12/16): **질문이 직접 물은 답**(값 · 이름 · 예/아니요)은 true.
    그 밖의 사실은 **"이게 빠지면 묻는 사람이 잘못 행동해서 문제가 생기나?"**로 정하세요. 생기면 true, 몰라도 행동이 맞으면 false.
    - true 예: "식당 안에 흡연실을 만들 수 있나요?" → "실내와 차단된 밀폐 공간 + 환기시설을 갖춰야 함" (모르고 만들면 법 위반)
    - false 예: 당연한 전제("주택에는 소화기를 둬야 함"), 배경 설명 · 정의, 처벌 · 과태료 안내, 절차 안내,
      묻는 사람에게 해당하지 않는 예외("서빙 직원도 건강진단?"에 "완전 포장 식품만 운반하는 사람은 제외"),
      드문 예외 · 완화 규정("보도 폭 2m, 다만 지형상 불가능하면 1.2m")
  - answers_question: 이 point가 **질문이 직접 물은 답 그 자체**(값 · 이름 · 예/아니요)면 true, 조건 · 이유 · 예외 · 절차 · 설명이면 false.
    질문 하나에 보통 1개, 질문이 여러 가지를 물었으면 물은 것마다 1개. 조건에 따라 갈리는 질문은 갈래마다 그 갈래의 답 point가 true.
  - 값이 특정 조건에서만 성립하면(지역 · 시간대 · 대상 · 기간 · 예외) condition에 그 조건을 쓰세요. 질문의 답을 바꾸는 예외나 단서(다만 ~이면 ~)도 point로 넣으세요.
  - basis: 원문 규정이 질문의 경우를 **포함하면** "direct"입니다. 질문의 대상 · 경우가 원문 규정의 대상 · 범위에 들어가는 것을 확인하는 것(예: 원문 "판매하는 일에 직접 종사하는 종업원은 건강진단을 받아야 함" → 질문 "서빙 직원도 받아야 하나요?")은 추론이 아니라 direct입니다.
    원문에 없는 **새 결론**을 여러 문장을 합쳐 만들거나(예: "자격이 개인별 + 1인 1계좌" → "부부가 각각 가입 가능"), 원문 값으로 **계산**한 결과면 "inferred"입니다.
- quote에는 그 사실의 근거가 되는 원문을 **글자 그대로** 복사하세요 (표면 그 행 한 줄). 값과 그 조건이 다른 문장에 있으면 두 원문을 " … "로 이어 붙이세요. 값만 달랑 옮기지 마세요. chunkId에는 그 쪽의 id를 쓰세요.
- answerable: 원문에 **직접** 근거(basis=direct)가 있는 답이 있으면 true. 추론으로만 답할 수 있거나 답이 없으면 false.
- answer에는 사용자에게 하듯 질문에 **바로 답하는** 한두 문장을 쓰세요. 내용은 points에 있는 사실로만, essential=true인 사실은 빠짐없이 넣으세요.
  - "~할 수 있나요? · ~해야 하나요?"처럼 예/아니요로 답할 질문일 때만 "예" 또는 "아니요"로 시작하세요. "언제 · 얼마 · 무엇 · 어떻게"를 묻는 질문은 예/아니요로 시작하지 마세요.
  - 값을 묻는 질문이면 값과 단위를 쓰세요. 원문의 정의 · 설명을 옮겨 적지 마세요. (나쁜 예: "음식류를 조리·판매하며 음주가 허용되는 업종은 일반음식점영업입니다" / 좋은 예: "일반음식점영업으로 신고해야 해요")
  - answerable=false인데 추론으로 답할 수 있으면 "문서에 직접 나오지는 않지만 …"처럼 추론임을 밝혀 쓰고, 답이 전혀 없으면 ""로 두세요.
- 질문에 조건이 빠져서 문서 안에서 답이 여러 갈래로 나뉘면 needsClarification=true로 하고, 갈래마다 condition을 달아 points에 넣으세요. answer는 되묻는 말이 아니라 "조건에 따라 달라요: A면 …, B면 …"처럼 갈래를 요약하세요 (갈래가 많으면 대표 몇 개 + "그 밖은 조건을 확인").
- note에는 판단 이유를 한두 문장으로 쓰세요."""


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
BRANCH_NOTE = (
    "<branches>이 질문은 조건에 따라 답이 갈립니다. 위 문서 쪽들에서 질문에 해당할 수 있는 경우(대상 · 시설 · 기간 · 지역 등)를 "
    "빠짐없이 찾아, 갈래마다 condition을 달아 points에 넣으세요. 처음 보이는 몇 갈래만 쓰지 말고 모든 쪽을 확인하세요.</branches>"
)


def build_messages(question: str, pages: list[dict]) -> list[dict]:
    """pages: [{chunk_id, text}] (근거 찾기 결과). 봇 답은 받지 않는다."""
    body = "\n".join(
        f'<page id="{p["chunk_id"]}">\n{p["text"][:PAGE_MAX]}\n</page>' for p in pages
    )
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"<question>{question}</question>\n{body}"},
    ]


def _norm(s: str) -> str:
    """띄어쓰기 · 줄바꿈 · 표 칸 선(|)을 지움 (PDF 줄바꿈 · 마크다운 표 모양 차이를 넘어서 찾기)."""
    return re.sub(r"[\s|]", "", s)


def quote_found(quote: str, page_text: str) -> bool:
    """quote가 쪽 글에 글자 그대로 있나. " … "로 이은 여러 원문이면 조각마다 모두 있어야 함."""
    parts = [_norm(x) for x in re.split(r"\s*(?:…|\.\.\.)\s*", quote)]
    parts = [x for x in parts if x]
    page = _norm(page_text)
    return bool(parts) and all(x in page for x in parts)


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
        got = json.loads(r.text)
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
                + "\n".join(f"- {q}" for q in bad)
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
