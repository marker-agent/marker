"""평가(run) · 채점(judge_run)에 쓰는 SQL. 라우트(API)와 작업자가 같이 쓴다.

함수마다 연결(conn)을 받는다. 트랜잭션은 부른 쪽이 정한다.
"""

from __future__ import annotations

from datetime import timedelta

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from server.evaluation import Job, Results

# running인 채로 이보다 오래 지나면 작업자가 죽은 것으로 보고 failed로 바꾼다
STALE_RUNNING_AFTER = timedelta(hours=2)
STALE_REASON = "stale_running"  # judge_run.config.fail_reason에 적는 값

# ---------- API (POST /api/runs · GET /api/runs/{runId}) ----------


def find_bot(conn, bot_id: int) -> dict | None:
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "SELECT id, project_id, name, version, endpoint, config "
        "FROM marker.bot WHERE id = %s",
        (bot_id,),
    ).fetchone()


def find_question_set(conn, question_set_id: int) -> dict | None:
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "SELECT id, project_id FROM marker.question_set WHERE id = %s",
        (question_set_id,),
    ).fetchone()


def create_run(
    conn, bot_id: int, question_set_id: int, marker_version: str
) -> tuple[int, int]:
    """run · judge_run을 queued로 만든다. (run_id, judge_run_id)."""
    run_id = conn.execute(
        "INSERT INTO marker.run (bot_id, question_set_id, status) "
        "VALUES (%s, %s, 'queued') RETURNING id",
        (bot_id, question_set_id),
    ).fetchone()[0]
    judge_run_id = conn.execute(
        "INSERT INTO marker.judge_run (run_id, marker_version, config, status) "
        "VALUES (%s, %s, %s, 'queued') RETURNING id",
        (run_id, marker_version, Jsonb({})),
    ).fetchone()[0]
    return run_id, judge_run_id


def mark_failed(conn, run_id: int, reason: str | None = None) -> None:
    """run과 그 채점들을 failed로 (끝난 시각도 적음).

    실패 이유는 run에 칸이 없어서 judge_run.config의 fail_reason에 짧게 적는다 (표 구조는 안 바꿈).
    reason에는 에러 원문 · 접속 정보를 넣지 않는다.
    """
    conn.execute(
        "UPDATE marker.run SET status = 'failed', finished_at = now() WHERE id = %s",
        (run_id,),
    )
    conn.execute(
        "UPDATE marker.judge_run SET status = 'failed', finished_at = now(), "
        "config = config || %s "
        "WHERE run_id = %s AND status IN ('queued', 'running')",
        (Jsonb({"fail_reason": reason} if reason else {}), run_id),
    )


def fail_stale_runs(conn, run_id: int | None = None) -> list[int]:
    """running인 채로 STALE_RUNNING_AFTER보다 오래된 run(과 그 채점)을 failed로. 바꾼 run id들.

    작업자가 죽거나 꺼져서 끝을 못 적은 평가를 정리한다. run_id를 주면 그 평가 하나만 본다.
    """
    rows = conn.execute(
        "UPDATE marker.run SET status = 'failed', finished_at = now() "
        "WHERE status = 'running' AND started_at < now() - %s "
        "AND (%s::bigint IS NULL OR id = %s) RETURNING id",
        (STALE_RUNNING_AFTER, run_id, run_id),
    ).fetchall()
    ids = [r[0] for r in rows]
    if ids:
        conn.execute(
            "UPDATE marker.judge_run SET status = 'failed', finished_at = now(), "
            "config = config || %s "
            "WHERE run_id = ANY(%s) AND status IN ('queued', 'running')",
            (Jsonb({"fail_reason": STALE_REASON}), ids),
        )
    return ids


