"""문서 올리기 · 목록 · 지우기 · 처리에 쓰는 SQL (docs/db.md document · chunk · chunk_embedding).

함수마다 연결(conn)을 받는다. 트랜잭션은 부른 쪽이 정한다. 작업자는 PgDocumentStore를 쓴다.
"""

from __future__ import annotations

from datetime import timedelta

import psycopg
from psycopg.rows import dict_row

# running인 채로 이보다 오래 지나면 작업자가 죽은 것으로 본다 (worker.JOB_TIMEOUT 2시간보다 길게)
STALE_RUNNING_AFTER = timedelta(hours=2, minutes=10)
STALE_REASON = "stale_running"

# ---------- 목록 · 상태 ----------

_SELECT = """
SELECT d.id, d.filename, d.pages, d.status,
       (SELECT count(*) FROM marker.chunk c WHERE c.document_id = d.id) AS chunks,
       (SELECT count(*) FROM marker.chunk c
         WHERE c.document_id = d.id
           AND EXISTS (SELECT 1 FROM marker.chunk_embedding e
                        WHERE e.chunk_id = c.id)) AS chunks_done
  FROM marker.document d
"""


def list_documents(conn, project_id: int) -> list[dict]:
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        _SELECT + " WHERE d.project_id = %s ORDER BY d.id", (project_id,)
    ).fetchall()


def get_document(conn, document_id: int) -> dict | None:
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(_SELECT + " WHERE d.id = %s", (document_id,)).fetchone()


def fail_stale(
    conn, *, project_id: int | None = None, document_id: int | None = None
) -> list[int]:
    """running인 채로 오래된 문서를 failed로. 바꾼 문서 id들. 조건을 안 주면 전부 본다."""
    rows = conn.execute(
        "UPDATE marker.document SET status = 'failed', fail_reason = %s "
        "WHERE status = 'running' AND started_at < now() - %s "
        "AND (%s::bigint IS NULL OR project_id = %s) "
        "AND (%s::bigint IS NULL OR id = %s) RETURNING id",
        (
            STALE_REASON,
            STALE_RUNNING_AFTER,
            project_id,
            project_id,
            document_id,
            document_id,
        ),
    ).fetchall()
    return [r[0] for r in rows]


# ---------- 올리기 ----------


def create_document(
    conn, project_id: int, filename: str, content_hash: str
) -> int | None:
    """queued 문서 한 줄. 이 프로젝트에 같은 내용의 공통 문서가 있으면 None."""
    row = conn.execute(
        "INSERT INTO marker.document "
        "(project_id, filename, source_type, content_hash, status) "
        "VALUES (%s, %s, 'upload', %s, 'queued') "
        "ON CONFLICT (project_id, bot_id, content_hash) DO NOTHING RETURNING id",
        (project_id, filename, content_hash),
    ).fetchone()
    return row[0] if row else None


def requeue_failed(
    conn, project_id: int, filename: str, content_hash: str
) -> int | None:
    """같은 내용의 문서가 failed면 처음부터 다시 처리하게 되돌린다. failed가 아니면 None."""
    row = conn.execute(
        "UPDATE marker.document SET status = 'queued', filename = %s, pages = NULL, "
        "parse_method = NULL, fail_reason = NULL, started_at = NULL "
        "WHERE project_id = %s AND bot_id IS NULL AND content_hash = %s "
        "AND status = 'failed' RETURNING id",
        (filename, project_id, content_hash),
    ).fetchone()
    if row is None:
        return None
    conn.execute("DELETE FROM marker.chunk WHERE document_id = %s", (row[0],))
    return row[0]


def mark_failed(conn, document_id: int, reason: str) -> None:
    """처리 중(queued · running)인 문서를 failed로. reason에 에러 원문 · 경로를 넣지 않는다."""
    conn.execute(
        "UPDATE marker.document SET status = 'failed', fail_reason = %s "
        "WHERE id = %s AND status IN ('queued', 'running')",
        (reason[:100], document_id),
    )


# ---------- 지우기 (순서는 sql/006_run_document.sql 끝) ----------


def lock_document(conn, document_id: int) -> bool:
    """문서 줄을 잠근다. 지우는 동안 새 평가 · 시험지가 이 문서에 이어지지 않는다."""
    row = conn.execute(
        "SELECT id FROM marker.document WHERE id = %s FOR UPDATE", (document_id,)
    ).fetchone()
    return row is not None


def find_dependents(conn, document_id: int) -> tuple[list[int], list[dict]]:
    """같이 지울 (시험지 id들, 평가 [{id, status}]).

    시험지는 이 문서로 만든 것만, 평가는 그 시험지의 평가 + 이 문서를 쓴 평가.
    NOWAIT라 평가를 만들거나 저장하는 중이면 기다리지 않고 LockNotAvailable이 난다
    (기다리면 결과를 저장하는 작업자와 서로 물려서 그 저장이 깨질 수 있다).
    """
    set_ids = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM marker.question_set WHERE id IN "
            "(SELECT question_set_id FROM marker.question_set_document "
            "  WHERE document_id = %s) ORDER BY id FOR UPDATE NOWAIT",
            (document_id,),
        ).fetchall()
    ]
    cur = conn.cursor(row_factory=dict_row)
    runs = cur.execute(
        "SELECT id, status FROM marker.run WHERE question_set_id = ANY(%s) OR id IN "
        "(SELECT run_id FROM marker.run_document WHERE document_id = %s) "
        "ORDER BY id FOR UPDATE NOWAIT",
        (set_ids, document_id),
    ).fetchall()
    return set_ids, runs


