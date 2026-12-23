"""시험지 올리기 · 질문 목록 (docs/api.md "시험지 올리기", A 목록).

- POST /api/projects/{projectId}/question-sets (multipart/form-data) → 201 {questionSetId, name, total, withAnswer}
  폼 칸: name(필수) · split(tune · test, 기본 tune) · file(시험지 JSONL, 필수) · keyFile(2주차 열쇠 JSONL, 선택)
  1주차 파일은 file 하나, 2주차는 file(_튜닝40) + keyFile(_열쇠40)을 id로 합친다 (server/question_file.py).
  시험지와 질문은 한 트랜잭션으로 넣는다. 하나라도 틀리면 아무것도 안 들어간다.
- GET /api/question-sets/{questionSetId}/questions → 질문 목록 (정답은 expectedAnswer)

사람이 올린 시험지는 문서와 잇지 않는다 (question_set_document는 질문 만들기에서만, 12/12).
"""

import psycopg
from fastapi import APIRouter, Depends, File, Form, UploadFile
from psycopg_pool import ConnectionPool

from server import question_sets_db
from server.db import get_pool
from server.question_file import BadQuestionFile, parse
from server.routes.runs import DB_TIMEOUT, db_down, error

router = APIRouter(tags=["question-sets"])

MAX_FILE_BYTES = 5 * 1024 * 1024  # 파일 하나 상한. 40문항 시험지가 약 30KB
MAX_NAME = 100  # question_set.name VARCHAR(100)
SPLITS = ("tune", "test")


async def _read_limited(upload: UploadFile, label: str) -> bytes:
    data = await upload.read(MAX_FILE_BYTES + 1)
    if len(data) > MAX_FILE_BYTES:
        raise BadQuestionFile(
            "file_too_large",
            f"{label} 파일이 너무 커요 ({MAX_FILE_BYTES // (1024 * 1024)}MB까지)",
        )
    return data


def _bad_row(e: psycopg.Error):
    """DB가 질문 줄을 거절함(CHECK · 무결성 · 값 모양). 연결 문제가 아니라 파일 문제라 400.
    message에는 걸린 칸 · 규칙 이름만 넣는다 (에러 원문 · 값은 넣지 않음, #202)."""
    diag = e.diag
    where = diag.column_name or diag.constraint_name
    detail = f" ({where})" if where else ""
    return error(400, "invalid_question", f"DB 규칙에 맞지 않는 질문이 있어요{detail}")


@router.post("/projects/{project_id}/question-sets", status_code=201)
async def upload_question_set(
    project_id: int,
    name: str = Form(...),
    split: str = Form("tune"),
    file: UploadFile = File(...),
    keyFile: UploadFile | None = File(None),  # 폼 칸 이름은 camelCase
    pool: ConnectionPool | None = Depends(get_pool),
):
    name = name.strip()
    if not name or len(name) > MAX_NAME:
        return error(
            400, "invalid_request", f"시험지 이름은 1~{MAX_NAME}자로 적어 주세요"
        )
    if split not in SPLITS:
        return error(400, "invalid_request", "split은 tune · test 중 하나예요")
    try:
        sheet = await _read_limited(file, "시험지")
        key = await _read_limited(keyFile, "열쇠") if keyFile is not None else None
        questions = parse(sheet, key)
    except BadQuestionFile as e:
        return error(400, e.code, e.message)

    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    chunk_ids = [q.source_chunk_id for q in questions if q.source_chunk_id]
    try:
        # 연결 하나 = 트랜잭션 하나. 블록 안에서 예외가 나면 풀이 되돌리고, 끝나면 커밋한다.
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not question_sets_db.lock_project(conn, project_id):
                return error(404, "project_not_found", "프로젝트를 찾지 못했어요")
            if question_sets_db.name_taken(conn, project_id, name):
                return error(
                    409,
                    "question_set_name_taken",
                    "이 프로젝트에 같은 이름의 시험지가 이미 있어요",
                )
            missing = question_sets_db.missing_chunks(conn, chunk_ids)
            if missing:
                return error(
                    400,
                    "source_chunk_not_found",
                    "sourceChunkId가 MARKER 문서 조각에 없어요: "
                    + ", ".join(missing[:5]),
                )
            set_id = question_sets_db.insert_question_set(
                conn, project_id, name, split, questions
            )
    # 블록을 나오면서 풀이 이미 되돌렸다. DB가 줄을 거절한 것만 400, 나머지는 연결 문제로 503
    except (psycopg.IntegrityError, psycopg.DataError) as e:
        return _bad_row(e)
    except Exception as e:
        return db_down(e)
    return {
        "questionSetId": set_id,
        "name": name,
        "total": len(questions),
        "withAnswer": sum(1 for q in questions if q.expected_answer is not None),
    }


def _question_out(row: dict) -> dict:
    return {
        "questionId": row["code"],
        "type": row["type"],
        "text": row["text"],
        "expectedAnswer": row["expected_answer"],
        "goldFacts": row["gold_facts"],
        "goldSource": row["gold_source"],
        "goldPages": row["gold_pages"],
        "sourceChunkId": row["source_chunk_id"],
        "media": row["media"],
        "clarifyWith": row["clarify_with"],
        "clarify": row["clarify"],
    }


@router.get("/question-sets/{question_set_id}/questions")
def list_questions(
    question_set_id: int, pool: ConnectionPool | None = Depends(get_pool)
):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not question_sets_db.question_set_exists(conn, question_set_id):
                return error(404, "question_set_not_found", "시험지를 찾지 못했어요")
            rows = question_sets_db.questions(conn, question_set_id)
    except Exception as e:
        return db_down(e)
    return [_question_out(r) for r in rows]
