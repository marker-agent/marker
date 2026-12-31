"""평가(run) · 채점(judge_run)에 쓰는 SQL. 라우트(API)와 작업자가 같이 쓴다.

함수마다 연결(conn)을 받는다. 트랜잭션은 부른 쪽이 정한다.
"""

from __future__ import annotations

from datetime import timedelta

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from server import convert
from server.evaluation import Job, Results

# running인 채로 이보다 오래 지나면 작업자가 죽은 것으로 보고 failed로 바꾼다.
# 살아 있는 평가를 건드리지 않게 worker.EVALUATION_TIMEOUT(2시간 30분)보다 길게
STALE_RUNNING_AFTER = timedelta(hours=2, minutes=40)
STALE_REASON = "stale_running"  # judge_run.config.fail_reason에 적는 값

# 에이전트 평가가 질문을 담으려고 만든 시험지인지 (question_set을 qs로 부를 때).
# 시험지 목록처럼 사람이 고르는 곳에서는 이것을 뺀다
AUTO_SET = (
    "EXISTS (SELECT 1 FROM marker.run ar "
    "JOIN marker.judge_run aj ON aj.run_id = ar.id "
    "WHERE ar.question_set_id = qs.id AND aj.config @> '{\"agent\": true}')"
)

# ---------- API (POST /api/runs · GET /api/runs/{runId}) ----------


def find_bot(conn, bot_id: int) -> dict | None:
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "SELECT id, project_id, name, version, endpoint, config "
        "FROM marker.bot WHERE id = %s",
        (bot_id,),
    ).fetchone()


def find_question_set(conn, question_set_id: int) -> dict | None:
    """사람이 올린 시험지. 에이전트 평가가 쓰는 시험지(AUTO_SET)는 다시 못 쓰게 없는 것으로 본다."""
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "SELECT qs.id, qs.project_id FROM marker.question_set qs "
        f"WHERE qs.id = %s AND NOT {AUTO_SET}",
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


def project_documents(conn, project_id: int, bot_id: int) -> list[dict]:
    """평가가 쓸 수 있는 문서 (프로젝트 공통 + 이 봇의 문서) [{id, status}].

    잠가서 읽는다: 평가를 만드는 동안 지워지지 않고, 지우는 중이면 끝나길 기다린다.
    """
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        "SELECT id, status FROM marker.document "
        "WHERE project_id = %s AND (bot_id IS NULL OR bot_id = %s) "
        "ORDER BY id FOR KEY SHARE",
        (project_id, bot_id),
    ).fetchall()


def create_agent_run(
    conn, bot_id: int, project_id: int, document_ids: list[int], marker_version: str
) -> tuple[int, int]:
    """시험지 없이 시작하는 평가. 에이전트가 만들 질문을 담을 빈 시험지를 평가마다 하나 만든다.

    질문 번호(Q001 …)는 한 시험 안에서만 안 겹쳐서 평가끼리 시험지를 나눠 쓰지 않는다.
    문서와 이어 두어서, 문서를 지우면 시험지와 평가가 같이 지워진다.
    """
    set_id = conn.execute(
        "INSERT INTO marker.question_set (project_id, name, split) "
        "VALUES (%s, '자동 출제', 'tune') RETURNING id",
        (project_id,),
    ).fetchone()[0]
    run_id, judge_run_id = create_run(conn, bot_id, set_id, marker_version)
    conn.execute(
        "UPDATE marker.question_set SET name = %s WHERE id = %s",
        (f"자동 출제 {run_id}", set_id),
    )
    conn.execute(
        "UPDATE marker.judge_run SET config = %s WHERE id = %s",
        (Jsonb({"agent": True}), judge_run_id),
    )
    for table, column, owner in (
        ("question_set_document", "question_set_id", set_id),
        ("run_document", "run_id", run_id),
    ):
        conn.execute(
            f"INSERT INTO marker.{table} ({column}, document_id) "
            "SELECT %s, unnest(%s::bigint[])",
            (owner, document_ids),
        )
    return run_id, judge_run_id


def mark_failed(conn, run_id: int, reason: str | None = None) -> None:
    """아직 안 끝난 run과 그 채점들을 failed로 (끝난 시각도 적음). 이미 끝난 평가는 그대로 둔다.

    실패 이유는 run에 칸이 없어서 judge_run.config의 fail_reason에 짧게 적는다 (표 구조는 안 바꿈).
    reason에는 에러 원문 · 접속 정보를 넣지 않는다.
    """
    conn.execute(
        "UPDATE marker.run SET status = 'failed', finished_at = now() "
        "WHERE id = %s AND status IN ('queued', 'running')",
        (run_id,),
    )
    conn.execute(
        "UPDATE marker.judge_run SET status = 'failed', finished_at = now(), "
        "config = config || %s "
        "WHERE run_id = %s AND status IN ('queued', 'running')",
        (Jsonb({"fail_reason": reason} if reason else {}), run_id),
    )


