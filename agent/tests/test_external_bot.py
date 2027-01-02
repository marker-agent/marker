"""외부 챗봇 API 연결 (#101): 헤더 · 키, 보내는 모양, 받는 모양. 가짜 봇으로 검사한다."""

import json

import pytest
from connect.http_bot import (
    _MISSING,
    BotBadResponseError,
    BotConfigError,
    BotFatalError,
    ask,
    build_request,
    get_path,
    normalize_sources,
)
from connect.run_ask import run

NO_WAIT = lambda s: None
ENV = {"SOME_BOT_KEY": "sk-test-123"}


def external(fb, **over):
    """모양이 다른 외부 봇 설정 (키 · 본문 틀 · 깊은 답 위치)."""
    bot = {
        "name": "some-bank-bot",
        "version": "v1-finance",
        "url": fb.url,
        "headers": {"Authorization": "Bearer ${SOME_BOT_KEY}", "X-Client": "marker"},
        "request": {
            "body": {"query": "{question}", "user": "marker", "options": {"lang": "ko"}}
        },
        "response": {
            "answer_path": "data.reply",
            "llm_path": "meta.model",
            "sources_path": "data.refs",
        },
    }
    bot.update(over)
    return bot


REPLY = {
    "data": {
        "reply": "연 200만 원까지 보장돼요.",
        "refs": [{"source": "약관.pdf", "page": 7, "chunkId": "f07-p7-c1"}],
    },
    "meta": {"model": "gpt-x-mini"},
}


def test_external_bot_headers_body_and_answer_path(fake_bot):
    fb = fake_bot([(200, REPLY)])
    got = ask(external(fb), "해외 치료도 되나요?", sleep=NO_WAIT, env=ENV)

    assert fb.requests == [
        {"query": "해외 치료도 되나요?", "user": "marker", "options": {"lang": "ko"}}
    ]
    assert fb.headers[0]["Authorization"] == "Bearer sk-test-123"
    assert fb.headers[0]["X-Client"] == "marker"
    assert got["answer"] == "연 200만 원까지 보장돼요."
    assert got["llm"] == "gpt-x-mini"
    assert got["sources"] == [
        {"source": "약관.pdf", "page": 7, "chunk_id": "f07-p7-c1"}
    ]
    assert got["attempts"] == 1


def test_list_index_in_path(fake_bot):
    """OpenAI 모양처럼 목록 안에 답이 있어도 'choices.0.message.content'로 꺼낸다."""
    fb = fake_bot(
        [(200, {"choices": [{"message": {"content": "네, 됩니다."}}], "model": "m"})]
    )
    bot = external(
        fb, response={"answer_path": "choices.0.message.content", "llm_path": "model"}
    )
    got = ask(bot, "q", sleep=NO_WAIT, env=ENV)
    assert (got["answer"], got["llm"], got["sources"]) == ("네, 됩니다.", "m", [])


def test_question_inside_longer_string():
    """틀 안 문장 속의 {question}도 바꾼다 (예: 프롬프트를 통째로 보내는 API)."""
    body, _ = build_request(
        {"request": {"body": {"prompt": "질문: {question}\n답:"}}}, "환급금은?", env={}
    )
    assert json.loads(body) == {"prompt": "질문: 환급금은?\n답:"}


def test_old_config_still_works():
    """지금 우리 봇 설정(question_field만)은 그대로: {message: 질문}, 헤더는 Content-Type 하나."""
    body, headers = build_request(
        {"request": {"question_field": "message"}}, "질문", env={}
    )
    assert json.loads(body) == {"message": "질문"}
    assert headers == {"Content-Type": "application/json; charset=utf-8"}
    body, _ = build_request({}, "질문", env={})
    assert json.loads(body) == {"message": "질문"}


def test_missing_key_stops_before_asking_and_hides_nothing_secret(fake_bot):
    fb = fake_bot([(200, REPLY)])
    with pytest.raises(BotConfigError) as e:
        ask(external(fb), "q", sleep=NO_WAIT, env={})
    assert "SOME_BOT_KEY" in str(e.value)
    assert isinstance(e.value, BotFatalError)  # run_ask가 바로 멈추는 종류
    assert fb.requests == []  # 키 없이 봇을 부르지 않음


