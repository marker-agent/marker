"""평가 작업 (server/evaluation.py). 가짜 저장(store) · 가짜 엔진으로 DB · 봇 없이 돈다.

마지막 테스트는 진짜 엔진(agent/pipeline)을 쓰고 봇 묻기만 가짜로 바꿔,
DB 질문 줄 → 엔진(묻기 · m0 채점) → DB에 넣을 줄까지 한 번에 본다.
"""

import json

from server import engine, evaluation
from server.evaluation import Job


def q(id_, code, type_, text, gold, source=None, pages=None):
    return {
        "id": id_,
        "code": code,
        "type": type_,
        "text": text,
        "expected_answer": gold,
        "gold_source": source,
        "gold_pages": pages,
        "clarify_with": None,
    }


QUESTIONS = [
    q(11, "q1", "short", "신청 기한은 며칠인가요?", "30일", "안내.pdf", [3]),
    q(12, "q2", "short", "수수료는 얼마인가요?", "5,000원", "안내.pdf", [4]),
    q(13, "q3", "trap", "주차장은 몇 층인가요?", None),
]
BOT = {"name": "fake", "version": "v1", "endpoint": "http://bot/chat", "config": {}}


class FakeStore:
    def __init__(self, save_error=None):
        self.job = Job(1, 7, dict(BOT), QUESTIONS, "set-1")
        self.save_error = save_error
        self.saved = None
        self.failed = []
        self.reasons = []

    def start(self, run_id):
        return self.job if run_id == self.job.run_id else None

    def save(self, job, results):
        if self.save_error:
            raise self.save_error
        self.saved = results

    def fail(self, run_id, reason=None):
        self.failed.append(run_id)
        self.reasons.append(reason)


def write(out, name, rows):
    (out / name).write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )


def answer(qid, text, **kw):
    a = {
        "questionId": qid,
        "botName": "fake",
        "botVersion": "v1",
        "question": text,
        "answer": "답",
        "llm": "fake-llm",
        "sources": [],
        "latency_ms": 10,
    }
    a.update(kw)
    return a


def verdict(qid, v="grounded"):
    return {
        "questionId": qid,
        "verdict": v,
        "judge": "rule",
        "score": None,
        "escalated": False,
        "reason": "r",
        "evidenceChunkId": None,
        "flags": [],
        "checks": {},
    }


def fake_engine(answers, verdicts, stopped=None, seen=None):
    def run(bot, questions, out, *, question_set):
        if seen is not None:
            seen.update(bot=bot, questions=questions, question_set=question_set)
        write(out, "answers.jsonl", answers)
        write(out, "verdicts.jsonl", verdicts)
        return {"stopped": stopped}

    return run


def test_done_saves_turns_and_verdicts(tmp_path):
    store, seen = FakeStore(), {}
    run = fake_engine(
        [
            answer(
                "q1",
                "신청 기한은 며칠인가요?",
                sources=[{"source": "안내.pdf", "page": 3, "chunk_id": "c1"}],
            ),
            answer("q2", "수수료는 얼마인가요?", llm=None),
        ],
        [verdict("q1"), verdict("q2", "partial")],
        seen=seen,
    )
    assert evaluation.evaluate(1, store, run, workdir=tmp_path) == "done"

    # 엔진에 넘긴 모양
    assert seen["bot"] == {"name": "fake", "version": "v1", "url": "http://bot/chat"}
    assert [x["id"] for x in seen["questions"]] == ["q1", "q2", "q3"]
    assert seen["question_set"] == "set-1"

    r = store.saved
    assert r.status == "done" and r.llm == "fake-llm"
    assert [t.question_id for t in r.turns] == [11, 12]
    assert r.turns[0].turn["attempt"] == 1 and r.turns[0].turn["seq"] == 1
    assert r.turns[0].sources[0]["bot_chunk_ref"] == "c1"
    assert [(qid, v["verdict"]) for qid, v in r.verdicts] == [
        (11, "grounded"),
        (12, "partial"),
    ]
    assert store.failed == []
    assert list(tmp_path.iterdir()) == []  # 임시 폴더는 지워짐


def test_ignores_other_bot_and_unknown_questions(tmp_path):
    store = FakeStore()
    run = fake_engine(
        [
            answer("q1", "t"),
            answer("q9", "모르는 질문"),
            answer("q2", "t", botName="other"),
        ],
        [verdict("q1"), verdict("q2"), verdict("q9")],
    )
    evaluation.evaluate(1, store, run, workdir=tmp_path)
    assert [t.question_id for t in store.saved.turns] == [11]
    assert [qid for qid, _ in store.saved.verdicts] == [11]


def test_no_answer_at_all_is_failed_but_saved(tmp_path):
    store = FakeStore()
    run = fake_engine(
        [answer("q1", "t", answer=None, error="봇이 500을 돌려줌")],
        [verdict("q1", "missed")],
    )
    assert evaluation.evaluate(1, store, run, workdir=tmp_path) == "failed"
    assert store.saved.status == "failed"
    assert store.saved.turns[0].turn["error"] == "봇이 500을 돌려줌"


