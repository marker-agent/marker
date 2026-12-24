"""문서 올리기 · 목록 · 상태 · 지우기 (docs/api.md "문서 목록" · "문서 지우기").

- POST /api/projects/{projectId}/documents (multipart/form-data, 폼 칸 file) → 202 문서 한 줄
  PDF만 받는다. queued로 만들고 문서 큐에 넣는다. 읽기 · 자르기 · 임베딩은 작업자가 한다.
  같은 내용이 이미 있으면 409, 있는데 failed면 그 문서를 처음부터 다시 처리한다.
- GET /api/projects/{projectId}/documents → 문서 목록
- GET /api/documents/{documentId} → 목록의 한 줄과 같은 칸
- DELETE /api/documents/{documentId}?confirm=true → 204. 이 문서로 만든 시험지 · 쓴 평가까지 지운다

URL로 올리기는 아직 없다 (내부망 주소 막기 #275가 먼저).
"""

import hashlib
import logging
import os
import re
import tempfile
from pathlib import Path

import psycopg
from fastapi import APIRouter, Depends, File, Response, UploadFile
from fastapi.responses import JSONResponse
from psycopg_pool import ConnectionPool

from server import bots_db, documents, documents_db, runs_db
from server.db import get_pool
from server.routes.runs import DB_TIMEOUT, db_down, error
from server.worker import enqueue_document

router = APIRouter(tags=["documents"])
log = logging.getLogger(__name__)

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_FILENAME = 500  # document.filename VARCHAR(500)
_READ_SIZE = 1024 * 1024
PDF_MARK = b"%PDF-"  # 규격상 파일 앞 1024바이트 안에 있다


