"""Celery 작업 모음.

- run_evaluation(run_id): 평가 하나를 뒤에서 끝까지 (server/evaluation.py)
- 작업자가 켜질 때 한 번: running인 채로 오래된 평가를 failed로 (runs_db.fail_stale_runs)
"""

import logging

import psycopg
from celery.signals import worker_ready

from server import engine
from server.config import get_settings
from server.evaluation import evaluate
from server.runs_db import PgStore
from server.worker import app

log = logging.getLogger(__name__)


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


@worker_ready.connect
def fail_stale_on_start(**_):
    """작업자가 죽어 running으로 남은 평가를 정리한다. 실패해도 작업자는 그대로 뜬다."""
    try:
        ids = PgStore(_connect).fail_stale()
    except Exception as e:
        log.warning("오래된 running 정리 실패: %s", type(e).__name__)
        return
    if ids:
        log.warning("오래된 running 평가 %d개를 failed로: %s", len(ids), ids)
