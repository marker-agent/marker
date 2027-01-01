"""평가 시작 · 진행 상태 (docs/api.md "평가 시작" · "진행 상태").

- POST /api/runs {botId, questionSetId?, documentIds?, markerVersion?} → 202 {runId, judgeRunId, status, warnings}
  run · judge_run을 queued로 만들고 RQ 큐에 run_evaluation을 넣는다. 평가는 작업자가 한다.
  questionSetId를 빼면 MARKER 에이전트가 문서로 출제부터 하고, 질문 하나가 끝날 때마다 저장한다.
  올린 문서를 아직 읽는 중이면 409 documents_not_ready.
  markerVersion은 빼도 된다 (서버 기본값 engine.DEFAULT_MARKER_VERSION). 보냈는데 못 하는 버전이면 400.
  봇 설정의 ${이름}이 BOT_로 시작하지 않으면 400 bot_config_env_not_allowed (서버 .env 키가 새지 않게).
- POST /api/runs/{runId}/stop → 202 {runId, status, stopRequested}
  아직 queued면 바로 stopped. 도는 에이전트 평가는 표시만 하고, 작업자가 하던 호출 하나를 끝낸 뒤 멈춘다.
- GET /api/runs/{runId} → {runId, judgeRunId, status, total, answered, judged, startedAt, finishedAt, …}
  running인 채로 너무 오래(runs_db.STALE_RUNNING_AFTER) 지났으면 failed로 바꾸고 돌려준다.
  startedAt은 작업자가 평가를 집은 시각이다 (queued일 때는 요청 시각).

실시간 진행(WebSocket)은 아직 없다. 화면은 GET을 다시 불러 본다.
"""

import logging
import traceback
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from server import convert, documents_db, report, results_db, runs_db
from server.config import ROOT
from server.db import get_pool
from server.engine import (
    AGENT_MARKER_VERSION,
    DEFAULT_MARKER_VERSION,
    SUPPORTED_MARKER_VERSIONS,
    agent_ready,
)
from server.worker import enqueue_evaluation

router = APIRouter(prefix="/runs", tags=["runs"])
log = logging.getLogger(__name__)

DB_TIMEOUT = 5  # 초. 풀에서 연결을 기다리는 최대 시간


class StartRun(BaseModel):
    botId: int
    questionSetId: int | None = None  # 빼면 에이전트가 문서로 출제부터 한다
    documentIds: list[int] | None = None  # 에이전트가 쓸 문서. 빼면 다 읽은 문서 전부
    markerVersion: str | None = (
        None  # 빼면 서버 기본값 (사용자는 채점기 버전을 고르지 않음)
    )
    allowNoDocuments: bool = (
        False  # 문서 확인(409 no_documents_not_confirmed)은 아직 안 함
    )


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status, content={"error": {"code": code, "message": message}}
    )


def db_down(reason: str | Exception) -> JSONResponse:
    # 에러 원문에는 접속 정보가 들어 있을 수 있어서 종류만 남긴다
    if isinstance(reason, Exception):
        reason = type(reason).__name__
    log.warning("DB 연결 실패: %s", reason)
    return error(503, "db_unavailable", "DB에 연결하지 못했어요")


# DB 서버가 알려 준 에러 번호(SQLSTATE) 중 연결이 안 되거나 끊긴 것.
# 08P01(protocol_violation)은 SQL 인자 개수가 틀려도 나와서 넣지 않는다
_LOST_CONNECTION = frozenset(
    "08000 08001 08003 08004 08006 53300 "  # 연결 못 함 · 끊김 · 연결 수 꽉 참
    "57P01 57P02 57P03 57P04 57P05 25P03 25P04".split()  # 서버가 끊음 · 켜지는 중
)


def is_connection_error(e: Exception) -> bool:
    """DB에 못 붙었거나 도중에 끊긴 것인지.

    OperationalError에는 잠금 · 교착 · 시간 초과 같은 SQL 쪽 에러도 섞여 있어서 번호로 나눈다.
    번호가 없으면 서버 답을 못 받은 것이다 (연결 실패 · 끊김 · 풀의 PoolTimeout · PoolClosed).
    """
    if isinstance(e, psycopg.OperationalError) and e.sqlstate is None:
        return True
    return isinstance(e, psycopg.Error) and e.sqlstate in _LOST_CONNECTION


