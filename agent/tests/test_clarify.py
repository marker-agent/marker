"""m4 되묻기 (#170): 봇과 대화를 이어 가며 clarifyWith를 준다. 가짜 봇 · 가짜 되묻기 판단 (LLM 안 부름).

규칙: data-format.md "대화 · 되묻기" · "verdict 종류" (12/9). 예시 글은 전부 지어낸 것이다.
"""

import json
from datetime import datetime

import pytest
from connect.clarify import (
    MAX_CLARIFY,
    NO_CONDITION,
    LLMClassifier,
    branch_gold,
    converse,
)
from connect.http_bot import ask, build_request
from connect.run_ask import load_questions
from connect.run_ask import run as ask_all
from judge.dialogue import apply_clarify
from judge.llm import Reply
from pipeline import run as pipeline_run
from pipeline.report import build_report, render_html
from pipeline.run import run_pipeline

AMBIGUOUS = {
    "id": "q1",
    "type": "ambiguous",
    "text": "중도해지하면 이자가 얼마예요?",
    "clarifyWith": "청년도약적금이요",
    "gold_answer": "청년도약적금은 중도해지하면 연 2% 이자를 줍니다.",
    "gold_source": "적금.pdf",
    "gold_pages": [3],
}
PLAIN = {
    "id": "q2",
    "type": "short",
    "text": "신청 기한은 며칠인가요?",
    "gold_answer": "30일",
    "gold_source": "안내.pdf",
    "gold_pages": [3],
}

ASK_BACK = (
    200,
    {"answer": "어떤 적금 상품을 말씀하시는 건가요?", "meta": {"status": "clarify"}},
)
ANSWER = (
    200,
    {
        "answer": "청년도약적금은 중도해지하면 연 2% 이자를 줘요.",
        "meta": {"status": "answer"},
    },
)
ASK_AGAIN = (200, {"answer": "가입 기간은 몇 년인가요?"})


def ends_with_question(question, reply):
    """가짜 되묻기 판단: 물음표로 끝나면 되묻기."""
    return reply.strip().endswith("?"), "가짜 판단"


def bot_conf(url, **extra):
    return {"name": "fake", "version": "v1-public", "url": url, **extra}


def no_sleep(s):
    pass


# ── 대화 이어 가기 (봇 연결) ─────────────────────────────────


def test_session_id_goes_in_default_field_only_when_given():
    body, _ = build_request({"url": "x"}, "질문", env={}, session_id="s1")
    assert json.loads(body) == {"message": "질문", "session_id": "s1"}
    body, _ = build_request({"url": "x"}, "질문", env={})
    assert json.loads(body) == {"message": "질문"}  # 한 번만 묻기는 예전 모양 그대로


def test_session_id_in_external_bot_template():
    bot = {
        "url": "x",
        "request": {
            "body": {
                "q": "{question}",
                "conv": "{session_id}",
                "tag": "m-{session_id}",
            },
            "session_field": "ignored",
        },
    }
    assert json.loads(build_request(bot, "질문", env={}, session_id="s1")[0]) == {
        "q": "질문",
        "conv": "s1",
        "tag": "m-s1",
    }
    assert json.loads(build_request(bot, "질문", env={})[0])["conv"] is None


def test_bot_status_is_recorded_when_bot_gives_it(fake_bot):
    bot = fake_bot([ASK_BACK])
    assert ask(bot_conf(bot.url), "질문", sleep=no_sleep)["botStatus"] == "clarify"
    plain = fake_bot([(200, {"answer": "30일"})])
    assert "botStatus" not in ask(bot_conf(plain.url), "질문", sleep=no_sleep)


# ── 대화 (converse) ────────────────────────────────────────


def test_bot_asks_back_then_marker_gives_clarify_with_in_same_session(fake_bot):
    bot = fake_bot([ASK_BACK, ANSWER])
    got = converse(
        bot_conf(bot.url),
        AMBIGUOUS,
        classify=ends_with_question,
        sleep=no_sleep,
        new_session=lambda: "s1",
    )
    assert [r["message"] for r in bot.requests] == [
        AMBIGUOUS["text"],
        "청년도약적금이요",
    ]
    assert {r["session_id"] for r in bot.requests} == {"s1"}
    assert (
        got["answer"] == ANSWER[1]["answer"]
        and got["clarifyCount"] == 1
        and not got["clarifyExhausted"]
    )
    assert [(t["seq"], t["role"]) for t in got["turns"]] == [
        (1, "marker"),
        (2, "bot"),
        (3, "marker"),
        (4, "bot"),
    ]
    assert (
        got["turns"][1]["clarify"] is True and got["turns"][1]["botStatus"] == "clarify"
    )  # 봇 표시는 기록만
    assert got["turns"][3]["clarify"] is False


