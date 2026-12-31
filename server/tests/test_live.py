"""질문마다 저장 (server/live.py · evaluation.evaluate_agent). 가짜 에이전트 · 가짜 저장으로 본다."""

import psycopg
import pytest

from server import convert, documents, evaluation, live
from server.evaluation import Job
from server.tests.agent_fake import (
    CLARIFY_TURNS,
    excluded,
    fake_agent,
    metrics,
    result,
)

BOT = {"name": "bot", "version": "1", "endpoint": "http://bot/chat", "config": {}}
LOST = psycopg.OperationalError("connection to secret-host:25432 failed")


class FakeStore:
    """saved에 저장된 순서대로 쌓인다. errors: 부를 때마다 하나씩 꺼내 낼 에러 (None이면 성공)."""

    def __init__(self, errors=()):
        self.job = Job(
            1,
            7,
            dict(BOT),
            [],
            "자동 출제 1",
            5,
            True,
            [{"id": 1, "filename": "a.pdf"}],
        )
        self.errors = list(errors)
        self.saved, self.progress = [], []
        self.running = True
        self.stop_after = None  # 결과를 이만큼 저장하면 사용자가 멈춘 것으로
        self.asked = 0
        self.info = []
        self.finished = None

    def start(self, run_id):
        return self.job

    def _step(self):
        e = self.errors.pop(0) if self.errors else None
        if e:
            raise e
        return self.running

    def stop_requested(self, job):
        self.asked += 1
        return self.stop_after is not None and len(self.saved) >= self.stop_after

    def save_result(self, job, r, info):
        if not self._step():
            return False
        self.saved.append(r["question"]["id"])
        self.progress.append(dict(info["progress"]))
        self.info.append(dict(info))
        return True

    def exclude(self, job, code, reason, info):
        if not self._step():
            return False
        self.saved.append(f"-{code}")
        self.info.append(dict(info))
        return True

    def finish(self, job, status, info):
        self.finished = (status, info)


@pytest.fixture(autouse=True)
def upload(tmp_path, monkeypatch):
    folder = tmp_path / "uploads"
    folder.mkdir()
    (folder / "1.pdf").write_bytes(b"%PDF")
    monkeypatch.setattr(documents, "UPLOAD_DIR", folder)


def run(store, agent):
    waited = []
    status = evaluation.evaluate_agent(store.job, store, agent, sleep=waited.append)
    assert store.finished[0] == status
    return status, store.finished[1], waited


def test_saves_each_result_before_the_next_and_finishes():
    store, seen = FakeStore(), []

    def agent(bot, docs, out, on_result, should_stop):
        for n in (1, 2):
            on_result(result(f"Q{n}", done=n, total=5))
            seen.append(list(store.saved))
        on_result(excluded("Q1"))
        return metrics()

    status, info, waited = run(store, agent)
    assert seen == [["Q1"], ["Q1", "Q2"]]  # 끝날 때가 아니라 그때그때
    assert store.saved == ["Q1", "Q2", "-Q1"]
    assert status == "done" and info["cost_usd"] == 0.42
    # 탐색이 최대 수보다 적게 끝나도 다 끝난 평가는 물은 수가 전체
    assert info["progress"] == {"done": 2, "total": 2, "totalFixed": True}
    assert "fail_reason" not in info and waited == []


def test_failed_save_is_retried_in_order_with_next_result(caplog):
    store = FakeStore([LOST])
    agent = fake_agent([result("Q1"), result("Q2", done=2), result("Q3", done=3)])
    status, info, _ = run(store, agent)
    assert store.saved == ["Q1", "Q2", "Q3"] and status == "done"
    assert store.progress[0]["done"] == 2  # 늦게 저장해도 진행은 뒤로 안 감
    assert "OperationalError" in caplog.text and "secret-host" not in caplog.text


def test_db_down_until_the_end_is_retried_after_exam():
    store = FakeStore([LOST, LOST, LOST])
    status, _, waited = run(store, fake_agent([result("Q1"), excluded("Q1")]))
    assert store.saved == ["Q1", "-Q1"] and status == "done"
    assert waited == [1, 5]


