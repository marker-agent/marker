"""DB 줄 ↔ 엔진(agent/) 모양 바꾸기. DB를 부르지 않는 순수 함수만 둔다 (테스트하기 쉽게).

칸 이름 대응은 docs/data-format.md · docs/db.md 기준이다.
- DB bot 줄 → 엔진 봇 설정 dict (agent/connect/http_bot.py가 읽는 모양)
- DB question 줄 → 엔진 질문 dict (agent/connect/run_ask.py가 읽는 모양)
- 엔진 답(answers.jsonl 한 줄) → turn · turn_source 칸
- 엔진 판정(verdicts.jsonl 한 줄) → verdict 칸
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlparse

SUPPORTED_CONNECTORS = ("http",)

# 봇 설정의 ${이름}은 이 글자로 시작하는 이름만 허용한다 (예: ${BOT_KORAG_KEY}).
# 사용자가 헤더에 ${OPENAI_API_KEY}를 적고 주소를 자기 서버로 하면 서버 .env의 키가 새어 나가서 막는다.
ALLOWED_ENV_PREFIX = "BOT_"
# 엔진이 바꾸는 모양(${이름})보다 넓게 잡는다: ${...}는 무엇이든 검사 대상
_ENV_REF_RE = re.compile(r"\$\{([^}]*)\}")

# api.md "봇 등록"의 response 칸(camelCase) → 엔진 칸(snake_case)
_RESPONSE_KEYS = {
    "answerPath": "answer_path",
    "llmPath": "llm_path",
    "sourcesPath": "sources_path",
}
# 봇 설정에 있으면 그대로 넘기는 칸 (camelCase로 적어도 받아 줌)
_TUNING_KEYS = {
    "timeoutSec": "timeout_sec",
    "maxAttempts": "max_attempts",
    "retryBaseSec": "retry_base_sec",
}


class BotNotConnectable(ValueError):
    """이 봇은 엔진으로 물을 수 없음 (주소 없음 · 아직 안 되는 연결 방식)."""


class BotEnvNotAllowed(ValueError):
    """봇 설정에 허용 안 된 ${이름}이 있음. names에는 이름만 (값은 절대 안 넣음)."""

    def __init__(self, names: list[str]):
        super().__init__(f"허용 안 된 이름: {', '.join(names)}")
        self.names = names


def _strings(value):
    """dict · list 안의 모든 글자(키 포함)를 꺼낸다."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def env_names_not_allowed(bot: dict) -> list[str]:
    """엔진에 넘길 봇 설정 전체(주소 · 헤더 · 본문 …)에서 ALLOWED_ENV_PREFIX로 시작하지 않는 ${이름}들."""
    names = {m.group(1) for text in _strings(bot) for m in _ENV_REF_RE.finditer(text)}
    return sorted(n for n in names if not n.startswith(ALLOWED_ENV_PREFIX))


def check_env_names(bot: dict) -> None:
    bad = env_names_not_allowed(bot)
    if bad:
        raise BotEnvNotAllowed(bad)


def bot_to_engine(
    name: str, version: str, endpoint: str | None, config: dict | None
) -> dict:
    """DB bot 줄(name, version, endpoint, config JSONB) → 엔진 봇 설정 dict.

    config는 api.md "봇 등록" 모양(connector · headers · request · response)이다.
    키 값은 ${이름}으로만 들어 있고, 실제 값은 엔진이 .env에서 채운다.
    ${이름}이 ALLOWED_ENV_PREFIX(BOT_)로 시작하지 않으면 BotEnvNotAllowed.
    """
    config = config or {}
    if not endpoint:
        raise BotNotConnectable("봇 주소(endpoint)가 없음")
    connector = config.get("connector") or "http"
    if connector not in SUPPORTED_CONNECTORS:
        raise BotNotConnectable(f"아직 안 되는 연결 방식: {connector}")

    bot: dict = {"name": name, "version": version, "url": endpoint}
    if config.get("headers"):
        bot["headers"] = dict(config["headers"])

    request = config.get("request") or {}
    req: dict = {}
    if "body" in request:
        req["body"] = request["body"]
    field = request.get("questionField") or request.get("question_field")
    if field:
        req["question_field"] = field
    if req:
        bot["request"] = req

    response = config.get("response") or {}
    resp = {}
    for camel, snake in _RESPONSE_KEYS.items():
        value = response.get(camel) or response.get(snake)
        if value:
            resp[snake] = value
    if resp:
        bot["response"] = resp

    for camel, snake in _TUNING_KEYS.items():
        value = config.get(camel, config.get(snake))
        if value is not None:
            bot[snake] = value
    check_env_names(bot)
    return bot


