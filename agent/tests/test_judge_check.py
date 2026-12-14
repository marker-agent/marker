"""m1 판정 검사기 (#92). LLM은 부르지 않고, LLM이 낼 법한 판정을 직접 만들어 검사한다."""

import json

import pytest
from judge.check import JUDGE_FAILED, judge_checked, parse, problems

CHUNKS = {"fin-01-c003", "fin-02-c010"}


def good(**over):
    v = {
        "questionId": "fin-001",
        "verdict": "grounded",
        "judge": "llm",
        "score": 0.9,
        "escalated": False,
        "reason": "약관 제4조와 같은 금액",
        "evidenceChunkId": "fin-01-c003",
        "missingPoints": [],
        "flags": [],
    }
    v.update(over)
    return v


def check(v, qtype="short"):
    return problems(v, question_id="fin-001", question_type=qtype, chunk_ids=CHUNKS)


def test_good_verdict_passes():
    assert check(good()) == []
    assert (
        check(good(evidenceChunkId=None, score=None)) == []
    )  # 근거 · 확신 정도는 null이어도 됨
    assert check(good(verdict="partial", missingPoints=["납입 면제 조건"])) == []
    assert check(good(score=0)) == [] and check(good(score=1)) == []


@pytest.mark.parametrize(
    "over, expect",
    [
        ({"verdict": "wrong"}, "판정 이름"),
        (
            {"verdict": "unknown_ok"},
            "질문 종류와 짝",
        ),  # 함정 질문이 아닌데 모른다고 함 = missed여야
        ({"verdict": "clarified"}, "질문 종류와 짝"),  # 애매한 질문이 아닌데 되물음
        ({"reason": "  "}, "이유"),
        ({"reason": None}, "이유"),
        ({"evidenceChunkId": "fin-99-c999"}, "근거"),  # 지어낸 조각 번호
        ({"evidenceChunkId": 3}, "근거"),
        ({"score": 1.2}, "확신 정도"),
        ({"score": -0.1}, "확신 정도"),
        ({"score": "0.9"}, "확신 정도"),
        ({"score": True}, "확신 정도"),
        ({"questionId": "fin-002"}, "질문 번호"),
        ({"judge": "gpt"}, "채점기"),
        ({"escalated": "no"}, "모양"),
        ({"flags": None}, "모양"),
        ({"missingPoints": ["x"]}, "빠진 내용"),  # grounded인데 빠진 내용을 채움
    ],
)
def test_each_rule_catches(over, expect):
    found = check(good(**over))
    assert len(found) == 1 and found[0].startswith(expect), found


def test_missing_field():
    v = good()
    del v["reason"]
    assert check(v) == ["모양: 칸이 없음 ['reason']"]


def test_type_pairs_allowed():
    assert check(good(verdict="unknown_ok", evidenceChunkId=None), qtype="trap") == []
    assert (
        check(good(verdict="clarified", evidenceChunkId=None), qtype="ambiguous") == []
    )
    assert check(
        good(verdict="unknown_ok"), qtype=None
    )  # 종류를 모르면 함정으로 치지 않음


def test_parse():
    assert parse(json.dumps(good()))[0] == good()
    assert (
        parse("```json\n{}\n```")[0] is None
    )  # 코드 블록으로 감싼 건 고쳐 주지 않음 (프롬프트로 막음)
    assert parse("[1, 2]")[1].startswith("모양")
    assert parse(None)[1].startswith("모양")


def run(replies):
    calls = iter(replies)
    return judge_checked(
        lambda: next(calls),
        question_id="fin-001",
        question_type="short",
        chunk_ids=CHUNKS,
    )


def test_first_try_passes():
    v, history = run([good()])
    assert v == good() and history == [[]]


def test_retry_once_then_pass():
    v, history = run(["말로 답함", json.dumps(good())])
    assert v["verdict"] == "grounded"
    assert len(history) == 2 and history[0][0].startswith("모양") and history[1] == []


def test_fail_twice_gives_judge_failed():
    v, history = run([good(evidenceChunkId="made-up"), good(verdict="unknown_ok")])
    assert v["verdict"] is None and v["flags"] == [JUDGE_FAILED]
    assert v["questionId"] == "fin-001" and "질문 종류와 짝" in v["reason"]
    assert len(history) == 2
    # 판정 실패도 검사 모양은 지킨다 (verdict만 null)
    assert set(v) == set(good())


def test_does_not_ask_more_than_twice():
    asked = []

    def ask():
        asked.append(1)
        return "엉망"

    judge_checked(ask, question_id="fin-001", question_type="short", chunk_ids=CHUNKS)
    assert len(asked) == 2


@pytest.mark.parametrize("tries", [0, -1])
def test_max_tries_below_one_is_rejected(tries):
    """한 번도 안 물으면 history가 비어 history[-1]에서 터지므로 미리 막는다 (#95 리뷰 Nit 2)."""
    with pytest.raises(ValueError):
        judge_checked(
            lambda: good(),
            question_id="fin-001",
            question_type="short",
            chunk_ids=CHUNKS,
            max_tries=tries,
        )


def test_judge_failed_is_excluded_from_recall_precision():
    """판정 실패는 재현율 · 정밀도에서 빠지고 뺀 개수가 남는다 (judging.md)."""
    from judge.run_m0 import recall_precision

    v, _ = run(["x", "y"])
    row = {"id": "fin-001", "version": "v1-finance", "botName": "a", **v}
    out = recall_precision([(row, "오답")])
    assert out["n"] == 0 and sum(out["excluded"].values()) == 1
