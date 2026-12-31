"""runs_db SQL을 가짜 연결로 본다 (실제 DB 없이). SQL 모양 · 넘기는 값만 확인한다."""

from contextlib import contextmanager
from datetime import timedelta

from server import live, runs_db, tasks, worker
from server.runs_db import STALE_REASON, STALE_RUNNING_AFTER, PgStore


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        self.conn.calls.append((" ".join(sql.split()), params))
        self.conn.last = self.conn.answers.pop(0) if self.conn.answers else None
        return self

    def fetchone(self):
        return self.conn.last

    def fetchall(self):
        return self.conn.last or []


class FakeConn:
    def __init__(self, answers=None):
        self.calls = []
        self.answers = list(answers or [])
        self.last = None

    def execute(self, sql, params=None):
        return FakeCursor(self).execute(sql, params)

    def cursor(self, row_factory=None):
        return FakeCursor(self)


def store_for(conn):
    @contextmanager
    def connect():
        yield conn

    return PgStore(connect)


def test_start_restamps_started_at():
    conn = FakeConn(
        [
            {"id": 3, "bot_id": 2, "question_set_id": 1},
            {"id": 7},
            {"name": "b", "version": "v1", "endpoint": "http://x", "config": {}},
            {"name": "set"},
            [],
        ]
    )
    job = store_for(conn).start(3)
    assert job.run_id == 3 and job.judge_run_id == 7
    run_sql, jr_sql = conn.calls[0][0], conn.calls[1][0]
    assert "SET status = 'running', started_at = now()" in run_sql
    assert "status = 'queued'" in run_sql  # 큐에 있는 것만 집는다
    assert "SET status = 'running', started_at = now()" in jr_sql


def test_start_skips_not_queued():
    conn = FakeConn([None])
    assert store_for(conn).start(3) is None
    assert len(conn.calls) == 1


def test_mark_failed_writes_reason_to_config():
    conn = FakeConn()
    runs_db.mark_failed(conn, 3, "bot_config_env_not_allowed")
    sql, params = conn.calls[1]
    assert "config = config ||" in sql
    assert params[0].obj == {"fail_reason": "bot_config_env_not_allowed"}
    assert params[1] == 3


def test_fail_stale_runs_updates_old_running_and_judge_runs():
    conn = FakeConn([[(3,), (5,)]])
    assert runs_db.fail_stale_runs(conn) == [3, 5]
    run_sql, run_params = conn.calls[0]
    assert "status = 'running' AND started_at < now() -" in run_sql
    assert run_params == (STALE_RUNNING_AFTER, None, None)
    jr_sql, jr_params = conn.calls[1]
    assert "judge_run SET status = 'failed'" in jr_sql
    assert jr_params[0].obj == {"fail_reason": STALE_REASON}
    assert jr_params[1] == [3, 5]


def test_fail_stale_runs_one_run_nothing_stale():
    conn = FakeConn([[]])
    assert runs_db.fail_stale_runs(conn, 9) == []
    assert conn.calls[0][1] == (STALE_RUNNING_AFTER, 9, 9)
    assert len(conn.calls) == 1  # judge_run은 안 건드림


def test_time_limits_fire_in_order():
    """스스로 멈춤(2시간) → RQ 안전장치 → 죽은 평가 정리. RQ는 제한보다 1분 뒤에 프로세스를 끊는다."""
    assert live.TIME_LIMIT == timedelta(hours=2)
    assert live.TIME_LIMIT < worker.EVALUATION_TIMEOUT
    assert worker.EVALUATION_TIMEOUT + timedelta(minutes=2) < STALE_RUNNING_AFTER


def test_fail_stale_on_start_cleans_stale(monkeypatch):
    seen = []

    class Store:
        def __init__(self, connect):
            pass

        def fail_stale(self):
            seen.append(1)
            return [4]

    monkeypatch.setattr(tasks, "PgStore", Store)
    tasks.fail_stale_on_start()
    assert seen == [1]


def test_fail_stale_on_start_survives_db_down(monkeypatch, caplog):
    class Store:
        def __init__(self, connect):
            pass

        def fail_stale(self):
            raise OSError("connect to secret-host failed")

    monkeypatch.setattr(tasks, "PgStore", Store)
    tasks.fail_stale_on_start()  # 에러가 밖으로 안 나감
    assert "secret-host" not in caplog.text
