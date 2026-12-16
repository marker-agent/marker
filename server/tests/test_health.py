"""/health 테스트. 실제 DB 없이 가짜 풀로 돌린다."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from server.db import get_pool
from server.main import app


class FakeConn:
    def __init__(self, fail):
        self.fail = fail

    def execute(self, sql):
        if self.fail:
            raise OSError("connection to server at secret-host failed")
        assert sql == "SELECT 1"
        return self

    def fetchone(self):
        return (1,)


class FakePool:
    def __init__(self, fail=False):
        self.fail = fail

    @contextmanager
    def connection(self, timeout=None):
        yield FakeConn(self.fail)


@pytest.fixture
def client():
    # with 없이 만들면 lifespan(진짜 풀 열기)이 돌지 않는다
    yield TestClient(app)
    app.dependency_overrides.clear()


def use_pool(pool):
    app.dependency_overrides[get_pool] = lambda: pool


def test_health_ok(client):
    use_pool(FakePool())
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}


def test_health_db_down(client):
    use_pool(FakePool(fail=True))
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "error", "db": "down"}
    assert "secret-host" not in r.text  # 에러 원문이 응답에 새지 않음


def test_health_no_database_url(client):
    use_pool(None)
    r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "error", "db": "down"}
