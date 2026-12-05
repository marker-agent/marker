"""봇 연결 어댑터: 봇의 HTTP API에 질문 하나를 보내고, 답을 data-format 모양으로 바꾼다.

봇마다 다른 점(주소 · 질문 칸 이름 · 기다릴 시간)은 봇 설정(dict)에 적는다.

봇이 아프거나 고장 났을 때:
- 429 한도 · 5xx 붐빔 · 시간 초과 · 연결 끊김 → 기다렸다 다시 (기다리면 풀릴 수 있음)
- 그 밖의 4xx (400 · 401 · 403 · 404 · 422 …) → BotFatalError, 바로 멈춤 (설정 · 키를 고쳐야 함)
- 200인데 JSON이 아니거나 answer가 없음 → BotBadResponseError (봇 답이 이상함, 다시 묻지 않음)
- 다시 묻기를 다 써도 안 되면 → BotGaveUpError
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

# 근거 조각의 칸 이름이 봇마다 다르다. data-format 이름 → 봇이 쓸 수 있는 이름들 (앞에 있는 걸 먼저 찾음)
# chunk_id: data-format PR #38 기준. 예전 이름 chunkId로 주는 봇도 받아 준다.
SOURCE_KEYS = {
    "source": ["source"],
    "page": ["page"],
    "chunk_id": ["chunk_id", "chunkId"],
    "text": ["text"],
}

MAX_ATTEMPTS = 3      # 한 질문에 최대 몇 번 묻나 (봇 설정 max_attempts로 바꿀 수 있음)
RETRY_BASE_SEC = 2    # 기다림: 2초 → 4초 → 8초 … (봇 설정 retry_base_sec)
RETRY_AFTER_MAX = 60  # 봇이 Retry-After로 너무 오래 기다리라고 해도 최대 60초


class BotError(Exception):
    """봇 연결에서 난 오류의 공통 부모."""


class BotFatalError(BotError):
    """다시 해도 안 되는 오류 (키 · 주소 · 요청 모양 문제). 전체 실행을 멈춰야 한다."""

    def __init__(self, status: int, detail: str):
        super().__init__(f"봇이 {status}를 돌려줌 (다시 해도 안 됨, 설정을 확인하세요): {detail}")
        self.status = status


class BotGaveUpError(BotError):
    """기다렸다 다시 묻기를 다 써도 실패. 이 질문만 실패로 적고 다음 질문으로 넘어가면 된다."""

    def __init__(self, attempts: int, last: str):
        super().__init__(f"{attempts}번 물어도 실패: {last}")
        self.attempts = attempts


class BotBadResponseError(BotError):
    """봇이 200으로 답했지만 모양이 이상함 (JSON이 아님 · answer 없음)."""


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


def _is_retryable(status: int) -> bool:
    return status == 429 or status >= 500


def _retry_after(headers) -> float | None:
    """Retry-After 헤더(초)를 읽는다. 없거나 숫자가 아니면 None."""
    value = headers.get("Retry-After") if headers else None
    try:
        return min(float(value), RETRY_AFTER_MAX)
    except (TypeError, ValueError):
        return None


def _parse(raw: bytes) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise BotBadResponseError(f"JSON이 아님: {raw[:100]!r}") from e
    if not isinstance(data, dict) or "answer" not in data:
        raise BotBadResponseError(f"answer 칸이 없음: {str(data)[:100]}")
    return data


def ask(bot: dict, text: str, *, sleep=time.sleep) -> dict:
    """질문 하나를 봇에 보내고 {answer, llm, sources, latency_ms, attempts}를 돌려준다.

    sleep: 기다리는 함수. 테스트에서는 진짜로 기다리지 않게 바꿔 넣는다.
    """
    field = bot.get("request", {}).get("question_field", "message")
    body = json.dumps({field: text}, ensure_ascii=False).encode("utf-8")
    max_attempts = bot.get("max_attempts", MAX_ATTEMPTS)
    base = bot.get("retry_base_sec", RETRY_BASE_SEC)

    last = ""
    for attempt in range(1, max_attempts + 1):
        req = urllib.request.Request(bot["url"], data=body, method="POST",
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        wait = None  # 봇이 기다릴 시간을 알려 주면 여기에
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=bot.get("timeout_sec", 120)) as resp:
                raw = resp.read()
            data = _parse(raw)  # 모양이 이상하면 BotBadResponseError (다시 묻지 않음)
            return {
                "answer": data.get("answer"),
                "llm": data.get("llm"),  # 봇이 쓴 LLM (선택 칸, 안 주면 None)
                "sources": normalize_sources(data.get("sources")),
                "latency_ms": round((time.monotonic() - t0) * 1000),  # 성공한 마지막 시도만
                "attempts": attempt,
            }
        except urllib.error.HTTPError as e:  # 봇이 4xx · 5xx로 답함 (URLError보다 먼저 잡아야 함)
            detail = e.read()[:200].decode("utf-8", "replace")
            if not _is_retryable(e.code):
                raise BotFatalError(e.code, detail) from e
            last = f"{e.code} {detail}"
            wait = _retry_after(e.headers)
        except (TimeoutError, ConnectionError, urllib.error.URLError) as e:  # 시간 초과 · 연결 끊김
            last = f"{type(e).__name__}: {e}"

        if attempt < max_attempts:  # 마지막 실패 뒤에는 기다리지 않는다
            sleep(wait if wait is not None else base * 2 ** (attempt - 1))

    raise BotGaveUpError(max_attempts, last)
