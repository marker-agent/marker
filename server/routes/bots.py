"""프로젝트 · 봇 등록 · 연결 시험 (docs/api.md A "내 봇 · 봇 등록", 3 "봇 등록").

- POST /api/projects {name} → 201 {projectId, name}. 같은 이름이면 409 project_name_taken
- GET /api/projects → [{projectId, name}] (만든 순서)
- POST /api/projects/{projectId}/bots {name, version, connector, endpoint, headers, request, response}
  → 201 봇 한 줄 (아래 _bot_out 모양). connector · headers · request · response는 bot.config(JSONB) 한 칸에,
  endpoint는 따로. 같은 프로젝트 · 이름 · 버전이면 409 bot_version_taken, 없는 프로젝트 404 project_not_found
- GET /api/projects/{projectId}/bots → 봇 줄 목록 (만든 순서). config에는 ${이름}만 있음
- POST /api/bots/{botId}/test {question?} → 200 {question, answer, llm, sources, latencyMs}. DB에 저장 안 함

키 값은 받지 않는다:
- ${이름}은 BOT_로 시작해야 함 (convert.check_env_names, 평가 시작과 같은 검사) → 400 bot_config_env_not_allowed
- ${이름} 대신 키를 그대로 적은 것 같으면 (convert.literal_secrets) → 400 bot_config_secret_not_allowed
에러 message에는 주소 · 헤더 · 키 값을 넣지 않는다. 이름 · 위치(headers.Authorization)만.

profile(봇 설명서: topic · audience · must · must_not · instructions, 모두 선택)은 bot.config.profile에 둔다.
채점 참고용이라 봇에게 보내는 요청에는 넣지 않는다 (convert.bot_to_engine이 옮기지 않음).
그래서 키 검사(${이름} · literal_secrets)도 하지 않는다: .env로 채우지도 봇에게 보내지도 않고,
지시문에는 키처럼 보이는 글(상품 코드 · 예시 토큰)이 들어갈 수 있다.
"""

import os
from typing import Any

from fastapi import APIRouter, Depends
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field

from server import bots_db, convert, engine, runs_db
from server.db import get_pool
from server.routes.runs import DB_TIMEOUT, db_down, error

router = APIRouter(tags=["bots"])

TEST_TIMEOUT_SEC = 30  # 연결 시험 한 번에 봇을 기다리는 최대 시간 (다시 묻지 않음)
DEFAULT_TEST_QUESTION = "안녕하세요. 연결 시험이에요. 어떤 질문에 답할 수 있나요?"
MAX_TEST_QUESTION = 2000


class _Strict(BaseModel):
    # 칸 이름을 잘못 적으면(answer_path 등) 조용히 버리지 않고 400 invalid_request
    model_config = ConfigDict(extra="forbid")


class NewProject(_Strict):
    name: str = Field(min_length=1, max_length=100)  # project.name VARCHAR(100)


class BotRequest(_Strict):
    body: Any = None  # 보내는 모양 틀. "{question}" 자리에 질문
    questionField: str | None = None  # body가 없을 때 질문을 넣을 칸 (기본 message)


class BotResponse(_Strict):
    answerPath: str | None = None
    llmPath: str | None = None
    sourcesPath: str | None = None


MAX_PROFILE_ITEM = 1000  # 봇 설명서 한 항목 (data-format.md "봇 설명서")
MAX_PROFILE_INSTRUCTIONS = 4000  # 지시문(instructions)만 더 길게


class BotProfile(_Strict):
    """봇 설명서 (data-format.md "봇 설명서", 12/22). 모두 선택. 채점 참고용이라 봇에게 보내지 않는다."""

    topic: str | None = Field(default=None, max_length=MAX_PROFILE_ITEM)
    audience: str | None = Field(default=None, max_length=MAX_PROFILE_ITEM)
    must: str | None = Field(default=None, max_length=MAX_PROFILE_ITEM)
    must_not: str | None = Field(default=None, max_length=MAX_PROFILE_ITEM)
    instructions: str | None = Field(default=None, max_length=MAX_PROFILE_INSTRUCTIONS)