def request_stop(conn, run_id: int) -> str | None:
    """사용자가 평가를 멈춤. 없는 평가면 None, 아니면:

    - stopped: 아직 queued라 바로 멈췄다 (작업자는 queued만 집으니 돌지 않는다)
    - stopping: 도는 중이라 표시만 했다. 작업자가 보고(PgStore.stop_requested) 멈춘다
    - unsupported: 시험지로 하는 평가는 도는 중에 멈출 수 없다
    - finished: 이미 끝났다
    """
    row = conn.execute(
        "SELECT status FROM marker.run WHERE id = %s FOR UPDATE", (run_id,)
    ).fetchone()
    if row is None:
        return None
    if row[0] == "queued":
        conn.execute(
            "UPDATE marker.run SET status = 'stopped', finished_at = now() "
            "WHERE id = %s",
            (run_id,),
        )
        conn.execute(
            "UPDATE marker.judge_run SET status = 'stopped', finished_at = now(), "
            "config = config || %s WHERE run_id = %s AND status = 'queued'",
            (Jsonb({"stop_requested": True, "stop_reason": "user"}), run_id),
        )
        return "stopped"
    if row[0] != "running":
        return "finished"
    marked = conn.execute(
        "UPDATE marker.judge_run SET config = config || '{\"stop_requested\": true}' "
        "WHERE run_id = %s AND status = 'running' "
        "AND config @> '{\"agent\": true}' RETURNING id",
        (run_id,),
    ).fetchone()
    return "stopping" if marked else "unsupported"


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
    """GET /api/runs/{runId}의 숫자. judged는 평가를 시작할 때 만든 채점(첫 judge_run)의 판정 수.

    config는 judge_run.config (에이전트 평가의 진행 · 비용 · 실패 이유).
    """
    cur = conn.cursor(row_factory=dict_row)
    return cur.execute(
        """
        SELECT r.id AS run_id, r.status, r.started_at, r.finished_at,
               jr.id AS judge_run_id, jr.config,
               (SELECT count(*) FROM marker.question q
                 WHERE q.question_set_id = r.question_set_id) AS total,
               (SELECT count(*) FROM marker.turn t
                 WHERE t.run_id = r.id AND t.seq = 1) AS answered,
               (SELECT count(*) FROM marker.verdict v
                 WHERE v.judge_run_id = jr.id) AS judged,
               (SELECT sum(v.cost_usd) FROM marker.verdict v
                 WHERE v.judge_run_id = jr.id) AS verdict_cost_usd
          FROM marker.run r
          LEFT JOIN LATERAL (
                SELECT id, config FROM marker.judge_run
                 WHERE run_id = r.id ORDER BY id LIMIT 1) jr ON true
         WHERE r.id = %s
        """,
        (run_id,),
    ).fetchone()


# ---------- 작업자 (server/evaluation.py의 Store) ----------


def insert_turn(
    conn, run_id: int, question_id: int, turn: dict, sources: list[dict]
) -> int | None:
    """답 한 줄과 봇 근거. 같은 답(run · 질문 · attempt · seq)이 이미 있으면 아무것도 안 넣고 None."""
    row = conn.execute(
        "INSERT INTO marker.turn (run_id, question_id, attempt, seq, kind, "
        "prompt, answer, latency_ms, error) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (run_id, question_id, attempt, seq) DO NOTHING RETURNING id",
        (
            run_id,
            question_id,
            turn["attempt"],
            turn["seq"],
            turn["kind"],
            turn["prompt"],
            turn["answer"],
            turn["latency_ms"],
            turn["error"],
        ),
    ).fetchone()
    if row is None:
        return None
    for s in sources:
        conn.execute(
            "INSERT INTO marker.turn_source "
            "(turn_id, rank, source, page, bot_chunk_ref, text) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (
                row[0],
                s["rank"],
                s["source"],
                s["page"],
                s["bot_chunk_ref"],
                s["text"],
            ),
        )
    return row[0]