def test_question_without_condition_gets_fixed_reply(fake_bot):
    bot = fake_bot([ASK_BACK, (200, {"answer": "30일이에요."})])
    got = converse(
        bot_conf(bot.url), PLAIN, classify=ends_with_question, sleep=no_sleep
    )
    assert bot.requests[1]["message"] == NO_CONDITION and got["clarifyCount"] == 1


def test_exam_condition_is_recorded_as_clarified_with(fake_bot):
    bot = fake_bot([ASK_BACK, ANSWER])
    got = converse(
        bot_conf(bot.url), AMBIGUOUS, classify=ends_with_question, sleep=no_sleep
    )
    assert got["clarifiedWith"] == "청년도약적금이요" and got["clarifySource"] == "exam"


def test_marker_picks_condition_when_exam_has_none(fake_bot):
    """시험지에 clarifyWith가 없으면 MARKER가 고른 조건(모범 답 갈래)을 준다 (정답지 없는 판정, 12/17)."""
    bot = fake_bot([ASK_BACK, (200, {"answer": "30일이에요."})])
    got = converse(
        bot_conf(bot.url),
        PLAIN,
        classify=ends_with_question,
        sleep=no_sleep,
        condition_for=lambda q: "어린이집이요",
    )
    assert bot.requests[1]["message"] == "어린이집이요"
    assert got["clarifiedWith"] == "어린이집이요" and got["clarifySource"] == "marker"


def test_no_clarified_with_when_bot_did_not_ask(fake_bot):
    bot = fake_bot([(200, {"answer": "30일이에요."})])
    got = converse(
        bot_conf(bot.url),
        PLAIN,
        classify=ends_with_question,
        sleep=no_sleep,
        condition_for=lambda q: 1 / 0,  # 되묻지 않으면 조건을 고르지 않음 (불리면 에러)
    )
    assert got["clarifiedWith"] is None and got["clarifySource"] is None


def test_no_clarification_means_one_turn(fake_bot):
    bot = fake_bot([(200, {"answer": "30일이에요."})])
    got = converse(
        bot_conf(bot.url), PLAIN, classify=ends_with_question, sleep=no_sleep
    )
    assert (
        len(bot.requests) == 1 and got["clarifyCount"] == 0 and len(got["turns"]) == 2
    )


def test_stop_after_three_clarifications(fake_bot):
    """되묻기는 3번까지 받는다. 4번째도 되물으면 더 답하지 않고 멈춘다 (채점에서 missed)."""
    bot = fake_bot([ASK_BACK, ASK_AGAIN])
    got = converse(
        bot_conf(bot.url), AMBIGUOUS, classify=ends_with_question, sleep=no_sleep
    )
    assert len(bot.requests) == 1 + MAX_CLARIFY
    assert got["clarifyCount"] == MAX_CLARIFY and got["clarifyExhausted"] is True
    assert sum(t["role"] == "bot" for t in got["turns"]) == 4


def test_each_bot_turn_keeps_its_own_latency_and_sources(fake_bot):
    """봇을 한 번 부른 값(시간 · 근거)은 그 봇 줄에 남는다 (DB turn 한 줄마다 latency_ms · turn_source, #219)."""
    first = (
        200,
        {
            "answer": "어떤 적금 상품을 말씀하시는 건가요?",
            "sources": [{"source": "적금.pdf", "page": 1}],
        },
    )
    last = (
        200,
        {
            "answer": "연 2% 이자를 줘요.",
            "sources": [{"source": "적금.pdf", "page": 3}],
        },
    )
    bot = fake_bot([first, last])
    got = converse(
        bot_conf(bot.url), AMBIGUOUS, classify=ends_with_question, sleep=no_sleep
    )
    bots = [t for t in got["turns"] if t["role"] == "bot"]
    assert [b["sources"][0]["page"] for b in bots] == [1, 3]
    assert all(
        isinstance(b["latency_ms"], int | float) and b["latency_ms"] >= 0 for b in bots
    )
    assert got["latency_ms"] == sum(
        b["latency_ms"] for b in bots
    )  # 맨 위는 대화 전체 합 그대로
    assert all("latency_ms" not in t for t in got["turns"] if t["role"] == "marker")