def test_result_that_never_saves_fails_run_but_keeps_others():
    bad = psycopg.errors.CheckViolation("값")
    store = FakeStore([bad, bad, None, bad, bad, bad])
    status, info, waited = run(store, fake_agent([result("Q1"), result("Q2", done=2)]))
    assert store.saved == ["Q2"]
    assert status == "failed"
    assert info["fail_reason"] == "results_not_saved" and info["save_failed"] == 1
    assert info["cost_usd"] == 0.42
    assert waited == list(live.FINAL_RETRY_SEC)


def test_stops_saving_when_run_is_gone():
    store = FakeStore()
    store.running = False
    saver = live.Saver(store.job, store)
    saver(result("Q1"))
    saver(result("Q2"))
    assert saver.closed and saver.pending == [] and store.saved == []


def test_agent_crash_keeps_saved_results(caplog):
    store = FakeStore()
    boom = RuntimeError("http://secret-host 실패")
    status, info, _ = run(store, fake_agent([result("Q1", total=9)], boom=boom))
    assert status == "failed" and store.saved == ["Q1"]
    assert info["fail_reason"] == "error: RuntimeError"
    assert info["progress"]["total"] == 9 and "cost_usd" not in info
    assert "secret-host" not in caplog.text


def test_budget_stop_is_done_with_reason():
    end = metrics("예산 소진: 예산 $3.00을 다 씀", planned=26, graded=12)
    store = FakeStore()
    status, info, _ = run(store, fake_agent([result(total=26)], end=end))
    assert status == "done"
    assert info["incomplete"] == {
        "reason": "budget_exceeded",
        "planned": 26,
        "graded": 12,
        "auditSkipped": False,
        "judgeFailed": 0,
        "skippedStages": [],
    }
    assert info["progress"]["total"] == 26


NO_MONEY = "BudgetExceeded: 예산 $0.00을 다 씀 ($0.000)"


def test_audit_skipped_for_budget_is_not_plain_done():
    end = metrics(planned=1, graded=1, audit=NO_MONEY)
    status, info, _ = run(FakeStore(), fake_agent([result(total=9)], end=end))
    assert status == "done"
    assert info["incomplete"] == {
        "reason": "audit_budget_exceeded",
        "planned": 1,
        "graded": 1,
        "auditSkipped": True,
        "judgeFailed": 0,
        "skippedStages": ["audit"],
    }
    assert info["progress"]["total"] == 1  # 질문은 다 물었다

    # 본 시험도 예산으로 멈췄으면 그것이 먼저, 감사를 못 한 것도 보인다
    end = metrics("예산 소진: x", planned=26, graded=12, audit=NO_MONEY)
    _, info, _ = run(FakeStore(), fake_agent([result(total=26)], end=end))
    assert info["incomplete"]["reason"] == "budget_exceeded"
    assert info["incomplete"]["auditSkipped"] is True


# ---------- 채점 실패 · 못 한 단계 ----------

BOT_ERROR = dict(answer=None, error="HTTPError: 500")  # 봇 오류 → no_answer
OURS = dict(verdict=None, error="ValueError: x")  # 답은 받았는데 채점 실패
CLASSIFY = dict(verdict=None, answer=None, error="x")  # 되물음을 가리다 실패


def ended(*results, **kw):
    """본 시험 결과(칸들)를 차례로 보내고 끝난 상태를 본다."""
    events = [
        result(f"Q{n}", done=n, total=len(results), **r)
        for n, r in enumerate(results, 1)
    ]
    status, info, _ = run(FakeStore(), fake_agent(events, end=metrics(**kw)))
    return status, info


@pytest.mark.parametrize("ours", [OURS, CLASSIFY])
def test_all_judge_failed_is_our_failure_not_the_bots(ours):
    status, info = ended(ours, ours)
    assert (status, info["fail_reason"]) == ("failed", "judge_failed")
    assert "incomplete" not in info
    # 예산으로 멈췄어도 채점한 문항이 없으면 같다
    status, info = ended(ours, why="예산 소진: x")
    assert (status, info["fail_reason"]) == ("failed", "judge_failed")


