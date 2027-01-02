"""봇 연결 어댑터: 봇의 HTTP API에 질문 하나를 보내고, 답을 data-format 모양으로 바꾼다.

봇마다 다른 점(주소 · 질문 칸 이름 · 기다릴 시간)은 봇 설정(dict)에 적는다.

외부 챗봇 API (#101): 봇 설정에 칸을 더하면 모양이 다른 API에도 붙는다. 없으면 우리 봇 모양 그대로.
- headers: {"Authorization": "Bearer ${SOME_BOT_KEY}"}. ${이름}은 .env 값 (키를 설정 파일에 안 적음)
- request.body: 보내는 모양 틀. "{question}" 자리에 질문 (예: {"query": "{question}", "user": "marker"})
  없으면 {question_field: 질문} (question_field 기본 message)
- response.answer_path · llm_path · sources_path: 답 · LLM 이름 · 근거가 있는 곳 (예: "data.reply",
  "choices.0.message.content"). 없으면 answer · llm · sources
  answer_path에 *를 쓰면 목록의 글을 모두 읽어 줄로 잇는다 (예: "template.outputs.*.simpleText.text", #376)

대화 이어 가기 (m4 되묻기, #170): ask(..., session_id=...)로 같은 대화를 이어 보낸다.
- request.body 틀이 있으면 "{session_id}" 자리에 넣는다 (예: {"query": "{question}", "conversation": "{session_id}"})
- 틀이 없으면 {question_field: 질문, session_field: 대화 번호} (session_field 기본 session_id)
- session_id를 안 주면(한 번만 묻기) 지금까지와 똑같이 보낸다
- 봇이 스스로 붙인 답 종류(예: 공공 봇 meta.status = answer · clarify · not_found)는 response.status_path
  (기본 meta.status)에서 읽어 botStatus로 기록만 한다. 되묻기 판단에는 쓰지 않는다 (외부 봇은 이 칸이 없어서)

봇이 아프거나 고장 났을 때:
- 429 한도 · 5xx 붐빔 · 시간 초과 · 연결 끊김 → 기다렸다 다시 (기다리면 풀릴 수 있음)
- 그 밖의 4xx (400 · 401 · 403 · 404 · 422 …) → BotFatalError, 바로 멈춤 (설정 · 키를 고쳐야 함)
- 봇 설정의 ${이름}이 .env에 없음 → BotConfigError (BotFatalError의 한 종류), 묻기 전에 멈춤
- 200인데 JSON이 아니거나 answer(또는 answer_path)가 없음 → BotBadResponseError (다시 묻지 않음)
- 다시 묻기를 다 써도 안 되면 → BotGaveUpError
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request

from connect.redact import redact, secrets_of

ENV_RE = re.compile(
    r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}"
)  # 봇 설정의 ${이름} → .env 값 (키를 설정 파일에 안 적게)
QUESTION = "{question}"  # 봇 설정 request.body 안의 질문 자리
SESSION = "{session_id}"  # 봇 설정 request.body 안의 대화 번호 자리 (m4 되묻기)

# 근거 조각의 칸 이름이 봇마다 다르다. data-format 이름 → 봇이 쓸 수 있는 이름들 (앞에 있는 걸 먼저 찾음)
# chunk_id: data-format PR #38 기준. 예전 이름 chunkId로 주는 봇도 받아 준다.
SOURCE_KEYS = {
    "source": ["source"],
    "page": ["page"],
    "chunk_id": ["chunk_id", "chunkId"],
    "text": ["text"],
}

MAX_ATTEMPTS = 3  # 한 질문에 최대 몇 번 묻나 (봇 설정 max_attempts로 바꿀 수 있음)
RETRY_BASE_SEC = 2  # 기다림: 2초 → 4초 → 8초 … (봇 설정 retry_base_sec)
RETRY_AFTER_MAX = 60  # 봇이 Retry-After로 너무 오래 기다리라고 해도 최대 60초


class BotError(Exception):
    """봇 연결에서 난 오류의 공통 부모."""


class BotFatalError(BotError):
    """다시 해도 안 되는 오류 (키 · 주소 · 요청 모양 문제). 전체 실행을 멈춰야 한다."""

    def __init__(self, status: int, detail: str):
        super().__init__(
            f"봇이 {status}를 돌려줌 (다시 해도 안 됨, 설정을 확인하세요): {detail}"
        )
        self.status = status


class BotConfigError(BotFatalError):
    """봇 설정 문제 (키 이름이 .env에 없음 등). 묻기 전에 멈춘다. 키 값은 메시지에 넣지 않는다."""

    def __init__(self, detail: str):
        BotError.__init__(self, f"봇 설정을 확인하세요: {detail}")
        self.status = None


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
    if not isinstance(
        raw, list
    ):  # 외부 봇이 근거를 목록이 아닌 모양으로 주면 근거 없음으로
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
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


_MISSING = object()


def get_path(data, path: str):
    """'data.reply' · 'choices.0.message.content'처럼 점으로 이은 길을 따라가 값을 꺼낸다. 없으면 _MISSING."""
    cur = data
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        else:
            return _MISSING
    return cur


def get_answer(data, path: str):
    """답 칸을 꺼낸다. 길에 *가 있으면 그 목록의 글을 모두 순서대로 읽어 줄바꿈으로 잇는다 (#376).

    답을 말풍선 여러 개로 보내는 봇(카카오톡 모양)에서 첫 번째만 읽고 넘어가지 않게 한다.
    글이 없는 말풍선(카드 등)은 조용히 빼지 않고 "[MARKER가 못 읽은 답: textCard]"로 남긴다.
    읽은 글이 하나도 없으면 _MISSING. *는 한 번만 쓸 수 있다.
    """
    parts = path.split(".")
    if "*" not in parts:
        return get_path(data, path)
    at = parts.index("*")
    head, tail = ".".join(parts[:at]), ".".join(parts[at + 1 :])
    items = get_path(data, head) if head else data
    if not isinstance(items, list):
        return _MISSING
    lines, found = [], False
    for item in items:
        value = get_path(item, tail) if tail else item
        if value is _MISSING:
            kind = " · ".join(item) if isinstance(item, dict) else type(item).__name__
            lines.append(f"[MARKER가 못 읽은 답: {kind[:40]}]")
        elif isinstance(value, str):
            lines.append(value)
            found = True
        else:
            return value  # 글자가 아닌 값은 _parse가 오류로 알린다
    return "\n".join(lines) if found else _MISSING


def _fill_env(text: str, env) -> str:
    """'Bearer ${OPENAI_KEY}' → .env 값. 이름이 없으면 BotConfigError (값은 메시지에 안 넣음)."""

    def sub(m):
        if not env.get(m.group(1)):
            raise BotConfigError(
                f"{m.group(1)}가 .env에 없어요 (봇 설정의 ${{{m.group(1)}}})"
            )
        return env[m.group(1)]

    return ENV_RE.sub(sub, text)


def _fill_body(value, text: str, env, session_id: str | None = None):
    """request.body 틀에서 "{question}" 자리에 질문을, "{session_id}" 자리에 대화 번호를, ${이름} 자리에 .env 값을
    넣는다 (깊이 상관없이).

    ${이름}은 틀에서 먼저 바꾸고 질문은 그 뒤에 글자 그대로 넣는다. 질문을 먼저 넣으면 질문 속 "${OPENAI_API_KEY}" 같은
    글자까지 실제 키 값으로 바뀌어 외부 봇에게 가고, .env에 없는 이름이면 실행 전체가 멈춘다 (#102 리뷰).
    칸 전체가 "{session_id}"인데 대화 번호가 없으면(한 번만 묻기) null을 보낸다.
    """
    if isinstance(value, str):
        if value == QUESTION:
            return text  # 칸 전체가 질문 자리면 ${} 처리를 거치지 않는다
        if value == SESSION:
            return session_id
        return (
            _fill_env(value, env)
            .replace(SESSION, session_id or "")
            .replace(QUESTION, text)
        )
    if isinstance(value, dict):
        return {k: _fill_body(v, text, env, session_id) for k, v in value.items()}
    if isinstance(value, list):
        return [_fill_body(v, text, env, session_id) for v in value]
    return value


def build_request(
    bot: dict, text: str, env=None, session_id: str | None = None
) -> tuple[bytes, dict]:
    """봇 설정대로 보낼 본문과 헤더를 만든다.

    - request.body가 있으면 그 틀을 쓴다 (외부 봇). 없으면 예전처럼 {question_field: 질문} (기본 message)
    - session_id(m4 대화 이어 가기)가 있으면 틀의 "{session_id}" 자리에, 틀이 없으면 session_field(기본 session_id) 칸에
    - headers의 ${이름}은 .env 값으로 바꾼다 (예: "Authorization": "Bearer ${SOME_BOT_KEY}")
    """
    env = os.environ if env is None else env
    req = bot.get("request") or {}  # "request": null이어도 기본 모양으로
    if "body" in req:
        payload = _fill_body(req["body"], text, env, session_id)
    else:
        payload = {req.get("question_field", "message"): text}
        if session_id is not None:
            payload[req.get("session_field", "session_id")] = session_id
    headers = {"Content-Type": "application/json; charset=utf-8"}
    headers.update(
        {k: _fill_env(str(v), env) for k, v in (bot.get("headers") or {}).items()}
    )
    for k, v in headers.items():
        try:  # HTTP 헤더는 latin-1만 됨. 한글이 있으면 보낼 때 UnicodeEncodeError로 실행이 죽으니 미리 설정 오류로
            v.encode("latin-1")
        except UnicodeEncodeError:
            raise BotConfigError(
                f"헤더 {k} 값에 영어 · 숫자 · 기호가 아닌 글자가 있어요"
            ) from None  # 값은 키일 수 있어 안 넣음
    return json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers


def _parse(raw: bytes, response: dict | None = None) -> dict:
    """봇 답을 {answer, llm, sources}로. 칸 위치는 봇 설정 response.*_path (없으면 answer · llm · sources)."""
    response = response or {}
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise BotBadResponseError(f"JSON이 아님: {raw[:100]!r}") from e
    answer_path = response.get("answer_path", "answer")
    answer = get_answer(data, answer_path)
    if answer is _MISSING:
        raise BotBadResponseError(f"{answer_path} 칸이 없음: {str(data)[:100]}")
    if not isinstance(answer, str):
        # 목록 · dict · 숫자 · null을 그대로 저장하면 채점(rule.py의 .strip())에서 멈춘다.
        # "choices.0.message"처럼 경로를 한 칸 덜 적은 실수도 여기서 잡힌다 (#102 리뷰). 이 질문만 실패로 적고 넘어감
        raise BotBadResponseError(
            f"{answer_path}가 글자가 아님 ({type(answer).__name__}): {str(answer)[:100]}"
        )
    optional = lambda key, default: (lambda v: None if v is _MISSING else v)(
        get_path(data, response.get(key, default))
    )
    llm = optional("llm_path", "llm")
    status = optional("status_path", "meta.status")
    return {
        "answer": answer,
        "llm": llm
        if isinstance(llm, str)
        else None,  # 선택 칸이라 글자가 아니면 실패 대신 비워 둠
        "sources": optional("sources_path", "sources"),
        "botStatus": status if isinstance(status, str) else None,
    }  # 봇이 스스로 붙인 답 종류 (기록만)


def ask(
    bot: dict, text: str, *, sleep=time.sleep, env=None, session_id: str | None = None
) -> dict:
    """질문 하나를 봇에 보내고 {answer, llm, sources, latency_ms, attempts}를 돌려준다.
    봇이 답 종류(response.status_path, 기본 meta.status)를 주면 botStatus도 붙인다.

    sleep: 기다리는 함수. 테스트에서는 진짜로 기다리지 않게 바꿔 넣는다.
    env: ${이름}을 찾을 곳 (기본 os.environ, 테스트에서 바꿔 넣음)
    session_id: 같은 대화로 이어 보낼 때 (m4 되묻기). 없으면 한 번만 묻기
    봇 오류(BotError)의 문구에서는 봇 주소 · 헤더 · 키 값을 가린다 (#203: 문구가 화면 · DB까지 감).
    """
    env = os.environ if env is None else env
    try:
        return _ask(bot, text, sleep=sleep, env=env, session_id=session_id)
    except BotError as e:
        e.args = (redact(str(e), secrets_of(bot, env)),)
        raise


def _ask(bot: dict, text: str, *, sleep, env, session_id: str | None = None) -> dict:
    body, headers = build_request(
        bot, text, env, session_id
    )  # 키 이름이 없으면 묻기 전에 BotConfigError
    max_attempts = bot.get("max_attempts", MAX_ATTEMPTS)
    base = bot.get("retry_base_sec", RETRY_BASE_SEC)

    last = ""
    for attempt in range(1, max_attempts + 1):
        req = urllib.request.Request(
            bot["url"], data=body, method="POST", headers=headers
        )
        wait = None  # 봇이 기다릴 시간을 알려 주면 여기에
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(
                req, timeout=bot.get("timeout_sec", 120)
            ) as resp:
                raw = resp.read()
            data = _parse(
                raw, bot.get("response")
            )  # 모양이 이상하면 BotBadResponseError (다시 묻지 않음)
            got = {
                "answer": data["answer"],
                "llm": data["llm"],  # 봇이 쓴 LLM (선택 칸, 안 주면 None)
                "sources": normalize_sources(data["sources"]),
                "latency_ms": round(
                    (time.monotonic() - t0) * 1000
                ),  # 성공한 마지막 시도만
                "attempts": attempt,
            }
            if data["botStatus"] is not None:  # 주는 봇만 (예전 답 파일 모양은 그대로)
                got["botStatus"] = data["botStatus"]
            return got
        except (
            urllib.error.HTTPError
        ) as e:  # 봇이 4xx · 5xx로 답함 (URLError보다 먼저 잡아야 함)
            detail = e.read()[:200].decode("utf-8", "replace")
            if not _is_retryable(e.code):
                raise BotFatalError(e.code, detail) from e
            last = f"{e.code} {detail}"
            wait = _retry_after(e.headers)
        except (
            TimeoutError,
            ConnectionError,
            urllib.error.URLError,
        ) as e:  # 시간 초과 · 연결 끊김
            last = f"{type(e).__name__}: {e}"

        if attempt < max_attempts:  # 마지막 실패 뒤에는 기다리지 않는다
            sleep(wait if wait is not None else base * 2 ** (attempt - 1))

    raise BotGaveUpError(max_attempts, last)
