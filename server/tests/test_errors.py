"""에러 구분과 모양: 연결 문제만 503, 나머지는 500, 404 · 405도 docs/api.md 모양. 가짜 DB로 돈다."""

import logging

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import errors as pg
from psycopg_pool import PoolClosed, PoolTimeout, TooManyRequests

from server import bots_db, documents, documents_db, results_db, runs_db
from server.db import get_pool, open_pool
from server.main import app
from server.routes.runs import db_down
from server.tests.test_documents import pdf_bytes
from server.tests.test_question_sets_api import WEEK1, jsonl
from server.tests.test_runs_api import FakePool, error_code

SECRET = "postgresql://admin:pw-1234@secret-host:5432"


@pytest.fixture
def client():
    app.dependency_overrides[get_pool] = lambda: FakePool()
    # 예상 못 한 에러도 화면이 받는 응답 그대로 보려고 다시 던지지 않게 한다
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.clear()


def raiser(e):
    def broken(*args, **kwargs):
        raise e

    return broken


def check_hidden(r, caplog):
    for text in (r.text, caplog.text):
        assert "secret-host" not in text and "pw-1234" not in text


@pytest.mark.parametrize(
    "exc",
    [
        psycopg.OperationalError,  # 연결 실패 · 도중에 끊김 (서버 답이 없어 번호도 없음)
        pg.ConnectionTimeout,
        PoolTimeout,
        PoolClosed,
        TooManyRequests,
        pg.ConnectionFailure,
        pg.TooManyConnections,
        pg.AdminShutdown,
        pg.CannotConnectNow,
        pg.IdleInTransactionSessionTimeout,
    ],
)
def test_connection_problem_is_503(client, monkeypatch, caplog, exc):
    monkeypatch.setattr(runs_db, "run_progress", raiser(exc(SECRET)))
    r = client.get("/api/runs/3")
    assert (r.status_code, error_code(r)) == (503, "db_unavailable")
    assert exc.__name__ in caplog.text
    check_hidden(r, caplog)


@pytest.mark.parametrize(
    "exc",
    [
        KeyError,
        RuntimeError,
        OSError,
        pg.UndefinedColumn,
        pg.UniqueViolation,
        pg.NumericValueOutOfRange,
        psycopg.InterfaceError,
        # 아래는 OperationalError의 한 종류지만 연결은 살아 있다
        pg.DeadlockDetected,
        pg.LockNotAvailable,
        pg.QueryCanceled,
        pg.ProtocolViolation,
    ],
)
def test_other_errors_are_500_with_place_in_log(client, monkeypatch, caplog, exc):
    monkeypatch.setattr(runs_db, "run_progress", raiser(exc(SECRET)))
    r = client.get("/api/runs/3")
    assert (r.status_code, error_code(r)) == (500, "internal_error")
    assert f"서버 에러: {exc.__name__} (server/tests/test_errors.py:" in caplog.text
    assert caplog.text.rstrip().endswith("broken)")
    assert all(rec.exc_info is None for rec in caplog.records)
    check_hidden(r, caplog)


def test_real_pool_without_db_is_503(client, monkeypatch, caplog):
    """진짜 풀로 아무도 안 듣는 내 PC 포트에 붙어 본다."""
    monkeypatch.setattr("server.routes.runs.DB_TIMEOUT", 0.3)
    pool = open_pool("postgresql://u:pw-1234@127.0.0.1:1/x?connect_timeout=1")
    app.dependency_overrides[get_pool] = lambda: pool
    try:
        r = client.get("/api/runs/3")
    finally:
        pool.close()
    assert (r.status_code, error_code(r)) == (503, "db_unavailable")
    check_hidden(r, caplog)


def test_db_down_logs_only_kind_of_exception(caplog):
    """예외를 바로 넘겨도 원문은 로그에 안 남는다."""
    assert db_down(psycopg.OperationalError(SECRET)).status_code == 503
    assert "DB 연결 실패: OperationalError" in caplog.text
    assert "secret-host" not in caplog.text and "pw-1234" not in caplog.text


def test_no_database_url_is_503(client):
    app.dependency_overrides[get_pool] = lambda: None
    r = client.get("/api/runs/3")
    assert (r.status_code, error_code(r)) == (503, "db_unavailable")


