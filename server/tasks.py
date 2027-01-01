"""작업자(RQ)가 부르는 작업들. 보통 함수라서 큐 없이도 바로 부를 수 있다.

- run_evaluation(run_id): 평가 하나를 뒤에서 끝까지 (server/evaluation.py). API가 worker.enqueue_evaluation으로 넣음
- process_document(document_id): 문서 하나를 읽기 → 자르기 → 저장 (server/documents.py)
- embed_document(document_id): 그 문서의 빈 벡터 채우기. DOCUMENT_EMBED를 켰을 때만 큐에 들어감
- fail_killed_run(run_id): 평가 작업 프로세스가 죽었을 때 failed로
- fail_killed_document(document_id): 문서 작업 프로세스가 죽었을 때 (메모리 부족 등) failed로
- fail_stale_on_start(): 작업자가 켜질 때 한 번, running인 채로 오래된 평가 · 문서를 failed로
"""

import logging

import psycopg

from server import documents, engine, worker
from server.config import get_settings
from server.documents_db import PgDocumentStore
from server.evaluation import evaluate
from server.runs_db import PgStore

log = logging.getLogger(__name__)


def _connect():
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL 없음")
    # DB가 꺼져 있을 때 오래 붙잡히지 않게 (에이전트가 멈춤을 물을 때마다도 붙는다)
    return psycopg.connect(url, connect_timeout=5)


def run_evaluation(run_id: int) -> dict:
    """봇에 질문 → 채점 → DB 저장. 상태는 DB(run · judge_run)에 남기고, 결과로는 상태만 돌려준다.

    queued인 평가만 집어서(PgStore.start) 같은 평가가 두 번 돌지 않는다.
    DB에 못 붙는 등 평가 밖의 에러는 그대로 올려 RQ 실패 기록에 남긴다.
    """
    status = evaluate(
        run_id, PgStore(_connect), engine.run_pipeline, agent=engine.run_agent
    )
    return {"runId": run_id, "status": status}


def process_document(document_id: int) -> dict:
    """문서 하나를 처리한다. 상태는 document.status에 남기고, queued인 문서만 집는다.

    임베딩을 켰으면 done 뒤에 따로 큐에 넣는다. 못 넣어도 문서는 done이다 (작업자를 다시 켜면 채움).
    """
    status = documents.process(document_id, PgDocumentStore(_connect), engine)
    if status == "done" and get_settings().document_embed:
        try:
            worker.enqueue_embedding(document_id)
        except Exception as e:
            log.warning(
                "문서 %d 임베딩 작업 넘기기 실패: %s", document_id, type(e).__name__
            )
    return {"documentId": document_id, "status": status}


def embed_document(document_id: int) -> dict:
    """문서 하나의 빈 벡터를 채운다. 실패하면 RQ 실패 기록에 남고 문서는 done 그대로다."""
    saved = documents.embed(
        document_id, PgDocumentStore(_connect), engine.load_embedder()
    )
    return {"documentId": document_id, "embedded": saved}


def enqueue_missing_embeddings() -> None:
    """임베딩을 켰으면, 벡터가 빈 done 문서를 모두 큐에 넣는다 (문서 작업자가 켜질 때)."""
    if not get_settings().document_embed:
        return
    try:
        model = engine.load_embedder().model_id
        ids = PgDocumentStore(_connect).documents_without_vector(model)
        for document_id in ids:
            worker.enqueue_embedding(document_id)
    except Exception as e:
        log.warning("빈 벡터 채우기 준비 실패: %s", type(e).__name__)
        return
    if ids:
        log.info("벡터가 빈 문서 %d개를 임베딩 큐에 넣음", len(ids))


def fail_killed_document(document_id: int) -> None:
    try:
        PgDocumentStore(_connect).fail(document_id, "worker_killed")
    except Exception as e:
        log.warning("죽은 문서 작업 정리 실패: %s", type(e).__name__)


def fail_killed_run(run_id: int) -> None:
    """평가 작업 프로세스가 죽었을 때. 그때까지 저장한 결과는 남고 상태만 failed로."""
    try:
        PgStore(_connect).fail(run_id, "worker_killed")
    except Exception as e:
        log.warning("죽은 평가 작업 정리 실패: %s", type(e).__name__)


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