def test_stopped_midway_is_failed(tmp_path):
    store = FakeStore()
    run = fake_engine([answer("q1", "t")], [verdict("q1")], stopped="fatal: 401")
    assert evaluation.evaluate(1, store, run, workdir=tmp_path) == "failed"
    assert len(store.saved.turns) == 1


def test_engine_error_marks_failed_without_leaking(tmp_path, caplog):
    store = FakeStore()

    def boom(*a, **k):
        raise OSError("connect to secret-host:25432 failed")

    assert evaluation.evaluate(1, store, boom, workdir=tmp_path) == "failed"
    assert store.failed == [1] and store.saved is None
    assert store.reasons == ["error: OSError"]
    assert "secret-host" not in caplog.text
    assert "OSError" in caplog.text


def test_bot_without_endpoint_fails(tmp_path):
    store = FakeStore()
    store.job.bot["endpoint"] = None
    called = []

    def run(*a, **k):
        called.append(1)

    assert evaluation.evaluate(1, store, run, workdir=tmp_path) == "failed"
    assert called == [] and store.failed == [1]
    assert store.reasons == ["bot_not_connectable"]


def test_bot_env_not_allowed_fails_before_engine(tmp_path, monkeypatch, caplog):
    """큐에 들어간 뒤 봇 설정이 바뀌었어도 작업자가 엔진 전에 막는다 (서버 .env 키 새는 것 방지)."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    store = FakeStore()
    store.job.bot["config"] = {"headers": {"Authorization": "Bearer ${OPENAI_API_KEY}"}}
    called = []

    def run(*a, **k):
        called.append(1)

    assert evaluation.evaluate(1, store, run, workdir=tmp_path) == "failed"
    assert called == []
    assert store.failed == [1] and store.reasons == ["bot_config_env_not_allowed"]
    assert "sk-secret-value" not in caplog.text


def test_bot_env_allowed_prefix_runs(tmp_path):
    store = FakeStore()
    store.job.bot["config"] = {"headers": {"Authorization": "Bearer ${BOT_KEY}"}}
    seen = {}
    run = fake_engine([answer("q1", "t")], [verdict("q1")], seen=seen)
    assert evaluation.evaluate(1, store, run, workdir=tmp_path) == "done"
    assert seen["bot"]["headers"] == {"Authorization": "Bearer ${BOT_KEY}"}


def test_save_error_marks_failed(tmp_path):
    store = FakeStore(save_error=RuntimeError("db"))
    run = fake_engine([answer("q1", "t")], [verdict("q1")])
    assert evaluation.evaluate(1, store, run, workdir=tmp_path) == "failed"
    assert store.failed == [1]


def test_not_queued_run_is_skipped(tmp_path):
    store = FakeStore()
    assert evaluation.evaluate(99, store, fake_engine([], []), workdir=tmp_path) is None
    assert store.saved is None and store.failed == []


def test_real_engine_with_fake_bot(tmp_path, monkeypatch):
    """DB 질문 줄 → 진짜 엔진(묻기 · m0 채점) → DB 줄. 봇 HTTP 호출만 가짜."""
    engine._load()  # agent/를 import 경로에 넣는다
    import connect.run_ask

    replies = {
        "신청 기한은 며칠인가요?": {
            "answer": "신청 기한은 30일입니다.",
            "llm": "fake-llm",
            "sources": [{"source": "안내.pdf", "page": 3, "chunk_id": "c1"}],
        },
        "수수료는 얼마인가요?": {
            "answer": "수수료는 9,000원이에요.",
            "llm": "fake-llm",
            "sources": [],
        },
        "주차장은 몇 층인가요?": {
            "answer": "자료에 없는 내용입니다.",
            "llm": "fake-llm",
            "sources": [],
        },
    }

    def fake_ask(bot, text, sleep=None):
        return {**replies[text], "latency_ms": 5, "attempts": 1}

    monkeypatch.setattr(connect.run_ask, "ask", fake_ask)
    store = FakeStore()
    assert (
        evaluation.evaluate(1, store, engine.run_pipeline, workdir=tmp_path) == "done"
    )

    r = store.saved
    assert r.llm == "fake-llm"
    assert [t.question_id for t in r.turns] == [11, 12, 13]
    assert r.turns[0].turn["latency_ms"] == 5
    assert r.turns[0].sources[0]["bot_chunk_ref"] == "c1"
    got = dict(r.verdicts)
    assert got[11]["verdict"] == "grounded"
    assert got[11]["detail"]["bot_evidence_chunk_id"] == "c1"
    assert got[11]["evidence_chunk_id"] is None
    assert got[12]["verdict"] in ("contradiction", "hallucination")
    assert got[13]["verdict"] == "unknown_ok"
