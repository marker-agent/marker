"""작업 큐 (RQ + Redis). Redis 주소는 config의 REDIS_URL.

엔진 · DB 연결이 모두 동기 함수라 RQ 작업으로 그대로 넣는다.

작업자 켜기 (RQ 작업자는 윈도에서 안 돌아서 윈도는 도커로):

    docker compose up worker                      # 윈도 · 맥 · 리눅스
    uv run python -m server.worker                # 리눅스 · 맥에서 직접
    uv run rq worker -w server.worker.MarkerWorker --url <REDIS_URL> marker   # rq 명령으로 직접

문서 처리는 큐와 작업자가 따로다 (평가와 서로 기다리지 않게). 읽기 · 자르기를 먼저 하고,
임베딩(config DOCUMENT_EMBED, 기본 꺼짐)은 문서 큐가 비었을 때 한다:

    docker compose up document-worker
    uv run --extra pymupdf python -m server.worker documents

작업자가 켜질 때 한 번, running인 채로 오래된 평가 · 문서를 failed로 바꾼다 (MarkerWorker).
"""

from __future__ import annotations

import logging
import sys
from datetime import timedelta

from redis import Redis
from rq import Queue, Worker

from server.config import get_settings

log = logging.getLogger(__name__)

RUN_TASK = "server.tasks.run_evaluation"
QUEUE_NAME = "marker"  # 평가 작업 큐 이름 (API와 작업자가 같은 이름을 씀)
DOCUMENT_QUEUE_NAME = "marker-documents"  # 문서 처리 큐
DOCUMENT_TASK = "server.tasks.process_document"
EMBED_QUEUE_NAME = "marker-embeddings"  # 문서 임베딩 큐 (DOCUMENT_EMBED를 켰을 때만)
EMBED_TASK = "server.tasks.embed_document"
# 문서 작업 하나의 시간 제한. documents_db.STALE_RUNNING_AFTER보다 짧게
JOB_TIMEOUT = timedelta(hours=2)
# 평가 하나의 마지막 안전장치. 에이전트 평가의 진짜 제한은 live.TIME_LIMIT(2시간)이 스스로 멈추는 것이고,
# 이 에러는 에이전트 안에서 질문 하나의 실패로 먹힐 수 있다. 정리(runs_db.STALE_RUNNING_AFTER)보다는 짧게
EVALUATION_TIMEOUT = timedelta(hours=2, minutes=30)
RESULT_TTL = timedelta(days=1)  # 성공한 작업 기록을 Redis에 남기는 시간
# 실패한 작업은 RQ 실패 기록(FailedJobRegistry)에 오래 남김
FAILURE_TTL = timedelta(days=30)


def redis_connection() -> Redis:
    """Redis 연결. 실제로 붙는 건 첫 명령을 보낼 때다 (꺼져 있으면 그때 에러)."""
    return Redis.from_url(get_settings().redis_url)


def get_queue(name: str = QUEUE_NAME) -> Queue:
    return Queue(name, connection=redis_connection())


def enqueue_evaluation(run_id: int, queue: Queue | None = None):
    """평가 하나를 큐에 넣는다. Redis가 꺼져 있으면 에러를 그대로 올린다 (API가 503으로 바꿈)."""
    queue = queue or get_queue()
    return queue.enqueue_call(
        RUN_TASK,
        args=(run_id,),
        timeout=int(EVALUATION_TIMEOUT.total_seconds()),
        result_ttl=int(RESULT_TTL.total_seconds()),
        failure_ttl=int(FAILURE_TTL.total_seconds()),
        description=f"run_evaluation(run_id={run_id})",
    )


def _enqueue_document_task(task: str, queue: Queue, document_id: int):
    return queue.enqueue_call(
        task,
        args=(document_id,),
        timeout=int(JOB_TIMEOUT.total_seconds()),
        result_ttl=int(RESULT_TTL.total_seconds()),
        failure_ttl=int(FAILURE_TTL.total_seconds()),
        description=f"{task.rsplit('.', 1)[-1]}(document_id={document_id})",
    )


def enqueue_document(document_id: int, queue: Queue | None = None):
    """문서 하나를 문서 큐에 넣는다. Redis가 꺼져 있으면 에러를 그대로 올린다."""
    return _enqueue_document_task(
        DOCUMENT_TASK, queue or get_queue(DOCUMENT_QUEUE_NAME), document_id
    )


def enqueue_embedding(document_id: int, queue: Queue | None = None):
    """문서 하나의 임베딩을 임베딩 큐에 넣는다 (DOCUMENT_EMBED를 켰을 때만 부른다)."""
    return _enqueue_document_task(
        EMBED_TASK, queue or get_queue(EMBED_QUEUE_NAME), document_id
    )


class MarkerWorker(Worker):
    """RQ 작업자. 일을 받기 전에 한 번 오래된 running 평가 · 문서를 정리한다."""

    def work(self, *args, **kwargs):
        from server.tasks import fail_stale_documents_on_start, fail_stale_on_start

        fail_stale_on_start()
        fail_stale_documents_on_start()
        return super().work(*args, **kwargs)

    def handle_work_horse_killed(self, job, retpid, ret_val, rusage):
        """작업 프로세스가 통째로 죽으면(메모리 부족 등) 작업 안에서는 failed를 못 적어서 여기서 적는다."""
        super().handle_work_horse_killed(job, retpid, ret_val, rusage)
        if job.func_name == DOCUMENT_TASK:
            from server.tasks import fail_killed_document

            fail_killed_document(*job.args)
        elif job.func_name == RUN_TASK:
            from server.tasks import fail_killed_run

            fail_killed_run(*job.args)


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args not in ([], ["documents"]):
        raise SystemExit("쓰는 법: python -m server.worker [documents]")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    # 앞에 적은 큐부터 비운다
    queues = [DOCUMENT_QUEUE_NAME, EMBED_QUEUE_NAME] if args else [QUEUE_NAME]
    worker = MarkerWorker(queues, connection=redis_connection())
    if args:
        from server.tasks import enqueue_missing_embeddings

        enqueue_missing_embeddings()
    worker.work(logging_level="INFO")


if __name__ == "__main__":
    main()
