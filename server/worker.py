"""작업 큐 (RQ + Redis). Redis 주소는 config의 REDIS_URL.

엔진 · DB 연결이 모두 동기 함수라 RQ 작업으로 그대로 넣는다.

작업자 켜기 (RQ 작업자는 윈도에서 안 돌아서 윈도는 도커로):

    docker compose up worker                      # 윈도 · 맥 · 리눅스
    uv run python -m server.worker                # 리눅스 · 맥에서 직접
    uv run rq worker -w server.worker.MarkerWorker --url <REDIS_URL> marker   # rq 명령으로 직접

문서 처리는 큐와 작업자가 따로다 (임베딩이 무겁고 오래 걸려서 평가가 기다리지 않게):

    docker compose up document-worker
    uv run --extra embed --extra pymupdf python -m server.worker documents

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

QUEUE_NAME = "marker"  # 평가 작업 큐 이름 (API와 작업자가 같은 이름을 씀)
DOCUMENT_QUEUE_NAME = "marker-documents"  # 문서 처리 큐
DOCUMENT_TASK = "server.tasks.process_document"
# 작업 하나(평가 하나 · 문서 하나)의 시간 제한. 질문 수백 개 · 봇이 느리면 오래 걸려서 넉넉히.
# runs_db.STALE_RUNNING_AFTER(2시간)보다 길면 정리가 먼저 failed로 바꿀 수 있으니 같게 맞춘다
JOB_TIMEOUT = timedelta(hours=2)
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
        "server.tasks.run_evaluation",
        args=(run_id,),
        timeout=int(JOB_TIMEOUT.total_seconds()),
        result_ttl=int(RESULT_TTL.total_seconds()),
        failure_ttl=int(FAILURE_TTL.total_seconds()),
        description=f"run_evaluation(run_id={run_id})",
    )


def enqueue_document(document_id: int, queue: Queue | None = None):
    """문서 하나를 문서 큐에 넣는다. Redis가 꺼져 있으면 에러를 그대로 올린다."""
    queue = queue or get_queue(DOCUMENT_QUEUE_NAME)
    return queue.enqueue_call(
        DOCUMENT_TASK,
        args=(document_id,),
        timeout=int(JOB_TIMEOUT.total_seconds()),
        result_ttl=int(RESULT_TTL.total_seconds()),
        failure_ttl=int(FAILURE_TTL.total_seconds()),
        description=f"process_document(document_id={document_id})",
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


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args not in ([], ["documents"]):
        raise SystemExit("쓰는 법: python -m server.worker [documents]")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    worker = MarkerWorker(
        [DOCUMENT_QUEUE_NAME if args else QUEUE_NAME], connection=redis_connection()
    )
    worker.work(logging_level="INFO")


if __name__ == "__main__":
    main()
