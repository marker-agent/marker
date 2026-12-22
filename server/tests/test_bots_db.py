"""bots_db SQL을 가짜 연결로 본다 (실제 DB 없이). SQL 모양 · 넘기는 값만 확인한다."""

from psycopg.types.json import Jsonb

from server import bots_db
from server.tests.test_runs_db import FakeConn


def test_create_project_on_conflict():
    conn = FakeConn(answers=[{"id": 1, "name": "p"}])
    assert bots_db.create_project(conn, "p") == {"id": 1, "name": "p"}
    sql, params = conn.calls[0]
    assert "ON CONFLICT (name) DO NOTHING RETURNING id, name" in sql
    assert params == ("p",)


def test_create_project_conflict_none():
    assert bots_db.create_project(FakeConn(answers=[None]), "p") is None


def test_project_exists():
    assert bots_db.project_exists(FakeConn(answers=[(1,)]), 1) is True
    assert bots_db.project_exists(FakeConn(answers=[None]), 1) is False


def test_create_bot_config_jsonb():
    conn = FakeConn(answers=[{"id": 3}])
    bots_db.create_bot(conn, 1, "b", "v1", "http://x", {"connector": "http"})
    sql, params = conn.calls[0]
    assert "INSERT INTO marker.bot (project_id, name, version, endpoint, config)" in sql
    assert "ON CONFLICT (project_id, name, version) DO NOTHING" in sql
    assert params[:4] == (1, "b", "v1", "http://x")
    assert isinstance(params[4], Jsonb) and params[4].obj == {"connector": "http"}


def test_list_bots_by_project():
    conn = FakeConn(answers=[[{"id": 1}]])
    assert bots_db.list_bots(conn, 7) == [{"id": 1}]
    sql, params = conn.calls[0]
    assert "WHERE project_id = %s ORDER BY id" in sql and params == (7,)