@pytest.mark.parametrize(
    "results", [[BOT_ERROR, OURS, CLASSIFY], [BOT_ERROR, BOT_ERROR, BOT_ERROR, OURS]]
)
def test_no_graded_answer_is_judge_failed_even_with_bot_errors(results):
    """봇이 한 답을 하나도 채점하지 못했으면, 봇 오류만으로 0점인 done이 되지 않는다."""
    status, info = ended(*results)
    assert (status, info["fail_reason"]) == ("failed", "judge_failed")
    assert "incomplete" not in info


def test_all_bot_errors_is_bot_no_answer():
    # #364는 이때 본 시험의 why도 채워 보낸다
    for why in ("", "봇이 한 번도 답하지 못함 (주소 · 키 확인)"):
        status, info = ended(BOT_ERROR, BOT_ERROR, why=why)
        assert (status, info["fail_reason"]) == ("failed", "bot_no_answer")


@pytest.mark.parametrize(
    "results, failed",
    [
        ([{}, OURS, CLASSIFY], 2),  # 일부만 채점 실패
        ([BOT_ERROR, OURS, {}], 1),  # 하나라도 채점했으면 점수가 있다
        ([dict(review=True), OURS], 1),  # 분모는 0이지만 채점은 했다
    ],
)
def test_some_judge_failed_is_done_with_count(results, failed):
    status, info = ended(*results, planned=3, graded=1)
    assert status == "done"
    assert info["incomplete"] == {
        "reason": "judge_failed",
        "planned": 3,
        "graded": 1,
        "auditSkipped": False,
        "judgeFailed": failed,
        "skippedStages": [],
    }
    assert info["progress"]["total"] == len(results)  # 질문은 다 물었다


def test_only_review_or_excluded_is_plain_done():
    events = [result("Q1", review=True), result("Q2", done=2), excluded("Q2")]
    status, info, _ = run(FakeStore(), fake_agent(events))
    assert status == "done" and "incomplete" not in info


def test_judge_failed_counts_main_exam_once():
    """같은 결과가 또 오거나 뒤 단계에서 실패한 것은 세지 않는다 (리포트의 judgeFailed와 같게)."""
    events = [
        result("Q1"),
        result("Q2", None, done=2),
        result("Q2", None, done=2),
        result("R1", None, done=3, stage="robust"),
    ]
    _, info, _ = run(FakeStore(), fake_agent(events))
    assert info["incomplete"]["judgeFailed"] == 1


def test_budget_gone_before_first_answer_does_not_blame_the_bot():
    status, info = ended(why="예산 소진: x", planned=3, graded=0)
    assert (status, info["fail_reason"]) == ("failed", "budget_exceeded")
    status, info = ended(why="RuntimeError: 색인 실패", planned=3, graded=0)
    assert (status, info["fail_reason"]) == ("failed", "stopped_midway")


SECRET = "RuntimeError: http://secret-host?key=abc"


@pytest.mark.parametrize(
    "later, skipped",
    [
        ([("강건성", None, None, SECRET)], ["robust"]),
        ([("추가 질문", None, None, SECRET)], ["followup"]),
        ([("탐색", None, None, SECRET)], ["explore"]),
        ([("탐색", None, 0, SECRET)], ["explore"]),  # 첫 질문 전에 실패
        ([("감사", None, None, SECRET)], ["audit"]),  # 예산이 아닌 이유
        ([("추가 질문 1바퀴", 4, 0, "예산 소진: x")], ["followup"]),
        ([(SECRET, None, None, SECRET)], []),  # 모르는 이름은 내보내지 않는다
        ([("강건성", 5, 5, ""), ("탐색", None, 0, "")], []),  # 정상 · 스스로 끝냄
        (
            [("감사", None, None, "x"), ("강건성", None, None, "x")],
            ["robust", "audit"],
        ),
    ],
)
def test_skipped_stages(later, skipped, caplog):
    status, info = ended({}, later=later)
    assert status == "done"
    assert "secret-host" not in str(info) + caplog.text
    if not skipped:
        assert "incomplete" not in info
        return
    assert info["incomplete"]["skippedStages"] == skipped
    assert info["incomplete"]["reason"] == "stage_skipped"
    assert info["incomplete"]["auditSkipped"] is False  # 예산 때문일 때만 true
    assert info["progress"]["total"] == 1


