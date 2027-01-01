"""에이전트 평가를 진짜 DB로 처음부터 끝까지: POST /api/runs → 가짜 에이전트 → 저장 → 결과 API → 지우기.

내 PC의 빈 DB에서만 돈다. 주소를 안 주면 돌지 않는다 (server/README.md "진짜 DB로 보는 테스트"):

    MARKER_TEST_DATABASE_URL=postgresql://markeradminister:…@127.0.0.1:25499/marker
"""

import os
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import conninfo_to_dict
from psycopg_pool import ConnectionPool

from server import documents, live, tasks
from server.db import get_pool
from server.evaluation import evaluate
from server.main import app
from server.routes import runs as run_routes
from server.runs_db import PgStore
from server.tests.agent_fake import (
    CLARIFY_TURNS,
    excluded,
    fake_agent,
    metrics,
    result,
)

URL = os.environ.get("MARKER_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="MARKER_TEST_DATABASE_URL 없음")

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
TABLES = (
    "question_set question run turn turn_source judge_run verdict document chunk "
    "question_set_document run_document"
).split()


@pytest.fixture(scope="module", autouse=True)
def schema():
    # 팀 DB를 실수로 건드리지 않게 내 PC 주소만 받는다
    assert conninfo_to_dict(URL).get("host") in ("localhost", "127.0.0.1")
    with psycopg.connect(URL, autocommit=True) as conn:
        if conn.execute("SELECT to_regnamespace('marker')").fetchone()[0]:
            return
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        for f in sorted(SQL_DIR.glob("*.sql")):
            conn.execute(f.read_text(encoding="utf-8"))


def connect():
    return psycopg.connect(URL)


def one(sql, *params):
    with connect() as conn:
        return conn.execute(sql, params).fetchone()[0]


def counts():
    return {t: one(f"SELECT count(*) FROM marker.{t}") for t in TABLES}


@pytest.fixture
def world(tmp_path, monkeypatch):
    """프로젝트 · 봇 · 다 읽은 문서 하나(조각 둘)와 API."""
    monkeypatch.setattr(documents, "UPLOAD_DIR", tmp_path)
    monkeypatch.setattr(run_routes, "agent_ready", lambda: True)
    monkeypatch.setattr(run_routes, "enqueue_evaluation", lambda run_id: None)
    with connect() as conn:
        project = conn.execute(
            "INSERT INTO marker.project (name) VALUES (%s) RETURNING id",
            (str(tmp_path)[-100:],),
        ).fetchone()[0]
        bot = conn.execute(
            "INSERT INTO marker.bot (project_id, name, version, endpoint) "
            "VALUES (%s, 'bot', '1', 'http://bot/chat') RETURNING id",
            (project,),
        ).fetchone()[0]
        doc = conn.execute(
            "INSERT INTO marker.document "
            "(project_id, filename, source_type, content_hash, status) "
            "VALUES (%s, '약관.pdf', 'upload', 'h', 'done') RETURNING id",
            (project,),
        ).fetchone()[0]
        for n, text in enumerate(
            ("앞 조각", "계약일부터 90일 이내의\n입원은 지급하지 않습니다."), 1
        ):
            conn.execute(
                "INSERT INTO marker.chunk (id, document_id, page, paragraph, content) "
                "VALUES (%s, %s, 9, %s, %s)",
                (f"doc{doc}-p9-c{n}", doc, n, text),
            )
    (tmp_path / f"{doc}.pdf").write_bytes(b"%PDF")
    with ConnectionPool(URL, min_size=1, max_size=4) as pool:
        app.dependency_overrides[get_pool] = lambda: pool
        yield type(
            "World", (), dict(project=project, bot=bot, doc=doc, api=TestClient(app))
        )
        app.dependency_overrides.clear()


def start(w):
    r = w.api.post("/api/runs", json={"botId": w.bot})
    assert r.status_code == 202, r.text
    return r.json()["runId"], r.json()["judgeRunId"]


def work(run_id, agent, tmp_path):
    return evaluate(run_id, PgStore(connect), None, agent=agent, workdir=tmp_path)


def test_results_show_up_one_by_one_then_report_and_delete(world, tmp_path):
    w, d = world, f"doc{world.doc}"
    before = counts()
    run_id, judge_run_id = start(w)
    assert w.api.get(f"/api/runs/{run_id}").json()["total"] == 0
    seen = []

    def agent(bot, docs_dir, out, on_result, should_stop):
        assert [p.name for p in docs_dir.iterdir()] == [f"{d} 약관.pdf"]
        events = [
            result("Q001", "contradiction", doc=d, total=5),
            result("Q001", "grounded", doc=d, total=5),  # 같은 번호가 또 옴
            result("Q002", doc=d, done=2, total=5, review=True, expected=None),
            result("Q003", doc=d, done=3, total=5, turns=CLARIFY_TURNS),
            result(
                "Q004", "contradiction", doc=d, done=4, total=5, quote="조각에 없음"
            ),
            result("R001", None, doc=d, done=5, total=6, stage="robust"),
            excluded("Q004"),
        ]
        for e in events:
            on_result(e)
            turns = w.api.get(f"/api/runs/{run_id}/turns").json()
            run = w.api.get(f"/api/runs/{run_id}").json()
            seen.append((len(turns), run["judged"], run["total"], run["status"]))
        return metrics()

    assert work(run_id, agent, tmp_path) == "done"
    assert seen == [
        (1, 1, 5, "running"),
        (1, 1, 5, "running"),
        (2, 2, 5, "running"),
        (3, 3, 5, "running"),
        (4, 4, 5, "running"),
        (5, 5, 6, "running"),
        (5, 5, 6, "running"),
    ]

    run = w.api.get(f"/api/runs/{run_id}").json()
    assert (run["status"], run["total"], run["totalFixed"]) == ("done", 5, True)
    assert (run["needsReview"], run["excluded"], run["costUsd"]) == (1, 1, 0.42)
    assert run["failReason"] is None and run["finishedAt"]

    report = w.api.get(f"/api/judge-runs/{judge_run_id}/report").json()
    s = report["summary"]
    # 본 시험 4문항: 틀림 1 · 확인 필요 1 · 맞음 1 · 뺀 문항 1. robust는 안 셈
    assert (s["total"], s["judged"], s["correct"], s["wrong"]) == (4, 2, 1, 1)
    assert (s["correctRate"], s["costUsd"]) == (0.5, 0.42)
    by_id = {t["questionId"]: t for t in report["turns"]}
    assert len(by_id) == 5 and by_id["R001"]["stage"] == "robust"
    q1 = by_id["Q001"]
    assert q1["expectedAnswer"] == "아니요. 가입 후 90일 이내 입원은 지급하지 않아요."
    assert by_id["Q002"]["expectedAnswer"] is None
    assert q1["verdict"] == "contradiction"  # 먼저 온 결과가 남음
    assert q1["evidence"]["chunkId"] == f"{d}-p9-c2"
    assert q1["evidenceList"] == [
        {
            "documentId": w.doc,
            "filename": "약관.pdf",
            "page": 9,
            "quote": "계약일부터 90일 이내의 입원은 지급하지 않습니다.",
        }
    ]
    assert by_id["Q004"]["evidence"]["chunkId"] is None
    assert by_id["Q004"]["excludedReason"] and by_id["Q004"]["grade"] is None
    assert by_id["Q003"]["answer"] == "기본 이율의 절반이에요."

    detail = w.api.get(
        f"/api/judge-runs/{judge_run_id}/turns/{by_id['Q003']['turnId']}"
    ).json()
    assert [c["kind"] for c in detail["conversation"]] == [None, "clarify"]
    assert detail["botSources"][0]["source"] == "상품.pdf"

    [row] = w.api.get(f"/api/projects/{w.project}/judge-runs").json()
    assert row["autoQuestionSet"] is True and row["questionSetName"] == (
        f"자동 출제 {run_id}"
    )
    assert (row["judged"], row["correctRate"], row["needsReview"]) == (2, 0.5, 1)
    # 자동으로 만든 시험지로는 다시 시작할 수 없다
    body = {"botId": w.bot, "questionSetId": row["questionSetId"]}
    assert w.api.post("/api/runs", json=body).status_code == 404

    # 문서를 지우면 시험지 · 질문 · 답 · 판정 · 근거까지 남는 것이 없다
    url = f"/api/documents/{w.doc}"
    r = w.api.delete(url)
    assert r.json()["willDelete"] == {"questionSets": 1, "runs": 1}
    assert w.api.delete(f"{url}?confirm=true").status_code == 204
    after = counts()
    assert after.pop("document") == before.pop("document") - 1
    assert after.pop("chunk") == before.pop("chunk") - 2
    assert after == before


def test_two_runs_with_same_question_numbers_do_not_mix(world, tmp_path):
    d = f"doc{world.doc}"
    runs = [start(world) for _ in range(2)]
    for (run_id, _), text in zip(runs, ("첫 시험?", "둘째 시험?"), strict=True):
        work(run_id, fake_agent([result(doc=d, text=text)]), tmp_path)
    for (run_id, _), text in zip(runs, ("첫 시험?", "둘째 시험?"), strict=True):
        [t] = world.api.get(f"/api/runs/{run_id}/turns").json()
        assert t["question"] == text


def test_killed_worker_keeps_results(world, tmp_path, monkeypatch):
    """작업 프로세스가 통째로 죽음: 그때까지 저장된 것은 보이고 상태만 failed."""
    monkeypatch.setattr(tasks, "_connect", connect)
    run_id, judge_run_id = start(world)

    class Killed(BaseException):
        pass

    def agent(bot, docs, out, on_result, should_stop):
        on_result(result(doc=f"doc{world.doc}", cost=0.12))
        raise Killed  # evaluate가 잡지 못하는 죽음

    with pytest.raises(Killed):
        work(run_id, agent, tmp_path)
    assert world.api.get(f"/api/runs/{run_id}").json()["status"] == "running"
    tasks.fail_killed_run(run_id)
    run = world.api.get(f"/api/runs/{run_id}").json()
    assert (run["status"], run["failReason"]) == ("failed", "worker_killed")
    assert (run["judged"], run["costUsd"]) == (1, 0.12)  # 마지막 결과까지의 비용
    report = world.api.get(f"/api/judge-runs/{judge_run_id}/report").json()
    assert len(report["turns"]) == 1

    # 이미 끝난 평가는 늦게 온 결과나 죽음 알림이 바꾸지 못한다
    done_id, _ = start(world)
    work(done_id, fake_agent([result(doc=f"doc{world.doc}")]), tmp_path)
    tasks.fail_killed_run(done_id)
    assert world.api.get(f"/api/runs/{done_id}").json()["status"] == "done"


def test_user_stop_while_running(world, tmp_path, monkeypatch):
    monkeypatch.setattr(live, "STOP_CHECK_SEC", 0)
    api, d = world.api, f"doc{world.doc}"
    run_id, judge_run_id = start(world)

    def events():
        yield result("Q001", doc=d, total=5, cost=0.1)
        r = api.post(f"/api/runs/{run_id}/stop")
        assert (r.status_code, r.json()["status"]) == (202, "running")
        assert api.post(f"/api/runs/{run_id}/stop").status_code == 202  # 또 눌러도 됨
        run = api.get(f"/api/runs/{run_id}").json()
        assert (run["status"], run["stopRequested"]) == ("running", True)
        yield result("Q002", doc=d, done=2, total=5)

    assert work(run_id, fake_agent(events()), tmp_path) == "stopped"
    run = api.get(f"/api/runs/{run_id}").json()
    assert (run["status"], run["stopReason"], run["failReason"]) == (
        "stopped",
        "user",
        None,
    )
    assert (run["judged"], run["costUsd"], run["total"]) == (1, 0.3, 5)
    assert run["finishedAt"]
    report = api.get(f"/api/judge-runs/{judge_run_id}/report").json()
    assert [t["questionId"] for t in report["turns"]] == ["Q001"]
    r = api.post(f"/api/runs/{run_id}/stop")
    assert r.json()["error"]["code"] == "run_already_finished"


def test_stop_before_worker_takes_it(world, tmp_path):
    run_id, judge_run_id = start(world)
    r = world.api.post(f"/api/runs/{run_id}/stop")
    assert r.json() == {"runId": run_id, "status": "stopped", "stopRequested": True}
    agent = fake_agent([result(doc=f"doc{world.doc}")])
    assert work(run_id, agent, tmp_path) is None  # 작업자는 집지 않는다
    run = world.api.get(f"/api/runs/{run_id}").json()
    assert (run["status"], run["stopReason"], run["judged"]) == ("stopped", "user", 0)
    assert (
        one("SELECT status FROM marker.judge_run WHERE id = %s", judge_run_id)
        == "stopped"
    )
    assert world.api.post("/api/runs/999999/stop").status_code == 404


def test_bot_error_counts_as_wrong(world, tmp_path):
    """봇이 답하지 못한 문항은 분모에 들어가고 오답으로 센다 (오너 결정)."""
    d = f"doc{world.doc}"
    run_id, judge_run_id = start(world)
    events = [
        result("Q001", doc=d),
        result("Q002", doc=d, done=2, answer=None, error="HTTPError: 500"),
    ]
    assert work(run_id, fake_agent(events), tmp_path) == "done"
    s = world.api.get(f"/api/judge-runs/{judge_run_id}/report").json()["summary"]
    assert (s["judged"], s["correct"], s["missed"]) == (2, 1, 1)
    assert (s["correctRate"], s["wrongRate"]) == (0.5, 0.5)
    turns = world.api.get(f"/api/runs/{run_id}/turns").json()
    assert [t["flags"] for t in turns] == [[], ["no_answer"]]


def test_incomplete_reasons_reach_the_api(world, tmp_path):
    """일부 채점 실패 · 못 한 단계가 API로 나오고, 개수는 리포트와 같다."""
    d = f"doc{world.doc}"
    run_id, judge_run_id = start(world)
    events = [result("Q001", doc=d), result("Q002", None, doc=d, done=2)]
    end = metrics(planned=2, graded=1, later=[("탐색", None, None, "KeyError: 비밀")])
    assert work(run_id, fake_agent(events, end=end), tmp_path) == "done"
    r = world.api.get(f"/api/runs/{run_id}")
    assert r.json()["incomplete"] == {
        "reason": "judge_failed",
        "planned": 2,
        "graded": 1,
        "auditSkipped": False,
        "judgeFailed": 1,
        "skippedStages": ["explore"],
    }
    assert "비밀" not in r.text
    s = world.api.get(f"/api/judge-runs/{judge_run_id}/report").json()["summary"]
    assert (s["judged"], s["judgeFailed"], s["correctRate"]) == (1, 1, 1.0)


def test_bad_result_is_reported_and_rolled_back(world, tmp_path, monkeypatch):
    """DB가 거절하는 결과 하나: 질문만 남지 않고 통째로 되돌리고, 평가에 저장 못 한 수를 남긴다."""
    monkeypatch.setattr(live, "FINAL_RETRY_SEC", (0,))
    d = f"doc{world.doc}"
    bad = result("Q001", "이상한 판정", doc=d)
    good = result("Q002", doc=d, done=2, text="NUL\x00 글자")
    run_id, _ = start(world)
    assert work(run_id, fake_agent([bad, good]), tmp_path) == "failed"
    run = world.api.get(f"/api/runs/{run_id}").json()
    assert (run["failReason"], run["saveFailed"]) == ("results_not_saved", 1)
    [t] = world.api.get(f"/api/runs/{run_id}/turns").json()
    assert (t["questionId"], t["question"]) == ("Q002", "NUL 글자")


def test_reading_document_blocks_start(world):
    with connect() as conn:
        conn.execute(
            "UPDATE marker.document SET status = 'queued' WHERE id = %s", (world.doc,)
        )
    r = world.api.post("/api/runs", json={"botId": world.bot})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "documents_not_ready"


def test_question_set_run_still_works(world, tmp_path):
    """시험지로 하는 평가(m0)는 예전처럼 끝날 때 한 번에 저장하고, 없던 칸은 비어 있다."""
    from server.tests.test_evaluation import answer, fake_engine, verdict

    with connect() as conn:
        set_id = conn.execute(
            "INSERT INTO marker.question_set (project_id, name, split) "
            "VALUES (%s, '올린 시험지', 'tune') RETURNING id",
            (world.project,),
        ).fetchone()[0]
        for code in ("q1", "q2"):
            conn.execute(
                "INSERT INTO marker.question (question_set_id, code, text) "
                "VALUES (%s, %s, '질문')",
                (set_id, code),
            )
    body = {"botId": world.bot, "questionSetId": set_id}
    r = world.api.post("/api/runs", json=body).json()
    mine = {"botName": "bot", "botVersion": "1"}
    source = {"source": "a.pdf", "page": 1, "chunk_id": "c1"}
    with connect() as conn:  # 도는 중에는 멈출 수 없다
        conn.execute(
            "UPDATE marker.run SET status = 'running' WHERE id = %s", (r["runId"],)
        )
    stop = world.api.post(f"/api/runs/{r['runId']}/stop")
    assert stop.json()["error"]["code"] == "stop_not_supported"
    with connect() as conn:
        conn.execute(
            "UPDATE marker.run SET status = 'queued' WHERE id = %s", (r["runId"],)
        )
    engine = fake_engine(
        [answer("q1", "질문", sources=[source], **mine), answer("q2", "질문", **mine)],
        [verdict("q1"), verdict("q2", "missed")],
    )
    store = PgStore(connect)
    assert evaluate(r["runId"], store, engine, workdir=tmp_path) == "done"
    run = world.api.get(f"/api/runs/{r['runId']}").json()
    assert (run["total"], run["totalFixed"], run["judged"]) == (2, True, 2)
    report = world.api.get(f"/api/judge-runs/{r['judgeRunId']}/report").json()
    assert report["summary"]["correctRate"] == 0.5
    assert report["turns"][0]["stage"] is None
    [row] = world.api.get(f"/api/projects/{world.project}/judge-runs").json()
    assert row["autoQuestionSet"] is False
    assert world.api.post("/api/runs", json=body).status_code == 202  # 다시 쓸 수 있음
