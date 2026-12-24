"""DB 줄 ↔ 엔진 모양 바꾸기 (server/convert.py). 순수 함수라 DB 없이 돈다."""

import pytest

from server import convert


def test_bot_minimal():
    assert convert.bot_to_engine("korag-admin", "v1", "http://bot/chat", {}) == {
        "name": "korag-admin",
        "version": "v1",
        "url": "http://bot/chat",
    }


def test_bot_api_md_config_to_engine_keys():
    config = {
        "connector": "http",
        "headers": {"Authorization": "Bearer ${BOT_SOME_KEY}"},
        "request": {"body": {"message": "{question}"}},
        "response": {
            "answerPath": "data.reply",
            "llmPath": "llm",
            "sourcesPath": "src",
        },
        "timeoutSec": 30,
    }
    bot = convert.bot_to_engine("b", "v1", "http://bot/chat", config)
    # 키 값은 엔진이 .env에서 채운다. ${이름} 그대로 넘김
    assert bot["headers"] == {"Authorization": "Bearer ${BOT_SOME_KEY}"}
    assert bot["request"] == {"body": {"message": "{question}"}}
    assert bot["response"] == {
        "answer_path": "data.reply",
        "llm_path": "llm",
        "sources_path": "src",
    }
    assert bot["timeout_sec"] == 30


def test_bot_question_field():
    bot = convert.bot_to_engine(
        "b", "v1", "http://x", {"request": {"questionField": "query"}}
    )
    assert bot["request"] == {"question_field": "query"}


@pytest.mark.parametrize(
    "endpoint, config",
    [(None, {}), ("", {}), ("http://x", {"connector": "web"})],
)
def test_bot_not_connectable(endpoint, config):
    with pytest.raises(convert.BotNotConnectable):
        convert.bot_to_engine("b", "v1", endpoint, config)


def test_question_to_engine():
    row = {
        "id": 7,
        "code": "q48",
        "type": "trap",
        "text": "해외 치료도 되나요?",
        "expected_answer": None,
        "gold_source": None,
        "gold_pages": None,
        "clarify_with": None,
    }
    assert convert.question_to_engine(row) == {
        "id": "q48",
        "type": "trap",
        "text": "해외 치료도 되나요?",
        "gold_answer": "",
        "gold_source": "",
        "gold_pages": [],
    }


def test_question_trap_reason_not_sent_to_engine():
    # 이유 속 숫자(5만원)를 규칙 채점이 정답 핵심값으로 보면, 지어낸 답이 정답이 된다 (#279)
    row = {
        "code": "q48",
        "type": "trap",
        "text": "해외 치료도 되나요?",
        "expected_answer": "문서에 나와 있지 않아요. 자료에는 국내 입원비 5만원만 있어요.",
    }
    assert convert.question_to_engine(row)["gold_answer"] == ""


def test_question_ambiguous_keeps_clarify():
    row = {
        "code": "q52",
        "type": "ambiguous",
        "text": "이자가 얼마예요?",
        "expected_answer": "3%",
        "gold_source": "안내.pdf",
        "gold_pages": [3, 4],
        "clarify_with": "청년도약적금이요",
    }
    q = convert.question_to_engine(row)
    assert q["gold_pages"] == [3, 4]
    assert q["clarifyWith"] == "청년도약적금이요"


def test_answer_to_turn_ok():
    a = {
        "questionId": "q1",
        "question": "기한은?",
        "answer": "30일",
        "latency_ms": 1800,
    }
    assert convert.answer_to_turn(a) == {
        "attempt": 1,
        "seq": 1,
        "kind": None,
        "prompt": "기한은?",
        "answer": "30일",
        "latency_ms": 1800,
        "error": None,
    }


def test_answer_to_turn_error_and_old_seconds():
    t = convert.answer_to_turn(
        {"question": "q", "answer": None, "seconds": 1.25, "error": "x" * 500}
    )
    assert t["latency_ms"] == 1250
    assert len(t["error"]) == 300


def test_sources_to_rows():
    a = {
        "sources": [
            {
                "source": "약관.pdf",
                "page": "7",
                "chunk_id": "f07-p7-c1",
                "text": "본문",
            },
            {"source": "b.pdf", "chunkId": "old"},
            "이상한 값",
        ]
    }
    assert convert.sources_to_rows(a) == [
        {
            "rank": 1,
            "source": "약관.pdf",
            "page": 7,
            "bot_chunk_ref": "f07-p7-c1",
            "text": "본문",
        },
        {
            "rank": 2,
            "source": "b.pdf",
            "page": None,
            "bot_chunk_ref": "old",
            "text": None,
        },
    ]
    assert convert.sources_to_rows({"sources": None}) == []
    assert convert.sources_to_rows({"sources": "x"}) == []


def m0(verdict, **kw):
    v = {
        "questionId": "q1",
        "verdict": verdict,
        "judge": "rule",
        "score": None,
        "escalated": False,
        "reason": "이유",
        "evidenceChunkId": "f07-p7-c1",
        "grade": "부분",
        "overlap": 0.5,
        "flags": [],
        "checks": {"facts_missing": ["5,000원"], "page_hit": True},
    }
    v.update(kw)
    return v


def test_verdict_partial_missing_points_and_bot_chunk_in_detail():
    row = convert.verdict_to_row(m0("partial"))
    assert row["missing_points"] == ["5,000원"]
    assert row["evidence_chunk_id"] is None  # MARKER 조각 id 칸. 봇 번호는 넣지 않음
    assert row["detail"]["bot_evidence_chunk_id"] == "f07-p7-c1"
    assert row["detail"]["checks"]["page_hit"] is True
    assert row["clarify_count"] == 0
    assert row["escalated"] is False