@pytest.mark.parametrize(
    "stage, later",
    [
        ("robust", [("강건성", 5, 1, "예산 소진: x")]),  # 예산으로 일부만
        ("explore", [("탐색", None, 1, "KeyError: x")]),
        # 추가 질문을 만들 약점 하나만 실패하고 나머지는 물음
        (
            "followup1",
            [("추가 질문", None, None, "KeyError: x"), ("추가 질문 1바퀴", 2, 2, "")],
        ),
        ("followup1", [("추가 질문", None, None, "KeyError: x")]),
    ],
)
def test_partly_done_stage_is_not_called_skipped(stage, later):
    events = [result("Q1"), result("X1", done=2, stage=stage)]
    _, info, _ = run(FakeStore(), fake_agent(events, end=metrics(later=later)))
    assert "incomplete" not in info


def test_incomplete_reason_order():
    later = [("강건성", None, None, "x")]
    both = ({}, OURS)
    _, info = ended(*both, why="예산 소진: x", later=later, audit=NO_MONEY)
    assert info["incomplete"] == {
        "reason": "budget_exceeded",
        "planned": 3,
        "graded": 3,
        "auditSkipped": True,
        "judgeFailed": 1,
        "skippedStages": ["robust", "audit"],
    }
    _, info = ended(*both, later=later, audit=NO_MONEY)
    assert info["incomplete"]["reason"] == "audit_budget_exceeded"
    _, info = ended(*both, later=later)
    assert info["incomplete"]["reason"] == "judge_failed"


# ---------- 멈추기 · 시간 제한 · 비용 ----------


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    """질문 하나에 1분씩 걸리는 것처럼 StopCheck의 시계만 바꾼다."""
    c, real = Clock(), live.StopCheck
    monkeypatch.setattr(live, "StopCheck", lambda job, store: real(job, store, c))
    return c


def test_user_stop_is_stopped_and_keeps_results(clock):
    store = FakeStore()
    store.stop_after = 2

    def events():
        for n in range(1, 6):
            clock.now += 60
            yield result(f"Q{n}", done=n, total=5, cost=n / 10)

    status, info, _ = run(store, fake_agent(events()))
    assert store.saved == ["Q1", "Q2"]
    assert (status, info["stop_reason"]) == ("stopped", "user")
    assert info["cost_usd"] == 0.3 and "fail_reason" not in info  # 에러의 cost_usd
    assert info["progress"] == {"done": 2, "total": 5, "totalFixed": True}


def test_time_limit_is_stopped_with_its_own_reason(clock):
    store = FakeStore()

    def events():
        yield result("Q1", total=5)
        clock.now += live.TIME_LIMIT.total_seconds()
        yield result("Q2", done=2, total=5)

    status, info, _ = run(store, fake_agent(events()))
    assert (status, info["stop_reason"]) == ("stopped", "time_limit")
    assert store.saved == ["Q1"]


def test_stop_before_first_question_is_not_bot_failure(clock):
    store = FakeStore()
    store.stop_after = 0
    status, info, _ = run(store, fake_agent([result()], stop_cost=0.0))
    assert status == "stopped" and "fail_reason" not in info
    assert info["cost_usd"] == 0.0


def test_stop_check_asks_db_only_now_and_then():
    store, clock = FakeStore(), Clock()
    check = live.StopCheck(store.job, store, clock)
    assert not any(check() for _ in range(100))
    assert store.asked == 1
    store.stop_after = 0
    assert not check()  # 아직 다시 볼 때가 아님
    clock.now += live.STOP_CHECK_SEC
    assert check() and store.asked == 2
    store.stop_after = None
    assert check() and store.asked == 2  # 한 번 멈추면 계속, 더 안 물어봄


def test_stop_check_survives_db_down_but_time_limit_still_works(caplog):
    store, clock = FakeStore(), Clock()

    def down(job):
        raise LOST

    store.stop_requested = down
    check = live.StopCheck(store.job, store, clock)
    assert not check()
    assert "secret-host" not in caplog.text
    clock.now += live.TIME_LIMIT.total_seconds()
    assert check() and check.reason == "time_limit"