class NewBot(_Strict):
    name: str = Field(min_length=1, max_length=100)  # bot.name VARCHAR(100)
    version: str = Field(min_length=1, max_length=20)  # bot.version VARCHAR(20)
    connector: str = "http"
    endpoint: str = Field(min_length=1, max_length=500)  # bot.endpoint VARCHAR(500)
    headers: dict[str, str] | None = None
    request: BotRequest | None = None
    response: BotResponse | None = None
    profile: BotProfile | None = None


class BotTest(_Strict):
    question: str | None = Field(default=None, max_length=MAX_TEST_QUESTION)


def _no_project():
    return error(404, "project_not_found", "프로젝트를 찾지 못했어요")


def _env_not_allowed(names: list[str]):
    # 이름만 알려 준다. 값은 읽지도 넣지도 않는다 (routes/runs.py와 같은 문구)
    return error(
        400,
        "bot_config_env_not_allowed",
        f"봇 설정의 ${{이름}}은 {convert.ALLOWED_ENV_PREFIX}로 시작해야 해요: "
        + ", ".join(names),
    )


def _not_connectable():
    return error(
        400, "bot_not_connectable", "봇 주소가 없거나 아직 안 되는 연결 방식이에요"
    )


def _project_out(row: dict) -> dict:
    return {"projectId": row["id"], "name": row["name"]}


def _bot_out(row: dict) -> dict:
    config = row["config"] or {}
    return {
        "botId": row["id"],
        "projectId": row["project_id"],
        "name": row["name"],
        "version": row["version"],
        "connector": config.get("connector") or "http",
        "endpoint": row["endpoint"],
        "headers": config.get("headers"),
        "request": config.get("request"),
        "response": config.get("response"),
        "profile": config.get("profile"),
    }


def _bot_config(body: NewBot) -> dict:
    """bot.config에 넣을 dict (api.md 모양 그대로, 안 보낸 칸은 뺌)."""
    config: dict = {"connector": body.connector}
    if body.headers:
        config["headers"] = dict(body.headers)
    if body.request is not None:
        req = body.request.model_dump(exclude_unset=True)
        if req:
            config["request"] = req
    if body.response is not None:
        resp = body.response.model_dump(exclude_none=True)
        if resp:
            config["response"] = resp
    if body.profile is not None:
        # 앞뒤 빈칸을 떼고, 빈 항목은 저장하지 않는다 (marker ui clean_profile과 같게)
        items = body.profile.model_dump(exclude_none=True).items()
        profile = {k: v.strip() for k, v in items if v.strip()}
        if profile:
            config["profile"] = profile
    return config


def _bad_header_names(headers: dict[str, str] | None) -> list[str]:
    """HTTP 헤더는 latin-1만 보낼 수 있다. ${이름}을 뺀 글에 한글 등이 있는 헤더 이름들."""
    bad = []
    for k, v in (headers or {}).items():
        try:
            (k + convert._ENV_REF_RE.sub("", v)).encode("latin-1")
        except UnicodeEncodeError:
            bad.append(k)
    return bad


# ---------- 프로젝트 ----------


@router.post("/projects", status_code=201)
def create_project(body: NewProject, pool: ConnectionPool | None = Depends(get_pool)):
    name = body.name.strip()
    if not name:
        return error(400, "invalid_request", "프로젝트 이름을 적어 주세요")
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            row = bots_db.create_project(conn, name)
    except Exception as e:
        return db_down(e)
    if row is None:
        return error(409, "project_name_taken", "같은 이름의 프로젝트가 이미 있어요")
    return _project_out(row)


