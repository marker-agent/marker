"""봇 연결 어댑터 테스트. 진짜 봇 · LLM 없이 가짜 봇(conftest.py)만 쓴다."""

import pytest
from connect.http_bot import BotBadResponseError, BotFatalError, BotGaveUpError, ask

OK = {"answer": "5,000원입니다."}


def make_bot(url, **kw):
    """테스트용 봇 설정. 필요한 것만 kw로 바꿔 쓴다."""
    bot = {
        "name": "fake",
        "version": "v1",
        "url": url,
        "request": {"question_field": "message"},
        "timeout_sec": 5,
    }
    bot.update(kw)
    return bot


def test_ask_sends_question_and_keeps_bot_answer(fake_bot):
    """질문을 message로 보내고, 답 · 근거 · llm을 data-format(PR #38) 모양으로 받는다."""
    fb = fake_bot(
        [
            (
                200,
                {
                    "answer": "5,000원입니다.",
                    "llm": "gemini-3.5-flash-lite",
                    "sources": [
                        {
                            "source": "a.pdf",
                            "page": 7,
                            "chunk_id": "f07-p7-c1",
                            "text": "수수료 5,000원",
                        }
                    ],
                },
            )
        ]
    )

    got = ask(make_bot(fb.url), "수수료는?")

    assert fb.requests == [{"message": "수수료는?"}]
    assert got["answer"] == "5,000원입니다."
    assert got["llm"] == "gemini-3.5-flash-lite"
    assert got["sources"] == [
        {
            "source": "a.pdf",
            "page": 7,
            "chunk_id": "f07-p7-c1",
            "text": "수수료 5,000원",
        }
    ]
    assert got["attempts"] == 1


def test_old_chunkId_key_becomes_chunk_id(fake_bot):
    """예전 data-format 이름(chunkId)으로 주는 봇도 chunk_id로 맞춘다."""
    fb = fake_bot(
        [
            (
                200,
                {
                    "answer": "답",
                    "sources": [{"source": "a.pdf", "page": 7, "chunkId": "f07-p7-c1"}],
                },
            )
        ]
    )

    assert ask(make_bot(fb.url), "질문")["sources"] == [
        {"source": "a.pdf", "page": 7, "chunk_id": "f07-p7-c1"}
    ]


def test_bot_without_sources_or_llm(fake_bot):
    """근거 · llm을 안 주는 봇도 있다. sources는 빈 목록, llm은 None."""
    fb = fake_bot([(200, {"answer": "모르겠어요."})])

    got = ask(make_bot(fb.url), "질문")

    assert got["sources"] == []
    assert got["llm"] is None


# ── 5단계: 봇이 아프거나 고장 났을 때 ─────────────────────────────
# 테스트에서는 진짜로 기다리지 않는다. sleep 대신 waits.append를 넘겨 "몇 초 기다리려 했는지"만 적는다.


def test_retries_503_then_succeeds(fake_bot):
    """503(붐빔)은 기다렸다 다시. 두 번 실패 후 세 번째에 답이 오면 성공, 기다림은 2초 → 4초로 늘린다."""
    fb = fake_bot([(503, {"detail": "busy"}), (503, {"detail": "busy"}), (200, OK)])
    waits = []

    got = ask(make_bot(fb.url), "질문", sleep=waits.append)

    assert got["answer"] == "5,000원입니다."
    assert got["attempts"] == 3
    assert waits == [2, 4]


def test_429_waits_as_long_as_retry_after(fake_bot):
    """429(한도)에 Retry-After 헤더가 오면, 봇이 말한 만큼 기다렸다 다시."""
    fb = fake_bot(
        [(429, {"detail": "quota"}, {"headers": {"Retry-After": "7"}}), (200, OK)]
    )
    waits = []

    got = ask(make_bot(fb.url), "질문", sleep=waits.append)

    assert got["attempts"] == 2
    assert waits == [7]


def test_401_stops_without_retry(fake_bot):
    """401(키 오류)은 다시 해도 똑같다. 한 번만 묻고 바로 멈춤 에러."""
    fb = fake_bot([(401, {"detail": "bad key"})])

    with pytest.raises(BotFatalError) as err:
        ask(make_bot(fb.url), "질문", sleep=lambda s: None)

    assert err.value.status == 401
    assert len(fb.requests) == 1


def test_gives_up_after_max_attempts(fake_bot):
    """계속 503이면 3번까지만 묻고 포기한다."""
    fb = fake_bot([(503, {"detail": "busy"})])
    waits = []

    with pytest.raises(BotGaveUpError) as err:
        ask(make_bot(fb.url), "질문", sleep=waits.append)

    assert err.value.attempts == 3
    assert len(fb.requests) == 3
    assert waits == [2, 4]  # 마지막 실패 뒤에는 기다리지 않는다


def test_timeout_is_retried(fake_bot):
    """봇이 시간 안에 답하지 않으면 다시 묻는다."""
    fb = fake_bot([(200, {"answer": "늦은 답"}, {"delay": 0.5}), (200, OK)])

    got = ask(make_bot(fb.url, timeout_sec=0.1), "질문", sleep=lambda s: None)

    assert got["answer"] == "5,000원입니다."
    assert got["attempts"] == 2


def test_broken_json_is_bad_response(fake_bot):
    """200인데 JSON이 아니면 봇 답이 이상한 것. 다시 묻지 않는다."""
    fb = fake_bot([(200, "<html>oops</html>")])

    with pytest.raises(BotBadResponseError):
        ask(make_bot(fb.url), "질문", sleep=lambda s: None)

    assert len(fb.requests) == 1


def test_missing_answer_is_bad_response(fake_bot):
    """200이고 JSON이지만 answer 칸이 없으면 봇 답이 이상한 것."""
    fb = fake_bot([(200, {"result": "다른 이름으로 줌"})])

    with pytest.raises(BotBadResponseError):
        ask(make_bot(fb.url), "질문", sleep=lambda s: None)
