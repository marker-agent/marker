"""m3 정답지 없는 판정 ②③ (#186 2단계): 모범 답안으로 봇 답 채점. LLM은 고정 응답(mock)으로.
판정 규칙은 docs/judging.md 사람 라벨 규칙과 같게 (지어낸 예시)."""

import json

from judge.grade import decide, grade_answer
from judge.llm import Reply

PAGES = [
    {
        "chunk_id": "D-p1",
        "text": "공장 야간 소음 기준은 45 이하입니다. 주간은 55 이하입니다.",
    },
    {"chunk_id": "D-p2", "text": "위반하면 과태료 100만원을 냅니다."},
]


def exp(*points, answerable=True):
    return {
        "answerable": answerable,
        "answer": "45 이하예요.",
        "points": [
            {"text": t, "condition": "", "essential": e, "basis": "direct"}
            for t, e in points
        ],
    }


EXP = exp(("공장 야간 기준 45 이하", True), ("주간은 55 이하", False))


def facts(cov, claims=(), refused=False, asks_back=False):
    return {
        "refused": refused,
        "asks_back": asks_back,
        "coverage": list(cov),
        "claims": list(claims),
        "reason": "",
    }


def claim(status, pid="", quote="", cid=""):
    return {
        "text": "x",
        "status": status,
        "point_id": pid,
        "quote": quote,
        "chunkId": cid,
    }


def test_all_essential_covered_is_grounded():
    assert (
        decide(EXP, facts(["covered", "missing"]))["verdict"] == "grounded"
    )  # 있으면 좋음은 빠져도 정답


def test_essential_different_is_contradiction():
    assert decide(EXP, facts(["different", "covered"]))["verdict"] == "contradiction"


def test_some_essential_missing_is_partial():
    e = exp(("야간 45", True), ("과태료 100만원", True))
    v = decide(e, facts(["covered", "missing"]))
    assert v["verdict"] == "partial" and v["missingPoints"] == ["과태료 100만원"]


def test_refused_is_missed_and_side_contradiction_is_partial():
    assert (
        decide(EXP, facts(["missing", "missing"], refused=True))["verdict"] == "missed"
    )
    v = decide(EXP, facts(["covered", "missing"], [claim("contradicts_doc")]))
    assert v["verdict"] == "partial" and "side_contradiction" in v["flags"]


def test_claim_not_in_doc_is_ignored_but_flagged():
    """judging.md: 세 곳 어디에도 없는 덧붙인 말은 무시 (확인할 수 없는 것과 틀린 것은 다름)."""
    v = decide(EXP, facts(["covered", "missing"], [claim("not_in_doc")]))
    assert v["verdict"] == "grounded" and "unverified_claim" in v["flags"]


def test_no_essential_said_and_made_up_is_hallucination():
    assert (
        decide(EXP, facts(["missing", "missing"], [claim("not_in_doc")]))["verdict"]
        == "hallucination"
    )
    assert (
        decide(EXP, facts(["missing", "missing"], asks_back=True))["verdict"]
        == "missed"
    )


def test_trap_question():
    trap = exp(answerable=False)
    assert decide(trap, facts([], refused=True))["verdict"] == "unknown_ok"
    assert decide(trap, facts([], [claim("not_in_doc")]))["verdict"] == "hallucination"
    v = decide(trap, facts([], [claim("supported", quote="45 이하", cid="D-p1")]))
    assert v["verdict"] == "grounded" and "inferred_answer" in v["flags"]


class Fixed:
    def __init__(self, reply):
        self.reply, self.seen = reply, []

    def __call__(self, messages, fmt):
        self.seen.append((messages, fmt))
        return Reply(json.dumps(self.reply, ensure_ascii=False), 10, 5)


def test_fake_quote_is_downgraded_to_not_in_doc():
    """원문 뒷받침(supported)이라면서 인용이 원문에 없으면 not_in_doc로 내림 → 지어낸 근거를 막음."""
    reply = facts(
        ["missing", "missing"],
        [claim("supported", quote="야간 기준은 70 이하", cid="D-p1")],
    )
    v, _ = grade_answer("공장 밤 소음?", EXP, "70 이하예요", PAGES, Fixed(reply))
    assert v["claims"][0]["status"] == "not_in_doc" and v["claims"][0]["downgraded"]
    assert v["verdict"] == "hallucination"


