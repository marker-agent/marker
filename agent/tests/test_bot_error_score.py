"""봇 오류는 오답으로 세고 수를 따로 보여 줌 · MARKER가 채점을 못 한 문항은 점수에서 뺌 (12/30 능한과 맞춤).
리포트의 '사람이 확인할 문항' 목록도 여기서 봄. LLM · 봇은 가짜."""

from http.client import IncompleteRead

import pytest
from agentic import metrics, report_html
from agentic.results import to_result
from agentic.state import Item
from connect.http_bot import BotGaveUpError
from test_final_structure import _item
from test_score_trust import _cycle

BOT = {"error": "BotGaveUpError: 3번 물어도 실패", "answer": None, "bot_failed": True}
OURS = {"error": "ValueError: 채점 실패", "answer": "네, 돼요.", "bot_failed": False}


def test_bot_error_is_wrong_and_counted_apart():
    items = [_item("Q001", "grounded"), _item("Q002", "", **BOT)]
    m = metrics.compute(items)
    assert (m["accuracy"]["overall"]["k"], m["accuracy"]["overall"]["n"]) == (1, 2)
    assert m["accuracy"]["beforeAudit"]["n"] == 2 and m["byType"]
    assert m["counts"]["botErrors"] == 1 and m["counts"]["gradingErrors"] == 0
    assert m["errorCodes"]["BOT_ERROR"]["items"] == ["Q002"]
    # 답을 못 받았으니 답 내용을 재는 지표에는 안 섞음
    assert m["groundedness"]["measurable"]["n"] == 1
    assert m["accuracy"]["abstention"]["falseRefusal"]["n"] == 1
    h = report_html.render(m, items)
    assert "봇 오류 1개" in h and "봇 오류 (오답)" in h


def test_our_grading_failure_is_not_the_bots_fault():
    items = [_item("Q001", "grounded"), _item("Q002", "", **OURS)]
    m = metrics.compute(items)
    assert (m["accuracy"]["overall"]["k"], m["accuracy"]["overall"]["n"]) == (1, 1)
    assert m["counts"]["botErrors"] == 0 and m["counts"]["gradingErrors"] == 1
    assert m["errorCodes"]["GRADING_ERROR"]["items"] == ["Q002"]
    h = report_html.render(m, items)
    assert "채점 실패 1개" in h and "봇 오류 1개" not in h


def test_no_score_when_the_bot_never_answered():
    """주소 · 키가 틀려 한 번도 답을 못 받으면 0점이 아니라 '점수 없음' (서버도 이때는 실패로 끝냄)."""
    m = metrics.compute([_item("Q001", "", **BOT), _item("Q002", "", **BOT)])
    assert m["accuracy"]["overall"]["rate"] is None and m["counts"]["botErrors"] == 2


@pytest.mark.parametrize(
    "side, flag, verdict", [(True, "no_answer", "missed"), (False, "judge_failed", None)]
)  # fmt: skip
def test_result_says_whose_failure_it_was(side, flag, verdict):
    """되물음을 가리는 AI가 실패해도 답 칸은 비어 있음 → 답이 없다는 것만으로 봇 탓을 하지 않음."""
    item = Item(qid="Q1", question="질문?", origin="suite", error="x", bot_failed=side)
    v = to_result(item, {"name": "b"}, lambda _: None, "r", 1, 1, True)["verdict"]
    assert v["flags"] == [flag] and v["verdict"] == verdict


@pytest.mark.parametrize(
    "error, bots_fault",
    [(BotGaveUpError(3, "500"), True), (IncompleteRead(b""), True), (RuntimeError("AI 끊김"), False)],
)  # fmt: skip
def test_cycle_tells_the_two_failures_apart(
    fake_bot, tmp_path, monkeypatch, error, bots_fault
):
    from agentic import agent

    real, n = agent.converse, []

    def once(*a, **k):
        n.append(1)
        if len(n) == 2:
            raise error
        return real(*a, **k)

    monkeypatch.setattr(agent, "converse", once)
    m, html = _cycle(fake_bot, tmp_path, monkeypatch)
    c = m["counts"]
    assert (c["botErrors"], c["gradingErrors"]) == ((1, 0) if bots_fault else (0, 1))
    assert m["accuracy"]["overall"]["n"] == (4 if bots_fault else 3)
    assert ("4문항 중 3문항만 채점" in html) == (not bots_fault)


def test_report_lists_what_a_person_should_check():
    """채점끼리 갈린 문항이 이유와 함께 한곳에. 맞음으로 센 문항(의도엔 맞음 · 독립 둘 다 틀림)도 빠지지 않게."""
    items = [
        _item("Q001", "grounded", b={"decision": "맞음"}),
        _item("Q002", "grounded", b={"decision": "확인 필요", "intentMismatch": True}),
        _item(
            "Q003", "grounded",
            b={"decision": "맞음", "intentOverride": True, "independent": {"verdict": "contradiction"},
               "a": {"verdict": "contradiction"}, "b": {"verdict": "contradiction"}},
        ),
        _item("Q004", "grounded", b={"decision": "확인 필요", "intentFailed": True}),
    ]  # fmt: skip
    h = report_html.render(metrics.compute(items), items)
    box = h[h.index("<h2>사람이 확인할 문항") : h.index("<h2>유형별 정답률")]
    assert "Q001" not in box and all(q in box for q in ("Q002", "Q003", "Q004"))
    assert "점수에서 뺌" in box and "맞음으로 셈" in box
    assert "독립 채점 둘 다 틀림" in box and "채점 하나가 실패" in box
    assert "partial" not in report_html._plain("A · B 엇갈림 (A partial · B grounded)")
    none = [_item("Q001", "grounded")]
    assert "사람이 확인할 문항" not in report_html.render(metrics.compute(none), none)


def test_regrade_of_an_old_run_keeps_whose_failure_it_was(fake_bot, tmp_path):
    """예전 실행에는 bot_failed 칸이 없음: 답이 없으면 봇 쪽, 답이 있으면 MARKER 쪽."""
    from agentic.state import Budget, RunState, Store
    from test_agentic import FakeChat, handlers, runner_for

    old = {"items": [_item("Q001", "", **BOT), _item("Q002", "", **OURS)]}
    for it in old["items"]:
        del it["bot_failed"]
    r = runner_for(FakeChat(handlers()), Store(tmp_path / "runs"), [])
    st = r.regrade(old, RunState("re", "regrade", {}, Budget(2, 0, 1.0)))
    assert [i.bot_failed for i in st.items] == [True, False]