def insert_verdict(conn, judge_run_id: int, turn_id: int, v: dict) -> None:
    conn.execute(
        "INSERT INTO marker.verdict (judge_run_id, turn_id, verdict, judge, "
        "score, escalated, reason, evidence_chunk_id, flags, missing_points, "
        "clarify_count, detail) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            judge_run_id,
            turn_id,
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


def _lock_running(conn, run_id: int) -> bool:
    row = conn.execute(
        "SELECT id FROM marker.run WHERE id = %s AND status = 'running' FOR UPDATE",
        (run_id,),
    ).fetchone()
    return row is not None


def _add_config(conn, judge_run_id: int, info: dict) -> None:
    conn.execute(
        "UPDATE marker.judge_run SET config = config || %s WHERE id = %s",
        (Jsonb(info), judge_run_id),
    )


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
                "RETURNING id, config",
                (run_id,),
            ).fetchone()
            if jr is None:
                raise LookupError("judge_run 없음")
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
            agent = bool((jr.get("config") or {}).get("agent"))
            docs = []
            if agent:
                docs = cur.execute(
                    "SELECT d.id, d.filename FROM marker.document d "
                    "JOIN marker.run_document rd ON rd.document_id = d.id "
                    "WHERE rd.run_id = %s ORDER BY d.id",
                    (run_id,),
                ).fetchall()
        return Job(
            run_id=run_id,
            judge_run_id=jr["id"],
            bot=bot,
            questions=questions,
            question_set_name=qset["name"],
            question_set_id=run["question_set_id"],
            agent=agent,
            documents=docs,
        )

    def stop_requested(self, job: Job) -> bool:
        """더 돌지 않아야 하나: 사용자가 멈춤 (이미 끝난 것으로 정리됐거나 지워진 평가도)."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT r.status = 'running' "
                "AND NOT jr.config @> '{\"stop_requested\": true}' "
                "FROM marker.run r JOIN marker.judge_run jr ON jr.run_id = r.id "
                "WHERE jr.id = %s",
                (job.judge_run_id,),
            ).fetchone()
        return row is None or not row[0]

    def save_result(self, job: Job, result: dict, info: dict) -> bool:
        """에이전트 결과 하나를 한 트랜잭션으로: 질문 → 답 · 봇 근거 → 판정 · 근거 → 진행 · 비용.

        이미 저장한 질문이면 아무것도 바꾸지 않는다. 평가가 running이 아니면(지워짐 · 정리됨) False.
        """
        names = {d["id"]: d["filename"] for d in job.documents}
        question = convert.agent_question_to_row(result["question"], names)
        evidence = convert.agent_evidence(result.get("evidence"), names)
        verdict = convert.agent_verdict_to_row(result, evidence)
        with self._connect() as conn:
            if not _lock_running(conn, job.run_id):
                return False
            conn.execute(
                "INSERT INTO marker.question "
                "(question_set_id, code, type, text, expected_answer, "
                "gold_source, gold_pages) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (question_set_id, code) DO NOTHING",
                (
                    job.question_set_id,
                    question["code"],
                    question["type"],
                    question["text"],
                    question["expected_answer"],
                    question["gold_source"],
                    question["gold_pages"],
                ),
            )
            question_id = conn.execute(
                "SELECT id FROM marker.question WHERE question_set_id = %s AND code = %s",
                (job.question_set_id, question["code"]),
            ).fetchone()[0]
            turn_ids = []
            for turn, sources in convert.answer_to_turns(result["answer"]):
                turn_id = insert_turn(conn, job.run_id, question_id, turn, sources)
                if turn_id is None:  # 같은 결과가 또 옴
                    return True
                turn_ids.append(turn_id)
            if evidence and evidence[0]["documentId"] is not None:
                chunks = conn.execute(
                    "SELECT id, content FROM marker.chunk "
                    "WHERE document_id = %s AND page = %s "
                    "ORDER BY chunk_version DESC, paragraph",
                    (evidence[0]["documentId"], evidence[0]["page"]),
                ).fetchall()
                verdict["evidence_chunk_id"] = convert.find_chunk(
                    evidence[0]["quote"], chunks
                )
            insert_verdict(conn, job.judge_run_id, turn_ids[0], verdict)
            _add_config(conn, job.judge_run_id, info)
        return True

    def exclude(self, job: Job, code: str, reason: str, info: dict) -> bool:
        """이미 저장한 문항을 점수에서 뺀다. 판정은 지우지 않고 detail.excluded에 이유를 적는다."""
        with self._connect() as conn:
            if not _lock_running(conn, job.run_id):
                return False
            conn.execute(
                "UPDATE marker.verdict v "
                "SET detail = coalesce(v.detail, '{}') || %s "
                "FROM marker.turn t JOIN marker.question q ON q.id = t.question_id "
                "WHERE v.turn_id = t.id AND v.judge_run_id = %s "
                "AND t.run_id = %s AND q.code = %s",
                (
                    Jsonb({"excluded": reason}),
                    job.judge_run_id,
                    job.run_id,
                    code,
                ),
            )
            _add_config(conn, job.judge_run_id, info)
        return True

    def finish(self, job: Job, status: str, info: dict) -> None:
        """에이전트 평가의 마지막 상태 · 이유 · 비용. 그사이 이미 끝난 것으로 정리됐으면 그대로 둔다."""
        with self._connect() as conn:
            if not _lock_running(conn, job.run_id):
                return
            conn.execute(
                "UPDATE marker.run SET status = %s, finished_at = now() WHERE id = %s",
                (status, job.run_id),
            )
            conn.execute(
                "UPDATE marker.judge_run SET status = %s, finished_at = now() "
                "WHERE id = %s",
                (status, job.judge_run_id),
            )
            _add_config(conn, job.judge_run_id, info)

    def save(self, job: Job, results: Results) -> None:
        """답 · 봇 근거 · 판정 · run.llm · run_document · 상태를 한 트랜잭션으로."""
        with self._connect() as conn:
            turn_ids = {
                t.question_id: insert_turn(
                    conn, job.run_id, t.question_id, t.turn, t.sources
                )
                for t in results.turns
            }
            for qid, v in results.verdicts:
                insert_verdict(conn, job.judge_run_id, turn_ids[qid], v)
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
