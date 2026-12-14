"""answers-tune.jsonl(korag 82문항 × v1 · v2)을 marker 스키마에 넣는다.
실행: uv run python server/load_answers.py data/m0/answers-tune.jsonl
"""

import json
import os
import sys

import psycopg
from dotenv import load_dotenv

load_dotenv()

PROJECT = "korag-행정"  # 프로젝트 이름
BOT = "korag-admin"  # 봇 이름 (marker-bots/korag-admin)
QSET = "korag-tune"  # 시험지 이름
SPLIT = "tune"  # 용도: 개발용


def get_or_create(cur, select_sql, select_args, insert_sql, insert_args):
    """있으면 그 id를, 없으면 새로 만들어서 id를 돌려준다 (다시 돌려도 겹치지 않게)."""
    row = cur.execute(select_sql, select_args).fetchone()
    if row:
        return row[0]
    return cur.execute(insert_sql, insert_args).fetchone()[0]


def main(path):
    rows = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
    ok = [r for r in rows if not r.get("error")]
    print(f"전체 {len(rows)}줄, 오류 {len(rows) - len(ok)}줄은 빼고 {len(ok)}줄 넣기")

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        # 1) 프로젝트 · 시험지
        project_id = get_or_create(
            cur,
            "SELECT id FROM marker.project WHERE name = %s",
            (PROJECT,),
            "INSERT INTO marker.project (name) VALUES (%s) RETURNING id",
            (PROJECT,),
        )
        qset_id = get_or_create(
            cur,
            "SELECT id FROM marker.question_set WHERE project_id = %s AND name = %s",
            (project_id, QSET),
            "INSERT INTO marker.question_set (project_id, name, split) VALUES (%s, %s, %s) RETURNING id",
            (project_id, QSET, SPLIT),
        )

        # 2) 봇(v1, v2)과 평가실행(run) — 버전마다 하나씩
        run_ids = {}
        for version in sorted({r["version"] for r in ok}):
            bot_id = get_or_create(
                cur,
                "SELECT id FROM marker.bot WHERE project_id = %s AND name = %s AND version = %s",
                (project_id, BOT, version),
                "INSERT INTO marker.bot (project_id, name, version) VALUES (%s, %s, %s) RETURNING id",
                (project_id, BOT, version),
            )
            llm = next(r.get("llm") for r in ok if r["version"] == version)
            run_ids[version] = get_or_create(
                cur,
                "SELECT id FROM marker.run WHERE bot_id = %s AND question_set_id = %s",
                (bot_id, qset_id),
                "INSERT INTO marker.run (bot_id, question_set_id, status, llm, finished_at) "
                "VALUES (%s, %s, 'done', %s, now()) RETURNING id",
                (bot_id, qset_id, llm),
            )

        # 3) 질문 · 답(turn) · 봇 근거(turn_source)
        for r in ok:
            question_id = get_or_create(
                cur,
                "SELECT id FROM marker.question WHERE question_set_id = %s AND code = %s",
                (qset_id, r["id"]),
                "INSERT INTO marker.question (question_set_id, code, text, expected_answer, gold_source, gold_pages) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    qset_id,
                    r["id"],
                    r["question"],
                    r.get("gold_answer"),
                    r.get("gold_source"),
                    r.get("gold_pages"),
                ),
            )

            turn = cur.execute(
                "INSERT INTO marker.turn (run_id, question_id, prompt, answer, latency_ms) "
                "VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (run_id, question_id, seq) DO NOTHING RETURNING id",
                (
                    run_ids[r["version"]],
                    question_id,
                    r["question"],
                    r.get("answer"),
                    round(r["seconds"] * 1000)
                    if r.get("seconds") is not None
                    else None,
                ),
            ).fetchone()
            if turn is None:  # 이미 넣은 답이면 건너뜀
                continue

            for rank, s in enumerate(r.get("sources") or [], start=1):
                cur.execute(
                    "INSERT INTO marker.turn_source (turn_id, rank, source, page, bot_chunk_ref, text) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (
                        turn[0],
                        rank,
                        s.get("source"),
                        int(s["page"]) if s.get("page") is not None else None,
                        s.get("chunk_id") or s.get("chunkId"),
                        s.get("text"),
                    ),
                )
    print("끝! (한 번에 저장됨)")


if __name__ == "__main__":
    main(sys.argv[1])
