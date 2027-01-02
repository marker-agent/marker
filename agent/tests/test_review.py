"""사람 확인 목록 · 약점 확정 기준 (12/22 Claude · Codex Astra 합의) + 회귀 시험지 정보. LLM · 봇은 가짜.

판정은 재현 쪽(Fusion 그대로), 약점 '확인됨'은 두 심판이 같은 종류로 틀렸다고 한 문항만 센다.
"""

from __future__ import annotations

from agentic.report import build_report
from agentic.review import review_reasons, solid
from agentic.state import Budget, RunState
from test_agentic import FakeChat, bot_conf, direct, grade_facts, handlers, runner_for
from test_weakness import SEED, WRONG, WRONG2, _run


def v(final, a, b, **kw):
    return {"verdict": final, "a": {"verdict": a}, "b": {"verdict": b}, **kw}


def test_solid_needs_both_judges_wrong():
    assert solid(v("contradiction", "contradiction", "contradiction"))
    assert not solid(v("contradiction", "contradiction", "grounded", disagree=True))
    # 종류가 달라도 둘 다 틀림이면 셈 (공공 80에서 2/2 · 2/2 실제 오답)
    assert solid(v("contradiction", "partial", "contradiction"))
    assert not solid(v("grounded", "grounded", "grounded"))
    # 코드 방향 검사는 흔들리지 않음 → LLM 하나만 같이 틀려도 셈
    assert solid(v("contradiction", "partial", "grounded", clash=["14일"]))
    # 대화에서 정해진 판정(되묻기만 계속)
    assert solid({"verdict": "missed", "a": {}, "b": {}})
    # A가 자기모순으로 빠지면 안 셈
    assert not solid(v("partial", "partial", "partial", aDropped=True))
    assert not solid(v("partial", "partial", "partial", sameAnswerAs="P001"))


def test_review_reasons():
    assert review_reasons(v("contradiction", "partial", "contradiction")) == [
        "A · B 틀린 종류 다름 (A partial · B contradiction)"
    ]
    assert review_reasons(v("contradiction", "contradiction", "contradiction")) == []
    r = review_reasons(v("contradiction", "grounded", "grounded", clash=["14일"]))
    assert r == ["코드 방향 검사만 틀렸다고 함"]


def test_finding_waits_when_judges_split(fake_bot, tmp_path):
    # A만 틀렸다고 함(B는 맞음) → 판정은 틀림(Fusion), 같은 원인으로 두 번 틀려도 확인됨으로 안 올림
    chat = FakeChat(
        handlers(
            grade_facts=grade_facts(lambda u: True),
            direct_verdict=direct(["14일 미만"]),
        )
    )
    st, _, store = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "경계",
                "why": "경계",
            }
        ],
        [WRONG, WRONG2],
        chat=chat,
    )
    wrong = [i for i in st.items if i.verdict.get("verdict") != "grounded"]
    assert len(wrong) == 2 and all(i.verdict["disagree"] for i in wrong)
    f = st.findings[0]
    assert f.status == "candidate" and "확인 보류" in f.notes[-1]
    rep = build_report(store.load("exp-w"))
    assert {r["qid"] for r in rep["needsReview"]} == {i.qid for i in wrong}


def test_confirmed_finding_puts_its_evidence_on_review_list(fake_bot, tmp_path):
    st, _, store = _run(
        fake_bot,
        tmp_path,
        [
            {
                "action": "probe_boundary",
                "target": "shop-p1",
                "focus": "경계",
                "why": "경계",
            }
        ],
        [WRONG, WRONG2],
    )
    assert st.findings[0].status == "confirmed"
    rep = build_report(store.load("exp-w"))
    why = {r["qid"]: r["why"] for r in rep["needsReview"]}
    assert all("확인됨 약점 F1의 근거" in w for w in why.values()) and len(why) == 2


def test_suite_keeps_parent_source_and_level(fake_bot, tmp_path):
    chat = FakeChat(
        handlers(
            paraphrase=lambda u: {"questions": ["산 지 열흘 됐는데 무를 수 있어요?"]}
        )
    )
    st, _, store = _run(
        fake_bot,
        tmp_path,
        [{"action": "probe_paraphrase", "target": "S001", "focus": "", "why": "확인"}],
        [WRONG, WRONG2],
        chat=chat,
        seeds=SEED,
    )
    r = runner_for(FakeChat(handlers()), store, [])
    suite = r.export_suite(st)
    p = next(q for q in suite["questions"] if q["origin"] == "paraphrase")
    assert (p["parent"], p["level"]) == ("S001", "L1")
    # 회귀에서 다시 물을 때 그 정보가 그대로 살아남
    bot = fake_bot([WRONG, WRONG2])
    r.bot = bot_conf(bot.url)
    reg = RunState("reg-x", "regression", r.bot, Budget(max_usd=5.0))
    r.regression(reg, suite)
    got = next(i for i in reg.items if i.qid == p["qid"])
    assert (got.origin, got.parent, got.level) == ("paraphrase", "S001", "L1")
