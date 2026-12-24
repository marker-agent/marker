"""작업자(RQ)가 부르는 작업들. 보통 함수라서 큐 없이도 바로 부를 수 있다.

- run_evaluation(run_id): 평가 하나를 뒤에서 끝까지 (server/evaluation.py). API가 worker.enqueue_evaluation으로 넣음
- process_document(document_id): 문서 하나를 읽기 → 자르기 → 임베딩 (server/documents.py)
- fail_killed_document(document_id): 문서 작업 프로세스가 죽었을 때 (메모리 부족 등) failed로
- fail_stale_on_start(): 작업자가 켜질 때 한 번, running인 채로 오래된 평가 · 문서를 failed로
"""

import logging

import psycopg

from server import documents, engine
from server.config import get_settings
from server.documents_db import PgDocumentStore
from server.evaluation import evaluate
from server.runs_db import PgStore

log = logging.getLogger(__name__)


def _connect():
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL 없음")
    return psycopg.connect(url)


def run_evaluation(run_id: int) -> dict:
    """봇에 질문 → 채점 → DB 저장. 상태는 DB(run · judge_run)에 남기고, 결과로는 상태만 돌려준다.

    queued인 평가만 집어서(PgStore.start) 같은 평가가 두 번 돌지 않는다.
    DB에 못 붙는 등 평가 밖의 에러는 그대로 올려 RQ 실패 기록에 남긴다.
    """
    status = evaluate(run_id, PgStore(_connect), engine.run_pipeline)
    return {"runId": run_id, "status": status}


def process_document(document_id: int) -> dict:
    """문서 하나를 처리한다. 상태는 document.status에 남기고, queued인 문서만 집는다."""
    status = documents.process(document_id, PgDocumentStore(_connect), engine)
    return {"documentId": document_id, "status": status}


def fail_killed_document(document_id: int) -> None:
    try:
        PgDocumentStore(_connect).fail(document_id, "worker_killed")
    except Exception as e:
        log.warning("죽은 문서 작업 정리 실패: %s", type(e).__name__)


def fail_stale_on_start() -> None:
    """작업자가 죽어 running으로 남은 평가를 정리한다. 실패해도 작업자는 그대로 뜬다."""
    try:
        ids = PgStore(_connect).fail_stale()
    except Exception as e:
        log.warning("오래된 running 정리 실패: %s", type(e).__name__)
        return
    if ids:
        log.warning("오래된 running 평가 %d개를 failed로: %s", len(ids), ids)


def fail_stale_documents_on_start() -> None:
    """작업자가 죽어 running으로 남은 문서를 정리한다. 실패해도 작업자는 그대로 뜬다."""
    try:
        ids = PgDocumentStore(_connect).fail_stale()
    except Exception as e:
        log.warning("오래된 running 문서 정리 실패: %s", type(e).__name__)
        return
    if ids:
        log.warning("오래된 running 문서 %d개를 failed로: %s", len(ids), ids)
