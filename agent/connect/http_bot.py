"""봇 연결 어댑터: 봇의 HTTP API에 질문 하나를 보내고, 답을 data-format 모양으로 바꾼다.

봇마다 다른 점(주소 · 질문 칸 이름)은 봇 설정(dict)에 적는다.
"""

from __future__ import annotations

import json
import time
import urllib.request

# 근거 조각의 칸 이름이 봇마다 다르다. data-format 이름 → 봇이 쓸 수 있는 이름들 (앞에 있는 걸 먼저 찾음)
# chunk_id: data-format PR #38 기준. 예전 이름 chunkId로 주는 봇도 받아 준다.
SOURCE_KEYS = {
    "source": ["source"],
    "page": ["page"],
    "chunk_id": ["chunk_id", "chunkId"],
    "text": ["text"],
}


def normalize_sources(raw) -> list[dict]:
    """봇이 준 근거 목록을 data-format 모양으로. 근거가 없으면 []. 봇이 안 준 칸은 빼 둔다."""
    out = []
    for item in raw or []:
        src = {}
        for key, names in SOURCE_KEYS.items():
            for name in names:
                if item.get(name) is not None:
                    src[key] = item[name]
                    break
        out.append(src)
    return out


def ask(bot: dict, text: str) -> dict:
    """질문 하나를 봇에 보내고 {answer, llm, sources, latency_ms, attempts}를 돌려준다."""
    field = bot.get("request", {}).get("question_field", "message")
    body = json.dumps({field: text}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(bot["url"], data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=bot.get("timeout_sec", 120)) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return {
        "answer": data.get("answer"),
        "llm": data.get("llm"),  # 봇이 쓴 LLM (선택 칸, 안 주면 None)
        "sources": normalize_sources(data.get("sources")),
        "latency_ms": round((time.monotonic() - t0) * 1000),
        "attempts": 1,
    }
