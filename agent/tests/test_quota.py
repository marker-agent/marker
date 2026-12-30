"""시험지 구성: 규칙 종류별 최소 개수(author_quota) · 고객 말투(customer_voice). 상품은 지어낸 것, LLM은 가짜."""

import json

from agentic import cycle, report_html, robust, rules
from test_agentic import FakeChat


def bundle(n, *types, kind="금액 · 비율"):
    return {
        "id": f"R{n}",
        "title": f"보장{n}",
        "base": {"doc": "D", "page": n, "kind": kind, "text": f"기본{n}"},
        "modifiers": [
            {"doc": "D", "page": n, "type": t, "text": f"{t}{n}", "effect": "바뀜"}
            for t in types
        ],
    }


def made(combo, ok=True, need=None):
    names = ["기본", *(m["type"] for m in combo["modifiers"])]
    return {
        "disposition": "사용" if ok else "제외",
        "why": "",
        "q": {"question": combo["id"], "type": "계산", "intent": "다중홉"},
        "rulesNeeded": need or names,
    }


def plain(n):
    q = {"question": f"쉬움{n}", "type": "직접 확인", "intent": "단일 확인"}
    return {"disposition": "사용", "why": "", "q": q}


MANY = [bundle(i, "예외", "기간") for i in range(1, 7)] + [
    bundle(7, "감액", "예외", "기간"),
    bundle(8, "감액", "한도", kind="조건"),
    bundle(9, "한도", "기간"),
]


def test_rare_kinds_are_picked_before_common_ones():
    got = rules.combos(MANY, 3)
    kinds = [m["type"] for c in got for m in c["modifiers"]]
    assert kinds.count("감액") == 2 and kinds.count("한도") >= 1
    assert len({c["id"] for c in got}) == 3


def test_failed_questions_are_replaced_until_quota_is_met():
    tries = []

    def author(picks):  # 처음 고른 것들은 전부 검사에서 떨어짐
        tries.append([c["id"] for c in picks])
        return [made(c, ok=len(tries) > 1) for c in picks]

    many = MANY + [bundle(i, "감액", "한도") for i in range(10, 14)]
    out = cycle.author_quota([plain(i) for i in range(4)], many, author, 4)
    q = cycle.quota([plain(i) for i in range(4)] + out, many)
    assert len(tries) == 2 and not set(tries[0]) & set(tries[1])
    assert all(v["got"] >= v["want"] for v in q["kinds"].values()), q
    assert q["lack"] == 0 and q["joint"] / q["total"] >= rules.SHARE


def test_kind_missing_from_document_is_not_forced_and_rounds_are_bounded():
    few = [bundle(i, "예외", "기간") for i in range(1, 30)]
    calls = []

    def never(picks):
        calls.append(len(picks))
        return [made(c, ok=False) for c in picks]

    cycle.author_quota([plain(1)], few, never, 4)
    assert len(calls) == 1 + cycle.MORE_ROUNDS
    good = []
    out = cycle.author_quota(
        [], few, lambda p: good.append(1) or [made(c) for c in p], 4
    )
    q = cycle.quota(out, few)["kinds"]
    assert len(good) == 1 and q["감액"] == {"want": 2, "got": 0, "rules": 0}


def test_only_rules_that_change_the_answer_count_and_budget_stops():
    c = rules.combos([bundle(1, "감액", "한도")], 1)[0]
    q = cycle.quota([made(c, need=["기본", "한도"])], [bundle(1, "감액", "한도")])
    assert (q["kinds"]["감액"]["got"], q["kinds"]["한도"]["got"]) == (0, 1)
    calls = []

    def broke(picks):
        calls.append(1)
        return [{"why": "BudgetExceeded: 끝", "q": None, "disposition": "제외"}]

    cycle.author_quota([], MANY, broke, 2)
    assert len(calls) == 1