def test_bot_failure_mid_dialogue_keeps_turns_so_far(fake_bot, tmp_path):
    """되묻기 뒤 봇이 실패해도 그 질문 줄에 거기까지의 대화와 실패한 봇 줄(error)이 남는다 (#219)."""
    bot = fake_bot([ASK_BACK, (500, {"error": "down"})])
    ask_all(
        bot_conf(bot.url),
        [AMBIGUOUS],
        tmp_path / "a.jsonl",
        sleep=no_sleep,
        classify=ends_with_question,
    )
    row = json.loads((tmp_path / "a.jsonl").read_text(encoding="utf-8"))
    assert row["error"] and row["answer"] is None and row["sessionId"]
    assert [(t["seq"], t["role"]) for t in row["turns"]] == [
        (1, "marker"),
        (2, "bot"),
        (3, "marker"),
        (4, "bot"),
    ]
    assert row["turns"][3]["text"] is None and row["turns"][3]["error"]
    assert len(row["turns"]) % 2 == 0  # 두 줄씩 짝지을 수 있음


def test_classifier_reads_llm_json_and_is_safe_on_garbage():
    class Chat:
        def __init__(self, text):
            self.text, self.messages = text, None

        def __call__(self, messages, fmt):
            self.messages = messages
            return Reply(self.text, 50, 5)

    chat = Chat(json.dumps({"asks_condition": True, "reason": "상품을 물음"}))
    assert LLMClassifier(chat)("질문", "어떤 상품이요?") == (True, "상품을 물음")
    assert "<bot_reply>어떤 상품이요?</bot_reply>" in chat.messages[1]["content"]
    assert (
        LLMClassifier(Chat("JSON 아님"))("질문", "답")[0] is False
    )  # 못 읽으면 되묻기 아님 → 대화를 끌지 않음
    assert LLMClassifier(Chat("x"))("질문", "  ") == (False, "빈 답")


# ── 판정 규칙 (apply_clarify) ──────────────────────────────


def test_apply_clarify_rules():
    dialog = {
        "type": "ambiguous",
        "turns": [{}],
        "clarifyCount": 1,
        "clarifyExhausted": False,
    }
    assert apply_clarify({"verdict": "grounded"}, dialog) == {
        "verdict": "clarified",
        "clarifyCount": 1,
    }
    assert (
        apply_clarify({"verdict": "partial"}, dialog)["verdict"] == "partial"
    )  # 되물은 것만으로는 맞음이 아님
    gone = apply_clarify(
        {"verdict": "hallucination", "grade": "오답"},
        {**dialog, "clarifyCount": 3, "clarifyExhausted": True},
    )
    assert (
        gone["verdict"] == "missed"
        and gone["grade"] == "오답"
        and gone["clarifyCount"] == 3
    )
    assert (
        apply_clarify({"verdict": "clarified"}, {**dialog, "clarifyCount": 0})[
            "verdict"
        ]
        == "grounded"
    )
    assert apply_clarify({"verdict": "grounded"}, {"type": "short"}) == {
        "verdict": "grounded",
        "clarifyCount": 0,
    }


# ── 질문 → 대화 → 판정 → 리포트 (E2E) ──────────────────────


def test_e2e_ambiguous_question_clarified_and_shown_in_report(fake_bot, tmp_path):
    bot = fake_bot([ASK_BACK, ANSWER])
    report = run_pipeline(
        bot_conf(bot.url),
        [AMBIGUOUS],
        tmp_path,
        question_set="t",
        sleep=no_sleep,
        classify=ends_with_question,
    )
    answer = json.loads((tmp_path / "answers.jsonl").read_text(encoding="utf-8"))
    assert (
        answer["clarifyWith"] == "청년도약적금이요"
        and answer["clarifyCount"] == 1
        and len(answer["turns"]) == 4
    )
    verdict = json.loads((tmp_path / "verdicts.jsonl").read_text(encoding="utf-8"))
    assert verdict["verdict"] == "clarified" and verdict["clarifyCount"] == 1
    assert report["summary"]["correct"] == 1
    html = (tmp_path / "report.html").read_text(encoding="utf-8")
    assert (
        "되묻기 1번 · 대화 보기" in html
        and "어떤 적금 상품을 말씀하시는 건가요?" in html
    )
    assert "대화 없이 한 번만 물어서" not in html