def test_key_value_never_in_error_message(fake_bot):
    """봇이 401을 줘도 에러 메시지에 우리 키 값이 나오지 않는다."""
    fb = fake_bot([(401, {"detail": "invalid key"})])
    with pytest.raises(BotFatalError) as e:
        ask(external(fb), "q", sleep=NO_WAIT, env=ENV)
    assert "sk-test-123" not in str(e.value)


def test_missing_answer_path_is_bad_response(fake_bot):
    fb = fake_bot([(200, {"data": {"text": "다른 칸"}})])
    with pytest.raises(BotBadResponseError, match="data.reply"):
        ask(external(fb), "q", sleep=NO_WAIT, env=ENV)


def test_optional_paths_missing_are_none(fake_bot):
    fb = fake_bot([(200, {"data": {"reply": "답"}})])
    got = ask(external(fb), "q", sleep=NO_WAIT, env=ENV)
    assert got["llm"] is None and got["sources"] == []


def test_get_path():
    data = {"a": {"b": [{"c": 1}]}}
    assert get_path(data, "a.b.0.c") == 1
    assert (
        get_path(data, "a.x") is _MISSING and get_path(data, "a.b.5.c") is _MISSING
    )  # 둘 다 없음
    assert (
        get_path({"answer": None}, "answer") is None
    )  # 칸은 있는데 값이 null이면 null


def test_sources_not_a_list_becomes_empty():
    assert normalize_sources({"source": "a.pdf"}) == []
    assert normalize_sources(["문자열", {"source": "a.pdf"}]) == [{"source": "a.pdf"}]


def test_run_ask_with_external_bot(fake_bot, tmp_path, monkeypatch):
    """질문 파일 → 외부 봇 → data-format 답 파일 (MARKER가 바꿔서 저장, 답 모양은 그대로)."""
    monkeypatch.setenv("SOME_BOT_KEY", "sk-test-123")
    fb = fake_bot([(200, REPLY)])
    out = tmp_path / "answers.jsonl"
    summary = run(
        external(fb),
        [{"id": "q1", "text": "해외 치료?", "gold_answer": "보장 안 함"}],
        out,
        sleep=NO_WAIT,
    )
    assert summary["ok"] == 1 and summary["stopped"] is None
    row = json.loads(out.read_text(encoding="utf-8"))
    assert (
        row["botName"] == "some-bank-bot"
        and row["answer"] == "연 200만 원까지 보장돼요."
    )
    assert row["llm"] == "gpt-x-mini" and row["sources"][0]["chunk_id"] == "f07-p7-c1"
    assert row["gold_answer"] == "보장 안 함"


def test_run_ask_stops_when_key_missing(fake_bot, tmp_path, monkeypatch):
    monkeypatch.delenv("SOME_BOT_KEY", raising=False)
    fb = fake_bot([(200, REPLY)])
    summary = run(
        external(fb),
        [{"id": "q1", "text": "q"}, {"id": "q2", "text": "q"}],
        tmp_path / "a.jsonl",
        sleep=NO_WAIT,
    )
    assert (
        summary["stopped"].startswith("fatal") and "SOME_BOT_KEY" in summary["stopped"]
    )
    assert fb.requests == []


def test_dollar_brace_in_question_is_sent_as_text():
    # 질문 속 ${이름}은 키 값으로 바꾸지 않고 글자 그대로 보낸다 (#102 리뷰 Important 1)
    env = {"FAKE_SECRET": "s3cr3t-value"}
    q = "셸에서 ${FAKE_SECRET} 쓰는 법? 요금이 ${PRICE}원인가요?"  # PRICE는 env에 없음 → 멈추면 안 됨
    body, _ = build_request(
        {"request": {"body": {"q": "{question}", "w": "질문: {question}"}}}, q, env=env
    )
    sent = json.loads(body)
    assert sent == {"q": q, "w": "질문: " + q}
    assert "s3cr3t-value" not in body.decode("utf-8")


def test_dollar_brace_in_template_still_filled():
    body, _ = build_request(
        {"request": {"body": {"auth": "${SOME_BOT_KEY}", "q": "{question}"}}},
        "질문",
        env=ENV,
    )
    assert json.loads(body) == {"auth": "sk-test-123", "q": "질문"}


@pytest.mark.parametrize("value", [["답"], {"content": "답"}, 3, None])
def test_answer_not_text_is_bad_response(fake_bot, value):
    # answer_path가 글자가 아닌 값을 가리키면 그 질문만 실패 (#102 리뷰 Important 2)
    fb = fake_bot([(200, {"data": {"reply": value}})])
    with pytest.raises(BotBadResponseError, match="글자가 아님"):
        ask(external(fb), "q", sleep=NO_WAIT, env=ENV)


