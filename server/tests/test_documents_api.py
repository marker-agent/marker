"""문서 올리기 · 목록 · 상태 · 지우기 API. 가짜 DB(풀 · SQL 함수)와 가짜 큐로 돈다."""

import hashlib

import psycopg
import pytest
from fastapi.testclient import TestClient

from server import bots_db, documents, documents_db, runs_db
from server.db import get_pool
from server.main import app
from server.routes import documents as routes
from server.tests.test_documents import pdf_bytes
from server.tests.test_question_sets_api import TxPool
from server.tests.test_runs_api import FakePool, FakeQueue, error_code

PDF = pdf_bytes("hello")
URL = "/api/projects/1/documents"


class FakeDb:
    def __init__(self):
        self.by_hash = {}  # content_hash → (id, status)
        self.rows = {}
        self.failed, self.stale, self.deleted = [], [], []
        self.deps = ([], [])
        self.stale_runs = set()
        self.next_id = 7

    def create(self, conn, project_id, filename, content_hash):
        if content_hash in self.by_hash:
            return None
        self.by_hash[content_hash] = (self.next_id, "queued")
        return self.next_id

    def requeue(self, conn, project_id, filename, content_hash):
        doc_id, status = self.by_hash[content_hash]
        return doc_id if status == "failed" else None

    def dependents(self, conn, document_id):
        if isinstance(self.deps, Exception):
            raise self.deps
        return self.deps

    def install(self, monkeypatch):
        m = monkeypatch.setattr
        m(bots_db, "project_exists", lambda c, p: p == 1)
        m(documents_db, "create_document", self.create)
        m(documents_db, "requeue_failed", self.requeue)
        m(documents_db, "mark_failed", lambda c, i, r: self.failed.append((i, r)))
        m(documents_db, "fail_stale", lambda c, **kw: self.stale.append(kw))
        m(documents_db, "list_documents", lambda c, p: list(self.rows.values()))
        m(documents_db, "get_document", lambda c, i: self.rows.get(i))
        m(documents_db, "lock_document", lambda c, i: i in self.rows)
        m(documents_db, "find_dependents", self.dependents)
        m(documents_db, "delete_document", lambda c, *a: self.deleted.append(a))
        m(
            runs_db,
            "fail_stale_runs",
            lambda c, i: [i] if i in self.stale_runs else [],
        )


def row(doc_id=7, status="done", pages=24, chunks=38, done=38):
    return {
        "id": doc_id,
        "filename": "약관.pdf",
        "pages": pages,
        "status": status,
        "chunks": chunks,
        "chunks_done": done,
    }


@pytest.fixture
def db(monkeypatch, tmp_path):
    fake = FakeDb()
    fake.install(monkeypatch)
    fake.pool = TxPool()
    monkeypatch.setattr(documents, "UPLOAD_DIR", tmp_path / "uploads")
    app.dependency_overrides[get_pool] = lambda: fake.pool
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def queue(monkeypatch):
    q = FakeQueue()
    monkeypatch.setattr(routes, "enqueue_document", q.enqueue)
    return q


@pytest.fixture
def client():
    return TestClient(app)


def upload(client, data=PDF, name="약관.pdf", url=URL):
    return client.post(url, files={"file": (name, data, "application/pdf")})


def files_left():
    d = documents.UPLOAD_DIR
    return sorted(p.name for p in d.iterdir()) if d.exists() else []


# ---------- 올리기 ----------


def test_upload_202_saves_file_and_enqueues(client, db, queue):
    r = upload(client)
    assert r.status_code == 202
    assert r.json() == {
        "documentId": 7,
        "filename": "약관.pdf",
        "pages": None,
        "status": "queued",
        "chunks": None,
        "chunksDone": 0,
    }
    assert queue.sent == [7]
    assert files_left() == ["7.pdf"]
    assert documents.file_path(7).read_bytes() == PDF
    assert list(db.by_hash) == [hashlib.sha256(PDF).hexdigest()]


def test_upload_same_file_409(client, db, queue):
    db.by_hash[hashlib.sha256(PDF).hexdigest()] = (3, "done")
    r = upload(client)
    assert (r.status_code, error_code(r)) == (409, "document_already_exists")
    assert queue.sent == [] and files_left() == []


def test_upload_failed_file_again_requeues(client, db, queue):
    db.by_hash[hashlib.sha256(PDF).hexdigest()] = (3, "failed")
    r = upload(client)
    assert r.status_code == 202 and r.json()["documentId"] == 3
    assert queue.sent == [3] and files_left() == ["3.pdf"]


@pytest.mark.parametrize(
    "name,data,code",
    [
        ("a.docx", PDF, "unsupported_file_type"),
        ("a.pdf", b"PK\x03\x04 not a pdf", "unsupported_file_type"),
        ("a.pdf", b"", "invalid_request"),
        ("a" * 500 + ".pdf", PDF, "invalid_request"),
    ],
)
def test_upload_bad_file_400(client, db, queue, name, data, code):
    r = upload(client, data, name)
    assert (r.status_code, error_code(r)) == (400, code)
    assert db.by_hash == {} and queue.sent == [] and files_left() == []


def test_upload_too_large_400(client, db, queue, monkeypatch):
    monkeypatch.setattr(routes, "MAX_FILE_BYTES", len(PDF) - 1)
    r = upload(client)
    assert (r.status_code, error_code(r)) == (400, "file_too_large")
    assert files_left() == []


def test_upload_name_never_becomes_path(client, db, queue):
    r = upload(client, name="..\\..\\evil.pdf")
    assert r.json()["filename"] == "evil.pdf"
    assert files_left() == ["7.pdf"]