def run_progress(conn, run_id: int) -> dict | None:
    """GET /api/runs/{runId}의 숫자. judged는 평가를 시작할 때 만든 채점(첫 judge_run)의 판정 수."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        """
        SELECT r.id AS run_id, r.status, r.started_at, r.finished_at,
               jr.id AS judge_run_id,
               (SELECT count(*) FROM marker.question q
                 WHERE q.question_set_id = r.question_set_id) AS total,
               (SELECT count(*) FROM marker.turn t
                 WHERE t.run_id = r.id AND t.seq = 1) AS answered,
               (SELECT count(*) FROM marker.verdict v
                 WHERE v.judge_run_id = jr.id) AS judged
          FROM marker.run r
          LEFT JOIN LATERAL (
                SELECT id FROM marker.judge_run
                 WHERE run_id = r.id ORDER BY id LIMIT 1) jr ON true
         WHERE r.id = %s
        """,
        (run_id,),
    ).fetchone()


# ---------- 작업자 (server/evaluation.py의 Store) ----------


class PgStore:
    """evaluation.evaluate가 쓰는 DB 저장. 부를 때마다 새 연결을 연다 (작업자는 풀이 없음)."""

    def __init__(self, connect):
        self._connect = connect  # () -> psycopg 연결 (with로 닫힘 · 커밋)

    def start(self, run_id: int) -> Job | None:
        """queued인 run을 running으로 바꾸고 봇 · 질문을 읽는다. 이 바꿈은 바로 커밋한다.

        started_at은 큐에 넣은 시각이 아니라 작업자가 집은 시각으로 다시 찍는다.
        """
        with self._connect() as conn:
            cur = conn.cursor(row_factory=dict_row)
            run = cur.execute(
                "UPDATE marker.run SET status = 'running', started_at = now() "
                "WHERE id = %s AND status = 'queued' "
                "RETURNING id, bot_id, question_set_id",
                (run_id,),
            ).fetchone()
            if run is None:
                return None
            jr = cur.execute(
                "UPDATE marker.judge_run SET status = 'running', started_at = now() "
                "WHERE id = (SELECT min(id) FROM marker.judge_run WHERE run_id = %s) "
                "RETURNING id",
                (run_id,),
            ).fetchone()
            bot = cur.execute(
                "SELECT name, version, endpoint, config FROM marker.bot WHERE id = %s",
                (run["bot_id"],),
            ).fetchone()
            qset = cur.execute(
                "SELECT name FROM marker.question_set WHERE id = %s",
                (run["question_set_id"],),
            ).fetchone()
            questions = cur.execute(
                "SELECT id, code, type, text, expected_answer, gold_source, "
                "gold_pages, clarify_with FROM marker.question "
                "WHERE question_set_id = %s ORDER BY id",
                (run["question_set_id"],),
            ).fetchall()
        if jr is None:
            raise LookupError("judge_run 없음")
        return Job(
            run_id=run_id,
            judge_run_id=jr["id"],
            bot=bot,
            questions=questions,
            question_set_name=qset["name"],
        )

    def save(self, job: Job, results: Results) -> None:
        """답 · 봇 근거 · 판정 · run.llm · run_document · 상태를 한 트랜잭션으로."""
        with self._connect() as conn:
            turn_ids: dict[int, int] = {}
            for t in results.turns:
                c = t.turn
                turn_ids[t.question_id] = conn.execute(
                    "INSERT INTO marker.turn (run_id, question_id, attempt, seq, kind, "
                    "prompt, answer, latency_ms, error) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    (
                        job.run_id,
                        t.question_id,
                        c["attempt"],
                        c["seq"],
                        c["kind"],
                        c["prompt"],
                        c["answer"],
                        c["latency_ms"],
                        c["error"],
                    ),
                ).fetchone()[0]
                for s in t.sources:
                    conn.execute(
                        "INSERT INTO marker.turn_source "
                        "(turn_id, rank, source, page, bot_chunk_ref, text) "
                        "VALUES (%s, %s, %s, %s, %s, %s)",
                        (
                            turn_ids[t.question_id],
                            s["rank"],
                            s["source"],
                            s["page"],
                            s["bot_chunk_ref"],
                            s["text"],
                        ),
                    )
            for qid, v in results.verdicts:
                conn.execute(
                    "INSERT INTO marker.verdict (judge_run_id, turn_id, verdict, judge, "
                    "score, escalated, reason, evidence_chunk_id, flags, missing_points, "
                    "clarify_count, detail) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (
                        job.judge_run_id,
                        turn_ids[qid],
                        v["verdict"],
                        v["judge"],
                        v["score"],
                        v["escalated"],
                        v["reason"],
                        v["evidence_chunk_id"],
                        v["flags"],
                        v["missing_points"],
                        v["clarify_count"],
                        Jsonb(v["detail"]),
                    ),
                )
            # 이 평가가 채점에 쓴 문서 = 시험지를 만든 문서 (없으면 안 넣음)
            conn.execute(
                "INSERT INTO marker.run_document (run_id, document_id) "
                "SELECT r.id, qsd.document_id FROM marker.run r "
                "JOIN marker.question_set_document qsd "
                "  ON qsd.question_set_id = r.question_set_id "
                "WHERE r.id = %s ON CONFLICT DO NOTHING",
                (job.run_id,),
            )
            conn.execute(
                "UPDATE marker.run SET status = %s, llm = %s, finished_at = now() "
                "WHERE id = %s",
                (results.status, results.llm, job.run_id),
            )
            conn.execute(
                "UPDATE marker.judge_run SET status = %s, finished_at = now() "
                "WHERE id = %s",
                (results.status, job.judge_run_id),
            )

    def fail(self, run_id: int, reason: str | None = None) -> None:
        with self._connect() as conn:
            mark_failed(conn, run_id, reason)

    def fail_stale(self) -> list[int]:
        with self._connect() as conn:
            return fail_stale_runs(conn)