@router.get("/projects")
def list_projects(pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            rows = bots_db.list_projects(conn)
    except Exception as e:
        return db_down(e)
    return [_project_out(r) for r in rows]


# ---------- 봇 ----------


@router.post("/projects/{project_id}/bots", status_code=201)
def create_bot(
    project_id: int, body: NewBot, pool: ConnectionPool | None = Depends(get_pool)
):
    name, version, endpoint = body.name.strip(), body.version.strip(), body.endpoint
    if not name or not version:
        return error(400, "invalid_request", "봇 이름과 버전을 적어 주세요")
    if not endpoint.lower().startswith(("http://", "https://")):
        return error(
            400, "invalid_request", "봇 주소는 http:// 또는 https://로 시작해야 해요"
        )
    bad_headers = _bad_header_names(body.headers)
    if bad_headers:
        return error(
            400,
            "invalid_request",
            "헤더에는 영어 · 숫자 · 기호만 쓸 수 있어요: " + ", ".join(bad_headers),
        )
    config = _bot_config(body)
    try:
        # 평가 시작 · 작업자와 같은 검사 (연결 방식 · ${이름}은 BOT_로 시작)
        convert.bot_to_engine(name, version, endpoint, config)
    except convert.BotEnvNotAllowed as e:
        return _env_not_allowed(e.names)
    except convert.BotNotConnectable:
        return _not_connectable()
    secret_at = convert.literal_secrets(endpoint, config)
    if secret_at:
        return error(
            400,
            "bot_config_secret_not_allowed",
            "키는 그대로 적지 말고 ${BOT_이름}으로 적고 값은 서버 .env에 넣어 주세요: "
            + ", ".join(secret_at),
        )

    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not bots_db.project_exists(conn, project_id):
                return _no_project()
            row = bots_db.create_bot(conn, project_id, name, version, endpoint, config)
    except Exception as e:
        return db_down(e)
    if row is None:
        return error(
            409,
            "bot_version_taken",
            "이 프로젝트에 같은 이름 · 버전의 봇이 이미 있어요",
        )
    return _bot_out(row)


@router.get("/projects/{project_id}/bots")
def list_bots(project_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not bots_db.project_exists(conn, project_id):
                return _no_project()
            rows = bots_db.list_bots(conn, project_id)
    except Exception as e:
        return db_down(e)
    return [_bot_out(r) for r in rows]


# ---------- 연결 시험 ----------


def _source_out(s: dict) -> dict:
    return {
        "source": s.get("source"),
        "page": s.get("page"),
        "chunkId": s.get("chunk_id"),
        "text": s.get("text"),
    }


@router.post("/bots/{bot_id}/test")
def test_bot(
    bot_id: int,
    body: BotTest | None = None,
    pool: ConnectionPool | None = Depends(get_pool),
):
    question = ((body.question if body else None) or "").strip() or (
        DEFAULT_TEST_QUESTION
    )
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            row = runs_db.find_bot(conn, bot_id)
    except Exception as e:
        return db_down(e)
    if row is None:
        return error(404, "bot_not_found", "봇을 찾지 못했어요")
    try:
        bot = convert.bot_to_engine(
            row["name"], row["version"], row["endpoint"], row["config"]
        )
    except convert.BotEnvNotAllowed as e:
        return _env_not_allowed(e.names)
    except convert.BotNotConnectable:
        return _not_connectable()

    missing = convert.env_names_missing(bot, os.environ)
    if missing:
        return error(
            400,
            "bot_env_missing",
            "서버 .env에 이 이름의 값이 없어요: " + ", ".join(missing),
        )
    # 연결 시험은 한 번만, 오래 기다리지 않는다 (봇 설정의 timeoutSec이 더 짧으면 그걸 씀)
    bot["max_attempts"] = 1
    bot["timeout_sec"] = min(
        float(bot.get("timeout_sec") or TEST_TIMEOUT_SEC), TEST_TIMEOUT_SEC
    )
    try:
        got = engine.ask_once(bot, question)
    except engine.BotAskError as e:
        if e.kind == "config":
            return error(
                400, "bot_config_invalid", "봇 설정을 확인해 주세요 (헤더 · 키 이름)"
            )
        if e.kind == "bot_error":
            return error(
                502,
                "bot_error",
                f"봇이 {e.status} 에러를 돌려줬어요. 주소 · 키 · 보내는 모양을 확인해 주세요",
            )
        if e.kind == "bad_response":
            return error(
                502,
                "bot_bad_response",
                "봇 답에서 답 칸을 찾지 못했어요. response.answerPath를 확인해 주세요",
            )
        return error(502, "bot_unreachable", "봇 주소에 연결하지 못했어요")
    return {
        "question": question,
        "answer": got["answer"],
        "llm": got.get("llm"),
        "sources": [_source_out(s) for s in got.get("sources") or []],
        "latencyMs": got.get("latency_ms"),
    }