BOT = {
    "name": "b",
    "version": "v1",
    "connector": "http",
    "endpoint": "https://bot.example.com/chat",
    "request": {"body": {"message": "{question}"}},
    "response": {"answerPath": "answer"},
}


@pytest.mark.parametrize(
    "method, url, kwargs",
    [
        ("GET", "/api/projects", {}),
        ("POST", "/api/projects", {"json": {"name": "a"}}),
        ("GET", "/api/projects/1/bots", {}),
        ("POST", "/api/projects/1/bots", {"json": BOT}),
        ("POST", "/api/bots/1/test", {}),
        ("POST", "/api/runs", {"json": {"botId": 1, "questionSetId": 1}}),
        ("GET", "/api/runs/1", {}),
        ("POST", "/api/runs/1/stop", {}),
        ("GET", "/api/runs/1/turns", {}),
        ("GET", "/api/judge-runs/1/report", {}),
        ("GET", "/api/judge-runs/1/turns/1", {}),
        ("GET", "/api/projects/1/judge-runs", {}),
        ("GET", "/api/compare?base=1&target=2", {}),
        ("GET", "/api/question-sets/1/questions", {}),
        (
            "POST",
            "/api/projects/1/question-sets",
            {"data": {"name": "a"}, "files": {"file": ("a.jsonl", jsonl(*WEEK1))}},
        ),
        ("GET", "/api/projects/1/documents", {}),
        (
            "POST",
            "/api/projects/1/documents",
            {"files": {"file": ("a.pdf", pdf_bytes("x"))}},
        ),
        ("GET", "/api/documents/1", {}),
        ("DELETE", "/api/documents/1", {}),
    ],
)
def test_code_bug_is_500_on_every_db_route(
    client, tmp_path, monkeypatch, method, url, kwargs
):
    # 가짜 연결(object)에는 execute가 없어 어느 SQL 함수든 AttributeError = 우리 코드 버그
    monkeypatch.setattr(documents, "UPLOAD_DIR", tmp_path)
    r = client.request(method, url, **kwargs)
    assert (r.status_code, error_code(r)) == (500, "internal_error")
    assert list(tmp_path.iterdir()) == []


def test_upload_commit_failure_removes_file(client, tmp_path, monkeypatch):
    """파일을 제자리에 둔 뒤 커밋에서 실패하면 500이어도 파일을 지운다."""

    class CommitFails(FakePool):
        def connection(self, timeout=None):
            return _CommitFails()

    class _CommitFails:
        def __enter__(self):
            return object()

        def __exit__(self, exc_type, *rest):
            if exc_type is None:
                assert [p.name for p in tmp_path.glob("*.pdf")] == ["7.pdf"]
                raise pg.CheckViolation(SECRET)

    monkeypatch.setattr(documents, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(bots_db, "project_exists", lambda c, p: True)
    monkeypatch.setattr(documents_db, "create_document", lambda *a: 7)
    app.dependency_overrides[get_pool] = lambda: CommitFails()
    r = client.post(
        "/api/projects/1/documents", files={"file": ("a.pdf", pdf_bytes("x"))}
    )
    assert (r.status_code, error_code(r)) == (500, "internal_error")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("url", ["/api/nope", "/nope", "/api/runs/3/nope"])
def test_unknown_address_404(client, url):
    r = client.get(url)
    assert (r.status_code, error_code(r)) == (404, "not_found")


def test_wrong_method_405_keeps_allow_header(client):
    r = client.put("/api/runs/3")
    assert (r.status_code, error_code(r)) == (405, "method_not_allowed")
    assert r.headers["allow"] == "GET"


def test_unexpected_error_outside_db_block_500(client, monkeypatch, caplog):
    """DB 블록 밖(응답 만들기)에서 난 에러도 같은 모양이고, 우리 로그에는 원문이 없다."""
    caplog.set_level(logging.INFO)
    monkeypatch.setattr(results_db, "run_head", lambda c, i: {"judge_run_id": 1})
    monkeypatch.setattr(results_db, "items", lambda *a: [])
    r = client.get("/api/runs/3/turns")  # judge_status 칸이 없어 KeyError
    assert (r.status_code, error_code(r)) == (500, "internal_error")
    assert "서버 에러: KeyError (server/routes/results.py:" in caplog.text
    assert "judge_status" not in r.text + caplog.text
