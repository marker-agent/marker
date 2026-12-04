"""봇 연결 어댑터 테스트. 진짜 봇 · LLM 없이 가짜 봇(conftest.py)만 쓴다."""

from connect.http_bot import ask


def make_bot(url, **kw):
    """테스트용 봇 설정. 필요한 것만 kw로 바꿔 쓴다."""
    bot = {"name": "fake", "version": "v1", "url": url,
           "request": {"question_field": "message"}, "timeout_sec": 5}
    bot.update(kw)
    return bot


def test_ask_sends_question_and_keeps_bot_answer(fake_bot):
    """질문을 message로 보내고, 답 · 근거 · llm을 data-format(PR #38) 모양으로 받는다."""
    fb = fake_bot([(200, {"answer": "5,000원입니다.", "llm": "gemini-3.5-flash-lite",
                          "sources": [{"source": "a.pdf", "page": 7, "chunk_id": "f07-p7-c1", "text": "수수료 5,000원"}]})])

    got = ask(make_bot(fb.url), "수수료는?")

    assert fb.requests == [{"message": "수수료는?"}]
    assert got["answer"] == "5,000원입니다."
    assert got["llm"] == "gemini-3.5-flash-lite"
    assert got["sources"] == [{"source": "a.pdf", "page": 7, "chunk_id": "f07-p7-c1", "text": "수수료 5,000원"}]
    assert got["attempts"] == 1


def test_old_chunkId_key_becomes_chunk_id(fake_bot):
    """예전 data-format 이름(chunkId)으로 주는 봇도 chunk_id로 맞춘다."""
    fb = fake_bot([(200, {"answer": "답", "sources": [{"source": "a.pdf", "page": 7, "chunkId": "f07-p7-c1"}]})])

    assert ask(make_bot(fb.url), "질문")["sources"] == [{"source": "a.pdf", "page": 7, "chunk_id": "f07-p7-c1"}]


def test_bot_without_sources_or_llm(fake_bot):
    """근거 · llm을 안 주는 봇도 있다. sources는 빈 목록, llm은 None."""
    fb = fake_bot([(200, {"answer": "모르겠어요."})])

    got = ask(make_bot(fb.url), "질문")

    assert got["sources"] == []
    assert got["llm"] is None
