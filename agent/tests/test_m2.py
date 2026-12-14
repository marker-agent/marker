"""m2 규칙 + LLM (#114): m1 LLM 심판에 grep 경고를 붙이고, 규칙 판정도 같이 남긴다. LLM은 가짜.

예시 글은 전부 지어낸 것이다.
"""

import json

import pytest
from judge.llm import Reply, build_messages
from judge.run_m1 import SetupMismatch, load_done, run, summarize_m1

# 정답의 250억원이 봇 답에 빠진 답 1개 + 숫자가 다 맞는 답 1개
ANSWERS = [
    {
        "id": "q1",
        "version": "v1",
        "question": "은행별 최저자본금은?",
        "gold_answer": "시중은행은 1,000억원, 지방은행은 250억원입니다.",
        "answer": "시중은행은 1천억 원이 필요합니다.",
    },
    {
        "id": "q2",
        "version": "v1",
        "question": "신청 기한은?",
        "gold_answer": "사유 발생일부터 14일 이내입니다.",
        "answer": "14일 안에 신청하면 됩니다.",
    },
]


class RecordingChat:
    """받은 프롬프트를 남기고, 늘 같은 판정을 돌려준다."""

    def __init__(self, verdict="grounded"):
        self.verdict, self.messages = verdict, []

    def __call__(self, messages, fmt):
        self.messages.append(messages)
        return Reply(
            json.dumps(
                {"verdict": self.verdict, "reason": "가짜", "missingPoints": []}
            ),
            100,
            10,
        )


def user_text(messages):
    return messages[1]["content"]


def test_m2_adds_warning_only_when_a_value_is_missing(tmp_path):
    chat = RecordingChat()
    run(ANSWERS, tmp_path / "m2.jsonl", chat, model="m", grep=True)
    first, second = (user_text(m) for m in chat.messages)
    assert "<grep_warnings>" in first and "정답에 있는데 봇 답에 없음: 250억원" in first
    assert "<grep_warnings>" not in second


def test_m2_prompt_without_warning_is_same_as_m1(tmp_path):
    """경고가 없는 답은 m1과 프롬프트가 똑같다 → 캐시를 같이 쓸 수 있고, 차이는 경고 효과뿐."""
    chat = RecordingChat()
    run(ANSWERS[1:], tmp_path / "m2.jsonl", chat, model="m", grep=True)
    a = ANSWERS[1]
    assert chat.messages[0] == build_messages(
        a["question"], a["gold_answer"], a["answer"], None
    )


def test_m2_keeps_grep_and_rule_verdict_in_detail(tmp_path):
    """최종 판정은 LLM이 내고, 규칙(m0) 판정과 grep 경고는 detail에 같이 남긴다 (m4 비교용, 영동님 12/7)."""
    out = tmp_path / "m2.jsonl"
    run(ANSWERS, out, RecordingChat("partial"), model="m", grep=True)
    row = load_done(out)[0]
    assert row["verdict"] == "partial" and row["judge"] == "llm"
    assert row["detail"]["grep"] == [{"kind": "missing", "text": "250억원"}]
    assert row["detail"]["rule"]["verdict"] in (
        "grounded",
        "partial",
        "hallucination",
        "missed",
    )
    assert row["detail"]["rule"]["judge"] == "rule"


def test_m1_rows_have_no_detail(tmp_path):
    out = tmp_path / "m1.jsonl"
    chat = RecordingChat()
    run(ANSWERS, out, chat, model="m")
    assert all("detail" not in r for r in load_done(out))
    assert all("<grep_warnings>" not in user_text(m) for m in chat.messages)


def test_m1_and_m2_results_do_not_mix(tmp_path):
    """m1으로 채점한 --out에 m2(grep)로 이어 쓰면 멈춘다."""
    out = tmp_path / "m.jsonl"
    run(ANSWERS[:1], out, RecordingChat(), model="m")
    with pytest.raises(SetupMismatch, match="grep"):
        run(ANSWERS, out, RecordingChat(), model="m", grep=True)


def test_summary_counts_warnings(tmp_path):
    out = tmp_path / "m2.jsonl"
    run(ANSWERS, out, RecordingChat(), model="m", grep=True)
    s = summarize_m1(ANSWERS, load_done(out))
    assert s["grep"] == {"answers": 2, "with_warning": 1, "missing": 1, "extra": 0}