def test_answer_path_one_step_short_is_caught(fake_bot):
    # "choices.0.message.content" 대신 "choices.0.message"를 적은 실수
    fb = fake_bot(
        [(200, {"choices": [{"message": {"role": "assistant", "content": "답"}}]})]
    )
    bot = external(fb, response={"answer_path": "choices.0.message"})
    with pytest.raises(BotBadResponseError):
        ask(bot, "q", sleep=NO_WAIT, env=ENV)


def test_llm_not_text_becomes_none(fake_bot):
    fb = fake_bot([(200, {"data": {"reply": "답"}, "meta": {"model": {"name": "x"}}})])
    assert ask(external(fb), "q", sleep=NO_WAIT, env=ENV)["llm"] is None


def test_korean_in_header_is_config_error():
    with pytest.raises(BotConfigError, match="헤더 X-Team"):
        build_request({"headers": {"X-Team": "마커"}}, "q", env={})


def test_null_headers_and_request_use_defaults():
    body, headers = build_request({"headers": None, "request": None}, "질문", env={})
    assert json.loads(body) == {"message": "질문"}
    assert headers == {"Content-Type": "application/json; charset=utf-8"}


def test_run_ask_reads_repo_root_env():
    from pathlib import Path

    from connect.run_ask import REPO_ENV

    assert REPO_ENV == Path(__file__).resolve().parents[2] / ".env"


# --- 답이 여러 말풍선으로 올 때 (#376, 카카오톡 스킬 서버 모양) ---

KAKAO_ALL = {"answer_path": "template.outputs.*.simpleText.text"}


def kakao(*outputs):
    return {"version": "2.0", "template": {"outputs": list(outputs)}}


def bubble(text):
    return {"simpleText": {"text": text}}


def ask_kakao(fake_bot, reply, response=KAKAO_ALL):
    fb = fake_bot([(200, reply)])
    return ask(external(fb, response=response), "q", sleep=NO_WAIT, env=ENV)["answer"]


def test_star_path_reads_every_bubble_in_order(fake_bot):
    reply = kakao(bubble("안내드릴게요."), bubble("진짜 답은 3년이에요."))
    assert ask_kakao(fake_bot, reply) == "안내드릴게요.\n진짜 답은 3년이에요."


def test_star_path_with_one_bubble_is_same_as_index(fake_bot):
    reply = kakao(bubble("3년이에요."))
    index = {"answer_path": "template.outputs.0.simpleText.text"}
    assert ask_kakao(fake_bot, reply) == ask_kakao(fake_bot, reply, index)


def test_star_path_shows_bubble_it_could_not_read(fake_bot):
    # 카드를 조용히 빼면 답이 다 온 것처럼 보인다 → 못 읽었다고 그 자리에 남긴다
    reply = kakao(bubble("3년이에요."), {"textCard": {"title": "청구 안내"}})
    assert ask_kakao(fake_bot, reply) == "3년이에요.\n[MARKER가 못 읽은 답: textCard]"


@pytest.mark.parametrize(
    "reply",
    [
        kakao({"textCard": {"title": "청구 안내"}}),  # 읽을 글이 하나도 없음
        kakao(),
        {"version": "2.0", "useCallback": True},  # 늦게 오는 답
        {"template": {"outputs": {"simpleText": {"text": "목록이 아님"}}}},
    ],
)
def test_star_path_without_any_text_is_bad_response(fake_bot, reply):
    with pytest.raises(BotBadResponseError, match="칸이 없음"):
        ask_kakao(fake_bot, reply)


def test_star_path_non_text_value_is_bad_response(fake_bot):
    with pytest.raises(BotBadResponseError, match="글자가 아님"):
        ask_kakao(fake_bot, kakao(bubble("3년이에요."), bubble(None)))


def test_star_path_at_the_ends(fake_bot):
    # 목록이 맨 위에 있거나, 목록 안이 바로 글자일 때
    assert ask_kakao(fake_bot, [{"t": "가"}, {"t": "나"}], {"answer_path": "*.t"}) == (
        "가\n나"
    )
    assert ask_kakao(fake_bot, {"a": ["가", "나"]}, {"answer_path": "a.*"}) == "가\n나"