def db_failed(e: Exception) -> JSONResponse:
    """DB 블록에서 난 예외: 연결 문제만 503, 나머지(코드 버그 · SQL 에러)는 500."""
    return db_down(e) if is_connection_error(e) else internal_error(e)


def _where(e: Exception) -> str:
    """예외가 난 우리 코드의 위치 (파일:줄 함수). 우리 코드가 없으면 맨 안쪽."""
    frames = traceback.extract_tb(e.__traceback__)
    if not frames:
        return "위치 모름"
    ours = [
        f
        for f in frames
        if any(Path(f.filename).is_relative_to(ROOT / d) for d in ("server", "agent"))
    ]
    f = ours[-1] if ours else frames[-1]
    path = Path(f.filename)
    name = path.relative_to(ROOT).as_posix() if ours else path.name
    return f"{name}:{f.lineno} {f.name}"


def internal_error(e: Exception) -> JSONResponse:
    # 원문 대신 종류와 위치만 남긴다 (원문에는 접속 정보 · 값이 섞일 수 있음)
    log.error("서버 에러: %s (%s)", type(e).__name__, _where(e))
    return error(500, "internal_error", "서버에서 문제가 생겼어요")


@router.post("", status_code=202)
def start_run(body: StartRun, pool: ConnectionPool | None = Depends(get_pool)):
    by_agent = body.questionSetId is None
    if by_agent:
        marker_version = body.markerVersion or AGENT_MARKER_VERSION
        if marker_version != AGENT_MARKER_VERSION or not agent_ready():
            return _not_supported()
    else:
        marker_version = (
            DEFAULT_MARKER_VERSION if body.markerVersion is None else body.markerVersion
        )
        if marker_version not in SUPPORTED_MARKER_VERSIONS:
            return _not_supported()
        if body.documentIds is not None:
            return error(
                400,
                "invalid_request",
                "documentIds는 시험지(questionSetId) 없이 시작할 때만 보내요",
            )
    if pool is None:
        return db_down("DATABASE_URL 없음")
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            bot = runs_db.find_bot(conn, body.botId)
            if bot is None:
                return error(404, "bot_not_found", "봇을 찾지 못했어요")
            if not by_agent:
                qset = runs_db.find_question_set(conn, body.questionSetId)
                if qset is None:
                    return error(
                        404, "question_set_not_found", "시험지를 찾지 못했어요"
                    )
                if bot["project_id"] != qset["project_id"]:
                    return error(
                        400, "project_mismatch", "봇과 시험지가 다른 프로젝트에 있어요"
                    )
            try:
                convert.bot_to_engine(
                    bot["name"], bot["version"], bot["endpoint"], bot["config"]
                )
            except convert.BotEnvNotAllowed as e:
                # 이름만 알려 준다. 값은 읽지도 넣지도 않는다
                return error(
                    400,
                    "bot_config_env_not_allowed",
                    f"봇 설정의 ${{이름}}은 {convert.ALLOWED_ENV_PREFIX}로 시작해야 해요: "
                    + ", ".join(e.names),
                )
            except convert.BotNotConnectable:
                return error(
                    400,
                    "bot_not_connectable",
                    "봇 주소가 없거나 아직 안 되는 연결 방식이에요",
                )
            # 작업자가 죽어 running으로 남은 문서 때문에 영영 못 시작하는 일을 막는다
            documents_db.fail_stale(conn, project_id=bot["project_id"])
            docs = runs_db.project_documents(conn, bot["project_id"], body.botId)
            if by_agent:
                picked = _pick_documents(docs, body.documentIds)
                if isinstance(picked, JSONResponse):
                    return picked
                run_id, judge_run_id = runs_db.create_agent_run(
                    conn, body.botId, bot["project_id"], picked, marker_version
                )
            else:
                if any(d["status"] in ("queued", "running") for d in docs):
                    return _still_reading()
                run_id, judge_run_id = runs_db.create_run(
                    conn, body.botId, body.questionSetId, marker_version
                )
    except Exception as e:
        return db_failed(e)

    try:
        enqueue_evaluation(run_id)
    except Exception as e:
        log.warning("작업 넘기기 실패: %s", type(e).__name__)
        try:
            with pool.connection(timeout=DB_TIMEOUT) as conn:
                runs_db.mark_failed(conn, run_id, "queue_unavailable")
        except Exception as e2:
            log.warning("실패 상태 저장 실패: %s", type(e2).__name__)
        return error(503, "queue_unavailable", "작업 큐에 연결하지 못했어요")
    return {
        "runId": run_id,
        "judgeRunId": judge_run_id,
        "status": "queued",
        "warnings": [],
    }


