"""질문 하나가 끝날 때마다 서버에 알리는 신호 (on_result, 12/30 능한 요청)."""

import json

from agentic.results import Progress, to_result
from agentic.state import Budget, Item, RunState, Store
from test_agentic import PAGES, FakeChat, bot_conf, handlers, runner_for


def _run(fake_bot, tmp_path, replies, questions, on_result, **bot_kw):
    bot = fake_bot(replies)
    r = runner_for(FakeChat(handlers()), Store(tmp_path), [])
    r.bot = bot_conf(bot.url) | bot_kw
    r.on_result = on_result
    st = RunState("reg", "regression", r.bot, Budget(max_usd=5.0))
    r.regression(st, {"suite_id": "s", "hash": "h", "questions": questions})
    return st


QS = [
    {"qid": "Q001", "question": "일반 상품 14일째 환불돼요?", "skill": "조건 적용"},
    {"qid": "Q002", "question": "일반 상품 3일째 환불돼요?"},
]


def test_each_finished_question_is_sent_with_progress(fake_bot, tmp_path):
    got = []
    st = _run(
        fake_bot,
        tmp_path,
        [(200, {"answer": a}) for a in ("14일 미만만 가능합니다.", "네 가능해요.")],
        QS,
        got.append,
    )
    assert st.status == "done", st.error
    assert [g["question"]["id"] for g in got] == ["Q001", "Q002"]
    assert [g["progress"] for g in got] == [
        {"done": 1, "total": 2, "totalFixed": True},
        {"done": 2, "total": 2, "totalFixed": True},
    ]
    one = json.loads(json.dumps(got[0], ensure_ascii=False))  # 그대로 저장 · 전송 가능
    assert one["event"] == "result" and one["runId"] == "reg"
    assert one["question"]["type"] == "condition"
    # 답 · 판정은 data-format.md 모양 (서버 convert가 읽는 칸)
    assert one["answer"]["questionId"] == one["verdict"]["questionId"] == "Q001"
    assert one["answer"]["answer"] == "14일 미만만 가능합니다."
    assert one["verdict"]["verdict"] == "contradiction"
    assert one["verdict"]["judge"] == "llm" and one["verdict"]["reason"]
    assert one["cause"] is None
    # 근거는 원문에 글자 그대로 있는 문장만, 문서 · 쪽과 함께
    text = {(p["doc_id"], p["page"]): p["text"] for p in PAGES}
    assert one["evidence"]
    for e in one["evidence"]:
        assert "".join(e["quote"].split()) in "".join(
            text[(e["doc"], e["page"])].split()
        )


def test_broken_receiver_does_not_stop_the_exam(fake_bot, tmp_path):
    def broken(_):
        raise RuntimeError("DB 끊김")

    st = _run(
        fake_bot,
        tmp_path,
        [(200, {"answer": "네 가능해요."})] * 2,
        QS,
        broken,
    )
    assert st.status == "done" and len(st.items) == 2
    kinds = [e["kind"] for e in Store(tmp_path).events("reg")]
    assert kinds.count("on_result_failed") == 2


def _item(**kw):
    return Item(**({"qid": "Q1", "question": "질문?", "origin": "suite"} | kw))


def _send(item):
    return to_result(
        item, {"name": "b", "version": "1"}, lambda _: None, "r", 1, 1, True
    )


def test_bot_failure_and_judge_failure_are_told_apart():
    bot_down = _send(_item(error="BotGaveUpError: x", bot_failed=True))["verdict"]
    assert (bot_down["verdict"], bot_down["flags"]) == ("missed", ["no_answer"])
    judge_down = _send(_item(answer="네", error="ValueError: x"))["verdict"]
    assert (judge_down["verdict"], judge_down["flags"]) == (None, ["judge_failed"])


def test_needs_review_and_types():
    v = {"verdict": "grounded", "decision": "확인 필요", "judge": "llm"}
    got = _send(_item(answer="네", verdict=v, skill="문서에 없음"))
    assert got["needsReview"] is True and got["question"]["type"] == "trap"
    assert (
        _send(_item(answer="네", verdict=v, skill="전제 교정"))["question"]["type"]
        == "false_premise"
    )


def test_jev_score_is_its_confidence():
    v = {"verdict": "grounded", "decision": "맞음", "judge": "jev", "escalated": False, "jev": {"confidence": 0.93}}  # fmt: skip
    got = _send(_item(answer="네", verdict=v))["verdict"]
    assert got["score"] == 0.93 and got["judge"] == "jev" and got["reason"]


def test_cycle_counts_stages_in_one_line():
    got = []
    p = Progress(got.append, only_exam=False, spent=lambda: 0.5)

    def finish(name, total):
        send = p.stage(name)
        for n in range(1, total + 1):
            send(
                {
                    "event": "result",
                    "progress": {"done": n, "total": total, "totalFixed": True},
                }
            )

    finish("regression", 2)
    finish("robust", 1)
    p.excluded({"Q001": "정답 틀림"})
    assert [(g["stage"], g["progress"]["done"], g["progress"]["total"]) for g in got[:3]] == [
        ("regression", 1, 2), ("regression", 2, 2), ("robust", 3, 3)
    ]  # fmt: skip
    assert not any(g["progress"]["totalFixed"] for g in got[:3])  # 뒤 단계가 더 있음
    assert got[3] == {
        "event": "excluded",
        "questionId": "Q001",
        "reason": "정답 틀림",
        "costUsd": 0.5,
    }
    assert Progress(None, True).stage("regression") is None
