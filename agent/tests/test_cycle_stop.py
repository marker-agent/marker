"""서버(#372)가 부탁한 것 (12/30 능한): 화면의 정답 칸 · 한 사이클 전체 멈추기 · 지금까지 쓴 돈. LLM · 봇은 가짜."""

import pytest
from agentic.llm import CycleStopped, Ledger, Metered, Stopped
from agentic.results import to_result
from agentic.state import Item
from test_agentic import FakeChat, handlers
from test_score_trust import _boom, _cycle


def _send(**kw):
    item = Item(**({"qid": "Q1", "question": "질문?", "origin": "suite"} | kw))
    return to_result(item, {"name": "b"}, lambda _: None, "r", 1, 1, True)


def test_result_carries_the_right_answer():
    assert _send(intended="14일 이내예요.")["question"]["expectedAnswer"] == "14일 이내예요."  # fmt: skip
    # 함정은 정답 글이 비어 있을 수 있음: 화면에 빈칸 대신 무엇이 맞는 답인지
    assert "문서에 없" in _send(skill="문서에 없음")["question"]["expectedAnswer"]
    assert _send()["question"]["expectedAnswer"] is None


def test_each_result_says_what_was_spent_so_far(fake_bot, tmp_path, monkeypatch):
    from agentic import robust

    again = {"qid": "R001", "question": "환불 언제까지 돼요?", "origin": "repeat", "parent": "Q001"}  # fmt: skip
    monkeypatch.setattr(robust, "build", lambda *_, **__: [again])
    got = []
    m, _ = _cycle(fake_bot, tmp_path, monkeypatch, on_result=got.append, robust_n=(0, 1, 0))  # fmt: skip
    spent = [g["costUsd"] for g in got]
    assert len({g["stage"] for g in got}) == 2 and spent[0] > 0
    assert spent == sorted(spent)  # 단계가 바뀌어도 0으로 돌아가지 않음
    assert spent[-1] == pytest.approx(m["cost"]["total"], abs=1e-3)


@pytest.mark.parametrize("after", [1, 4])
def test_stop_ends_the_whole_cycle(fake_bot, tmp_path, monkeypatch, after):
    """본 시험 중간(1) · 본 시험이 끝난 직후(4)에 멈춰도 다음 단계로 안 넘어감."""
    got, strong = [], FakeChat(handlers())
    with pytest.raises(CycleStopped) as e:
        _cycle(
            fake_bot, tmp_path, monkeypatch, strong, on_result=got.append,
            should_stop=lambda: len(got) >= after, robust_n=(1, 1, 1), followup_rounds=2, explore_n=2, audit_on=True,
        )  # fmt: skip
    assert len(got) == after and {g["stage"] for g in got} == {"regression"}
    assert strong.calls == []  # 감사 · 강건성에서 돈을 더 안 씀
    assert e.value.cost_usd >= got[-1]["costUsd"] > 0


def test_stop_before_the_exam_asks_the_bot_nothing(fake_bot, tmp_path, monkeypatch):
    got = []
    with pytest.raises(CycleStopped):
        _cycle(fake_bot, tmp_path, monkeypatch, on_result=got.append, should_stop=lambda: True)  # fmt: skip
    assert got == []


def test_failed_cycle_also_says_what_was_spent(fake_bot, tmp_path, monkeypatch):
    from agentic import metrics

    monkeypatch.setattr(metrics, "compute", _boom)
    with pytest.raises(TypeError) as e:
        _cycle(fake_bot, tmp_path, monkeypatch)
    assert e.value.cost_usd > 0


def test_stop_reaches_every_model_call_and_a_broken_check_does_not_stop():
    asked, on = [], []
    ledger = Ledger(lambda: bool(on))
    chat = Metered(lambda *_: asked.append(1) or _Reply(), ledger.meter(1.0), "x")
    chat([], None)
    on.append(1)
    # 단계마다 있는 `except Exception`에 먹히지 않아야 함
    with pytest.raises(Stopped):
        try:
            chat([], None)
        except Exception:  # noqa: BLE001
            pass
    assert len(asked) == 1
    on.clear()
    assert ledger.stopping()  # 한 번 멈추라고 했으면 계속 멈춤

    def broken():
        raise RuntimeError("DB 끊김")

    assert not Ledger(broken).stopping()


class _Reply:
    text, input_tokens, output_tokens = "{}", 1000, 100
