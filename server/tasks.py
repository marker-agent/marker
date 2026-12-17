"""Celery 작업 모음.

- run_evaluation(run_id): 평가 하나를 뒤에서 끝까지 (server/evaluation.py)
"""

import psycopg

from server import engine
from server.config import get_settings
from server.evaluation import evaluate
from server.runs_db import PgStore
from server.worker import app


def _connect():
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL 없음")
    return psycopg.connect(url)


@app.task(name="marker.run_evaluation")
def run_evaluation(run_id: int) -> dict:
    """봇에 질문 → 채점 → DB 저장. 상태는 DB(run · judge_run)에 남기고, 결과로는 상태만 돌려준다."""
    status = evaluate(run_id, PgStore(_connect), engine.run_pipeline)
    return {"runId": run_id, "status": status}