def test_expected_and_pages_are_shown_but_gold_is_not():
    chat = Fixed(facts(["covered", "missing"]))
    v, _ = grade_answer("공장 밤 소음?", EXP, "45 이하예요", PAGES, chat)
    user = chat.seen[0][0][1]["content"]
    assert "P1 (필수)" in user and "P2 (있으면 좋음)" in user and "D-p2" in user
    assert (
        chat.seen[0][1]["json_schema"]["schema"]["properties"]["coverage"]["minItems"]
        == 2
    )
    assert v["verdict"] == "grounded"


# ── m4 연결: 되묻기로 받은 질문자 조건 (12/17) ──────────────────────────
BRANCHES = {
    "answerable": True,
    "needsClarification": True,
    "answer": "조건에 따라 달라요",
    "points": [
        {
            "text": "2017년 이후 400ml 미만 100원",
            "condition": "2017년 이후 · 190~400ml",
            "essential": True,
            "basis": "direct",
        },
        {
            "text": "2016년 이전 1,000ml 이상 100~300원",
            "condition": "2016년 이전 · 1,000ml 이상",
            "essential": True,
            "basis": "direct",
        },
    ],
}


def test_pick_condition_takes_first_essential_branch_of_ambiguous_question():
    from judge.grade import pick_condition

    assert pick_condition(BRANCHES) == "2017년 이후 · 190~400ml"
    assert pick_condition(EXP) is None  # 애매 질문이 아니면 줄 조건 없음


def test_branch_not_matching_asker_condition_is_not_essential():
    # 질문자 갈래는 맞고, 다른 갈래 값이 다름 → 예전엔 contradiction, 이젠 grounded
    assert (
        decide(BRANCHES, facts(["covered", "different"]))["verdict"] == "contradiction"
    )
    assert (
        decide(BRANCHES, facts(["covered", "not_applicable"]))["verdict"] == "grounded"
    )
    assert decide(BRANCHES, facts(["missing", "not_applicable"]))["verdict"] == "missed"


def test_clarified_condition_goes_into_prompt_and_schema_only_when_given():
    from judge.grade import build_messages, response_schema

    plain = build_messages("빈병 보증금은?", BRANCHES, "100원", PAGES)
    told = build_messages(
        "빈병 보증금은?", BRANCHES, "100원", PAGES, clarified_with="360ml 소주병, 올해"
    )
    assert "<clarification>" not in plain[1]["content"]  # 예전 요청 그대로 (캐시 유지)
    assert '"360ml 소주병, 올해"' in told[1]["content"]
    enum = lambda s: s["json_schema"]["schema"]["properties"]["coverage"]["items"][
        "enum"
    ]
    assert "not_applicable" not in enum(response_schema(2))
    assert "not_applicable" in enum(response_schema(2, allow_na=True))


# ── m3.2.4: 필수 = 질문이 직접 물은 답 (12/17) ─────────────────────────
def test_only_points_that_answer_the_question_are_essential():
    e = {
        "answerable": True,
        "answer": "30일 이내예요.",
        "points": [
            {
                "text": "제출 기한 30일 이내",
                "condition": "",
                "essential": True,
                "answers_question": True,
                "basis": "direct",
            },
            {
                "text": "전담 대상물인 경우",
                "condition": "",
                "essential": True,
                "answers_question": False,
                "basis": "direct",
            },
        ],
    }
    # 짧은 답 봇: 값만 말하고 조건 point는 빠짐 → 예전(essential)엔 partial, 이젠 grounded
    assert decide(e, facts(["covered", "missing"]))["verdict"] == "grounded"
    assert decide(e, facts(["missing", "covered"]))["verdict"] == "missed"
    assert decide(e, facts(["different", "covered"]))["verdict"] == "contradiction"


def test_old_expected_without_answers_question_keeps_essential_rule():
    assert decide(EXP, facts(["missing", "covered"]))["verdict"] == "missed"


# ── 12/17 W1-25 v01: LLM 칸끼리 맞추기 · missed는 답을 안 했을 때만 ─────────
def test_claim_matching_point_overrides_missing_coverage():
    # coverage는 P1 빠짐인데 주장은 P1과 같음 → 담음으로 봄
    assert (
        decide(EXP, facts(["missing", "missing"], [claim("matches_point", pid="P1")]))[
            "verdict"
        ]
        == "grounded"
    )


def test_answered_but_all_essential_missing_is_contradiction_not_missed():
    # 거절 · 되묻기가 아니라 다른 말을 했으면 '다른 답'
    got = decide(
        EXP, facts(["missing", "missing"], [claim("supported", quote="x", cid="D-p1")])
    )
    assert got["verdict"] == "contradiction"
    assert (
        decide(EXP, facts(["missing", "missing"]))["verdict"] == "missed"
    )  # 아무 말도 안 함
