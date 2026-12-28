"""시험지 올리기 · 질문 목록에 쓰는 SQL (docs/db.md question_set · question).

함수마다 연결(conn)을 받는다. 올리기는 라우터가 한 연결(= 한 트랜잭션) 안에서 부른다.
사람이 올린 시험지는 question_set_document에 적지 않는다 (data-format "문서 연결", 12/12).
"""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from server.question_file import Question


def lock_project(conn, project_id: int) -> bool:
    """프로젝트가 있으면 그 줄을 잠그고 True. 같은 이름 시험지가 동시에 두 번 들어가는 걸 막는다
    (question_set에 (project_id, name) UNIQUE가 없어서 서버가 확인한다)."""
    row = conn.execute(
        "SELECT id FROM marker.project WHERE id = %s FOR UPDATE", (project_id,)
    ).fetchone()
    return row is not None


def name_taken(conn, project_id: int, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM marker.question_set WHERE project_id = %s AND name = %s",
        (project_id, name),
    ).fetchone()
    return row is not None


def missing_chunks(conn, chunk_ids: list[str]) -> list[str]:
    """MARKER 조각(marker.chunk)에 없는 sourceChunkId (FK에 걸릴 것)."""
    if not chunk_ids:
        return []
    rows = conn.execute(
        "SELECT id FROM marker.chunk WHERE id = ANY(%s)", (chunk_ids,)
    ).fetchall()
    found = {r[0] for r in rows}
    return [c for c in dict.fromkeys(chunk_ids) if c not in found]


_INSERT_QUESTION = """
INSERT INTO marker.question
       (question_set_id, code, type, text, expected_answer, gold_facts,
        gold_source, gold_pages, source_chunk_id, media, clarify_with, clarify)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
"""


def _json(v):
    return None if v is None else Jsonb(v)


def insert_question_set(
    conn, project_id: int, name: str, split: str, questions: list[Question]
) -> int:
    """시험지 한 줄 + 질문 전부. 하나라도 실패하면 예외가 나고 호출한 쪽 트랜잭션이 통째로 되돌린다."""
    set_id = conn.execute(
        "INSERT INTO marker.question_set (project_id, name, split)"
        " VALUES (%s, %s, %s) RETURNING id",
        (project_id, name, split),
    ).fetchone()[0]
    with conn.cursor() as cur:
        cur.executemany(
            _INSERT_QUESTION,
            [
                (
                    set_id,
                    q.code,
                    q.type,
                    q.text,
                    q.expected_answer,
                    _json(q.gold_facts),
                    q.gold_source,
                    q.gold_pages,
                    q.source_chunk_id,
                    q.media,
                    q.clarify_with,
                    _json(q.clarify),
                )
                for q in questions
            ],
        )
    return set_id


def question_set_exists(conn, question_set_id: int) -> bool:
    row = conn.execute(
        "SELECT 1 FROM marker.question_set WHERE id = %s", (question_set_id,)
    ).fetchone()
    return row is not None


def questions(conn, question_set_id: int) -> list[dict]:
    """시험지 질문 전부 (올린 순서 = id 순서)."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        """
        SELECT code, type, text, expected_answer, gold_facts, gold_source, gold_pages,
               source_chunk_id, media, clarify_with, clarify
          FROM marker.question
         WHERE question_set_id = %s
         ORDER BY id
        """,
        (question_set_id,),
    ).fetchall()
