"""DB 연결 풀. SQL은 psycopg로 직접 쓴다 (ORM 쓰지 않음).

쓰는 법 (라우터 안에서):

    def handler(pool: ConnectionPool = Depends(get_pool)):
        with pool.connection() as conn:
            conn.execute("SELECT ...")
"""

import logging

from fastapi import Request
from psycopg_pool import ConnectionPool

# psycopg_pool은 접속 실패 로그에 서버 주소를 적는다. 접속 정보가 로그에 남지 않게 끈다.
logging.getLogger("psycopg.pool").setLevel(logging.CRITICAL)


def open_pool(database_url: str | None) -> ConnectionPool | None:
    """풀을 연다. DB가 꺼져 있어도 서버는 뜨게 기다리지 않는다 (wait=False)."""
    if not database_url:
        return None
    pool = ConnectionPool(database_url, min_size=1, max_size=5, open=False)
    pool.open(wait=False)
    return pool


def close_pool(pool: ConnectionPool | None) -> None:
    if pool is not None:
        pool.close()


def get_pool(request: Request) -> ConnectionPool | None:
    """FastAPI 의존성: 앱이 시작할 때 연 풀을 꺼낸다. 테스트에서는 가짜로 바꾼다."""
    return getattr(request.app.state, "pool", None)
