"""GET /health: 서버와 DB가 살아 있는지 본다."""

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool

from server.db import get_pool

router = APIRouter()
log = logging.getLogger(__name__)

DB_TIMEOUT = 3  # 초. 풀에서 연결을 기다리는 최대 시간


@router.get("/health")
def health(pool: ConnectionPool | None = Depends(get_pool)):
    try:
        if pool is None:
            raise RuntimeError("DATABASE_URL 없음")
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            conn.execute("SELECT 1").fetchone()
    except Exception as e:
        # 에러 원문에는 접속 정보가 들어 있을 수 있어서 종류만 남긴다
        log.warning("DB 확인 실패: %s", type(e).__name__)
        return JSONResponse(status_code=503, content={"status": "error", "db": "down"})
    return {"status": "ok", "db": "ok"}
