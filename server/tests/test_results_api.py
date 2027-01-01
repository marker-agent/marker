"""결과 보기 API (리포트 · 문항 상세 · 질문마다 상태 · 지난 채점 · 비교). 가짜 DB(풀 · SQL 함수)로 돈다."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from server import results_db
from server.db import get_pool
from server.main import app
from server.tests.test_report import item
from server.tests.test_runs_api import FakePool, error_code

T0 = datetime(2026, 12, 15, 14, 0, tzinfo=timezone(timedelta(hours=9)))


def head(jr_id, run_id, qset=1, bot_version="v1", cost=None):
    return {
        "judge_run_id": jr_id,
        "run_id": run_id,
        "marker_version": "m1",
        "status": "done",
        "started_at": T0,
        "finished_at": T0 + timedelta(seconds=180),
        "bot_id": 2,
        "bot_name": "korag-admin",
        "bot_version": bot_version,
        "question_set_id": qset,
        "question_set_name": f"set-{qset}",
        "project_id": 1,
        "cost_usd": cost,
        "agent": False,
    }


class FakeDb:
    def __init__(self):
        self.heads = {
            7: head(7, 3, cost=Decimal("0.013000")),
            5: head(5, 2, bot_version="v0"),
            9: head(9, 4, qset=2),
        }
        self.items = {
            3: [
                item("q1", "grounded", turn_id=41),
                item("q2", "hallucination", turn_id=42, type="trap"),
                item("q3", None, turn_id=43),
                item("q4", "partial", turn_id=44, missing_points=["빠진 것"]),
                # 봇 응답 없음 (연결 실패로 답 줄이 없음)
                item(
                    "q5",
                    None,
                    turn_id=None,
                    attempt=None,
                    answer=None,
                    has_verdict=False,
                    question_id=5,
                ),
            ],
            2: [
                item("q1", "hallucination", turn_id=31),
                item("q2", "hallucination", turn_id=32, type="trap"),
                item("q3", "grounded", turn_id=33),
                item("q4", "grounded", turn_id=34),
            ],
        }
        self.runs = {
            3: {
                "run_id": 3,
                "status": "done",
                "judge_run_id": 7,
                "judge_status": "done",
            },
            8: {
                "run_id": 8,
                "status": "running",
                "judge_run_id": 11,
                "judge_status": "running",
            },
        }
        self.items[8] = [
            item(c, None, turn_id=None, has_verdict=False, attempt=None)
            for c in ("q1", "q2")
        ]
        self.projects = {1: [7, 5]}
        self.calls = []

    def install(self, monkeypatch):
        monkeypatch.setattr(
            results_db, "judge_run_head", lambda c, i: self.heads.get(i)
        )
        monkeypatch.setattr(results_db, "items", self.get_items)
        monkeypatch.setattr(results_db, "run_head", lambda c, i: self.runs.get(i))
        monkeypatch.setattr(
            results_db,
            "turn_conversation",
            lambda c, run, t: [
                {
                    "id": t,
                    "seq": 1,
                    "kind": None,
                    "prompt": "어떤 거요?",
                    "answer": "어떤 상품요?",
                },
                {
                    "id": t + 100,
                    "seq": 2,
                    "kind": "clarify",
                    "prompt": "적금요",
                    "answer": "절반이에요",
                },
            ],
        )
        monkeypatch.setattr(results_db, "turn_sources", self.sources)
        monkeypatch.setattr(
            results_db, "project_exists", lambda c, p: p in self.projects
        )
        monkeypatch.setattr(
            results_db,
            "project_judge_runs",
            lambda c, p: [self.heads[i] for i in self.projects[p]],
        )
        monkeypatch.setattr(results_db, "verdict_counts", self.counts)

    def get_items(self, conn, run_id, jr_id, turn_id=None):
        self.calls.append((run_id, jr_id, turn_id))
        rows = self.items.get(run_id, [])
        if turn_id is not None:
            rows = [r for r in rows if r["turn_id"] == turn_id]
        return rows

    def sources(self, conn, turn_id):
        self.calls.append(("sources", turn_id))
        return [{"source": "상품설명서.pdf", "page": 3, "text": None}]

    def counts(self, conn, ids):
        out = []
        for jr in ids:
            for r in self.items[self.heads[jr]["run_id"]]:
                out.append(
                    {
                        "judge_run_id": jr,
                        "has_verdict": r["has_verdict"],
                        "verdict": r["verdict"],
                        "n": 1,
                        "review": False,
                        "excluded": False,
                    }
                )
        return out


@pytest.fixture
def db(monkeypatch):
    fake = FakeDb()
    fake.install(monkeypatch)
    app.dependency_overrides[get_pool] = lambda: FakePool()
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client():
    return TestClient(app)


def test_report(client, db):
    r = client.get("/api/judge-runs/7/report")
    assert r.status_code == 200
    body = r.json()
    assert body["judgeRunId"] == 7 and body["runId"] == 3
    assert body["bot"] == {"botId": 2, "name": "korag-admin", "version": "v1"}
    assert body["questionSet"] == {"questionSetId": 1, "name": "set-1"}
    assert body["warnings"] == []
    assert body["summary"] == {
        "total": 5,
        "needsReview": 0,
        "judged": 3,
        "correct": 1,
        "partial": 1,
        "wrong": 1,
        "missed": 0,
        "correctRate": 0.3333,
        "score": 0.5,
        "wrongRate": 0.3333,
        "judgeFailed": 1,
        "notJudged": 1,
        "excluded": 0,
        "durationSec": 180,
        "costUsd": 0.013,
    }
    assert body["byType"] == [
        {
            "type": "short",
            "total": 4,
            "correct": 1,
            "partial": 1,
            "wrong": 0,
            "missed": 0,
        },
        {
            "type": "trap",
            "total": 1,
            "correct": 0,
            "partial": 0,
            "wrong": 1,
            "missed": 0,
        },
    ]
    assert [t["turnId"] for t in body["turns"]] == [42, 44, 41, 43, None]
    last = body["turns"][-1]  # 봇 응답 없음은 맨 끝
    assert last["state"] == "no_response" and last["grade"] is None
    assert last["questionId"] == "q5" and last["answer"] is None
    s = body["summary"]
    assert (
        s["total"]
        == len(body["turns"])
        == (s["judged"] + s["judgeFailed"] + s["notJudged"] + s["excluded"])
    )
    partial = body["turns"][1]
    assert partial["missingPoints"] == ["빠진 것"] and partial["grade"] == "partial"
    assert set(partial) == {
        "turnId",
        "questionId",
        "attempt",
        "type",
        "question",
        "state",
        "answer",
        "grade",
        "verdict",
        "reason",
        "highlights",
        "expectedAnswer",
        "evidence",
        "missingPoints",
        "clarifyCount",
        "cautions",
        "evidenceList",
        "stage",
        "needsReview",
        "excludedReason",
        "cause",
    }


def test_turn_detail(client, db):
    r = client.get("/api/judge-runs/7/turns/42")
    assert r.status_code == 200
    body = r.json()
    assert body["turnId"] == 42 and body["grade"] == "wrong"
    assert [c["seq"] for c in body["conversation"]] == [1, 2]
    assert body["conversation"][1]["kind"] == "clarify"
    assert body["botSources"] == [{"source": "상품설명서.pdf", "page": 3, "text": None}]
    assert ("sources", 142) in db.calls  # 마지막 봇 답(seq 2)의 근거


@pytest.mark.parametrize(
    "url, code",
    [
        ("/api/judge-runs/99/report", "judge_run_not_found"),
        ("/api/judge-runs/99/turns/42", "judge_run_not_found"),
        ("/api/judge-runs/7/turns/999", "turn_not_found"),
        ("/api/runs/99/turns", "run_not_found"),
        ("/api/projects/99/judge-runs", "project_not_found"),
        ("/api/compare?base=7&target=99", "judge_run_not_found"),
    ],
)
def test_not_found(client, db, url, code):
    r = client.get(url)
    assert r.status_code == 404
    assert error_code(r) == code


def test_run_turns_done(client, db):
    r = client.get("/api/runs/3/turns")
    assert r.status_code == 200
    rows = r.json()
    assert [x["state"] for x in rows] == [
        "judged",
        "judged",
        "failed",
        "judged",
        "failed",
    ]
    assert rows[0]["questionId"] == "q1" and rows[0]["latencyMs"] == 1800
    assert db.calls == [(3, 7, None)]


def test_run_turns_running_all_waiting(client, db):
    rows = client.get("/api/runs/8/turns").json()
    assert [x["state"] for x in rows] == ["waiting", "waiting"]
    assert all(x["turnId"] is None and x["grade"] is None for x in rows)


def test_project_judge_runs(client, db):
    r = client.get("/api/projects/1/judge-runs")
    assert r.status_code == 200
    rows = r.json()
    assert [x["judgeRunId"] for x in rows] == [7, 5]
    assert rows[0] == {
        "judgeRunId": 7,
        "runId": 3,
        "botId": 2,
        "botName": "korag-admin",
        "botVersion": "v1",
        "questionSetId": 1,
        "questionSetName": "set-1",
        "autoQuestionSet": False,
        "markerVersion": "m1",
        "status": "done",
        "total": 5,
        "judged": 3,
        "correctRate": 0.3333,
        "score": 0.5,
        "wrong": 1,
        "missed": 0,
        "needsReview": 0,
        "startedAt": T0.isoformat(),
    }


def test_compare(client, db):
    r = client.get("/api/compare?base=5&target=7")
    assert r.status_code == 200
    body = r.json()
    assert body["changed"] == "bot" and body["warnings"] == []
    assert body["base"]["judgeRunId"] == 5 and body["base"]["botVersion"] == "v0"
    assert body["target"]["correct"] == 1 and body["target"]["judged"] == 3
    assert [(c["questionId"], c["result"]) for c in body["changedTurns"]] == [
        ("q1", "better"),
        ("q4", "worse"),
    ]
    assert body["excludedCount"] == 2  # q3 target 채점 못 함 · q5 base에 없음
    assert body["byType"][0]["total"] == 4  # 시험지의 short 질문 수
    assert body["byType"][1] == {
        "type": "trap",
        "total": 1,
        "baseCorrect": 0,
        "targetCorrect": 0,
        "baseWrong": 1,
        "targetWrong": 1,
    }


def test_compare_same_run_is_judge_change(client, db):
    db.heads[6] = head(6, 3)
    assert client.get("/api/compare?base=6&target=7").json()["changed"] == "judge"


def test_compare_different_question_set_409(client, db):
    r = client.get("/api/compare?base=7&target=9")
    assert r.status_code == 409
    assert error_code(r) == "different_question_set"


@pytest.mark.parametrize("url", ["/api/compare?base=7", "/api/compare?base=a&target=7"])
def test_compare_bad_query_400(client, db, url):
    r = client.get(url)
    assert r.status_code == 400
    assert error_code(r) == "invalid_request"


@pytest.mark.parametrize(
    "url",
    [
        "/api/judge-runs/7/report",
        "/api/judge-runs/7/turns/42",
        "/api/runs/3/turns",
        "/api/projects/1/judge-runs",
        "/api/compare?base=5&target=7",
    ],
)
def test_db_down_503_without_secrets(client, db, url):
    app.dependency_overrides[get_pool] = lambda: FakePool(fail=True)
    r = client.get(url)
    assert r.status_code == 503
    assert error_code(r) == "db_unavailable"
    assert "secret-host" not in r.text


def test_no_pool_503(client, db):
    app.dependency_overrides[get_pool] = lambda: None
    r = client.get("/api/judge-runs/7/report")
    assert r.status_code == 503 and error_code(r) == "db_unavailable"
