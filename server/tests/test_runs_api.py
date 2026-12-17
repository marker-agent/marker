"""POST /api/runs · GET /api/runs/{runId}. 가짜 DB(풀 · SQL 함수)와 가짜 Celery로 돈다."""

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from server import runs_db
from server.db import get_pool
from server.main import app
from server.routes import runs as run_routes


class FakePool:
    def __init__(self, fail=False):
        self.fail = fail

    @contextmanager
    def connection(self, timeout=None):
        if self.fail:
            raise OSError("connection to server at secret-host failed")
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

    def delay(self, run_id):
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
    monkeypatch.setattr(run_routes, "run_evaluation", q)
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


@pytest.mark.parametrize("body", [{"botId": 2}, {**BODY, "botId": "abc"}, {}])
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
    monkeypatch.setattr(run_routes, "run_evaluation", FakeQueue(fail=True))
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
    t0 = datetime(2026, 12, 17, 5, 0, tzinfo=timezone.utc)
    db.progress[3] = {
        "run_id": 3,
        "judge_run_id": 7,
        "status": "running",
        "total": 30,
        "answered": 14,
        "judged": 12,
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
        "startedAt": "2026-12-17T05:00:00+00:00",
        "finishedAt": None,
    }


def running_row(started_at):
    return {
        "run_id": 3,
        "judge_run_id": 7,
        "status": "running",
        "total": 30,
        "answered": 0,
        "judged": 0,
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


def test_celery_task_registered():
    from server.worker import app as celery_app

    assert "marker.run_evaluation" in celery_app.tasks
    assert celery_app.conf.task_serializer == "json"
