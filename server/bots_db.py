"""프로젝트 · 봇 등록에 쓰는 SQL (docs/db.md project · bot).

함수마다 연결(conn)을 받는다. 트랜잭션은 부른 쪽이 정한다.
같은 이름이 있으면 INSERT … ON CONFLICT DO NOTHING이라 None을 돌려준다 (라우트가 409로).
"""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

_BOT_COLS = "id, project_id, name, version, endpoint, config"


def create_project(conn, name: str) -> dict | None:
    """만든 줄 {id, name}. 같은 이름이 있으면 None."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "INSERT INTO marker.project (name) VALUES (%s) "
        "ON CONFLICT (name) DO NOTHING RETURNING id, name",
        (name,),
    ).fetchone()


def list_projects(conn) -> list[dict]:
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute("SELECT id, name FROM marker.project ORDER BY id").fetchall()


def project_exists(conn, project_id: int) -> bool:
    row = conn.execute(
        "SELECT 1 FROM marker.project WHERE id = %s", (project_id,)
    ).fetchone()
    return row is not None


def create_bot(
    conn,
    project_id: int,
    name: str,
    version: str,
    endpoint: str | None,
    config: dict,
) -> dict | None:
    """만든 bot 줄. 같은 프로젝트 · 이름 · 버전이 있으면 None."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "INSERT INTO marker.bot (project_id, name, version, endpoint, config) "
        "VALUES (%s, %s, %s, %s, %s) "
        f"ON CONFLICT (project_id, name, version) DO NOTHING RETURNING {_BOT_COLS}",
        (project_id, name, version, endpoint, Jsonb(config)),
    ).fetchone()


def list_bots(conn, project_id: int) -> list[dict]:
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        f"SELECT {_BOT_COLS} FROM marker.bot WHERE project_id = %s ORDER BY id",
        (project_id,),
    ).fetchall()