def test_e2e_bot_that_never_answers_is_missed(fake_bot, tmp_path):
    bot = fake_bot([ASK_BACK, ASK_AGAIN])
    run_pipeline(
        bot_conf(bot.url),
        [AMBIGUOUS],
        tmp_path,
        question_set="t",
        sleep=no_sleep,
        classify=ends_with_question,
    )
    verdict = json.loads((tmp_path / "verdicts.jsonl").read_text(encoding="utf-8"))
    assert verdict["verdict"] == "missed" and verdict["clarifyCount"] == 3


def test_clarify_llm_outage_skips_question_and_fatal_stops(fake_bot, tmp_path):
    """되묻기 판단 LLM이 끊기면(LLMUnavailable) 그 질문만 저장하지 않고 건너뛰고, 다시 돌리면 이어서 묻는다.
    키 · 크레딧 문제(LLMFatal)면 이유를 남기고 멈춘다. 봇 잘못이 아니라 답 파일 error에는 안 넣는다 (#173 리뷰)."""
    from judge.llm import LLMFatal, LLMUnavailable

    qs = [{"id": f"q{i}", "type": "short", "text": f"질문 {i}"} for i in range(1, 5)]
    out = tmp_path / "a.jsonl"

    def flaky(question, reply):
        if question == "질문 2":
            raise LLMUnavailable("연결 끊김")
        return False, "답함"

    bot = fake_bot([(200, {"answer": f"답 {i}"}) for i in range(1, 5)])
    s = ask_all(bot_conf(bot.url), qs, out, sleep=no_sleep, classify=flaky)
    rows = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert [r["id"] for r in rows] == ["q1", "q3", "q4"]
    assert not any(r.get("error") for r in rows)
    assert [x["id"] for x in s["llmSkipped"]] == ["q2"] and s["stopped"] is None

    bot2 = fake_bot([(200, {"answer": "답 2"})])
    s2 = ask_all(
        bot_conf(bot2.url), qs, out, sleep=no_sleep, classify=ends_with_question
    )
    assert s2["ok"] == 1 and [r["message"] for r in bot2.requests] == ["질문 2"]

    def dead(question, reply):
        raise LLMFatal("크레딧 없음")

    bot3 = fake_bot([(200, {"answer": "답"})])
    s3 = ask_all(
        bot_conf(bot3.url), qs, tmp_path / "b.jsonl", sleep=no_sleep, classify=dead
    )
    assert s3["stopped"].startswith("되묻기 판단 LLM 멈춤") and len(bot3.requests) == 1
    assert not (tmp_path / "b.jsonl").read_text(encoding="utf-8").strip()

    # 리뷰에서 재현한 경우: 4문항 중 2번째에서 끊겨도 나머지는 묻고 리포트가 나온다
    bot4 = fake_bot([(200, {"answer": f"답 {i}"}) for i in range(1, 5)])
    golds = [{**q, "gold_answer": f"답 {q['id'][1]}"} for q in qs]
    rep = run_pipeline(
        bot_conf(bot4.url),
        golds,
        tmp_path / "run",
        question_set="t",
        judge_name="m0",
        sleep=no_sleep,
        classify=flaky,
    )
    assert (tmp_path / "run" / "report.json").exists() and rep["summary"][
        "answered"
    ] == 3


def test_without_clarify_flag_nothing_changes(fake_bot, tmp_path):
    """--clarify 없이 돌리면 예전처럼 한 번만 묻고, 애매한 질문은 리포트에 경고를 남긴다."""
    bot = fake_bot([ASK_BACK])
    summary = ask_all(
        bot_conf(bot.url), [AMBIGUOUS], tmp_path / "a.jsonl", sleep=no_sleep
    )
    assert summary["ok"] == 1 and "session_id" not in bot.requests[0]
    row = json.loads((tmp_path / "a.jsonl").read_text(encoding="utf-8"))
    assert "turns" not in row
    report = build_report(
        bot_conf(bot.url),
        [AMBIGUOUS],
        [{**row, "id": "q1"}],
        [],
        question_set="t",
        marker_version="m0",
        started=datetime.now().astimezone(),
    )
    assert "대화 없이 한 번만 물어서" in render_html(report)


# ── LLM 심판(m1)과 되묻기 (#173 리뷰: 한 번만 물었는데 clarified가 나옴, 공공 W1-38 · 39) ──


