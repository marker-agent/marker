"""봇 연결 에러 문구에서 비밀값 가리기 (#203). 에러 문구는 답 파일 error · 멈춤 이유를 거쳐 화면 · DB까지 간다.
키는 모두 지어낸 값."""

import json

import pytest
from connect.http_bot import BotBadResponseError, BotFatalError, BotGaveUpError, ask
from connect.redact import MASK, redact, secrets_of
from connect.run_ask import run

KEY = "sk-test-FAKEKEY1234567890"
ENV = {"FAKE_BOT_KEY": KEY}


def bot_with_key(url, **kw):
    bot = {
        "name": "fake",
        "version": "v1",
        "url": url,
        "headers": {
            "Authorization": "Bearer ${FAKE_BOT_KEY}",
            "X-Team": "marker-team-secret",
        },
        "request": {"question_field": "message"},
        "timeout_sec": 5,
        "max_attempts": 1,
    }
    bot.update(kw)
    return bot


def assert_clean(text, bot):
    for bad in (KEY, "FAKEKEY1234", "marker-team-secret", bot["url"], "127.0.0.1"):
        assert bad not in text, f"{bad!r}가 에러 문구에 남음: {text}"


# ── 가리는 함수 ─────────────────────────────────────────────


def test_secrets_are_header_values_env_values_and_url():
    bot = bot_with_key("https://bot.example.com/chat?api_key=QUERYKEY999")
    s = secrets_of(bot, ENV)
    assert KEY in s and "marker-team-secret" in s
    assert "https://bot.example.com/chat?api_key=QUERYKEY999" in s
    assert "bot.example.com" in s and "QUERYKEY999" in s


def test_redact_masks_known_values_and_key_like_patterns():
    bot = bot_with_key("https://bot.example.com/chat")
    msg = (
        f"401 Incorrect API key provided: {KEY}. "
        "url https://bot.example.com/chat, other sk-proj-ZZZZZZZZZZZZ, Bearer abc.def.ghi"
    )
    out = redact(msg, secrets_of(bot, ENV))
    assert_clean(out, bot)
    assert "sk-proj-ZZZZZZZZZZZZ" not in out and "abc.def.ghi" not in out
    assert (
        out.startswith("401 Incorrect API key provided") and MASK in out
    )  # 무슨 에러인지는 남음


def test_redact_keeps_plain_text():
    assert redact("봇이 503을 돌려줌", []) == "봇이 503을 돌려줌"


# ── 실제 에러 경로 (가짜 봇) ───────────────────────────────────


def test_fatal_error_body_echoing_key_is_masked(fake_bot):
    fb = fake_bot([(401, {"error": f"Incorrect API key provided: {KEY}", "url": "x"})])
    bot = bot_with_key(fb.url)
    with pytest.raises(BotFatalError) as e:
        ask(bot, "질문", sleep=lambda s: None, env=ENV)
    assert e.value.status == 401 and "401" in str(e.value)
    assert_clean(str(e.value), bot)
    assert fb.headers[0]["Authorization"] == f"Bearer {KEY}"  # 봇에는 진짜 키가 감


def test_bad_response_echoing_headers_is_masked(fake_bot):
    fb = fake_bot(
        [(200, f"not json, you sent Bearer {KEY} and X-Team marker-team-secret")]
    )
    bot = bot_with_key(fb.url)
    with pytest.raises(BotBadResponseError) as e:
        ask(bot, "질문", sleep=lambda s: None, env=ENV)
    assert "JSON이 아님" in str(e.value)
    assert_clean(str(e.value), bot)


def test_gave_up_error_is_masked(fake_bot):
    fb = fake_bot([(503, {"detail": f"upstream {KEY} down"})])
    bot = bot_with_key(fb.url)
    with pytest.raises(BotGaveUpError) as e:
        ask(bot, "질문", sleep=lambda s: None, env=ENV)
    assert "503" in str(e.value)
    assert_clean(str(e.value), bot)


def test_run_ask_error_and_stopped_fields_are_masked(fake_bot, tmp_path, monkeypatch):
    """답 파일 error 칸과 멈춤 이유(stopped)까지 — 서버가 화면 · DB에 쓰는 글"""
    monkeypatch.setenv("FAKE_BOT_KEY", KEY)
    fb = fake_bot([(200, f"<html>{KEY}</html>"), (401, {"error": f"bad key {KEY}"})])
    bot = bot_with_key(fb.url)
    out = tmp_path / "answers.jsonl"
    qs = [{"id": "q1", "text": "질문1"}, {"id": "q2", "text": "질문2"}]
    summary = run(bot, qs, out, sleep=lambda s: None)
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["error"] and "JSON이 아님" in rows[0]["error"]
    assert_clean(rows[0]["error"], bot)
    assert summary["stopped"] and "401" in summary["stopped"]
    assert_clean(summary["stopped"], bot)
