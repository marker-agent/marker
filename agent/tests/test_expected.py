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


def point(text, quote, cid="PUB-D08-p21", cond="", essential=True, basis="direct"):
    return {
        "text": text,
        "condition": cond,
        "quote": quote,
        "chunkId": cid,
        "essential": essential,
        "basis": basis,
    }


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
            "answer": "45 이하예요.",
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
        "answer": "45 이하예요.",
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
        "answer": "45 이하예요.",
        "points": [point("야간 45", "공장 야간 45")],
        "note": "",
    }
    good = {
        "answerable": True,
        "needsClarification": False,
        "answer": "45 이하예요.",
        "points": [point("야간 45", "공장 | 55 이하 | 45 이하")],
        "note": "",
    }
    exp, usage = make_expected("공장 밤 소음 기준은?", PAGES, Fixed(bad, good))
    assert exp["points"][0]["verified"] and usage["tries"] == 2


def test_not_answerable_drops_direct_points():
    """함정 질문: 직접 근거가 없으면 answerable=false, 직접(direct) point는 버림 → 남는 게 없으면 answer도 비움."""
    reply = {
        "answerable": False,
        "needsClarification": False,
        "answer": "45 이하예요.",
        "points": [point("x", "공장")],
        "note": "문서에 없음",
    }
    exp, _ = make_expected("공연 예매 취소 수수료는?", PAGES, Fixed(reply))
    assert exp["answerable"] is False and exp["points"] == [] and exp["answer"] == ""


def test_quote_with_several_parts_needs_every_part():
    """값과 조건이 다른 문장이면 ' … '로 이어 붙임 → 조각마다 원문에 있어야 함."""
    page = PAGES[1]["text"] + " 다만 야간에는 별도 기준을 따릅니다."
    assert quote_found("작업 시간을 조정하도록 … 야간에는 별도 기준", page)
    assert not quote_found("작업 시간을 조정하도록 … 주말에는 금지", page)


def test_inferred_points_are_kept_when_not_answerable():
    """직접 근거는 없지만 여러 문장을 합친 추론은 버리지 않고 '추론'으로 남김 (12/16 T-FIN-W1-34)."""
    reply = {
        "answerable": False,
        "needsClarification": False,
        "answer": "문서에 직접 나오지는 않지만, 공장 야간 기준은 45 이하로 보여요.",
        "points": [
            point("공장 야간 45 이하", "공장 | 55 이하 | 45 이하", basis="inferred")
        ],
        "note": "추론",
    }
    exp, _ = make_expected("학교 옆 공장 밤 소음은?", PAGES, Fixed(reply))
    assert exp["answerable"] is False
    assert [p["basis"] for p in exp["points"]] == ["inferred"] and exp[
        "answer"
    ].startswith("문서에 직접")


def test_widen_pages_when_no_direct_answer():
    """직접 근거를 못 찾으면 근거 쪽을 넓혀 한 번 더 (검색이 정답 쪽을 놓친 경우, 12/16 T-FIN-W1-05)."""
    none = {
        "answerable": False,
        "needsClarification": False,
        "answer": "",
        "points": [],
        "note": "없음",
    }
    found = {
        "answerable": True,
        "needsClarification": False,
        "answer": "작업 시간을 조정하라는 명령을 받을 수 있어요.",
        "points": [
            point("작업 시간 조정 명령", "작업 시간을 조정하도록", cid="PUB-D08-p22")
        ],
        "note": "",
    }
    chat = Fixed(none, found)
    asked = []

    def widen(question, pages):
        asked.append([p["chunk_id"] for p in pages])
        return PAGES[1:]

    exp, usage = make_expected("공사장 소음 명령은?", PAGES[:1], chat, widen=widen)
    assert usage["widened"] and usage["tries"] == 2 and asked == [["PUB-D08-p21"]]
    assert exp["answerable"] and exp["points"][0]["verified"]
    assert (
        "PUB-D08-p22" in chat.seen[1][1]["content"]
    )  # 넓힌 쪽이 두 번째 질문에 들어감


def test_no_widen_when_answerable():
    reply = {
        "answerable": True,
        "needsClarification": False,
        "answer": "45 이하예요.",
        "points": [point("야간 45", "공장 | 55 이하 | 45 이하")],
        "note": "",
    }
    exp, usage = make_expected(
        "공장 밤 소음은?", PAGES, Fixed(reply), widen=lambda q, p: 1 / 0
    )
    assert not usage["widened"] and usage["tries"] == 1


def test_ambiguous_question_widens_to_collect_branches():
    """애매 질문은 직접 근거가 있어도 넓혀서 갈래를 다시 모음 (v3.3, 12/17 영동 T-PUB-W1-39)."""
    first = {
        "answerable": True,
        "needsClarification": True,
        "answer": "조건에 따라 달라요: 공장이면 야간 45 이하",
        "points": [point("공장 야간 45", "공장 | 55 이하 | 45 이하", cond="공장")],
        "note": "",
    }
    both = dict(
        first,
        answer="조건에 따라 달라요: 공장이면 야간 45 이하, 공사장이면 작업 시간 조정 명령",
        points=first["points"]
        + [
            point(
                "공사장은 작업 시간 조정",
                "작업 시간을 조정하도록",
                cid="PUB-D08-p22",
                cond="공사장",
            )
        ],
    )
    chat = Fixed(first, both)
    exp, usage = make_expected(
        "학교 주변 소음 기준은?", PAGES[:1], chat, widen=lambda q, p: PAGES[1:]
    )
    assert usage["widened"] and usage.get("branches") and usage["tries"] == 2
    assert (
        "<branches>" in chat.seen[1][1]["content"]
        and "PUB-D08-p22" in chat.seen[1][1]["content"]
    )
    assert (
        "<branches>" not in chat.seen[0][1]["content"]
    )  # 첫 질문은 그대로 (보통 질문 캐시 유지)
    assert [p["condition"] for p in exp["points"]] == ["공장", "공사장"]