def delete_document(
    conn, document_id: int, set_ids: list[int], run_ids: list[int]
) -> None:
    """평가 → 시험지 → 문서 순서로 지운다. 한 트랜잭션 안에서 부른다."""
    if run_ids:
        conn.execute(
            "DELETE FROM marker.label WHERE turn_id IN "
            "(SELECT id FROM marker.turn WHERE run_id = ANY(%s))",
            (run_ids,),
        )
        # verdict는 judge_run, turn_source는 turn, run_document는 run을 따라 지워진다
        conn.execute("DELETE FROM marker.judge_run WHERE run_id = ANY(%s)", (run_ids,))
        conn.execute("DELETE FROM marker.turn WHERE run_id = ANY(%s)", (run_ids,))
        conn.execute("DELETE FROM marker.run WHERE id = ANY(%s)", (run_ids,))
    if set_ids:
        conn.execute(
            "DELETE FROM marker.question WHERE question_set_id = ANY(%s)", (set_ids,)
        )
        conn.execute("DELETE FROM marker.question_set WHERE id = ANY(%s)", (set_ids,))
    # chunk · chunk_embedding은 문서를 따라 지워지고, 다른 데서 가리키던 칸은 NULL이 된다
    conn.execute("DELETE FROM marker.document WHERE id = %s", (document_id,))


# ---------- 작업자 (server/documents.py의 store) ----------


_NO_VECTOR = (
    "NOT EXISTS (SELECT 1 FROM marker.chunk_embedding e "
    "WHERE e.chunk_id = c.id AND e.embed_model = %s)"
)


class PgDocumentStore:
    """documents.process가 쓰는 DB 저장. 부를 때마다 새 연결을 열고 바로 커밋한다 (진행이 보이게).

    save_*와 finish는 문서가 그사이 지워졌거나 맞는 상태가 아니면 False를 돌려준다.
    """

    def __init__(self, connect):
        self._connect = connect  # () -> psycopg 연결 (with로 닫힘 · 커밋)

    def start(self, document_id: int) -> bool:
        """queued인 문서만 running으로 집는다."""
        with self._connect() as conn:
            row = conn.execute(
                "UPDATE marker.document SET status = 'running', started_at = now(), "
                "fail_reason = NULL WHERE id = %s AND status = 'queued' RETURNING id",
                (document_id,),
            ).fetchone()
        return row is not None

    def save_chunks(
        self, document_id: int, pages: int, parse_method: str, chunks: list[dict]
    ) -> bool:
        """쪽 수 · 읽은 방법 · 조각 본문을 한 트랜잭션으로."""
        with self._connect() as conn:
            row = conn.execute(
                "UPDATE marker.document SET pages = %s, parse_method = %s "
                "WHERE id = %s AND status = 'running' RETURNING id",
                (pages, parse_method, document_id),
            ).fetchone()
            if row is None:
                return False
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO marker.chunk "
                    "(id, document_id, page, paragraph, content, chunk_version) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    [
                        (
                            c["id"],
                            document_id,
                            c["page"],
                            c["order"],
                            c["text"],
                            c["version"],
                        )
                        for c in chunks
                    ],
                )
        return True

    def documents_without_vector(self, model: str) -> list[int]:
        """done인데 이 모델의 벡터가 없는 조각이 있는 문서 id들."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT d.id FROM marker.document d "
                "WHERE d.status = 'done' AND EXISTS ("
                f"SELECT 1 FROM marker.chunk c WHERE c.document_id = d.id AND {_NO_VECTOR}"
                ") ORDER BY d.id",
                (model,),
            ).fetchall()
        return [r[0] for r in rows]

    def chunks_without_vector(
        self, document_id: int, model: str
    ) -> list[tuple[str, str]]:
        """done인 문서에서 이 모델의 벡터가 없는 조각 [(chunk_id, 본문)]."""
        with self._connect() as conn:
            return conn.execute(
                "SELECT c.id, c.content FROM marker.chunk c "
                "JOIN marker.document d ON d.id = c.document_id "
                f"WHERE d.id = %s AND d.status = 'done' AND {_NO_VECTOR} "
                "ORDER BY c.page, c.paragraph",
                (document_id, model),
            ).fetchall()

    def save_vectors(
        self, document_id: int, model: str, vectors: list[tuple[str, list[float]]]
    ) -> bool:
        """조각 묶음 하나의 임베딩 [(chunk_id, 벡터)]. 이미 있는 벡터는 그대로 둔다."""
        try:
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT id FROM marker.document "
                    "WHERE id = %s AND status = 'done' FOR SHARE",
                    (document_id,),
                ).fetchone()
                if row is None:
                    return False
                with conn.cursor() as cur:
                    cur.executemany(
                        "INSERT INTO marker.chunk_embedding "
                        "(chunk_id, embed_model, embedding) VALUES (%s, %s, %s::vector) "
                        "ON CONFLICT (chunk_id, embed_model) DO NOTHING",
                        [(cid, model, _vector(v)) for cid, v in vectors],
                    )
        except psycopg.errors.ForeignKeyViolation:  # 그사이 조각이 지워짐
            return False
        return True

    def finish(self, document_id: int) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "UPDATE marker.document SET status = 'done' "
                "WHERE id = %s AND status = 'running' RETURNING id",
                (document_id,),
            ).fetchone()
        return row is not None

    def fail(self, document_id: int, reason: str) -> None:
        with self._connect() as conn:
            mark_failed(conn, document_id, reason)

    def fail_stale(self) -> list[int]:
        with self._connect() as conn:
            return fail_stale(conn)


def _vector(v) -> str:
    """pgvector가 읽는 글 모양 [0.1,0.2]."""
    return "[" + ",".join(repr(float(x)) for x in v) + "]"
