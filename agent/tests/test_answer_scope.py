"""모범 답에는 질문이 물은 것만 (12/30 전체 실행: 안 물은 가입금액 · 통지 의무 · 환급률이 모범 답에 섞여,
맞게 답한 봇 3개가 '확인 필요'로 감). 덧붙일 말은 extra에 적고 채점에 안 씀. LLM은 가짜."""

import json

from agentic import author3, author_whole, cycle, probes
from test_author_whole import PAGES, chats, exam

EXTRA = "가입 나이는 만 19세부터 60세까지입니다."


def test_author_has_a_separate_place_for_what_was_not_asked():
    whole = author_whole.FMT["json_schema"]["schema"]["properties"]["questions"]
    topic = author3._write_fmt(True)["json_schema"]["schema"]["properties"]["questions"]
    for fmt in (whole, topic):
        assert "extra" in fmt["items"]["required"]
    for prompt in (author_whole.OPEN, author3.WRITE_INTENT):
        assert "extra" in prompt and "묻지 않은" in prompt
    for prompt in (author3.FIX, probes.SYSTEM):  # 칸은 없고 규칙만
        assert "묻지 않은" in prompt


def test_extra_never_reaches_the_answer_key():
    made = [{**q, "extra": EXTRA} for q in exam()]
    got = author_whole.write("D1", PAGES, 2, chats(made))
    used = [r for r in got if r["disposition"] == "사용"]
    assert used and all(r["q"]["extra"] == EXTRA for r in used)
    suite = json.dumps(cycle.to_suite(got, "s"), ensure_ascii=False)
    assert EXTRA not in suite and used[0]["q"]["answer"] in suite


def test_old_exam_without_extra_still_works():  # 예전 출제 저장본(칸 없음)
    got = author_whole.write("D1", PAGES, 2, chats(exam()))
    assert any(r["disposition"] == "사용" for r in got)
