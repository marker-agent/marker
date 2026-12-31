"""점수와 리포트를 믿을 수 있나 (12/29 영동 #364 리뷰 Important 1~4). 문서 · 질문은 지어낸 것, LLM · 봇은 가짜."""

import json

import pytest
from agentic import audit, cycle, intent, metrics, report_html
from agentic.llm import by_number
from agentic.runtime import Runtime
from test_agentic import P1, PAGES, FakeChat, bot_conf, handlers

Q14 = "일반 상품은 수령 후 14일 이내에 환불할 수 있습니다."
assert Q14 in P1


# ── 1. 의도 채점 실패 ─────────────────────────────────────


@pytest.mark.parametrize("ind", ["partial", "contradiction", "grounded"])
def test_failed_intent_judge_is_never_counted_as_right(ind):
    v = intent.combine({"verdict": ind, "cause": "x"}, {}, {"verdict": None})
    assert v["decision"] == intent.REVIEW and v["intentFailed"]
    assert v["independent"]["verdict"] == ind  # 독립 채점이 뭐라 했는지는 남김
    m = metrics.compute([{"qid": "Q1", "question": "q", "origin": "suite", "verdict": v}])  # fmt: skip
    assert m["accuracy"]["overall"]["n"] == 0 and m["review"]["count"] == 1


# ── 2 · 3. 중간에 멈추거나 뒤 단계가 실패해도 리포트에 보임 ──────────


ASKS = [
    "일반 상품을 받은 지 사흘 됐는데 환불돼요?",
    "지난주에 배송받은 옷을 돌려보내고 싶어요.",
    "수령하고 2주째 되는 날에도 반품 신청이 되나요?",
    "마음이 바뀌었는데 언제까지 취소할 수 있죠?",
]


def _made(n):
    q = {
        "type": "조건 적용",
        "question": ASKS[n],
        "answer": f"{n + 1}번: 14일 이내에 환불할 수 있습니다.",
        "evidence": [{"page": 1, "quote": Q14, "chunkId": "shop-p1"}],
    }
    return {"ok": True, "disposition": "사용", "doc": "shop", "q": q, "flags": [], "why": ""}  # fmt: skip


def _cycle(fake_bot, tmp_path, monkeypatch, strong=None, **kw):
    bot = fake_bot([(200, {"answer": "14일 미만만 가능합니다."})] * 20)
    claim = {"id": "C1", "kind": "조건", "text": Q14, "quote": Q14, "doc": "shop", "page": 1}  # fmt: skip
    topic = {"id": "T1", "title": "환불", "category": "환불", "statements": [claim]}
    wiki = {"topics": [topic], "links": [], "tables": [], "linted": {}}
    (tmp_path / "w.json").write_text(json.dumps(wiki), encoding="utf-8")
    chat = FakeChat(handlers())
    rt = Runtime(tmp_path / "runs", chat_factory=lambda: chat, page_reader=lambda _: PAGES, use_embed=False)  # fmt: skip
    monkeypatch.setattr(rt, "model_chat", lambda *_: strong or chat)
    monkeypatch.setattr(cycle, "author_whole", lambda *_: [_made(n) for n in range(4)])  # fmt: skip
    opts = {"max_usd": 5.0, "robust_n": (0, 0, 0), "followup_rounds": 0, "explore_n": 0, "audit_on": False} | kw  # fmt: skip
    got = rt.cycle(
        bot_conf(bot.url), "shop", tmp_path / "out", wiki_path=tmp_path / "w.json", mix={"조건 적용": 4},
        rule_n=0, lint_on=False, voice_on=False, log=lambda _: None, **opts,
    )  # fmt: skip
    html = (tmp_path / "out/report.html").read_text(encoding="utf-8")
    return got["metrics"], html


def test_exam_cut_by_budget_says_so(fake_bot, tmp_path, monkeypatch):
    for d in ("a", "b"):
        (tmp_path / d).mkdir()
    full, html = _cycle(fake_bot, tmp_path / "a", monkeypatch)
    exam = full["progress"][0]
    assert (exam["planned"], exam["graded"], exam["why"]) == (4, 4, "")
    assert "끝까지 못 한 단계" not in html
    cut, html = _cycle(
        fake_bot, tmp_path / "b", monkeypatch, max_usd=full["cost"]["regression"] / 2
    )
    exam = cut["progress"][0]
    assert exam["planned"] == 4 and 0 < exam["graded"] < 4 and "예산" in exam["why"]
    assert "끝까지 못 한 단계" in html
    assert f"본 시험: 계획 4문항 중 {exam['graded']}문항만 채점" in html