class VerdictChat:
    """받은 프롬프트를 남기고, 스키마가 허락하면 정해 둔 판정을 돌려준다 (예전 버릇: 되묻기만 해도 clarified)."""

    def __init__(self, verdict):
        self.verdict, self.calls = verdict, []

    def __call__(self, messages, fmt):
        self.calls.append((messages, fmt))
        allowed = fmt["json_schema"]["schema"]["properties"]["verdict"]["enum"]
        v = self.verdict if self.verdict in allowed else "missed"
        return Reply(
            json.dumps({"verdict": v, "reason": "가짜", "missingPoints": []}), 10, 5
        )


def test_llm_cannot_pick_clarified_and_prompt_follows_data_format():
    from judge.llm import SYSTEM, build_messages, response_schema

    assert (
        "clarified"
        not in response_schema("ambiguous")["json_schema"]["schema"]["properties"][
            "verdict"
        ]["enum"]
    )
    assert (
        "clarified:" not in SYSTEM
        and "되묻기만 하고 답을 하지 않았으면 missed" in SYSTEM
    )
    plain = build_messages("q", "g", "a", "ambiguous")[1]["content"]
    assert "<clarification>" not in plain
    after = build_messages(
        "q", "g", "a", "ambiguous", clarified_with="360mL 소주병이요"
    )[1]["content"]
    assert '<clarification>챗봇이 조건을 되물어서 "360mL 소주병이요"' in after


def test_single_ask_where_bot_only_asks_back_is_not_clarified(tmp_path):
    """한 번만 물었을 때(대화 없음) 봇이 되묻기만 하면 clarified가 아니다 (data-format: 조건 받은 뒤 맞게 답해야)."""
    from judge.run_m1 import load_done, run

    answer = {
        "id": "q1",
        "version": "v1",
        "type": "ambiguous",
        "question": AMBIGUOUS["text"],
        "gold_answer": AMBIGUOUS["gold_answer"],
        "answer": "어떤 적금 상품을 말씀하시는 건가요?",
    }
    chat = VerdictChat("clarified")  # 예전처럼 LLM이 clarified를 고르려 해도
    out = tmp_path / "m1.jsonl"
    run([answer], out, chat, model="m")
    ((messages, _),) = chat.calls
    assert "<clarification>" not in messages[1]["content"]
    assert load_done(out)[0]["verdict"] == "missed"


def test_dialogue_answer_gets_condition_note_and_becomes_clarified(fake_bot, tmp_path):
    """대화로 물어 되묻고 → 조건 받고 → 맞게 답하면, LLM은 조건을 안내받고 grounded → 코드가 clarified로."""
    from judge.run_m1 import load_done, run

    bot = fake_bot([ASK_BACK, ANSWER])
    ask_all(
        bot_conf(bot.url),
        [AMBIGUOUS],
        tmp_path / "a.jsonl",
        sleep=no_sleep,
        classify=ends_with_question,
    )
    row = json.loads((tmp_path / "a.jsonl").read_text(encoding="utf-8"))
    chat = VerdictChat("grounded")
    run([row], tmp_path / "m1.jsonl", chat, model="m")
    ((messages, _),) = chat.calls
    assert '"청년도약적금이요"이라고 알려 준 뒤의 마지막 답' in messages[1]["content"]
    v = load_done(tmp_path / "m1.jsonl")[0]
    assert v["verdict"] == "clarified" and v["clarifyCount"] == 1


# ── 2주차 열쇠의 가지 (clarify.branches, #287) ──────────────

SHEET = {
    "id": "q3",
    "text": "입원비를 며칠까지 받아요?",
    "gold_answer": "1세대 약관은 90일까지, 2세대 약관은 180일까지 받습니다.",
    "gold_source": "1세대.pdf",
    "gold_pages": [3],
}
KEY = {
    "id": "q3",
    "type": "ambiguous",
    "kind": "애매",
    "note": "사람이 읽는 메모",
    "clarify": {
        "botShouldAsk": "몇 세대 약관인지",
        "branches": [
            {
                "userReply": "2세대 약관이요",
                "gold_answer": "180일",
                "goldFacts": [{"text": "180일", "required": True}],
                "gold_source": "2세대.pdf",
                "gold_pages": [7],
            },
            {"userReply": "1세대 약관이요", "gold_answer": "90일", "gold_pages": [3]},
        ],
    },
}
WHICH = (200, {"answer": "몇 세대 약관에 가입하셨나요?"})


def write_jsonl(path, *rows):
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8"
    )
    return path