def question_to_engine(row: dict) -> dict:
    """DB question 줄 → 엔진 질문 dict. id는 질문 코드(q48)를 쓴다 (DB id가 아님).

    row: {code, type, text, expected_answer, gold_source, gold_pages, clarify_with}
    함정(trap)의 정답 칸 글은 사람이 읽는 이유라 엔진에는 비워서 넘긴다 (#279). 그대로 넘기면 규칙
    채점(m0)이 이유 속 숫자 · 단어를 정답의 핵심값으로 보고 답과 맞춰 봐서 판정이 바뀐다.
    """
    qtype = row.get("type") or "short"
    q = {
        "id": row["code"],
        "type": qtype,
        "text": row["text"],
        "gold_answer": "" if qtype == "trap" else row.get("expected_answer") or "",
        "gold_source": row.get("gold_source") or "",
        "gold_pages": list(row.get("gold_pages") or []),
    }
    if row.get("clarify_with"):
        q["clarifyWith"] = row["clarify_with"]
    return q


def _int_or_none(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def answer_to_turn(answer: dict) -> dict:
    """엔진 답 한 줄 → turn 칸. 한 번만 묻고(attempt 1) 대화가 이어지지 않으니(seq 1) kind는 NULL."""
    latency = answer.get("latency_ms")
    if latency is None and answer.get("seconds") is not None:  # 예전 답 파일
        latency = round(answer["seconds"] * 1000)
    error = answer.get("error")
    return {
        "attempt": 1,
        "seq": 1,
        "kind": None,
        "prompt": answer.get("question"),
        "answer": answer.get("answer"),
        "latency_ms": _int_or_none(latency),
        "error": str(error)[:300] if error else None,
    }


def source_to_row(source: dict, rank: int) -> dict:
    """봇 근거 하나 → turn_source 칸. 봇 조각 번호는 bot_chunk_ref에 그대로 (data-format "답")."""
    return {
        "rank": rank,
        "source": source.get("source"),
        "page": _int_or_none(source.get("page")),
        "bot_chunk_ref": source.get("chunk_id") or source.get("chunkId"),
        "text": source.get("text"),
    }


def sources_to_rows(answer: dict) -> list[dict]:
    sources = answer.get("sources") or []
    if not isinstance(sources, list):
        return []
    return [
        source_to_row(s, rank)
        for rank, s in enumerate(sources, start=1)
        if isinstance(s, dict)
    ]


def verdict_to_row(v: dict) -> dict:
    """엔진 판정 한 줄 → verdict 칸.

    - evidence_chunk_id는 MARKER 조각 id 칸이라 비운다. m0가 넣는 봇 조각 번호는 detail.bot_evidence_chunk_id에
    - partial일 때만 빠진 내용(checks.facts_missing)을 missing_points에
    """
    checks = v.get("checks") or {}
    verdict = v.get("verdict")
    missing = v.get("missingPoints")
    if verdict == "partial":
        missing = missing or checks.get("facts_missing") or []
    else:
        missing = None
    return {
        "verdict": verdict,
        "judge": v["judge"],
        "score": v.get("score"),
        "escalated": bool(v.get("escalated", False)),
        "reason": v.get("reason"),
        "evidence_chunk_id": None,
        "flags": list(v.get("flags") or []),
        "missing_points": missing,
        "clarify_count": int(v.get("clarifyCount") or 0),
        "detail": {
            "grade": v.get("grade"),
            "overlap": v.get("overlap"),
            "checks": checks,
            "bot_evidence_chunk_id": v.get("evidenceChunkId"),
        },
    }


# ---------- 에이전트가 질문마다 보내는 결과 (data-format.md "에이전트가 보내는 결과") ----------

# 서버가 에이전트에게 문서를 줄 때 붙이는 이름 (server/live.py). 에이전트의 문서 번호가 된다
_AGENT_DOC = re.compile(r"doc(\d+)")
_AGENT_PAGE = re.compile(r"doc(\d+)-p(\d+)")


def without_nul(value):
    """dict · list 안의 글에서 NUL 글자를 뺀다 (PostgreSQL이 받지 않음)."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, dict):
        return {k: without_nul(v) for k, v in value.items()}
    if isinstance(value, list):
        return [without_nul(v) for v in value]
    return value


def agent_question_to_row(question: dict, filenames: dict[int, str]) -> dict:
    """결과의 question → question 칸. filenames: 이 평가가 쓰는 문서 {document id: 파일 이름}."""
    m = _AGENT_PAGE.fullmatch(question.get("sourceChunkId") or "")
    source = filenames.get(int(m[1])) if m else None
    return {
        "code": str(question["id"]),
        "type": question.get("type") or "short",
        "text": question["text"],
        # 정답 없이 물은 질문이면 null로 온다. 지어내지 않고 비워 둔다
        "expected_answer": question.get("expectedAnswer") or None,
        "gold_source": source,
        "gold_pages": [int(m[2])] if source else None,
    }


def answer_to_turns(answer: dict) -> list[tuple[dict, list[dict]]]:
    """답 하나 → [(turn 칸, turn_source 칸들)]. 되묻기 등으로 대화가 이어졌으면 주고받은 말마다 한 줄.

    한 번만 주고받았거나 대화 기록이 없으면 answer_to_turn 한 줄이다.
    """
    pairs: list[tuple[str | None, dict]] = []
    said = None
    for t in answer.get("turns") or []:
        if t.get("role") == "marker":
            said = t.get("text")
        else:
            pairs.append((said, t))
            said = None
    if len(pairs) < 2:
        return [(answer_to_turn(answer), sources_to_rows(answer))]
    out = []
    for seq, (prompt, bot) in enumerate(pairs, 1):
        row = answer_to_turn({**bot, "question": prompt, "answer": bot.get("text")})
        asked_back = seq > 1 and pairs[seq - 2][1].get("clarify")
        row["seq"] = seq
        row["kind"] = None if seq == 1 else "clarify" if asked_back else "followup"
        out.append((row, sources_to_rows(bot)))
    return out


def agent_evidence(evidence: list[dict], filenames: dict[int, str]) -> list[dict]:
    """결과의 evidence → 화면에 줄 근거 [{documentId, filename, page, quote}]."""
    out = []
    for e in evidence or []:
        m = _AGENT_DOC.fullmatch(e.get("doc") or "")
        known = m is not None and int(m[1]) in filenames
        out.append(
            {
                "documentId": int(m[1]) if known else None,
                "filename": filenames[int(m[1])] if known else e.get("filename"),
                "page": _int_or_none(e.get("page")),
                "quote": e.get("quote"),
            }
        )
    return out


def agent_verdict_to_row(result: dict, evidence: list[dict]) -> dict:
    """결과 하나 → verdict 칸. 근거 · 확인 필요 · 단계 · 원인은 detail(JSONB)에 넣는다."""
    row = verdict_to_row(result["verdict"])
    # DB 규칙: 판정이 비었으면 judge_failed가 꼭 있어야 한다
    if row["verdict"] is None and "judge_failed" not in row["flags"]:
        row["flags"].append("judge_failed")
    question = result["question"]
    row["detail"] = {
        "stage": result.get("stage") or None,
        "origin": question.get("origin"),
        "parent_id": question.get("parentId"),
        "needs_review": bool(result.get("needsReview")),
        "evidence": evidence,
        "cause": result.get("cause"),
        "agent_chunk_id": result["verdict"].get("evidenceChunkId"),
    }
    return row


def find_chunk(quote: str | None, chunks: list[tuple[str, str]]) -> str | None:
    """문장이 통째로 들어 있는 조각 id (띄어쓰기 · 줄바꿈 무시). chunks: [(id, 본문)]. 없으면 None."""
    flat = re.sub(r"\s+", "", quote or "")
    if not flat:
        return None
    return next((i for i, text in chunks if flat in re.sub(r"\s+", "", text)), None)


def pick_llm(answers: list[dict]) -> str | None:
    """run.llm: 봇이 알려 준 LLM 이름 (처음 나온 것). 안 줬으면 None."""
    return next((a["llm"] for a in answers if a.get("llm")), None)


# ---------- 봇 등록 · 연결 시험에서 쓰는 검사 ----------


def env_names_missing(bot: dict, env) -> list[str]:
    """엔진 봇 설정의 ${이름} 중 env(.env)에 값이 없는 이름들. 값은 읽기만 하고 돌려주지 않는다."""
    names = {m.group(1) for text in _strings(bot) for m in _ENV_REF_RE.finditer(text)}
    return sorted(n for n in names if not env.get(n))


# 키를 ${이름} 대신 그대로 적은 것처럼 보이는 글 (봇 등록에서 막음, 값은 메시지에 안 넣음)
_KEY_LIKE = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}"),  # OpenAI 계열 키 모양
    re.compile(r"(?i)\b(bearer|basic|token)\s+[A-Za-z0-9._~+/=\-]{8,}"),
]
# 길고 영어와 숫자가 섞인 글 (키 · 토큰 모양). 주소 · 문장은 / . 공백에서 끊겨 잘 안 걸린다
_LONG_TOKEN = re.compile(r"[A-Za-z0-9_\-]{24,}")
# 이름이 이렇게 생긴 헤더 · 본문 칸 · 주소 쿼리는 값이 ${이름}이어야 한다
_SECRET_NAME = re.compile(
    r"(?i)(authorization|api[-_]?key|access[-_]?token|token|secret|password|passwd|cookie|^key$)"
)
# Authorization 값 앞의 방식 이름은 키가 아님 ("Bearer ${BOT_KEY}")
_AUTH_SCHEME = re.compile(r"(?i)^\s*(bearer|basic|token)\s+")


def _looks_like_key(text: str) -> bool:
    rest = _ENV_REF_RE.sub("", text)
    if any(p.search(rest) for p in _KEY_LIKE):
        return True
    for m in _LONG_TOKEN.finditer(rest):
        s = m.group(0)
        if any(c.isdigit() for c in s) and any(c.isalpha() for c in s):
            return True
    return False


def _literal_left(text: str) -> bool:
    """${이름}과 방식 이름(Bearer …)을 빼고도 글자가 남나 (= 값을 그대로 적음)."""
    rest = _AUTH_SCHEME.sub("", _ENV_REF_RE.sub("", text)).strip()
    return bool(rest)


def _walk(value, path: str):
    """(위치, 칸 이름, 글) 목록. 칸 이름은 dict 키 (목록 안이면 위 칸 이름)."""
    if isinstance(value, str):
        yield path, path.rsplit(".", 1)[-1], value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, f"{path}.{k}")
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            for p, _, text in _walk(v, f"{path}.{i}"):
                yield p, path.rsplit(".", 1)[-1], text


def literal_secrets(endpoint: str | None, config: dict | None) -> list[str]:
    """봇 설정에서 키를 ${이름} 대신 그대로 적은 것처럼 보이는 곳(위치만, 값은 안 돌려줌).

    - 헤더 · request.body 어디든: sk-… · "Bearer 긴글" · 영어와 숫자가 섞인 24자 넘는 글
    - 이름이 Authorization · *key* · *token* · secret · password · cookie인 헤더 · 본문 칸 ·
      주소 쿼리는 ${이름}(과 Bearer 같은 방식 이름) 말고 다른 글이 있으면 키로 본다
    - 주소(endpoint)는 경로에 긴 id가 흔해서 sk-… 모양과 쿼리 이름만 본다
    """
    config = config or {}
    found: list[str] = []
    for path, name, text in _walk(config.get("headers") or {}, "headers"):
        if _looks_like_key(text) or (_SECRET_NAME.search(name) and _literal_left(text)):
            found.append(path)
    body = (config.get("request") or {}).get("body")
    for path, name, text in _walk(body, "request.body"):
        if text == "{question}":
            continue
        if _looks_like_key(text) or (_SECRET_NAME.search(name) and _literal_left(text)):
            found.append(path)
    if endpoint:
        rest = _ENV_REF_RE.sub("", endpoint)
        query = parse_qsl(urlparse(rest).query, keep_blank_values=True)
        if _KEY_LIKE[0].search(rest) or any(
            _SECRET_NAME.search(k) and v.strip() for k, v in query
        ):
            found.append("endpoint")
    return found
