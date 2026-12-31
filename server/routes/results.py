"""결과 보기 (docs/api.md C 채점 리포트 · D 비교 · B "질문마다 지금 상태"). 읽기만 한다.

- GET /api/judge-runs/{judgeRunId}/report → 요약 · 종류별 표 · 문항 전부 (틀린 것부터)
- GET /api/judge-runs/{judgeRunId}/turns/{turnId} → 리포트 한 줄 + 대화 전체 · 봇 근거
- GET /api/runs/{runId}/turns → 질문마다 상태 (에이전트 평가는 도는 동안에도 하나씩 늘어남)
- GET /api/projects/{projectId}/judge-runs → 지난 채점 목록 (최근 것 먼저)
- GET /api/compare?base=&target= → 두 채점 비교. 시험지가 다르면 409 different_question_set

grade · 합계 · 비율은 저장하지 않고 여기서 센다 (server/report.py).
다른 채점기로 다시 채점 · too_many_changes · 채점기 버전 검사는 하지 않는다 (12/18, 사용자 웹은 채점기 하나).
"""

from fastapi import APIRouter, Depends
from psycopg_pool import ConnectionPool

from server import report, results_db
from server.db import get_pool
from server.routes.runs import DB_TIMEOUT, db_down, error

router = APIRouter(tags=["results"])

# 지금은 문서 없이 평가하는 확인(no_documents)을 하지 않아서 늘 빈 목록
NO_WARNINGS: list[str] = []


def _no_judge_run():
    return error(404, "judge_run_not_found", "채점 결과를 찾지 못했어요")


def _report_head(head: dict, counts: dict) -> dict:
    return {
        "judgeRunId": head["judge_run_id"],
        "runId": head["run_id"],
        "markerVersion": head["marker_version"],
        "bot": {
            "botId": head["bot_id"],
            "name": head["bot_name"],
            "version": head["bot_version"],
        },
        "questionSet": {
            "questionSetId": head["question_set_id"],
            "name": head["question_set_name"],
        },
        "warnings": list(NO_WARNINGS),
        "summary": {
            **counts,
            "durationSec": report.duration_sec(head["started_at"], head["finished_at"]),
            "costUsd": report.to_float(head["cost_usd"]),
        },
    }


@router.get("/judge-runs/{judge_run_id}/report")
def get_report(judge_run_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            head = results_db.judge_run_head(conn, judge_run_id)
            if head is None:
                return _no_judge_run()
            items = results_db.items(conn, head["run_id"], judge_run_id)
    except Exception as e:
        return db_down(e)
    return {
        **_report_head(head, report.count_items(items)),
        "byType": report.by_type(items),
        "turns": report.report_turns(items),
    }


@router.get("/judge-runs/{judge_run_id}/turns/{turn_id}")
def get_turn(
    judge_run_id: int, turn_id: int, pool: ConnectionPool | None = Depends(get_pool)
):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            head = results_db.judge_run_head(conn, judge_run_id)
            if head is None:
                return _no_judge_run()
            rows = results_db.items(conn, head["run_id"], judge_run_id, turn_id)
            if not rows:
                return error(404, "turn_not_found", "문항을 찾지 못했어요")
            conversation = results_db.turn_conversation(conn, head["run_id"], turn_id)
            # 봇 근거는 마지막 봇 답(채점한 답)이 준 것
            last_turn = conversation[-1]["id"] if conversation else turn_id
            sources = results_db.turn_sources(conn, last_turn)
    except Exception as e:
        return db_down(e)
    return {
        **report.report_turn(rows[0]),
        "conversation": [
            {
                "seq": c["seq"],
                "kind": c["kind"],
                "prompt": c["prompt"],
                "answer": c["answer"],
            }
            for c in conversation
        ],
        "botSources": [
            {"source": s["source"], "page": s["page"], "text": s["text"]}
            for s in sources
        ],
    }


@router.get("/runs/{run_id}/turns")
def get_run_turns(run_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            run = results_db.run_head(conn, run_id)
            if run is None:
                return error(404, "run_not_found", "평가를 찾지 못했어요")
            items = results_db.items(conn, run_id, run["judge_run_id"])
    except Exception as e:
        return db_down(e)
    # 채점(judge_run)이 없으면 평가 상태로 본다
    status = run["judge_status"] or run["status"]
    return [report.run_turn(i, status) for i in items]


@router.get("/projects/{project_id}/judge-runs")
def list_judge_runs(project_id: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            if not results_db.project_exists(conn, project_id):
                return error(404, "project_not_found", "프로젝트를 찾지 못했어요")
            heads = results_db.project_judge_runs(conn, project_id)
            rows = results_db.verdict_counts(conn, [h["judge_run_id"] for h in heads])
    except Exception as e:
        return db_down(e)
    out = []
    for h in heads:
        c = report.count(
            (r["has_verdict"], r["verdict"], r["n"], r["review"], r["excluded"])
            for r in rows
            if r["judge_run_id"] == h["judge_run_id"]
        )
        out.append(
            {
                "judgeRunId": h["judge_run_id"],
                "runId": h["run_id"],
                "botId": h["bot_id"],
                "botName": h["bot_name"],
                "botVersion": h["bot_version"],
                "questionSetId": h["question_set_id"],
                "questionSetName": h["question_set_name"],
                "autoQuestionSet": h["agent"],
                "markerVersion": h["marker_version"],
                "status": h["status"],
                "total": c["total"],
                "judged": c["judged"],
                "correctRate": c["correctRate"],
                "score": c["score"],
                "wrong": c["wrong"],
                "missed": c["missed"],
                "needsReview": c["needsReview"],
                "startedAt": report.iso(h["started_at"]),
            }
        )
    return out


@router.get("/compare")
def compare(base: int, target: int, pool: ConnectionPool | None = Depends(get_pool)):
    if pool is None:
        return db_down(RuntimeError("DATABASE_URL 없음"))
    try:
        with pool.connection(timeout=DB_TIMEOUT) as conn:
            b = results_db.judge_run_head(conn, base)
            t = results_db.judge_run_head(conn, target)
            if b is None or t is None:
                return _no_judge_run()
            if b["question_set_id"] != t["question_set_id"]:
                return error(
                    409,
                    "different_question_set",
                    "시험지가 달라서 비교할 수 없어요",
                )
            b_items = results_db.items(conn, b["run_id"], base)
            t_items = results_db.items(conn, t["run_id"], target)
    except Exception as e:
        return db_down(e)
    return {
        # 같은 답(run)을 다시 채점했으면 채점기가, 아니면 봇이 바뀐 것
        "changed": "judge" if b["run_id"] == t["run_id"] else "bot",
        "warnings": list(NO_WARNINGS),
        "base": report.compare_side(b, report.count_items(b_items)),
        "target": report.compare_side(t, report.count_items(t_items)),
        "byType": report.compare_by_type(b_items, t_items),
        "changedTurns": report.changed_turns(b_items, t_items),
        "excludedCount": report.compare_excluded_count(b_items, t_items),
    }
