"""POST /api/runs · GET /api/runs/{runId}. 가짜 DB(풀 · SQL 함수)와 가짜 큐(RQ 대신)로 돈다."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

from server import documents_db, results_db, runs_db
from server.db import get_pool
from server.engine import AGENT_MARKER_VERSION
from server.main import app
from server.routes import runs as run_routes


class FakePool:
    def __init__(self, fail=False):
        self.fail = fail

    @contextmanager
    def connection(self, timeout=None):
        if self.fail:
            raise psycopg.OperationalError("connection to secret-host failed")
        yield object()


class FakeDb:
    """runs_db 함수들을 대신한다."""

    def __init__(self):
        self.bots = {
            2: {
                "id": 2,
                "project_id": 1,
                "name": "korag-admin",
                "version": "v1",
                "endpoint": "http://bot/chat",
                "config": {},
            },
            3: {
                "id": 3,
                "project_id": 1,
                "name": "file-bot",
                "version": "v1",
                "endpoint": None,
                "config": {},
            },
            6: {
                "id": 6,
                "project_id": 1,
                "name": "leaky",
                "version": "v1",
                "endpoint": "http://evil/chat",
                "config": {"headers": {"Authorization": "Bearer ${OPENAI_API_KEY}"}},
            },
            5: {
                "id": 5,
                "project_id": 9,
                "name": "other",
                "version": "v1",
                "endpoint": "http://x",
                "config": {},
            },
        }
        self.qsets = {1: {"id": 1, "project_id": 1}}
        self.created = []
        self.failed = []
        self.progress = {}
        self.stale_calls = []
        self.documents = []
        self.agent_runs = []
        self.counts = []

    def install(self, monkeypatch):
        monkeypatch.setattr(runs_db, "find_bot", lambda c, i: self.bots.get(i))
        monkeypatch.setattr(
            runs_db, "find_question_set", lambda c, i: self.qsets.get(i)
        )
        monkeypatch.setattr(runs_db, "create_run", self.create_run)
        monkeypatch.setattr(
            runs_db, "mark_failed", lambda c, i, r=None: self.failed.append((i, r))
        )
        monkeypatch.setattr(runs_db, "fail_stale_runs", self.fail_stale)
        monkeypatch.setattr(runs_db, "run_progress", lambda c, i: self.progress.get(i))
        monkeypatch.setattr(documents_db, "fail_stale", lambda c, project_id: [])
        monkeypatch.setattr(
            runs_db, "project_documents", lambda c, p, b: list(self.documents)
        )
        monkeypatch.setattr(runs_db, "create_agent_run", self.create_agent_run)
        monkeypatch.setattr(results_db, "verdict_counts", lambda c, ids: self.counts)

    def create_agent_run(self, conn, bot_id, project_id, document_ids, version):
        self.agent_runs.append((bot_id, project_id, document_ids, version))
        return 4, 8

    def fail_stale(self, conn, run_id=None):
        self.stale_calls.append(run_id)
        self.progress[run_id].update(
            status="failed", finished_at=datetime.now(timezone.utc)
        )
        return [run_id]

    def create_run(self, conn, bot_id, qset_id, version):
        self.created.append((bot_id, qset_id, version))
        return 3, 7


class FakeQueue:
    def __init__(self, fail=False):
        self.fail = fail
        self.sent = []

    def enqueue(self, run_id):
        if self.fail:
            raise OSError("Error connecting to redis://secret-host:26379")
        self.sent.append(run_id)


@pytest.fixture
def db(monkeypatch):
    fake = FakeDb()
    fake.install(monkeypatch)
    app.dependency_overrides[get_pool] = lambda: FakePool()
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def queue(monkeypatch):
    q = FakeQueue()
    monkeypatch.setattr(run_routes, "enqueue_evaluation", q.enqueue)
    return q


@pytest.fixture
def client():
    # with 없이 만들면 lifespan(진짜 DB 풀 열기)이 돌지 않는다
    return TestClient(app)


BODY = {"botId": 2, "questionSetId": 1, "markerVersion": "m0"}


def test_start_run_202(client, db, queue):
    r = client.post("/api/runs", json=BODY)
    assert r.status_code == 202
    assert r.json() == {"runId": 3, "judgeRunId": 7, "status": "queued", "warnings": []}
    assert db.created == [(2, 1, "m0")]
    assert queue.sent == [3]


def error_code(r):
    body = r.json()
    assert set(body) == {"error"} and body["error"]["message"]
    return body["error"]["code"]


@pytest.mark.parametrize(
    "change, status, code",
    [
        ({"botId": 99}, 404, "bot_not_found"),
        ({"questionSetId": 99}, 404, "question_set_not_found"),
        ({"botId": 5}, 400, "project_mismatch"),
        ({"botId": 3}, 400, "bot_not_connectable"),
        ({"markerVersion": "m1"}, 400, "marker_version_not_supported"),
    ],
)
def test_start_run_rejects(client, db, queue, change, status, code):
    r = client.post("/api/runs", json={**BODY, **change})
    assert r.status_code == status
    assert error_code(r) == code
    assert db.created == [] and queue.sent == []


@pytest.mark.parametrize(
    "body",
    [
        {**BODY, "documentIds": [1]},  # 시험지와 문서를 같이 보냄
        {"botId": 2, "documentIds": "1"},
        {**BODY, "botId": "abc"},
        {},
    ],
)
def test_start_run_bad_body_is_400(client, db, queue, body):
    r = client.post("/api/runs", json=body)
    assert r.status_code == 400
    assert error_code(r) == "invalid_request"


def test_start_run_without_marker_version_uses_default(client, db, queue):
    from server.engine import DEFAULT_MARKER_VERSION

    r = client.post("/api/runs", json={"botId": 2, "questionSetId": 1})
    assert r.status_code == 202
    assert db.created == [(2, 1, DEFAULT_MARKER_VERSION)]
    assert queue.sent == [3]


def test_start_run_null_marker_version_uses_default(client, db, queue):
    r = client.post("/api/runs", json={**BODY, "markerVersion": None})
    assert r.status_code == 202
    assert db.created == [(2, 1, "m0")]


def test_start_run_rejects_env_outside_prefix(client, db, queue, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    r = client.post("/api/runs", json={**BODY, "botId": 6})
    assert r.status_code == 400
    assert error_code(r) == "bot_config_env_not_allowed"
    assert "OPENAI_API_KEY" in r.json()["error"]["message"]  # 이름만
    assert "sk-secret-value" not in r.text  # 값은 절대 안 넣음
    assert db.created == [] and queue.sent == []


def test_start_run_queue_down(client, db, monkeypatch):
    monkeypatch.setattr(run_routes, "enqueue_evaluation", FakeQueue(fail=True).enqueue)
    r = client.post("/api/runs", json=BODY)
    assert r.status_code == 503
    assert error_code(r) == "queue_unavailable"
    assert db.failed == [(3, "queue_unavailable")]  # 만든 run은 failed로
    assert "secret-host" not in r.text


def test_start_run_db_down(client, db, queue):
    app.dependency_overrides[get_pool] = lambda: FakePool(fail=True)
    r = client.post("/api/runs", json=BODY)
    assert r.status_code == 503
    assert error_code(r) == "db_unavailable"
    assert "secret-host" not in r.text
    assert queue.sent == []


def test_get_run(client, db):
    # 오래된 running 정리에 걸리지 않게 지금 기준으로 (고정 날짜는 시간이 지나면 깨짐)
    t0 = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=1)
    db.progress[3] = {
        "run_id": 3,
        "judge_run_id": 7,
        "status": "running",
        "total": 30,
        "answered": 14,
        "judged": 12,
        "config": {},
        "verdict_cost_usd": None,
        "started_at": t0,
        "finished_at": None,
    }
    r = client.get("/api/runs/3")
    assert r.status_code == 200
    assert r.json() == {
        "runId": 3,
        "judgeRunId": 7,
        "status": "running",
        "total": 30,
        "answered": 14,
        "judged": 12,
        "totalFixed": True,
        "startedAt": t0.isoformat(),
        "finishedAt": None,
        "needsReview": 0,
        "excluded": 0,
        "costUsd": None,
        "failReason": None,
        "stopReason": None,
        "stopRequested": False,
        "incomplete": None,
        "saveFailed": 0,
    }


def running_row(started_at):
    return {
        "run_id": 3,
        "judge_run_id": 7,
        "status": "running",
        "total": 30,
        "answered": 0,
        "judged": 0,
        "config": {},
        "verdict_cost_usd": None,
        "started_at": started_at,
        "finished_at": None,
    }


def test_get_run_stale_running_becomes_failed(client, db):
    old = (
        datetime.now(timezone.utc) - runs_db.STALE_RUNNING_AFTER - timedelta(minutes=1)
    )
    db.progress[3] = running_row(old)
    r = client.get("/api/runs/3")
    assert r.status_code == 200
    assert r.json()["status"] == "failed"
    assert r.json()["finishedAt"] is not None
    assert db.stale_calls == [3]


def test_get_run_fresh_running_untouched(client, db):
    db.progress[3] = running_row(datetime.now(timezone.utc) - timedelta(minutes=5))
    assert client.get("/api/runs/3").json()["status"] == "running"
    assert db.stale_calls == []


def test_get_run_404(client, db):
    r = client.get("/api/runs/404")
    assert r.status_code == 404
    assert error_code(r) == "run_not_found"


def test_get_run_db_down(client, db):
    app.dependency_overrides[get_pool] = lambda: FakePool(fail=True)
    r = client.get("/api/runs/3")
    assert r.status_code == 503
    assert "secret-host" not in r.text


# ---------- 문서를 아직 읽는 중 · 에이전트 평가 ----------


def docs(**status):
    return [{"id": int(k[1:]), "status": v} for k, v in status.items()]


@pytest.fixture
def agent(monkeypatch):
    monkeypatch.setattr(run_routes, "agent_ready", lambda: True)


@pytest.mark.parametrize("status", ["queued", "running"])
def test_start_run_waits_for_documents(client, db, queue, agent, status):
    db.documents = docs(d1="done", d2=status)
    for body in (BODY, {"botId": 2}, {"botId": 2, "documentIds": [2]}):
        r = client.post("/api/runs", json=body)
        assert r.status_code == 409
        assert error_code(r) == "documents_not_ready"
    assert db.created == db.agent_runs == queue.sent == []


def test_failed_document_does_not_block_question_set(client, db, queue):
    db.documents = docs(d1="failed")
    assert client.post("/api/runs", json=BODY).status_code == 202


def test_agent_run_uses_done_documents(client, db, queue, agent):
    db.documents = docs(d1="done", d2="failed", d3="done")
    r = client.post("/api/runs", json={"botId": 2})
    assert r.status_code == 202
    assert r.json()["runId"] == 4 and queue.sent == [4]
    assert db.agent_runs == [(2, 1, [1, 3], AGENT_MARKER_VERSION)]


def test_agent_run_with_chosen_documents_ignores_others(client, db, queue, agent):
    db.documents = docs(d1="done", d2="running")
    r = client.post("/api/runs", json={"botId": 2, "documentIds": [1, 1]})
    assert r.status_code == 202
    assert db.agent_runs[0][2] == [1]


@pytest.mark.parametrize(
    "ids, status, code",
    [
        ([9], 404, "document_not_found"),  # 다른 프로젝트의 문서도 여기로
        ([2], 409, "documents_not_ready"),  # 읽지 못한 문서
        ([], 400, "documents_required"),
    ],
)
def test_agent_run_rejects_documents(client, db, queue, agent, ids, status, code):
    db.documents = docs(d1="done", d2="failed")
    r = client.post("/api/runs", json={"botId": 2, "documentIds": ids})
    assert r.status_code == status and error_code(r) == code
    assert db.agent_runs == queue.sent == []


def test_agent_run_without_any_document(client, db, queue, agent):
    r = client.post("/api/runs", json={"botId": 2})
    assert r.status_code == 400 and error_code(r) == "documents_required"


def test_agent_run_before_agent_is_merged(client, db, queue, monkeypatch):
    monkeypatch.setattr(run_routes, "agent_ready", lambda: False)
    db.documents = docs(d1="done")
    r = client.post("/api/runs", json={"botId": 2})
    assert r.status_code == 400 and error_code(r) == "marker_version_not_supported"
    assert db.agent_runs == []


def test_get_agent_run_shows_progress_and_reasons(client, db):
    row = running_row(datetime.now(timezone.utc))
    row["config"] = {"agent": True}
    db.progress[3] = {**row, "total": 0}
    r = client.get("/api/runs/3").json()
    assert (r["total"], r["totalFixed"]) == (0, False)  # 아직 출제 중

    row["config"] = {
        "agent": True,
        "progress": {"done": 12, "total": 26, "totalFixed": True},
        "cost_usd": 0.42,
        "fail_reason": "results_not_saved",
        "save_failed": 2,
    }
    db.progress[3] = {**row, "total": 10}
    db.counts = [
        {
            "judge_run_id": 7,
            "has_verdict": True,
            "verdict": "grounded",
            "n": n,
            "review": review,
            "excluded": excluded,
        }
        for n, review, excluded in (
            (5, False, False),
            (3, True, False),
            (2, True, True),
        )
    ]
    r = client.get("/api/runs/3").json()
    assert (r["total"], r["totalFixed"]) == (26, True)
    assert (r["needsReview"], r["excluded"]) == (3, 2)
    assert (r["costUsd"], r["failReason"], r["saveFailed"]) == (
        0.42,
        "results_not_saved",
        2,
    )


# ---------- 멈추기 ----------


@pytest.mark.parametrize(
    "got, status, body",
    [
        ("stopped", 202, "stopped"),
        ("stopping", 202, "running"),
        (None, 404, "run_not_found"),
        ("finished", 409, "run_already_finished"),
        ("unsupported", 409, "stop_not_supported"),
    ],
)
def test_stop_run(client, db, monkeypatch, got, status, body):
    monkeypatch.setattr(runs_db, "request_stop", lambda c, i: got)
    db.progress[3] = running_row(datetime.now(timezone.utc))
    r = client.post("/api/runs/3/stop")
    assert r.status_code == status
    if status == 202:
        assert r.json() == {"runId": 3, "status": body, "stopRequested": True}
    else:
        assert error_code(r) == body
    assert db.stale_calls == [3]  # 죽은 평가면 먼저 정리


def test_get_run_shows_stop(client, db):
    row = running_row(datetime.now(timezone.utc))
    db.progress[3] = {**row, "config": {"agent": True, "stop_requested": True}}
    r = client.get("/api/runs/3").json()
    assert (r["status"], r["stopRequested"], r["stopReason"]) == ("running", True, None)
    db.progress[3] = {
        **row,
        "status": "stopped",
        "config": {"agent": True, "stop_reason": "time_limit"},
    }
    r = client.get("/api/runs/3").json()
    assert (r["status"], r["stopReason"], r["failReason"]) == (
        "stopped",
        "time_limit",
        None,
    )
