"""질문 파일 → 봇 → 답 파일 테스트. 진짜 봇 · LLM 없이 가짜 봇(conftest.py)만 쓴다."""

import json

from connect.run_ask import load_jsonl, main, run
from judge.rule import judge

SRC = "행정안내.pdf"
QUESTIONS = [
    {
        "id": "q1",
        "type": "short",
        "text": "수수료는 얼마인가요?",
        "gold_answer": "수수료는 5,000원이다.",
        "gold_source": SRC,
        "gold_pages": [7],
    },
    {
        "id": "q2",
        "type": "short",
        "text": "신청 기간은 언제인가요?",
        "gold_answer": "신청 기간은 3월 1일부터 15일까지이다.",
        "gold_source": SRC,
        "gold_pages": [8],
    },
    {
        "id": "q3",
        "type": "short",
        "text": "담당 기관은 어디인가요?",
        "gold_answer": "담당 기관은 한국주택금융공사이다.",
        "gold_source": SRC,
        "gold_pages": [9],
    },
]


def bot_at(url):
    return {
        "name": "fake",
        "version": "v1",
        "url": url,
        "request": {"question_field": "message"},
        "timeout_sec": 5,
    }


def reply(answer, page):
    return (
        200,
        {
            "answer": answer,
            "llm": "fake-llm",
            "sources": [
                {
                    "source": SRC,
                    "page": page,
                    "chunk_id": f"d1-p{page}-c1",
                    "text": "...",
                }
            ],
        },
    )


def no_wait(seconds):
    pass


def test_e2e_questions_to_m0_verdicts(fake_bot, tmp_path):
    """E2E: 질문 3개 → 어댑터 → 답 파일 → m0 채점 → 판정 JSON (AGENTS.md "새 기능은 E2E 먼저")."""
    fb = fake_bot(
        [
            reply("수수료는 5,000원입니다.", 7),
            reply("3월 1일부터 15일까지예요.", 8),
            reply("국토교통부가 담당합니다.", 9),
        ]
    )
    out = tmp_path / "answers.jsonl"

    summary = run(bot_at(fb.url), QUESTIONS, out, sleep=no_wait)
    verdicts = [judge(r) for r in load_jsonl(out)]

    assert summary["ok"] == 3 and summary["stopped"] is None
    assert [v["questionId"] for v in verdicts] == ["q1", "q2", "q3"]
    assert [v["verdict"] for v in verdicts] == ["grounded", "grounded", "hallucination"]
    assert (
        verdicts[0]["evidenceChunkId"] == "d1-p7-c1"
    )  # 봇의 chunk_id를 m0가 근거로 집음


def test_answer_rows_have_data_format_and_m0_fields(fake_bot, tmp_path):
    """답 줄 = data-format 답 칸 + m0가 읽는 칸. 성공한 줄에는 error 칸이 없다."""
    fb = fake_bot([reply("5,000원입니다.", 7)])
    out = tmp_path / "answers.jsonl"

    run(bot_at(fb.url), QUESTIONS[:1], out, sleep=no_wait)
    row = load_jsonl(out)[0]

    assert fb.requests == [{"message": "수수료는 얼마인가요?"}]
    assert (
        row["questionId"] == "q1"
        and row["botVersion"] == "v1"
        and row["llm"] == "fake-llm"
    )
    assert row["sources"][0]["chunk_id"] == "d1-p7-c1"
    assert (
        row["id"] == "q1"
        and row["version"] == "v1"
        and row["question"] == "수수료는 얼마인가요?"
    )
    assert row["gold_pages"] == [7] and row["type"] == "short"
    assert row["attempts"] == 1 and "latency_ms" in row
    assert "error" not in row


def test_resume_skips_answered_and_retries_failed(fake_bot, tmp_path):
    """다시 실행하면 성공한 질문은 건너뛰고, 실패한 질문만 다시 묻는다."""
    out = tmp_path / "answers.jsonl"
    first = fake_bot(
        [reply("5,000원입니다.", 7), (503, {"detail": "busy"})]
    )  # q1 성공, q2부터 계속 503
    run(bot_at(first.url), QUESTIONS[:2], out, sleep=no_wait)

    second = fake_bot([reply("3월 1일부터 15일까지예요.", 8)])
    summary = run(bot_at(second.url), QUESTIONS[:2], out, sleep=no_wait)

    assert summary["skipped"] == 1 and summary["ok"] == 1
    assert second.requests == [
        {"message": "신청 기간은 언제인가요?"}
    ]  # q1은 다시 묻지 않음


def test_gave_up_question_is_recorded_and_run_continues(fake_bot, tmp_path):
    """한 질문이 3번 다 실패해도 error를 적고 다음 질문으로 간다. m0는 그 줄을 missed로 본다."""
    fb = fake_bot(
        [(503, {"detail": "busy"})] * 3 + [reply("3월 1일부터 15일까지예요.", 8)]
    )
    out = tmp_path / "answers.jsonl"

    summary = run(bot_at(fb.url), QUESTIONS[:2], out, sleep=no_wait)
    rows = load_jsonl(out)

    assert summary["failed"] == 1 and summary["ok"] == 1 and summary["stopped"] is None
    assert "3번 물어도 실패" in rows[0]["error"] and rows[0]["sources"] == []
    assert judge(rows[0])["verdict"] == "missed"
    assert "error" not in rows[1]


def test_fatal_error_stops_whole_run(fake_bot, tmp_path):
    """401(키 오류)이면 첫 질문에서 바로 멈추고, 답 줄을 남기지 않는다."""
    fb = fake_bot([(401, {"detail": "bad key"})])
    out = tmp_path / "answers.jsonl"

    summary = run(bot_at(fb.url), QUESTIONS, out, sleep=no_wait)

    assert summary["stopped"].startswith("fatal")
    assert len(fb.requests) == 1
    assert load_jsonl(out) == []


def test_stops_after_consecutive_failures(fake_bot, tmp_path):
    """키 오류를 500으로 주는 봇: 질문 3개가 연달아 실패하면 나머지는 묻지 않고 멈춘다."""
    fb = fake_bot([(500, {"detail": "Internal Server Error"})])
    out = tmp_path / "answers.jsonl"
    questions = [{**QUESTIONS[0], "id": f"q{i}"} for i in range(10)]

    summary = run(
        bot_at(fb.url), questions, out, sleep=no_wait, max_consecutive_failures=3
    )

    assert "연달아 실패" in summary["stopped"]
    assert summary["failed"] == 3
    assert len(fb.requests) == 9  # 3문항 × 3번, 나머지 7문항은 안 물음


def test_cli_writes_answers(fake_bot, tmp_path):
    """명령줄 실행: --bot · --questions · --out · --limit."""
    fb = fake_bot([reply("5,000원입니다.", 7)])
    bot_file = tmp_path / "bot.json"
    bot_file.write_text(json.dumps(bot_at(fb.url)), encoding="utf-8")
    q_file = tmp_path / "q.jsonl"
    q_file.write_text(
        "\n".join(json.dumps(q, ensure_ascii=False) for q in QUESTIONS),
        encoding="utf-8",
    )
    out = tmp_path / "answers.jsonl"

    code = main(
        [
            "--bot",
            str(bot_file),
            "--questions",
            str(q_file),
            "--out",
            str(out),
            "--limit",
            "2",
        ]
    )

    assert code == 0
    assert [r["questionId"] for r in load_jsonl(out)] == ["q1", "q2"]