class _BadUpload(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(code)
        self.code, self.message = code, message


def _clean_name(raw: str | None) -> str:
    """경로 · 제어 글자를 뺀 파일 이름."""
    name = re.sub(r"[\x00-\x1f\x7f]", "", re.split(r"[\\/]", raw or "")[-1]).strip()
    if not name or len(name) > MAX_FILENAME:
        raise _BadUpload(
            "invalid_request", f"파일 이름은 1~{MAX_FILENAME}자로 적어 주세요"
        )
    if not name.lower().endswith(".pdf"):
        raise _BadUpload("unsupported_file_type", "PDF 파일만 올릴 수 있어요")
    return name


def _save_temp(upload: UploadFile) -> tuple[Path, str]:
    """크기 · 종류를 보면서 임시 파일로 옮긴다. (임시 파일, sha256)."""
    documents.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    fd, tmp = tempfile.mkstemp(dir=documents.UPLOAD_DIR, suffix=".part")
    path = Path(tmp)
    try:
        with os.fdopen(fd, "wb") as out:
            while data := upload.file.read(_READ_SIZE):
                if size == 0 and PDF_MARK not in data[:1024]:
                    raise _BadUpload(
                        "unsupported_file_type", "PDF 파일만 올릴 수 있어요"
                    )
                size += len(data)
                if size > MAX_FILE_BYTES:
                    raise _BadUpload(
                        "file_too_large",
                        f"파일이 너무 커요 ({MAX_FILE_BYTES // (1024 * 1024)}MB까지)",
                    )
                digest.update(data)
                out.write(data)
        if size == 0:
            raise _BadUpload("invalid_request", "빈 파일이에요")
        path.chmod(0o644)  # mkstemp는 600이라 다른 계정으로 도는 작업자가 못 읽는다
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path, digest.hexdigest()


def _storage_down(e: Exception) -> JSONResponse:
    log.warning("문서 파일 저장 실패: %s", type(e).__name__)
    return error(503, "storage_unavailable", "문서 파일을 저장하지 못했어요")


@router.post("/projects/{project_id}/documents", status_code=202)
def upload_document(
    project_id: int,
    file: UploadFile = File(...),
    pool: ConnectionPool | None = Depends(get_pool),
):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        filename = _clean_name(file.filename)
        tmp, content_hash = _save_temp(file)
    except _BadUpload as e:
        return error(400, e.code, e.message)
    except OSError as e:
        return _storage_down(e)
    try:
        return _store_and_enqueue(pool, project_id, filename, tmp, content_hash)
    finally:
        tmp.unlink(missing_ok=True)  # 제자리로 옮겼으면 이미 없다


class _StorageError(Exception):
    pass


def _store_and_enqueue(pool, project_id, filename, tmp, content_hash):
    placed = None  # 새 문서의 파일. DB가 되돌려지면 같이 지운다
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not bots_db.project_exists(conn, project_id):
                return error(404, "project_not_found", "프로젝트를 찾지 못했어요")
            document_id = documents_db.create_document(
                conn, project_id, filename, content_hash
            )
            is_new = document_id is not None
            if not is_new:
                document_id = documents_db.requeue_failed(
                    conn, project_id, filename, content_hash
                )
            if document_id is None:
                return error(
                    409, "document_already_exists", "같은 문서가 이미 올라와 있어요"
                )
            # 커밋 전에 옮겨서, 파일을 못 두면 DB 줄도 남지 않게 한다
            try:
                os.replace(tmp, documents.file_path(document_id))
            except OSError as e:
                raise _StorageError from e
            if is_new:
                placed = documents.file_path(document_id)
    except _StorageError as e:
        return _storage_down(e.__cause__)
    except Exception as e:
        if placed is not None:
            _remove_file(placed)
        return db_down(e)

    try:
        enqueue_document(document_id)
    except Exception as e:
        log.warning("문서 작업 넘기기 실패: %s", type(e).__name__)
        try:
            with pool.connection(timeout=DB_TIMEOUT) as conn:
                documents_db.mark_failed(conn, document_id, "queue_unavailable")
        except Exception as e2:
            log.warning("실패 상태 저장 실패: %s", type(e2).__name__)
        return error(503, "queue_unavailable", "작업 큐에 연결하지 못했어요")
    return {
        "documentId": document_id,
        "filename": filename,
        "pages": None,
        "status": "queued",
        "chunks": None,
        "chunksDone": 0,
    }


def _remove_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError as e:
        log.warning("문서 파일 지우기 실패: %s", type(e).__name__)


def _document_out(row: dict) -> dict:
    read = row["pages"] is not None  # 아직 글자를 읽는 중이면 pages · chunks가 null
    return {
        "documentId": row["id"],
        "filename": row["filename"],
        "pages": row["pages"],
        "status": row["status"],
        "chunks": row["chunks"] if read else None,
        "chunksDone": row["chunks_done"],
    }


@router.get("/projects/{project_id}/documents")
def list_documents(project_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not bots_db.project_exists(conn, project_id):
                return error(404, "project_not_found", "프로젝트를 찾지 못했어요")
            documents_db.fail_stale(conn, project_id=project_id)
            rows = documents_db.list_documents(conn, project_id)
    except Exception as e:
        return db_down(e)
    return [_document_out(r) for r in rows]


@router.get("/documents/{document_id}")
def get_document(document_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            documents_db.fail_stale(conn, document_id=document_id)
            row = documents_db.get_document(conn, document_id)
    except Exception as e:
        return db_down(e)
    if row is None:
        return error(404, "document_not_found", "문서를 찾지 못했어요")
    return _document_out(row)


def _in_progress() -> JSONResponse:
    return error(
        409,
        "run_in_progress",
        "이 문서를 쓰는 평가가 돌아가는 중이에요. 끝난 뒤에 지울 수 있어요",
    )


def _will_delete(sets: int, runs: int) -> str:
    if not sets:
        return f"이 문서를 쓴 평가 {runs}개도 같이 지워져요"
    also = f"와 평가 {runs}개" if runs else ""
    return f"이 문서로 만든 시험지 {sets}개{also}도 같이 지워져요"


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(
    document_id: int,
    confirm: bool = False,
    pool: ConnectionPool | None = Depends(get_pool),
):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        # 연결 하나 = 트랜잭션 하나. 중간에 실패하면 전부 되돌아간다
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not documents_db.lock_document(conn, document_id):
                return error(404, "document_not_found", "문서를 찾지 못했어요")
            set_ids, runs = documents_db.find_dependents(conn, document_id)
            for run in runs:
                # 작업자가 죽어 running으로 남은 평가 때문에 영영 못 지우는 일을 막는다
                if run["status"] == "running" and runs_db.fail_stale_runs(
                    conn, run["id"]
                ):
                    run["status"] = "failed"
            if any(r["status"] in ("queued", "running") for r in runs):
                return _in_progress()
            if (set_ids or runs) and not confirm:
                return JSONResponse(
                    status_code=409,
                    content={
                        "error": {
                            "code": "delete_not_confirmed",
                            "message": _will_delete(len(set_ids), len(runs)),
                        },
                        "willDelete": {
                            "questionSets": len(set_ids),
                            "runs": len(runs),
                        },
                    },
                )
            documents_db.delete_document(
                conn, document_id, set_ids, [r["id"] for r in runs]
            )
    except psycopg.errors.LockNotAvailable:
        return _in_progress()
    except Exception as e:
        return db_down(e)
    _remove_file(documents.file_path(document_id))
    return Response(status_code=204)