def _boom(_):
    raise TimeoutError("시간 초과")


def test_audit_failure_still_writes_the_report(fake_bot, tmp_path, monkeypatch):
    strong = FakeChat(handlers() | {"recheck": _boom})
    m, html = _cycle(fake_bot, tmp_path, monkeypatch, strong, audit_on=True)
    [row] = [p for p in m["progress"] if p["stage"] == "감사"]
    assert "TimeoutError" in row["why"]
    assert "감사: 못 함" in html and m["accuracy"]["overall"]["n"] == 4


def test_empty_audit_answers_are_not_a_finished_audit(fake_bot, tmp_path, monkeypatch):
    """다시 푼 답이 비어도 에러는 안 남 → 감사를 다 한 것처럼 보이지 않게 progress에 남김 (#379 리뷰)."""
    for d in ("none", "some", "all"):
        (tmp_path / d).mkdir()

    def go(d, answers):
        strong = FakeChat(handlers() | {"recheck": lambda _: {"items": answers}})
        m, html = _cycle(fake_bot, tmp_path / d, monkeypatch, strong, audit_on=True)
        return [p for p in m["progress"] if p["stage"] == "감사"], html

    [row], html = go("none", [])
    assert row["graded"] is None and row["why"]  # 서버는 이 모양을 '못 한 단계'로 읽음
    assert "감사: 못 함" in html
    [row], html = go("some", [_rc(1, "14일입니다.")])
    assert (row["planned"], row["graded"]) == (4, 1) and row["why"]
    assert "감사: 계획 4문항 중 1문항만 다시 풀어 봄" in html
    rows, html = go("all", [_rc(n, "14일입니다.") for n in range(1, 5)])
    assert rows == [] and "끝까지 못 한 단계" not in html


@pytest.mark.parametrize("error", ["예산", "오류"])
def test_robust_failure_still_writes_the_report(fake_bot, tmp_path, monkeypatch, error):
    from agentic import robust
    from agentic.llm import BudgetExceeded

    def build(*_, **__):
        raise BudgetExceeded("예산 끝") if error == "예산" else ValueError("x")

    monkeypatch.setattr(robust, "build", build)
    m, html = _cycle(fake_bot, tmp_path, monkeypatch, robust_n=(1, 0, 0))
    assert [p["stage"] for p in m["progress"] if p["why"]] == ["강건성"]
    assert "강건성: 못 함" in html


def test_report_without_progress_still_renders():
    assert "끝까지 못 한 단계" not in report_html.render(metrics.compute([]), [], {})


# ── 4. 다시 푼 답은 번호로 맞춤 ─────────────────────────────


def _rc(n, answer):
    return {"n": n, "answer": answer, "in_doc": True, "quote": Q14, "missing_condition": "", "stage_mix": "", "other_answer": "", "common_knowledge": False}  # fmt: skip


def test_missing_audit_answer_does_not_invalidate_the_others():
    days = {"Q1": 14, "Q2": 30, "Q3": 7}
    items = [
        {"qid": q, "question": f"{q}?", "origin": "suite", "skill": "직접 확인", "intended": f"{d}일입니다.",
         "chunk_id": "shop-p1", "verdict": {"verdict": "contradiction"}}
        for q, d in days.items()
    ]  # fmt: skip
    chat = FakeChat({"recheck": lambda _: {"items": [_rc(2, "30일입니다."), _rc(3, "7일입니다.")]}})  # fmt: skip
    au = audit.run(items, PAGES, chat)
    assert au["invalid"] == {}
    assert [r["qid"] for r in au["checked"]] == ["Q2", "Q3"]
    assert au["unanswered"] == ["Q1"]


def test_by_number_does_not_guess():
    a, b = _rc(1, "가"), _rc(2, "나")
    assert by_number([b, a], 2) == [a, b]  # 순서가 바뀌어도 번호로
    assert by_number([b], 2) == [None, b]
    assert by_number([a, _rc(1, "다")], 2) == [None, None]  # 같은 번호가 두 개
    assert by_number([_rc(0, "가"), a], 3) == [None] * 3  # 0부터 센 답은 못 믿음