def test_upload_without_file_400(client, db, queue):
    r = client.post(URL, data={"url": "http://example.com/a.pdf"})
    assert (r.status_code, error_code(r)) == (400, "invalid_request")


def test_upload_unknown_project_404(client, db, queue):
    r = upload(client, url="/api/projects/2/documents")
    assert (r.status_code, error_code(r)) == (404, "project_not_found")
    assert files_left() == []


def test_upload_queue_down_marks_failed(client, db, queue):
    queue.fail = True
    r = upload(client)
    assert (r.status_code, error_code(r)) == (503, "queue_unavailable")
    assert db.failed == [(7, "queue_unavailable")]
    assert "secret-host" not in r.text


def test_upload_storage_error_rolls_back(client, db, queue, monkeypatch):
    def broken(src, dst):
        raise PermissionError(f"denied: {dst}")

    monkeypatch.setattr(routes.os, "replace", broken)
    r = upload(client)
    assert (r.status_code, error_code(r)) == (503, "storage_unavailable")
    assert "uploads" not in r.text
    assert db.pool.outcomes == ["rollback"]
    assert queue.sent == [] and files_left() == []


def test_upload_db_down_503_leaves_no_file(client, db, queue):
    app.dependency_overrides[get_pool] = lambda: FakePool(fail=True)
    r = upload(client)
    assert (r.status_code, error_code(r)) == (503, "db_unavailable")
    assert files_left() == []


# ---------- 목록 · 상태 ----------


def test_list_documents(client, db):
    db.rows = {
        7: row(),
        8: row(8, "running", 100, 158, 60),
        9: row(9, "running", None, 0, 0),
    }
    r = client.get(URL)
    assert r.status_code == 200
    assert r.json()[1] == {
        "documentId": 8,
        "filename": "약관.pdf",
        "pages": 100,
        "status": "running",
        "chunks": 158,
        "chunksDone": 60,
    }
    assert r.json()[2]["pages"] is None and r.json()[2]["chunks"] is None
    assert db.stale == [{"project_id": 1}]


def test_list_empty_and_unknown_project(client, db):
    assert client.get(URL).json() == []
    r = client.get("/api/projects/2/documents")
    assert (r.status_code, error_code(r)) == (404, "project_not_found")


def test_get_document(client, db):
    db.rows = {7: row()}
    assert client.get("/api/documents/7").json()["chunksDone"] == 38
    assert db.stale == [{"document_id": 7}]
    r = client.get("/api/documents/99")
    assert (r.status_code, error_code(r)) == (404, "document_not_found")


# ---------- 지우기 ----------


@pytest.fixture
def stored(db):
    db.rows = {7: row()}
    documents.UPLOAD_DIR.mkdir(parents=True)
    documents.file_path(7).write_bytes(PDF)
    return db


def run(run_id, status="done"):
    return {"id": run_id, "status": status}


def test_delete_nothing_attached_needs_no_confirm(client, stored):
    r = client.delete("/api/documents/7")
    assert r.status_code == 204 and r.content == b""
    assert stored.deleted == [(7, [], [])]
    assert files_left() == []


@pytest.mark.parametrize(
    "deps,message,will",
    [
        (
            ([1], [run(1), run(2)]),
            "이 문서로 만든 시험지 1개와 평가 2개도 같이 지워져요",
            {"questionSets": 1, "runs": 2},
        ),
        (
            ([1], []),
            "이 문서로 만든 시험지 1개도 같이 지워져요",
            {"questionSets": 1, "runs": 0},
        ),
        (
            ([], [run(2)]),
            "이 문서를 쓴 평가 1개도 같이 지워져요",
            {"questionSets": 0, "runs": 1},
        ),
    ],
)
def test_delete_asks_first_then_deletes(client, stored, deps, message, will):
    stored.deps = deps
    r = client.delete("/api/documents/7")
    assert r.status_code == 409
    assert r.json() == {
        "error": {"code": "delete_not_confirmed", "message": message},
        "willDelete": will,
    }
    assert stored.deleted == [] and files_left() == ["7.pdf"]
    assert client.delete("/api/documents/7?confirm=true").status_code == 204
    assert stored.deleted == [(7, deps[0], [x["id"] for x in deps[1]])]


@pytest.mark.parametrize("status", ["queued", "running"])
def test_delete_blocked_while_run_in_progress(client, stored, status):
    stored.deps = ([], [run(1), run(2, status)])
    r = client.delete("/api/documents/7?confirm=true")
    assert (r.status_code, error_code(r)) == (409, "run_in_progress")
    assert stored.deleted == [] and files_left() == ["7.pdf"]


def test_delete_stale_running_run_is_not_blocking(client, stored):
    stored.deps, stored.stale_runs = ([], [run(2, "running")]), {2}
    assert client.delete("/api/documents/7?confirm=true").status_code == 204


def test_delete_locked_by_worker_is_run_in_progress(client, stored):
    stored.deps = psycopg.errors.LockNotAvailable("x")
    r = client.delete("/api/documents/7?confirm=true")
    assert (r.status_code, error_code(r)) == (409, "run_in_progress")
    assert stored.pool.outcomes == ["rollback"]


def test_delete_db_error_keeps_file(client, stored, monkeypatch):
    def broken(*a):
        raise RuntimeError("secret-host")

    monkeypatch.setattr(documents_db, "delete_document", broken)
    r = client.delete("/api/documents/7")
    assert (r.status_code, error_code(r)) == (503, "db_unavailable")
    assert "secret-host" not in r.text
    assert stored.pool.outcomes == ["rollback"] and files_left() == ["7.pdf"]


def test_delete_unknown_404(client, db):
    r = client.delete("/api/documents/99")
    assert (r.status_code, error_code(r)) == (404, "document_not_found")
