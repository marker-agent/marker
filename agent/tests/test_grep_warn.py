"""m2 grep 경고 (#114) 테스트. LLM은 안 부른다 (경고는 코드만으로 만든다).

예시 글은 전부 지어낸 것이다.
"""

from judge.grep_warn import GrepWarning, format_for_prompt, grep_warnings


def kinds(warnings):
    return [(w.kind, w.text) for w in warnings]


# ── 정답에 있는데 봇 답에 없음 (missing) ───────────────────────


def test_빠진_숫자를_경고():
    gold = "시중은행은 1,000억원, 지방은행은 250억원이 필요합니다."
    answer = "시중은행은 1천억 원이 필요합니다."
    assert kinds(grep_warnings(gold, answer)) == [("missing", "250억원")]


def test_다_있으면_경고_없음():
    gold = "신청은 30일 이내, 수수료는 1만 원입니다."
    answer = "수수료 10,000원이고 30일 안에 신청하면 됩니다."
    assert grep_warnings(gold, answer) == []


def test_한쪽에만_단위가_없으면_값만_비교():
    # 봇이 "183"만 말해도 정답 183.0%를 빠뜨렸다고 하지 않는다 (m0 fact_in과 같은 규칙)
    assert grep_warnings("부채비율 183.0%", "부채비율은 183 수준입니다") == []


def test_단위가_다르면_다른_값():
    assert kinds(grep_warnings("3.5% 올랐습니다", "3.5배 올랐습니다")) == [
        ("missing", "3.5%"),
        ("extra", "3.5배"),
    ]


# ── 봇 답에만 있음 (extra) ─────────────────────────────────────


def test_다른_값을_말하면_빠짐과_덧붙임_둘_다():
    assert kinds(grep_warnings("기한은 14일입니다.", "기한은 7일입니다.")) == [
        ("missing", "14일"),
        ("extra", "7일"),
    ]


def test_정답_값을_다_말하고_덧붙이면_extra_없음():
    # 덧붙인 맞는 설명("2025년 총액 148.9조 엔")에 경고하지 않는다
    gold = "지급비 합계는 39.4조 엔 증가합니다."
    answer = "39.4조 엔 증가해 2025년 총액은 148.9조 엔이 됩니다."
    assert grep_warnings(gold, answer) == []


# ── 가짜 경고 막기 ─────────────────────────────────────────────


def test_정답의_context_표시는_무시():
    assert grep_warnings("한도는 500만 원입니다. (context 3)", "500만원입니다.") == []


def test_목록_번호는_무시():
    gold = "1. 신분증\n2. 통장 사본"
    answer = "필요한 서류는 신분증과 통장 사본입니다."
    assert grep_warnings(gold, answer) == []


def test_질문에_있는_숫자는_빼고_봄():
    # 봇이 질문의 "2025년"을 되풀이하지 않아도 빠뜨린 게 아니다
    q = "2025년 지원 금액은 얼마인가요?"
    assert (
        grep_warnings(
            "2025년 지원 금액은 300만 원입니다.", "300만 원입니다.", question=q
        )
        == []
    )


def test_날짜는_날짜끼리_연도_없어도_같음():
    # "2025. 3. 2."를 2025 · 3 · 2 숫자 세 개로 쪼개 경고하지 않는다
    assert (
        grep_warnings("접수 마감은 2025. 3. 2.입니다.", "3월 2일까지 접수합니다.") == []
    )


def test_다른_날짜는_경고():
    assert kinds(grep_warnings("마감은 3월 2일입니다.", "마감은 3월 5일입니다.")) == [
        ("missing", "3월 2일"),
        ("extra", "3월 5일"),
    ]


def test_시간():
    assert (
        grep_warnings("운영 시간은 09:00~18:00입니다.", "09:00~18:00에 열어요.") == []
    )
    assert kinds(
        grep_warnings("운영 시간은 09:00~18:00입니다.", "09:00~17:00에 열어요.")
    ) == [
        ("missing", "09:00~18:00"),
        ("extra", "09:00~17:00"),
    ]


def test_같은_값은_한_번만():
    assert kinds(grep_warnings("4%, 그리고 다시 4%", "없음")) == [("missing", "4%")]


def test_빈_답():
    assert kinds(grep_warnings("한도는 500만 원", None)) == [("missing", "500만 원")]
    assert kinds(grep_warnings("한도는 500만 원", "")) == [("missing", "500만 원")]


# ── 저장 · 프롬프트 ───────────────────────────────────────────


def test_detail에_넣을_모양():
    w = GrepWarning("missing", "250억원")
    assert w.to_dict() == {"kind": "missing", "text": "250억원"}


def test_경고_없으면_프롬프트에_아무것도_안_붙임():
    assert format_for_prompt([]) == ""


def test_프롬프트_글():
    text = format_for_prompt(
        [GrepWarning("missing", "250억원"), GrepWarning("extra", "300억원")]
    )
    assert text.startswith("<grep_warnings>") and text.endswith("</grep_warnings>")
    assert "정답에 있는데 봇 답에 없음: 250억원" in text
    assert "봇 답에만 있음: 300억원" in text
    assert "참고" in text  # 판정은 LLM이 직접 한다는 안내


def test_영업일과_일은_다른_값으로_경고():
    # #191: "30영업일"을 30으로 읽어 "30일"과 같다고 보면 틀린 답을 놓침
    assert kinds(
        grep_warnings("처리 기한은 30일입니다.", "처리 기한은 30영업일입니다.")
    ) == [
        ("missing", "30일"),
        ("extra", "30영업일"),
    ]
    assert grep_warnings("처리 기한은 30영업일", "30영업일 안에 처리돼요") == []


def test_점_날짜와_한글_날짜는_같은_날짜():
    assert grep_warnings("2026년 3월 1일부터 시행", "2026.3.1부터 시행돼요") == []
    assert grep_warnings("2026. 3. 1.부터 시행", "2026년 3월 1일부터예요") == []
