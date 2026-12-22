"""question_sets_db SQL을 가짜 연결로 본다 (실제 DB 없이). SQL 모양 · 넘기는 값만 확인한다."""

import pytest
from psycopg.types.json import Jsonb

from server import question_sets_db
from server.question_file import Question
from server.tests.test_runs_db import FakeConn


class ManyCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def executemany(self, sql, rows):
        if self.conn.fail_many:
            raise RuntimeError("CHECK 위반")
        self.conn.many.append((" ".join(sql.split()), rows))


class InsertConn(FakeConn):
    def __init__(self, answers=None, fail_many=False):
        super().__init__(answers)
        self.many = []
        self.fail_many = fail_many

    def cursor(self, row_factory=None):
        return ManyCursor(self)


def test_insert_question_set_maps_columns():
    conn = InsertConn([(9,)])
    qs = [
        Question(
            code="Q-2",
            text="중도해지?",
            type="ambiguous",
            expected_answer="2%",
            gold_facts=[{"text": "2%", "required": True}],
            gold_pages=[3],
            clarify={"botShouldAsk": "상품", "branches": []},
        ),
        Question(code="Q-3", text="외계인?", type="trap"),
    ]
    assert question_sets_db.insert_question_set(conn, 1, "fin", "tune", qs) == 9
    set_sql, set_params = conn.calls[0]
    assert "INSERT INTO marker.question_set (project_id, name, split)" in set_sql
    assert set_params == (1, "fin", "tune")
    sql, rows = conn.many[0]
    assert "gold_facts" in sql and "clarify_with" in sql
    first = rows[0]
    assert first[:5] == (9, "Q-2", "ambiguous", "중도해지?", "2%")
    assert isinstance(first[5], Jsonb) and first[5].obj == [
        {"text": "2%", "required": True}
    ]
    assert first[7] == [3] and isinstance(first[11], Jsonb)
    assert rows[1][5] is None and rows[1][11] is None  # 없으면 JSON null이 아니라 NULL


def test_insert_failure_raises():
    # 예외가 그대로 올라가야 라우터의 연결 블록이 트랜잭션을 되돌린다
    conn = InsertConn([(9,)], fail_many=True)
    with pytest.raises(RuntimeError):
        question_sets_db.insert_question_set(
            conn, 1, "fin", "tune", [Question(code="a", text="b")]
        )


def test_lock_project_locks_row():
    conn = FakeConn([(1,)])
    assert question_sets_db.lock_project(conn, 1) is True
    assert "FOR UPDATE" in conn.calls[0][0]
    assert question_sets_db.lock_project(FakeConn([None]), 2) is False


def test_missing_chunks():
    conn = FakeConn([[("c1",)]])
    assert question_sets_db.missing_chunks(conn, ["c1", "c2", "c2"]) == ["c2"]
    assert question_sets_db.missing_chunks(FakeConn(), []) == []
