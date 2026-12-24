"""작업 큐 (server/worker.py, RQ). 실제 Redis 없이 가짜 큐로 본다."""

from types import SimpleNamespace

import pytest
import rq
from redis.exceptions import ConnectionError as RedisConnectionError
from rq.utils import import_attribute

from server import documents_db, tasks, worker
from server.runs_db import STALE_RUNNING_AFTER


class FakeQueue:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def enqueue_call(self, func, **kw):
        if self.fail:
            raise RedisConnectionError("Error connecting to secret-host:26379")
        self.calls.append((func, kw))
        return "job"


def test_enqueue_evaluation_args():
    q = FakeQueue()
    assert worker.enqueue_evaluation(3, queue=q) == "job"
    [(func, kw)] = q.calls
    assert kw["args"] == (3,)
    assert kw["timeout"] == int(worker.JOB_TIMEOUT.total_seconds())
    assert kw["failure_ttl"] == int(worker.FAILURE_TTL.total_seconds())
    assert kw["result_ttl"] == int(worker.RESULT_TTL.total_seconds())
    # 작업자가 이 이름으로 함수를 찾는다
    assert import_attribute(func) is tasks.run_evaluation


def test_enqueue_evaluation_redis_down_raises():
    with pytest.raises(RedisConnectionError):
        worker.enqueue_evaluation(3, queue=FakeQueue(fail=True))


def test_limits_are_generous_and_failures_kept():
    assert worker.JOB_TIMEOUT >= STALE_RUNNING_AFTER
    assert worker.FAILURE_TTL.days >= 7
    assert worker.QUEUE_NAME == "marker"


def test_get_queue_uses_queue_name_without_connecting():
    q = worker.get_queue()  # Redis.from_url은 첫 명령 전까지 붙지 않는다
    assert q.name == worker.QUEUE_NAME


def test_marker_worker_cleans_stale_before_work(monkeypatch):
    order = []
    monkeypatch.setattr(tasks, "fail_stale_on_start", lambda: order.append("clean"))
    monkeypatch.setattr(
        tasks, "fail_stale_documents_on_start", lambda: order.append("clean-docs")
    )
    monkeypatch.setattr(rq.Worker, "work", lambda self, *a, **k: order.append("work"))
    w = worker.MarkerWorker.__new__(worker.MarkerWorker)  # Redis 없이 work만 본다
    w.work(burst=True)
    assert order == ["clean", "clean-docs", "work"]


def test_run_evaluation_calls_evaluate(monkeypatch):
    seen = {}

    def fake_evaluate(run_id, store, engine):
        seen["run_id"] = run_id
        return "done"

    monkeypatch.setattr(tasks, "evaluate", fake_evaluate)
    assert tasks.run_evaluation(5) == {"runId": 5, "status": "done"}
    assert seen == {"run_id": 5}


def test_enqueue_document_args():
    q = FakeQueue()
    worker.enqueue_document(4, queue=q)
    [(func, kw)] = q.calls
    assert kw["args"] == (4,)
    assert import_attribute(func) is tasks.process_document
    assert worker.JOB_TIMEOUT < documents_db.STALE_RUNNING_AFTER
    # 평가가 문서 처리를 기다리지 않게 큐가 다르다
    assert worker.get_queue(worker.DOCUMENT_QUEUE_NAME).name != worker.QUEUE_NAME


@pytest.mark.parametrize(
    "func,expected", [(worker.DOCUMENT_TASK, [4]), ("server.tasks.run_evaluation", [])]
)
def test_killed_document_job_marks_failed(monkeypatch, func, expected):
    failed = []
    monkeypatch.setattr(tasks, "fail_killed_document", failed.append)
    monkeypatch.setattr(rq.Worker, "handle_work_horse_killed", lambda self, *a: None)
    w = worker.MarkerWorker.__new__(worker.MarkerWorker)
    w.handle_work_horse_killed(SimpleNamespace(func_name=func, args=(4,)), 1, 9, None)
    assert failed == expected


def test_worker_main_picks_queue(monkeypatch):
    seen = []

    class W:
        def __init__(self, queues, connection):
            seen.append(queues)

        def work(self, logging_level):
            pass

    monkeypatch.setattr(worker, "MarkerWorker", W)
    worker.main([])
    worker.main(["documents"])
    assert seen == [["marker"], ["marker-documents"]]
    with pytest.raises(SystemExit):
        worker.main(["document"])