def test_cost_is_last_value_not_sum():
    store = FakeStore()
    events = [
        result("Q1", cost=0.1),
        result("Q2", done=2, cost=0.25),
        excluded("Q1", cost=0.4),
    ]
    boom = RuntimeError("x")  # 에러에 cost_usd가 없으면 마지막으로 받은 값
    _, info, _ = run(store, fake_agent(events, boom=boom))
    assert info["cost_usd"] == 0.4
    # 저장할 때마다 같이 적어서 작업자가 죽어도 남는다
    assert [i["cost_usd"] for i in store.info] == [0.1, 0.25, 0.4]

    boom.cost_usd = 0.55
    status, info, _ = run(FakeStore(), fake_agent(events, boom=boom))
    assert (status, info["cost_usd"]) == ("failed", 0.55)


@pytest.mark.parametrize(
    "events, end, reason",
    [
        ([result()], metrics("RuntimeError: x"), "stopped_midway"),
        ([result(answer=None, error="봇 에러")], None, "bot_no_answer"),
        ([], None, "bot_no_answer"),
    ],
)
def test_failed_endings(events, end, reason):
    status, info, _ = run(FakeStore(), fake_agent(events, end=end))
    assert (status, info["fail_reason"]) == ("failed", reason)


def test_missing_original_file():
    store = FakeStore()
    store.job.documents = [{"id": 2, "filename": "없음.pdf"}]
    status, info, _ = run(store, fake_agent([result()]))
    assert (status, info["fail_reason"]) == ("failed", "file_missing")
    assert store.saved == []


def test_document_names_give_document_ids(tmp_path):
    docs = [{"id": 1, "filename": f"실손/의료:보험 약관{'가' * 200}.pdf"}]
    live.place_documents(docs, tmp_path / "docs")
    [f] = (tmp_path / "docs").iterdir()
    assert f.stem.split(" ")[0] == "doc1"  # 에이전트가 문서 번호로 쓰는 부분
    assert len(f.name.encode()) <= 255


# ---------- 결과 → DB 칸 ----------


def test_question_and_evidence_point_to_our_documents():
    r = result(doc="doc12", page=9)
    names = {12: "실손 약관.pdf"}
    q = convert.agent_question_to_row(r["question"], names)
    assert q["expected_answer"] == r["question"]["expectedAnswer"]
    no_answer = result(expected=None)["question"]
    assert convert.agent_question_to_row(no_answer, names)["expected_answer"] is None
    assert (q["code"], q["gold_source"], q["gold_pages"]) == (
        "Q001",
        "실손 약관.pdf",
        [9],
    )
    [e] = convert.agent_evidence(r["evidence"], names)
    assert (e["documentId"], e["filename"], e["page"]) == (12, "실손 약관.pdf", 9)
    # 이 평가가 안 쓰는 문서 번호면 번호를 붙이지 않는다
    [e] = convert.agent_evidence(r["evidence"], {})
    assert e["documentId"] is None and e["filename"] == "doc12 약관.pdf"


def test_clarify_conversation_becomes_two_turns():
    r = result(turns=CLARIFY_TURNS, clarifyCount=1)
    (t1, s1), (t2, s2) = convert.answer_to_turns(r["answer"])
    assert (t1["seq"], t1["kind"], t1["answer"]) == (1, None, "어떤 상품이세요?")
    assert (t2["seq"], t2["kind"], t2["prompt"]) == (2, "clarify", "청년도약적금이요")
    assert (t1["latency_ms"], t2["latency_ms"]) == (700, 900)
    assert s1 == [] and s2[0]["bot_chunk_ref"] == "c9"


def test_earlier_question_in_same_conversation_is_followup():
    turns = [{k: v for k, v in t.items() if k != "clarify"} for t in CLARIFY_TURNS]
    rows = convert.answer_to_turns(result(turns=turns)["answer"])
    assert [t["kind"] for t, _ in rows] == [None, "followup"]


def test_empty_verdict_always_has_judge_failed():
    r = result(verdict=None)
    r["verdict"]["flags"] = []
    assert convert.agent_verdict_to_row(r, [])["flags"] == ["judge_failed"]


def test_find_chunk_ignores_spaces():
    chunks = [("c1", "다른 글"), ("c2", "계약일부터\n90일  이내의 입원")]
    assert convert.find_chunk("90일 이내의 입원", chunks) == "c2"
    assert convert.find_chunk("없는 문장", chunks) is None
    assert convert.find_chunk("", chunks) is None