def suite(n=6):
    qs = [
        {
            "qid": f"Q{i}",
            "question": f"저는 {i}번 치료를 받았습니다. 지급되는 금액은 얼마입니까?",
            "intended": "" if i == 6 else f"{i}만원",
            "skill": "문서에 없음" if i == 6 else "계산",
        }
        for i in range(1, n + 1)
    ]
    return {"questions": qs, "hash": "old"}


def chats(bad=()):
    def say(user):
        return {
            "questions": [
                f"{line.split('저는 ')[1][0]}번 받았는데 얼마 나와요?"
                for line in user.splitlines()
                if line.startswith("- question")
            ]
        }

    def same(user):
        items = json.loads(user.split("<items>\n")[1].split("\n</items>")[0])
        return {
            "items": [
                {
                    "item": x["item"],
                    "same": x["rewritten"][0] not in bad,
                    "lost": "조건",
                }
                for x in items
            ]
        }

    return FakeChat({"paraphrases": say, "paraphrase": say}), FakeChat(
        {"same_question": same}
    )


def test_half_of_the_exam_is_asked_in_customer_voice():
    s, dropped = suite(), []
    assert cycle.customer_voice(s, *chats(bad="1"), dropped) == 3
    q = {x["qid"]: x for x in s["questions"]}
    assert "doc_question" not in q["Q1"] and q["Q1"]["question"].startswith("저는")
    assert [k for k, x in q.items() if x.get("doc_question")] == ["Q2", "Q3", "Q4"]
    assert q["Q2"]["question"] == "2번 받았는데 얼마 나와요?" and q["Q2"]["intended"]
    assert dropped[0]["qid"] == "Q1" and s["hash"] != "old"


def test_reworded_pair_of_a_customer_question_is_its_original():
    s = suite(2)
    cycle.customer_voice(s, *chats())
    got = robust.build(s["questions"], {}, chats()[0], 2, 0, 0, chat_check=chats()[1])
    by = {x["parent"]: x["question"] for x in got}
    assert by["Q1"] == s["questions"][0]["doc_question"]
    assert by["Q2"] == "2번 받았는데 얼마 나와요?"


def test_report_shows_what_the_exam_covers():
    from agentic.metrics import compute

    m = compute([])
    m["quota"] = {**cycle.quota([], MANY), "voice": 3}
    html = report_html.render(m, [])
    assert "시험지 구성" in html and "고객 말투로 물은 문항 3개" in html


def test_rule_questions_reach_the_report_with_their_result():
    """관계 → 질문 → 봇 답 결과까지 이어짐: 틀린 묶음이 위로, 안 물은 묶음은 안 나옴."""
    from agentic.metrics import compute

    combos = rules.combos(MANY, 3)
    by_doc = {"D": [{"doc_id": "D", "page": n, "text": f"글{n}"} for n in range(1, 12)]}

    def run_one(doc, pages, types, focus):
        q = {"question": focus[-20:], "answer": focus[-9:], "type": types[0]}
        return [{"ok": True, "disposition": "사용", "q": q, "flags": [], "why": ""}]

    results = cycle.author_rules(combos, by_doc, run_one, lambda q, c: ["기본", "예외"])
    s, _ = cycle.to_suite(results, "t")
    assert [q["topic"] for q in s["questions"]] == [c["id"] for c in combos]
    says = ["grounded", "contradiction"]
    items = [{**q, "verdict": {"verdict": v}} for q, v in zip(s["questions"], says)]
    got = cycle.rule_results(results, items)
    assert [i["state"] for r in got for i in r["items"]] == ["틀림", "맞음"]
    assert [p["type"] for p in got[0]["parts"]][0] == "기본" and len(
        got[0]["parts"]
    ) == 3
    html = report_html.render({**compute(items), "rules": got}, items)
    assert (
        "규칙이 겹치는 곳의 결과" in html and combos[1]["modifiers"][0]["text"] in html
    )
