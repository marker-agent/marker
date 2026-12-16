"""m0 판정 파일을 marker.judge_run · marker.verdict에 넣는다.
실행: uv run python server/load_verdicts.py data/m0/m0-tune.jsonl
"""

import json
import os
import sys

import psycopg
from dotenv import load_dotenv
from psycopg.types.json import Jsonb

load_dotenv()

PROJECT, BOT, QSET = "korag-행정", "korag-admin", "korag-tune"  # load_answers.py와 같게
MARKER_VERSION = "m0"


def main(path):
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    print(f"판정 {len(rows)}줄 읽음")

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        judge_runs, saved, skipped = {}, 0, 0
        for v in rows:
            version = v["botVersion"]

            # 1) 이 버전의 평가실행(run)에 채점실행(judge_run)을 하나 만든다
            if version not in judge_runs:
                run_id = cur.execute(
                    "SELECT r.id FROM marker.run r "
                    "JOIN marker.bot b ON b.id = r.bot_id "
                    "JOIN marker.question_set qs ON qs.id = r.question_set_id "
                    "JOIN marker.project p ON p.id = b.project_id "
                    "WHERE p.name = %s AND b.name = %s AND b.version = %s AND qs.name = %s",
                    (PROJECT, BOT, version, QSET),
                ).fetchone()[0]
                judge_runs[version] = cur.execute(
                    "INSERT INTO marker.judge_run (run_id, marker_version, config, status, finished_at) "
                    "VALUES (%s, %s, %s, 'done', now()) RETURNING id",
                    (
                        run_id,
                        MARKER_VERSION,
                        Jsonb({"source_file": os.path.basename(path)}),
                    ),
                ).fetchone()[0]

            # 2) 판정이 가리키는 답(turn) 찾기
            turn = cur.execute(
                "SELECT t.id FROM marker.turn t "
                "JOIN marker.question q ON q.id = t.question_id "
                "JOIN marker.judge_run jr ON jr.run_id = t.run_id "
                "WHERE jr.id = %s AND q.code = %s AND t.seq = 1",
                (judge_runs[version], v["questionId"]),
            ).fetchone()
            if turn is None:  # 오류라서 DB에 안 넣은 답이면 건너뜀
                skipped += 1
                continue

            # 3) 판정 넣기
            checks = v.get("checks") or {}
            cur.execute(
                "INSERT INTO marker.verdict (judge_run_id, turn_id, verdict, judge, score, escalated, "
                "reason, evidence_chunk_id, flags, missing_points, detail) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s, %s, %s) "
                "ON CONFLICT (judge_run_id, turn_id) DO NOTHING",
                (
                    judge_runs[version],
                    turn[0],
                    v["verdict"],
                    v["judge"],
                    v.get("score"),
                    v.get("escalated", False),
                    v.get("reason"),
                    v.get("flags") or [],
                    checks.get("facts_missing") if v["verdict"] == "partial" else None,
                    Jsonb(
                        {
                            "grade": v.get("grade"),
                            "overlap": v.get("overlap"),
                            "checks": checks,
                            "bot_evidence_chunk_id": v.get("evidenceChunkId"),
                        }
                    ),
                ),
            )
            saved += 1
    print(f"끝! 판정 {saved}개 저장, {skipped}개 건너뜀")


if __name__ == "__main__":
    main(sys.argv[1])
