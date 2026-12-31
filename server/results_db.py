"""결과 보기(리포트 · 문항 상태 · 지난 채점 · 비교)에 쓰는 SQL. 읽기만 한다.

함수마다 연결(conn)을 받는다. 계산은 server/report.py가 한다.
"""

from __future__ import annotations

from psycopg.rows import dict_row

from server.report import MAIN_STAGE

# 문항 = 질문 × attempt. 답(turn)이 없는 질문도 한 줄(attempt NULL)로 나온다.
# 판정 · 문항 상태의 기준 턴은 대화의 첫 말(seq 1), answer는 대화의 마지막 봇 답이다
# (되묻기가 있으면 채점한 답이 마지막 답이라서).
_ITEMS_SQL = """
SELECT q.id AS question_id, q.code, q.type, q.text, q.expected_answer,
       t.id AS turn_id, t.attempt, last.answer, t.latency_ms,
       (t.error IS NOT NULL) AS turn_failed,
       (v.id IS NOT NULL) AS has_verdict, v.verdict, v.judge, v.score, v.escalated,
       v.reason, v.flags, v.missing_points, v.clarify_count, v.detail,
       c.id AS chunk_id, c.page AS chunk_page, c.content AS chunk_text,
       d.id AS document_id, d.filename
  FROM marker.run r
  JOIN marker.question q ON q.question_set_id = r.question_set_id
  LEFT JOIN marker.turn t
         ON t.run_id = r.id AND t.question_id = q.id AND t.seq = 1
  LEFT JOIN LATERAL (
        SELECT t2.answer FROM marker.turn t2
         WHERE t2.run_id = r.id AND t2.question_id = q.id AND t2.attempt = t.attempt
         ORDER BY t2.seq DESC LIMIT 1) last ON true
  LEFT JOIN marker.verdict v ON v.judge_run_id = %(jr)s AND v.turn_id = t.id
  LEFT JOIN marker.chunk c ON c.id = v.evidence_chunk_id
  LEFT JOIN marker.document d ON d.id = c.document_id
 WHERE r.id = %(run)s {extra}
 ORDER BY q.id, t.attempt
"""


def items(
    conn, run_id: int, judge_run_id: int | None, turn_id: int | None = None
) -> list[dict]:
    """평가 하나의 문항들 + 그 채점(judge_run_id)의 판정. turn_id를 주면 그 문항 하나만."""
    extra = "AND t.id = %(turn)s" if turn_id is not None else ""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        _ITEMS_SQL.format(extra=extra),
        {"run": run_id, "jr": judge_run_id, "turn": turn_id},
    ).fetchall()


_HEAD_SQL = """
SELECT jr.id AS judge_run_id, jr.run_id, jr.marker_version, jr.status,
       jr.started_at, jr.finished_at,
       b.id AS bot_id, b.name AS bot_name, b.version AS bot_version,
       qs.id AS question_set_id, qs.name AS question_set_name, qs.project_id,
       (SELECT coalesce((jr.config ->> 'cost_usd')::numeric, sum(v.cost_usd))
          FROM marker.verdict v
         WHERE v.judge_run_id = jr.id) AS cost_usd,
       (jr.config @> '{"agent": true}') AS agent
  FROM marker.judge_run jr
  JOIN marker.run r ON r.id = jr.run_id
  JOIN marker.bot b ON b.id = r.bot_id
  JOIN marker.question_set qs ON qs.id = r.question_set_id
"""


def judge_run_head(conn, judge_run_id: int) -> dict | None:
    """채점 하나의 머리 정보 (봇 · 시험지 · 버전 · 시각 · 비용)."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(_HEAD_SQL + " WHERE jr.id = %s", (judge_run_id,)).fetchone()


def run_head(conn, run_id: int) -> dict | None:
    """평가 하나와 그 첫 채점 (평가를 시작할 때 만든 judge_run, runs_db.run_progress와 같은 기준)."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        """
        SELECT r.id AS run_id, r.status, jr.id AS judge_run_id,
               jr.status AS judge_status
          FROM marker.run r
          LEFT JOIN LATERAL (
                SELECT id, status FROM marker.judge_run
                 WHERE run_id = r.id ORDER BY id LIMIT 1) jr ON true
         WHERE r.id = %s
        """,
        (run_id,),
    ).fetchone()


def turn_conversation(conn, run_id: int, turn_id: int) -> list[dict]:
    """turn_id(seq 1)가 시작한 대화 전체 (같은 run · 질문 · attempt), seq 순서."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        """
        SELECT t.id, t.seq, t.kind, t.prompt, t.answer
          FROM marker.turn first
          JOIN marker.turn t
            ON t.run_id = first.run_id AND t.question_id = first.question_id
           AND t.attempt = first.attempt
         WHERE first.id = %s AND first.run_id = %s
         ORDER BY t.seq
        """,
        (turn_id, run_id),
    ).fetchall()


def turn_sources(conn, turn_id: int) -> list[dict]:
    """봇이 준 근거 (turn_source), rank 순서."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "SELECT source, page, text FROM marker.turn_source "
        "WHERE turn_id = %s ORDER BY rank",
        (turn_id,),
    ).fetchall()


def project_exists(conn, project_id: int) -> bool:
    return (
        conn.execute(
            "SELECT 1 FROM marker.project WHERE id = %s", (project_id,)
        ).fetchone()
        is not None
    )


def project_judge_runs(conn, project_id: int) -> list[dict]:
    """프로젝트의 채점들 (최근 것 먼저)."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        _HEAD_SQL + " WHERE qs.project_id = %s ORDER BY jr.id DESC",
        (project_id,),
    ).fetchall()


def verdict_counts(conn, judge_run_ids: list[int]) -> list[dict]:
    """채점마다 (판정 줄 있음, verdict, 확인 필요, 뺀 문항)별 본 시험 문항 수. report.count()에 넣는 재료."""
    if not judge_run_ids:
        return []
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        """
        SELECT jr.id AS judge_run_id, (v.id IS NOT NULL) AS has_verdict,
               v.verdict,
               coalesce((v.detail ->> 'needs_review')::boolean, false) AS review,
               coalesce(v.detail ? 'excluded', false) AS excluded,
               count(*) AS n
          FROM marker.judge_run jr
          JOIN marker.run r ON r.id = jr.run_id
          JOIN marker.question q ON q.question_set_id = r.question_set_id
          LEFT JOIN marker.turn t
                 ON t.run_id = r.id AND t.question_id = q.id AND t.seq = 1
          LEFT JOIN marker.verdict v ON v.judge_run_id = jr.id AND v.turn_id = t.id
         WHERE jr.id = ANY(%s)
           AND coalesce(v.detail ->> 'stage', %s) = %s
         GROUP BY 1, 2, 3, 4, 5
        """,
        (judge_run_ids, MAIN_STAGE, MAIN_STAGE),
    ).fetchall()