def _not_supported() -> JSONResponse:
    return error(
        400,
        "marker_version_not_supported",
        f"지금은 {', '.join(SUPPORTED_MARKER_VERSIONS)}만 채점할 수 있어요",
    )


def _pick_documents(docs: list[dict], ids: list[int] | None):
    """에이전트가 쓸 문서 id들. 쓸 수 없으면 에러 응답."""
    if ids is not None:
        wanted = set(ids)
        docs = [d for d in docs if d["id"] in wanted]
        if len(docs) < len(wanted):
            return error(404, "document_not_found", "문서를 찾지 못했어요")
        if any(d["status"] == "failed" for d in docs):
            return error(
                409,
                "documents_not_ready",
                "읽지 못한 문서가 있어요. 그 문서를 빼거나 다시 올려 주세요",
            )
    if any(d["status"] in ("queued", "running") for d in docs):
        return _still_reading()
    done = [d["id"] for d in docs if d["status"] == "done"]
    if not done:
        return error(400, "documents_required", "질문을 만들 문서를 먼저 올려 주세요")
    return done


def _still_reading() -> JSONResponse:
    return error(
        409,
        "documents_not_ready",
        "올린 문서를 아직 읽는 중이에요. 다 읽은 뒤에 시작해 주세요",
    )


def _is_stale(row) -> bool:
    started = row["started_at"]
    return (
        row["status"] == "running"
        and started is not None
        and datetime.now(timezone.utc) - started > runs_db.STALE_RUNNING_AFTER
    )


def _iso(t):
    return t.isoformat() if t is not None else None


@router.get("/{run_id}")
def get_run(run_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down("DATABASE_URL 없음")
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            row = runs_db.run_progress(conn, run_id)
            if row is not None and _is_stale(row):
                # 작업자가 죽어 끝을 못 적은 평가: failed로 바꾸고 다시 읽는다
                if runs_db.fail_stale_runs(conn, run_id):
                    row = runs_db.run_progress(conn, run_id)
            counts = {}
            if row is not None and row["judge_run_id"] is not None:
                rows = results_db.verdict_counts(conn, [row["judge_run_id"]])
                counts = report.count(
                    (r["has_verdict"], r["verdict"], r["n"], r["review"], r["excluded"])
                    for r in rows
                )
    except Exception as e:
        return db_failed(e)
    if row is None:
        return error(404, "run_not_found", "평가를 찾지 못했어요")
    config = row["config"] or {}
    progress = config.get("progress") or {}
    cost = config.get("cost_usd")
    return {
        "runId": row["run_id"],
        "judgeRunId": row["judge_run_id"],
        "status": row["status"],
        # 에이전트 평가의 전체 수는 에이전트가 알려 준 값. 아직 없으면 0이고 늘 수 있다
        "total": progress.get("total", row["total"]),
        "totalFixed": progress.get("totalFixed", not config.get("agent")),
        "answered": row["answered"],
        "judged": row["judged"],
        "startedAt": _iso(row["started_at"]),
        "finishedAt": _iso(row["finished_at"]),
        "needsReview": counts.get("needsReview", 0),
        "excluded": counts.get("excluded", 0),
        "costUsd": cost
        if cost is not None
        else report.to_float(row["verdict_cost_usd"]),
        "failReason": config.get("fail_reason"),
        "stopReason": config.get("stop_reason"),
        "stopRequested": bool(config.get("stop_requested")),
        "incomplete": config.get("incomplete"),
        "saveFailed": config.get("save_failed", 0),
    }


@router.post("/{run_id}/stop", status_code=202)
def stop_run(run_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down("DATABASE_URL 없음")
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            # 작업자가 죽어 running으로 남은 평가는 멈출 사람이 없으니 먼저 정리한다
            runs_db.fail_stale_runs(conn, run_id)
            got = runs_db.request_stop(conn, run_id)
    except Exception as e:
        return db_failed(e)
    if got is None:
        return error(404, "run_not_found", "평가를 찾지 못했어요")
    if got == "finished":
        return error(409, "run_already_finished", "이미 끝난 평가예요")
    if got == "unsupported":
        return error(
            409, "stop_not_supported", "시험지로 하는 평가는 도는 중에 멈출 수 없어요"
        )
    return {
        "runId": run_id,
        "status": "stopped" if got == "stopped" else "running",
        "stopRequested": True,
    }
