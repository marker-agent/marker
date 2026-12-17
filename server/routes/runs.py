"""평가 시작 · 진행 상태 (docs/api.md "평가 시작" · "진행 상태").

- POST /api/runs {botId, questionSetId, markerVersion} → 202 {runId, judgeRunId, status, warnings}
  run · judge_run을 queued로 만들고 Celery 작업(run_evaluation)에 넘긴다. 평가는 작업자가 한다.
- GET /api/runs/{runId} → {runId, judgeRunId, status, total, answered, judged, startedAt, finishedAt}

실시간 진행(WebSocket)은 아직 없다. 화면은 GET을 다시 불러 본다.
"""

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

from server import convert, runs_db
from server.db import get_pool
from server.engine import SUPPORTED_MARKER_VERSIONS
from server.tasks import run_evaluation

router = APIRouter(prefix="/runs", tags=["runs"])
log = logging.getLogger(__name__)

DB_TIMEOUT = 5  # 초. 풀에서 연결을 기다리는 최대 시간


class StartRun(BaseModel):
    botId: int
    questionSetId: int
    markerVersion: str
    allowNoDocuments: bool = (
        False  # 문서 확인(409 no_documents_not_confirmed)은 아직 안 함
    )


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status, content={"error": {"code": code, "message": message}}
    )


def db_down(e: Exception) -> JSONResponse:
    # 에러 원문에는 접속 정보가 들어 있을 수 있어서 종류만 남긴다
    log.warning("DB 일 실패: %s", type(e).__name__)
    return error(503, "db_unavailable", "DB에 연결하지 못했어요")


@router.post("", status_code=202)
def start_run(body: StartRun, pool: ConnectionPool | None = Depends(get_pool)):
    if body.markerVersion not in SUPPORTED_MARKER_VERSIONS:
        return error(
            400,
            "marker_version_not_supported",
            f"지금은 {', '.join(SUPPORTED_MARKER_VERSIONS)}만 채점할 수 있어요",
        )
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            bot = runs_db.find_bot(conn, body.botId)
            if bot is None:
                return error(404, "bot_not_found", "봇을 찾지 못했어요")
            qset = runs_db.find_question_set(conn, body.questionSetId)
            if qset is None:
                return error(404, "question_set_not_found", "시험지를 찾지 못했어요")
            if bot["project_id"] != qset["project_id"]:
                return error(
                    400, "project_mismatch", "봇과 시험지가 다른 프로젝트에 있어요"
                )
            try:
                convert.bot_to_engine(
                    bot["name"], bot["version"], bot["endpoint"], bot["config"]
                )
            except convert.BotNotConnectable:
                return error(
                    400,
                    "bot_not_connectable",
                    "봇 주소가 없거나 아직 안 되는 연결 방식이에요",
                )
            run_id, judge_run_id = runs_db.create_run(
                conn, body.botId, body.questionSetId, body.markerVersion
            )
    except Exception as e:
        return db_down(e)

    try:
        run_evaluation.delay(run_id)
    except Exception as e:
        log.warning("작업 넘기기 실패: %s", type(e).__name__)
        try:
            with pool.connection(timeout=DB_TIMEOUT) as conn:
                runs_db.mark_failed(conn, run_id)
        except Exception as e2:
            log.warning("실패 상태 저장 실패: %s", type(e2).__name__)
        return error(503, "queue_unavailable", "작업 큐에 연결하지 못했어요")
    return {
        "runId": run_id,
        "judgeRunId": judge_run_id,
        "status": "queued",
        "warnings": [],
    }


def _iso(t):
    return t.isoformat() if t is not None else None


@router.get("/{run_id}")
def get_run(run_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            row = runs_db.run_progress(conn, run_id)
    except Exception as e:
        return db_down(e)
    if row is None:
        return error(404, "run_not_found", "평가를 찾지 못했어요")
    return {
        "runId": row["run_id"],
        "judgeRunId": row["judge_run_id"],
        "status": row["status"],
        "total": row["total"],
        "answered": row["answered"],
        "judged": row["judged"],
        "startedAt": _iso(row["started_at"]),
        "finishedAt": _iso(row["finished_at"]),
    }
