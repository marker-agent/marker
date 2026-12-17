"""작업 큐(연결 확인용 ping) 테스트. 실제 Redis 없이 돈다.

- 작업은 task_always_eager로 작업자 없이 그 자리에서 실행한다.
- GET 상태 조회는 AsyncResult를 가짜로 바꾼다 (결과 저장소 Redis에 안 붙음).
"""

import pytest
from fastapi.testclient import TestClient

from server import tasks
from server.main import app
from server.routes import tasks as task_routes
from server.worker import app as celery_app


@pytest.fixture
def eager(monkeypatch):
    old = {
        k: celery_app.conf[k] for k in ("task_always_eager", "task_eager_propagates")
    }
    celery_app.conf.update(task_always_eager=True, task_eager_propagates=True)
    slept = []
    monkeypatch.setattr(tasks.time, "sleep", slept.append)  # 진짜로 쉬지 않음
    yield slept
    celery_app.conf.update(old)


@pytest.fixture
def client():
    # with 없이 만들면 lifespan(진짜 DB 풀 열기)이 돌지 않는다
    return TestClient(app)


def test_celery_conf():
    conf = celery_app.conf
    assert conf.task_serializer == "json"
    assert conf.result_serializer == "json"
    assert conf.accept_content == ["json"]
    assert conf.timezone == "Asia/Seoul"
    assert "server.tasks" in conf.include


def test_ping_task(eager):
    r = tasks.ping.delay(2)
    assert r.get() == {"pong": True, "slept": 2}
    assert eager == [2]


def test_post_ping_returns_202_with_task_id(client, eager):
    r = client.post("/api/tasks/ping", params={"seconds": 1})
    assert r.status_code == 202
    body = r.json()
    assert set(body) == {"taskId"}
    assert body["taskId"]
    assert eager == [1]


def test_post_ping_default_seconds(client, eager):
    assert client.post("/api/tasks/ping").status_code == 202
    assert eager == [3]


@pytest.mark.parametrize("seconds", [-1, 61, "abc"])
def test_post_ping_rejects_bad_seconds(client, eager, seconds):
    r = client.post("/api/tasks/ping", params={"seconds": seconds})
    assert r.status_code == 422
    assert eager == []


def test_post_ping_queue_down(client, monkeypatch):
    def boom(*a, **k):
        raise OSError("Error connecting to redis://secret-host:26379")

    monkeypatch.setattr(tasks.ping, "delay", boom)
    r = client.post("/api/tasks/ping")
    assert r.status_code == 503
    assert "secret-host" not in r.text


class FakeResult:
    def __init__(self, status, result=None):
        self.status = status
        self.result = result


def use_result(monkeypatch, fake):
    seen = {}

    def make(task_id, app=None):
        seen["id"] = task_id
        return fake

    monkeypatch.setattr(task_routes, "AsyncResult", make)
    return seen


@pytest.mark.parametrize("status", ["PENDING", "STARTED"])
def test_get_task_not_done(client, monkeypatch, status):
    seen = use_result(monkeypatch, FakeResult(status))
    r = client.get("/api/tasks/abc")
    assert r.status_code == 200
    assert r.json() == {"taskId": "abc", "status": status, "result": None}
    assert seen["id"] == "abc"


def test_get_task_success(client, monkeypatch):
    use_result(monkeypatch, FakeResult("SUCCESS", {"pong": True, "slept": 3}))
    r = client.get("/api/tasks/abc")
    assert r.json() == {
        "taskId": "abc",
        "status": "SUCCESS",
        "result": {"pong": True, "slept": 3},
    }


def test_get_task_failure_hides_message(client, monkeypatch):
    use_result(monkeypatch, FakeResult("FAILURE", ValueError("secret-host detail")))
    r = client.get("/api/tasks/abc")
    assert r.json() == {
        "taskId": "abc",
        "status": "FAILURE",
        "result": {"error": "ValueError"},
    }
    assert "secret-host" not in r.text


def test_get_task_queue_down(client, monkeypatch):
    class Down:
        @property
        def status(self):
            raise OSError("Error connecting to redis://secret-host:26379")

    use_result(monkeypatch, Down())
    r = client.get("/api/tasks/abc")
    assert r.status_code == 503
    assert "secret-host" not in r.text
