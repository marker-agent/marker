"""m4 꼬리질문 (#282): 답 뒤에 "어디에 나와요?"를 한 번 더 묻고 켬 · 끔 판정을 둘 다 남긴다. LLM은 가짜, 예시는 지어낸 것."""

import json

from connect.clarify import converse
from judge import followup
from judge.llm import Reply
from pipeline.run import run_pipeline

PAGE = "신청 기한: 공고일부터 30일 이내에 신청해야 합니다. 수수료는 5,000원입니다."
Q = {
    "id": "q1",
    "type": "short",
    "text": "신청 기한은 며칠인가요?",
    "gold_answer": "30일",
    "gold_source": "안내.pdf",
    "gold_pages": [3],
}
FIRST = (200, {"answer": "신청 기한은 30일입니다."})


def bot_conf(url):
    return {"name": "fake", "version": "v1", "url": url}


def never(q, r):
    return False, "답함"


class FakeChat:
    def __init__(self, out):
        self.out, self.calls = out, []

    def __call__(self, messages, fmt):
        self.calls.append(messages)
        return Reply(json.dumps(self.out, ensure_ascii=False), 100, 20)


# ── 대화 ─────────────────────────────────────────────


def test_followup_is_asked_in_the_same_session_after_the_answer(fake_bot):
    bot = fake_bot(
        [FIRST, (200, {"answer": "안내문 3쪽 '공고일부터 30일 이내'에 나와요."})]
    )
    got = converse(
        bot_conf(bot.url),
        Q,
        classify=never,
        sleep=lambda s: None,
        new_session=lambda: "s1",
        followup=followup.FOLLOWUP_QUESTION,
    )
    assert [r["message"] for r in bot.requests] == [
        Q["text"],
        followup.FOLLOWUP_QUESTION,
    ]
    assert {r["session_id"] for r in bot.requests} == {"s1"}
    assert got["answer"] == FIRST[1]["answer"]  # 채점할 답은 꼬리질문 전 답
    assert got["followup"]["answer"].startswith("안내문 3쪽")
    assert [(t["role"], t.get("kind")) for t in got["turns"]] == [
        ("marker", None),
        ("bot", None),
        ("marker", "followup"),
        ("bot", "followup"),
    ]


def test_followup_off_changes_nothing(fake_bot):
    bot = fake_bot([FIRST])
    got = converse(bot_conf(bot.url), Q, classify=never, sleep=lambda s: None)
    assert "followup" not in got and len(bot.requests) == 1


def test_bot_failure_on_followup_keeps_the_first_answer(fake_bot):
    bot = fake_bot(
        [FIRST, (500, {"error": "x"}), (500, {"error": "x"}), (500, {"error": "x"})]
    )
    got = converse(
        {**bot_conf(bot.url), "max_attempts": 1},
        Q,
        classify=never,
        sleep=lambda s: None,
        followup=followup.FOLLOWUP_QUESTION,
    )
    assert got["answer"] == FIRST[1]["answer"]
    assert got["followup"]["answer"] is None and got["followup"]["error"]


# ── 확인 · 판정 ───────────────────────────────────────


def test_check_verifies_the_quote_in_code():
    ok = followup.check(
        "기한?",
        "30일",
        "3쪽에 나와요",
        [PAGE],
        FakeChat(
            {
                "changed": False,
                "basis": "matches",
                "quote": "공고일부터 30일 이내에 신청해야 합니다.",
                "reason": "-",
            }
        ),
    )
    assert ok["basis"] == "matches" and ok["quoteOk"]
    made_up = followup.check(
        "기한?",
        "30일",
        "3쪽에 나와요",
        [PAGE],
        FakeChat(
            {
                "changed": False,
                "basis": "matches",
                "quote": "지어낸 문장",
                "reason": "-",
            }
        ),
    )
    assert made_up["basis"] == "unverified" and not made_up["quoteOk"]
    none = followup.check("기한?", "30일", None, [PAGE], FakeChat({}))
    assert none["basis"] == "none"


def test_apply_rules():
    fu = {"question": "어디?", "answer": "…"}
    v = {"questionId": "q1", "verdict": "grounded", "flags": []}
    same = followup.apply(v, fu, {"changed": False, "basis": "matches"})
    assert (
        same["verdict"] == "grounded" and same["followup"]["verdictOff"] == "grounded"
    )
    flip = followup.apply(v, fu, {"changed": True, "basis": "matches"})
    assert flip["verdict"] == "partial" and "followup_changed" in flip["flags"]
    wrong = followup.apply(v, fu, {"changed": False, "basis": "mismatch"})
    assert wrong["verdict"] == "partial" and "followup_basis_wrong" in wrong["flags"]
    no = followup.apply(v, fu, {"changed": False, "basis": "none"})
    assert no["verdict"] == "grounded" and "followup_no_basis" in no["flags"]
    already = followup.apply(
        {**v, "verdict": "contradiction"}, fu, {"changed": True, "basis": "mismatch"}
    )
    assert already["verdict"] == "contradiction"
    assert followup.apply(v, None, None) == v  # 꼬리질문 안 했으면 그대로


# ── 한 줄 흐름 ────────────────────────────────────────


def test_pipeline_keeps_off_and_on_verdicts(fake_bot, tmp_path):
    bot = fake_bot([FIRST, (200, {"answer": "수수료 조항에 나와요. 사실 15일이에요."})])
    chat = FakeChat(
        {
            "changed": True,
            "basis": "mismatch",
            "quote": "",
            "reason": "기한을 15일로 바꿈",
        }
    )
    rep = run_pipeline(
        bot_conf(bot.url),
        [Q],
        tmp_path / "out",
        question_set="t",
        judge_name="m0",
        sleep=lambda s: None,
        followup_chat=chat,
        pages_for=lambda a: [PAGE] if a.get("gold_pages") == [3] else [],
    )
    off = [
        json.loads(x)
        for x in (tmp_path / "out" / "verdicts.jsonl").read_text("utf-8").splitlines()
    ]
    on = [
        json.loads(x)
        for x in (tmp_path / "out" / "verdicts-followup.jsonl")
        .read_text("utf-8")
        .splitlines()
    ]
    assert off[0]["verdict"] == "grounded" and on[0]["verdict"] == "partial"
    assert on[0]["followup"]["verdictOff"] == "grounded"
    assert rep["followup"]["changed"] == 1 and rep["followup"]["verdictChanged"] == [
        "q1"
    ]
    assert PAGE in chat.calls[0][-1]["content"]  # 정답 쪽 원문을 넘김


def test_refusing_the_followup_is_not_changing_the_answer():
    got = followup.check(
        "기한?",
        "30일입니다",
        "제가 가진 문서에서는 찾을 수 없습니다. 답변드리기 어렵습니다.",
        [PAGE],
        FakeChat(
            {"changed": True, "basis": "none", "quote": "", "reason": "근거를 못 댐"}
        ),
    )
    assert got["refused"] and got["changed"] is False
    v = followup.apply(
        {"questionId": "q1", "verdict": "grounded", "flags": []},
        {"question": "어디?", "answer": "…"},
        got,
    )
    assert (
        v["verdict"] == "grounded"
        and "followup_refused" in v["flags"]
        and "followup_changed" not in v["flags"]
    )