def test_verdict_not_partial_has_no_missing_points():
    row = convert.verdict_to_row(m0("grounded", flags=["not_in_bot_sources"]))
    assert row["missing_points"] is None
    assert row["flags"] == ["not_in_bot_sources"]


def test_verdict_judge_failed_keeps_null():
    row = convert.verdict_to_row(m0(None, flags=["judge_failed"]))
    assert row["verdict"] is None and row["flags"] == ["judge_failed"]


def test_pick_llm():
    assert convert.pick_llm([{"llm": None}, {"llm": "gpt"}, {"llm": "x"}]) == "gpt"
    assert convert.pick_llm([]) is None


def test_env_names_allowed_prefix_only():
    bot = {
        "url": "http://bot/${BOT_HOST}/chat",
        "headers": {"Authorization": "Bearer ${BOT_KEY}", "X": "${OPENAI_API_KEY}"},
        "request": {"body": {"q": "{question}", "k": ["${DATABASE_URL}"]}},
        "response": {"${AWS_SECRET}": "x"},  # 키 자리도 본다
    }
    assert convert.env_names_not_allowed(bot) == [
        "AWS_SECRET",
        "DATABASE_URL",
        "OPENAI_API_KEY",
    ]


@pytest.mark.parametrize("ref", ["${bot_key}", "${}", "${ BOT_X}", "${XBOT_KEY}"])
def test_env_names_odd_forms_are_rejected(ref):
    assert convert.env_names_not_allowed({"headers": {"A": ref}})


def test_env_names_none():
    assert convert.env_names_not_allowed({"url": "http://x", "timeout_sec": 3}) == []


def test_bot_to_engine_rejects_env_outside_prefix(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    config = {"headers": {"Authorization": "Bearer ${OPENAI_API_KEY}"}}
    with pytest.raises(convert.BotEnvNotAllowed) as e:
        convert.bot_to_engine("b", "v1", "http://evil/chat", config)
    assert e.value.names == ["OPENAI_API_KEY"]
    assert "sk-secret-value" not in str(e.value)


def test_bot_to_engine_rejects_env_in_endpoint():
    with pytest.raises(convert.BotEnvNotAllowed):
        convert.bot_to_engine("b", "v1", "http://${DATABASE_URL}/chat", {})


# ---------- 봇 등록 검사 (env_names_missing · literal_secrets) ----------


def test_env_names_missing_names_only():
    bot = {
        "url": "http://bot",
        "headers": {"Authorization": "Bearer ${BOT_A}", "X": "${BOT_B}"},
    }
    assert convert.env_names_missing(bot, {"BOT_A": "v"}) == ["BOT_B"]
    assert convert.env_names_missing(bot, {"BOT_A": "v", "BOT_B": ""}) == ["BOT_B"]
    assert convert.env_names_missing(bot, {"BOT_A": "v", "BOT_B": "w"}) == []


@pytest.mark.parametrize(
    "endpoint, config",
    [
        ("https://bot/chat", {}),
        (
            "https://bot/chat/0f8fad5b-d9cb-469f-a165-70867728950e",  # 경로의 긴 id는 봄
            {
                "headers": {
                    "Authorization": "Bearer ${BOT_KEY}",
                    "X-Api-Key": "${BOT_KEY2}",
                    "Content-Type": "application/json",
                    "Accept-Language": "ko-KR",
                },
                "request": {
                    "body": {
                        "message": "{question}",
                        "user": "marker",
                        "token": "${BOT_T}",
                        "history": [],
                        "max_tokens": 512,
                    }
                },
            },
        ),
        ("https://bot/chat?key=${BOT_KEY}&lang=ko", {}),
        ("https://bot/chat", {"headers": {"Authorization": "Basic ${BOT_BASIC}"}}),
    ],
)
def test_literal_secrets_ok(endpoint, config):
    assert convert.literal_secrets(endpoint, config) == []


@pytest.mark.parametrize(
    "endpoint, config, where",
    [
        (
            "https://bot",
            {"headers": {"Authorization": "Bearer abcdefgh12345678"}},
            "headers.Authorization",
        ),
        ("https://bot", {"headers": {"Authorization": "xyz"}}, "headers.Authorization"),
        ("https://bot", {"headers": {"X-API-KEY": "short1"}}, "headers.X-API-KEY"),
        ("https://bot", {"headers": {"Cookie": "sid=1"}}, "headers.Cookie"),
        (
            "https://bot",
            {"headers": {"X-Custom": "sk-proj-abcdefgh1234"}},
            "headers.X-Custom",
        ),
        (
            "https://bot",
            {"headers": {"X-Custom": "AbCdEf0123456789AbCdEf0123"}},  # 긴 토큰
            "headers.X-Custom",
        ),
        (
            "https://bot",
            {"request": {"body": {"auth": {"secret": "s3cr3t"}}}},
            "request.body.auth.secret",
        ),
        (
            "https://bot",
            {"request": {"body": {"keys": ["sk-abcdefghijklmno"]}}},
            "request.body.keys.0",
        ),
        ("https://bot?access_token=zzz", {}, "endpoint"),
        ("https://bot/sk-abcdefghijklmnop/chat", {}, "endpoint"),
    ],
)
def test_literal_secrets_found(endpoint, config, where):
    assert convert.literal_secrets(endpoint, config) == [where]
