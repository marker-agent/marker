"""이어 묻기는 무엇이 바뀌었는지 말해야 한다 (12/30 하윤 판정: "그럼 4개로 변경이면…"은 어느 쪽 4개인지 모름).
문서 · 숫자는 지어낸 것."""

import json

from agentic import robust
from test_agentic import FakeChat

Q = {
    "qid": "Q001",
    "question": "올해 가 치료를 3번, 나 치료를 2번 받았어요. 치료별로 몇 번까지 보장되나요?",
    "intended": "치료마다 1년에 3번까지라 모두 보장됩니다.",
    "intended_quote": "치료별 연간 3회 한도",
}
COUNTER = {
    "Q001": {
        "change": "같은 치료의 연간 횟수를 3번 → 4번으로 변경",
        "after": "가 치료는 3번까지만 보장됩니다.",
        "quote": "치료별 연간 3회 한도",
    }
}
GOOD = {
    "item": 1,
    "follow_up": "그럼 가 치료를 3번이 아니라 4번 받았으면 어떻게 돼요?",
    "condition": "가 치료를 4번 받았어요.",
    "whole": "올해 가 치료를 4번, 나 치료를 2번 받았어요. 치료별로 몇 번까지 보장되나요?",
}


def writer(**kw):
    return FakeChat({"follow_up": lambda u: {"items": [{**GOOD, **kw}]}})


def checker(clear=True, why=""):
    return FakeChat(
        {"follow_up_check": lambda u: {"items": [{"item": 1, "ok": clear, "why": why}]}}
    )


def build(chat, check, dropped=None):
    return robust.build([Q], COUNTER, chat, 0, 0, 1, chat_check=check, dropped=dropped)


def test_follow_up_names_what_changed():
    chat, check = writer(), checker()
    mt, solo = build(chat, check)
    assert mt["question"] == GOOD["follow_up"] and mt["prelude"] == [Q["question"]]
    # 한 번에 묻는 짝은 사람이 쓴 것처럼, 표시 글("이어서 물음") 없이
    assert solo["question"] == GOOD["whole"] == mt["grade_question"]
    assert mt["intended"] == solo["intended"] == COUNTER["Q001"]["after"]
    # 쓰는 쪽은 원래 질문 · 바뀐 조건을, 확인하는 쪽은 바뀐 뒤 정답까지 봄
    assert COUNTER["Q001"]["change"] in chat.calls[0][1][-1]["content"]
    assert COUNTER["Q001"]["after"] in check.calls[0][1][-1]["content"]


def test_bot_asking_back_gets_the_changed_condition():
    mt, solo = build(writer(), checker())
    assert mt["clarify_with"] == GOOD["condition"]
    assert solo["clarify_with"] == ""


def test_unclear_follow_up_is_dropped_with_the_reason():
    dropped = []
    out = build(writer(), checker(False, "가인지 나인지 모름"), dropped)
    assert out == []
    assert dropped[0]["qid"] == "Q001" and "가인지 나인지" in dropped[0]["why"]


def test_empty_writing_or_missing_check_is_not_used():
    assert build(writer(follow_up=" "), checker()) == []
    assert build(writer(whole=""), checker()) == []
    silent = FakeChat({"follow_up_check": lambda u: {"items": []}})
    assert build(writer(), silent) == []


def test_dropped_one_is_replaced_by_the_next_candidate():
    second = {**Q, "qid": "Q002", "question": "나 치료를 1번 받으면 보장되나요?"}
    counters = {**COUNTER, "Q002": COUNTER["Q001"]}

    def write(u):
        sent = json.loads(u.split("<items>\n")[1].split("\n</items>")[0])
        return {"items": [{**GOOD, "item": x["item"]} for x in sent]}

    check = FakeChat(
        {
            "follow_up_check": lambda u: {
                "items": [
                    {"item": 1, "ok": False, "why": "모호"},
                    {"item": 2, "ok": True, "why": ""},
                ]
            }
        }
    )
    out = robust.build(
        [Q, second],
        counters,
        FakeChat({"follow_up": write}),
        0,
        0,
        1,
        chat_check=check,
    )
    assert [x["origin"] for x in out] == ["multiturn", "multiturn_solo"]
    assert out[0]["parent"] == "Q002"


def test_without_a_model_only_plain_values_are_used():
    assert robust._turn2("같은 치료의 연간 횟수를 3번 → 4번으로 변경") == ""
    assert robust._turn2("연간 횟수 3번 → 4번으로 늘어남") == ""
