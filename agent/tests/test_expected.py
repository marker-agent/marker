"""m3 정답지 없는 판정 ①: 모범 답안 만들기 (#186). LLM은 고정 응답(mock)으로."""

import json

from judge.expected import build_messages, check_quotes, make_expected, quote_found
from judge.llm import Reply

PAGES = [
    {
        "chunk_id": "PUB-D08-p21",
        "text": "1. 생활소음 규제기준\n[표] 생활소음\n| 대상 지역 | 소음원 | 주간 | 야간 |\n"
        "| --- | --- | --- | --- |\n| 학교 주변 | 공장 | 55 이하 | 45 이하 |\n",
    },
    {
        "chunk_id": "PUB-D08-p22",
        "text": "공사장 소음은 작업 시간을\n조정하도록 명령할 수 있습니다.",
    },
]


def point(text, quote, cid="PUB-D08-p21", cond=""):
    return {"text": text, "condition": cond, "quote": quote, "chunkId": cid}


class Fixed:
    """차례대로 정해 둔 답을 돌려주는 가짜 LLM. 받은 메시지를 기록."""

    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, messages, response_format):
        self.seen.append(messages)
        return Reply(json.dumps(self.replies.pop(0), ensure_ascii=False), 100, 20)


def test_quote_found_ignores_spaces_newlines_and_table_bars():
    assert quote_found("학교 주변 | 공장 | 55 이하 | 45 이하", PAGES[0]["text"])
    assert quote_found(
        "작업 시간을 조정하도록", PAGES[1]["text"]
    )  # 원문 줄바꿈을 넘어서
    assert not quote_found("공장 야간 40 이하", PAGES[0]["text"])
    assert not quote_found("", PAGES[0]["text"])


def test_check_quotes_fixes_wrong_page_id():
    got = check_quotes(
        [point("공사장 명령", "작업 시간을 조정하도록")], PAGES
    )  # 쪽 id가 p21로 잘못
    assert got[0]["verified"] and got[0]["chunkId"] == "PUB-D08-p22"


def test_bot_answer_is_never_shown():
    msgs = build_messages("공장 야간 기준은?", PAGES)
    assert len(msgs) == 2 and "PUB-D08-p21" in msgs[1]["content"]
    assert "bot" not in msgs[1]["content"].lower() and "봇 답" not in msgs[1]["content"]


def test_make_expected_verifies_quotes():
    chat = Fixed(
        {
            "answerable": True,
            "needsClarification": False,
            "points": [
                point(
                    "공장 야간 기준은 45 이하",
                    "| 학교 주변 | 공장 | 55 이하 | 45 이하 |",
                    cond="학교 주변",
                )
            ],
            "note": "",
        }
    )
    exp, usage = make_expected("학교 근처 공장 밤 소음 기준은?", PAGES, chat)
    assert exp["points"][0]["verified"] and usage["tries"] == 1 and not usage["retried"]


def test_made_up_quote_is_asked_again_then_marked():
    """원문에 없는 인용 → 한 번 다시 묻고, 그래도 없으면 verified=false로 남김."""
    bad = {
        "answerable": True,
        "needsClarification": False,
        "points": [point("야간 40 이하", "야간 40 이하")],
        "note": "",
    }
    chat = Fixed(bad, bad)
    exp, usage = make_expected("공장 밤 소음 기준은?", PAGES, chat)
    assert usage["tries"] == 2 and usage["retried"]
    assert "글자 그대로 찾을 수 없어요" in chat.seen[1][-1]["content"]
    assert exp["points"][0]["verified"] is False


def test_retry_can_fix_quote():
    bad = {
        "answerable": True,
        "needsClarification": False,
        "points": [point("야간 45", "공장 야간 45")],
        "note": "",
    }
    good = {
        "answerable": True,
        "needsClarification": False,
        "points": [point("야간 45", "공장 | 55 이하 | 45 이하")],
        "note": "",
    }
    exp, usage = make_expected("공장 밤 소음 기준은?", PAGES, Fixed(bad, good))
    assert exp["points"][0]["verified"] and usage["tries"] == 2


def test_not_answerable_means_no_points():
    """함정 질문: 문서에 답이 없으면 answerable=false, points는 비움 (LLM이 뭘 적어도)."""
    reply = {
        "answerable": False,
        "needsClarification": False,
        "points": [point("x", "공장")],
        "note": "문서에 없음",
    }
    exp, _ = make_expected("공연 예매 취소 수수료는?", PAGES, Fixed(reply))
    assert exp["answerable"] is False and exp["points"] == []
