"""형광펜: 틀린 답에서 AI가 짚은 구절 (judge/highlight.py, #300). LLM은 가짜."""

import json

from judge.highlight import SCHEMA, find, highlight, locate
from judge.llm import LLMUnavailable, Reply
from judge.run_m1 import run
from pipeline.report import answer_parts, gold_parts, legend, mark_words

ANSWER = {
    "questionId": "q1",
    "botName": "b",
    "botVersion": "v1",
    "type": "short",
    "question": "보증금은 얼마예요?",
    "answer": "보증금은 130원이에요. 1130원은 아니에요.",
    "gold_answer": "100원. 큰 병은 130원이에요.",
}
SPANS = [{"wrong": "130원", "right": "100원"}]


class Fake:
    """채점 물음에는 판정을, 형광펜 물음에는 구절을 돌려준다."""

    def __init__(self, verdict="contradiction", spans=SPANS, raw=None):
        self.verdict, self.raw, self.asked = verdict, raw, []
        self.spans = spans

    def __call__(self, messages, fmt):
        mark = fmt == SCHEMA
        self.asked.append("mark" if mark else "judge")
        if mark:
            if isinstance(self.raw, Exception):
                raise self.raw
            return Reply(self.raw or json.dumps({"spans": self.spans}), 50, 5)
        got = {"verdict": self.verdict, "reason": "이유", "missingPoints": []}
        if self.verdict == "partial":
            got["missingPoints"] = ["빠진 것"]
        return Reply(json.dumps(got), 100, 10)


def _judge(tmp_path, chat, **kw):
    out = tmp_path / "v.jsonl"
    r = run([ANSWER], out, chat, model="m", **kw)
    [row] = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    return r, row


def test_숫자_경계를_지키고_없는_구절은_버린다():
    assert find("1130원 130원", "130원") == (6, 10)
    assert find("가나다", "라") is None and find("가나다", " ") is None
    spans = [
        {"wrong": "지어낸 말", "right": "100원"},
        {"wrong": "130원", "right": "없는 정답"},
        {"wrong": "130원이에요", "right": "100원"},  # 앞 구절과 겹침
    ]
    assert locate(spans, ANSWER["answer"], ANSWER["gold_answer"]) == [
        {"start": 5, "end": 9, "wrong": "130원", "right": ""}
    ]


def test_틀린_답만_한_번_더_묻고_판정은_그대로다(tmp_path):
    for i, (verdict, asked) in enumerate(
        [
            ("contradiction", ["judge", "mark"]),
            ("partial", ["judge", "mark"]),
            ("grounded", ["judge"]),
            ("missed", ["judge"]),
        ]
    ):
        (tmp_path / f"a{i}").mkdir()
        (tmp_path / f"b{i}").mkdir()
        chat = Fake(verdict)
        _, row = _judge(tmp_path / f"a{i}", chat, mark=highlight)
        _, plain = _judge(tmp_path / f"b{i}", Fake(verdict))
        assert chat.asked == asked
        assert bool(row["detail"]["highlights"]) == (len(asked) == 2)
        del row["detail"], row["m1"]["seconds"], plain["m1"]["seconds"]
        assert row == plain  # 형광펜 칸 말고는 채점 토큰까지 똑같다


def test_짚기에_실패해도_채점은_끝까지_간다(tmp_path):
    for i, raw in enumerate(
        [LLMUnavailable("끊김"), "JSON 아님", '{"spans": "x"}', "[]"]
    ):
        (tmp_path / str(i)).mkdir()
        r, row = _judge(tmp_path / str(i), Fake(raw=raw), mark=highlight)
        assert r["judged"] == 1 and r["stopped"] is None
        assert row["verdict"] == "contradiction" and row["detail"]["highlights"] == []
        assert row["detail"]["highlightError"]


def test_짚은_구절이_있으면_그것만_칠하고_예전_판정은_숫자로_칠한다():
    grep = [{"kind": "missing", "text": "100원"}]
    old = mark_words({"detail": {"grep": grep}})
    assert ("100원", "miss") in gold_parts(ANSWER["gold_answer"], old)

    detail = {"grep": grep, **highlight({"verdict": "contradiction"}, ANSWER, Fake())}
    new = mark_words({"detail": detail})
    assert answer_parts(ANSWER["answer"], new)[1] == ("130원", "wrong")
    assert gold_parts(ANSWER["gold_answer"], new)[0] == ("100원", "right")
    # 맞은 답은 숫자 대조 후보가 있어도 안 칠한다
    right = mark_words({"detail": {"grep": grep, "highlights": []}})
    assert gold_parts(ANSWER["gold_answer"], right) == [(ANSWER["gold_answer"], None)]
    got = legend({"wrong", "right"}, "span")
    assert [c[1] for c in got["colors"]] == ["빨강", "초록"] and "AI가 짚은" in got[
        "note"
    ]