def run_with_key(fake_bot, tmp_path, monkeypatch, replies, key=KEY):
    """시험지 + 열쇠를 파일로 두고 명령줄(pipeline.run --key --clarify)로 끝까지 돌린다."""
    bot = fake_bot(replies)
    monkeypatch.setattr(pipeline_run, "make_classifier", lambda *a: ends_with_question)
    out = tmp_path / "run"
    args = {
        "--bot": tmp_path / "bot.json",
        "--questions": write_jsonl(tmp_path / "s.jsonl", SHEET),
        "--key": write_jsonl(tmp_path / "k.jsonl", key),
        "--out-dir": out,
        "--judge": "m0",
    }
    args["--bot"].write_text(json.dumps(bot_conf(bot.url)), encoding="utf-8")
    argv = [str(x) for kv in args.items() for x in kv] + ["--clarify"]
    assert pipeline_run.main(argv, sleep=no_sleep) == 0
    answer, verdict = (
        json.loads((out / f"{f}.jsonl").read_text(encoding="utf-8"))
        for f in ("answers", "verdicts")
    )
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    return bot, answer, verdict, report


def test_e2e_key_branch_is_given_and_graded_with_its_own_gold(
    fake_bot, tmp_path, monkeypatch
):
    """되물으면 첫 가지의 userReply를 주고, 그 가지의 정답 · 문서 · 쪽으로 채점한다."""
    bot, answer, verdict, report = run_with_key(
        fake_bot, tmp_path, monkeypatch, [WHICH, (200, {"answer": "180일이에요."})]
    )
    assert [r["message"] for r in bot.requests] == [SHEET["text"], "2세대 약관이요"]
    assert answer["clarifiedWith"] == "2세대 약관이요"
    assert answer["clarifySource"] == "exam"
    assert (answer["gold_answer"], answer["gold_source"], answer["gold_pages"]) == (
        "180일",
        "2세대.pdf",
        [7],
    )
    assert verdict["verdict"] == "clarified"
    assert "1세대.pdf" not in json.dumps(report, ensure_ascii=False)


def test_e2e_answer_for_another_branch_is_not_correct(fake_bot, tmp_path, monkeypatch):
    """2세대라고 알려 줬는데 1세대 값을 답하면 맞음이 아니다 (모든 경우를 적은 정답으로 채점하면 놓침)."""
    _, _, verdict, _ = run_with_key(
        fake_bot, tmp_path, monkeypatch, [WHICH, (200, {"answer": "90일이에요."})]
    )
    assert verdict["verdict"] not in ("grounded", "clarified")


def test_e2e_no_clarification_is_graded_with_full_gold(fake_bot, tmp_path, monkeypatch):
    """되묻지 않고 경우를 나눠 답하면 시험지의 정답(모든 경우)으로 채점한다."""
    full = (200, {"answer": "1세대 약관은 90일, 2세대 약관은 180일까지예요."})
    _, answer, verdict, _ = run_with_key(fake_bot, tmp_path, monkeypatch, [full])
    assert answer["gold_answer"] == SHEET["gold_answer"]
    assert answer["gold_source"] == "1세대.pdf" and answer["gold_pages"] == [3]
    assert verdict["verdict"] == "grounded"


def test_branch_without_source_keeps_exam_source():
    """가지에 gold_source가 없으면 시험지와 같은 문서다 (data-format). 다른 문서인데 쪽이 없으면 시험지 쪽을 안 쓴다."""
    one, two = KEY["clarify"]["branches"]
    assert branch_gold(two) == {"gold_answer": "90일", "gold_pages": [3]}
    no_page = {k: v for k, v in one.items() if k != "gold_pages"}
    assert branch_gold(no_page)["gold_pages"] == []


def test_load_questions_takes_only_type_and_clarify_from_key(tmp_path):
    sheet = write_jsonl(tmp_path / "s.jsonl", SHEET)
    (q,) = load_questions(sheet, write_jsonl(tmp_path / "k.jsonl", KEY))
    assert q == {**SHEET, "type": "ambiguous", "clarify": KEY["clarify"]}
    assert load_questions(sheet) == [SHEET]


@pytest.mark.parametrize(
    "key, message",
    [
        ({**KEY, "id": "q9"}, "id가 안 맞아요"),
        ({**KEY, "clarify": {"branches": []}}, "가지"),
        ({**KEY, "clarify": {"branches": [{"userReply": "2세대"}]}}, "gold_answer"),
    ],
)
def test_bad_key_stops_before_asking_the_bot(tmp_path, key, message):
    sheet = write_jsonl(tmp_path / "s.jsonl", SHEET)
    with pytest.raises(ValueError, match=message):
        load_questions(sheet, write_jsonl(tmp_path / "k.jsonl", key))
