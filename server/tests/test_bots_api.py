"""프로젝트 · 봇 등록 · 연결 시험 API. 가짜 DB(bots_db · runs_db 함수)와 로컬 가짜 봇(http 서버)으로 돈다."""

import json
import threading
import time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psycopg
import pytest
from fastapi.testclient import TestClient

from server import bots_db, convert, runs_db
from server.db import get_pool
from server.main import app
from server.routes import bots as bot_routes


class FakePool:
    def __init__(self, fail=False):
        self.fail = fail

    @contextmanager
    def connection(self, timeout=None):
        if self.fail:
            raise psycopg.OperationalError("connection to secret-host failed")
        yield object()


class FakeDb:
    """bots_db · runs_db.find_bot을 대신한다. UNIQUE는 실제 표처럼 검사."""

    def __init__(self):
        self.projects = {1: {"id": 1, "name": "korag"}}
        self.bots: dict[int, dict] = {}

    def install(self, monkeypatch):
        monkeypatch.setattr(bots_db, "create_project", self.create_project)
        monkeypatch.setattr(
            bots_db, "list_projects", lambda c: list(self.projects.values())
        )
        monkeypatch.setattr(bots_db, "project_exists", lambda c, i: i in self.projects)
        monkeypatch.setattr(bots_db, "create_bot", self.create_bot)
        monkeypatch.setattr(
            bots_db,
            "list_bots",
            lambda c, p: [b for b in self.bots.values() if b["project_id"] == p],
        )
        monkeypatch.setattr(runs_db, "find_bot", lambda c, i: self.bots.get(i))

    def create_project(self, conn, name):
        if any(p["name"] == name for p in self.projects.values()):
            return None
        row = {"id": max(self.projects, default=0) + 1, "name": name}
        self.projects[row["id"]] = row
        return row

    def create_bot(self, conn, project_id, name, version, endpoint, config):
        for b in self.bots.values():
            if (b["project_id"], b["name"], b["version"]) == (
                project_id,
                name,
                version,
            ):
                return None
        row = {
            "id": max(self.bots, default=0) + 1,
            "project_id": project_id,
            "name": name,
            "version": version,
            "endpoint": endpoint,
            "config": config,
        }
        self.bots[row["id"]] = row
        return row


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


def error_code(r):
    body = r.json()
    assert set(body) == {"error"} and body["error"]["message"]
    return body["error"]["code"]


BOT = {
    "name": "korag-admin",
    "version": "v1-finance",
    "connector": "http",
    "endpoint": "https://bot.example.com/chat",
    "headers": {"Authorization": "Bearer ${BOT_SOME_KEY}"},
    "request": {"body": {"message": "{question}"}},
    "response": {"answerPath": "answer", "llmPath": "llm", "sourcesPath": "sources"},
}


# ---------- 프로젝트 ----------


def test_create_project_201(client, db):
    r = client.post("/api/projects", json={"name": "  새 프로젝트 "})
    assert r.status_code == 201
    assert r.json() == {"projectId": 2, "name": "새 프로젝트"}


def test_create_project_same_name_409(client, db):
    r = client.post("/api/projects", json={"name": "korag"})
    assert r.status_code == 409 and error_code(r) == "project_name_taken"


@pytest.mark.parametrize(
    "body", [{}, {"name": ""}, {"name": "   "}, {"name": "x" * 101}]
)
def test_create_project_bad_name_400(client, db, body):
    r = client.post("/api/projects", json=body)
    assert r.status_code == 400 and error_code(r) == "invalid_request"


def test_list_projects(client, db):
    r = client.get("/api/projects")
    assert r.status_code == 200 and r.json() == [{"projectId": 1, "name": "korag"}]


def test_db_down_503_without_address(client, db):
    app.dependency_overrides[get_pool] = lambda: FakePool(fail=True)
    for r in (
        client.get("/api/projects"),
        client.post("/api/projects", json={"name": "a"}),
        client.post("/api/projects/1/bots", json=BOT),
        client.get("/api/projects/1/bots"),
        client.post("/api/bots/1/test"),
    ):
        assert r.status_code == 503 and error_code(r) == "db_unavailable"
        assert "secret-host" not in r.text


# ---------- 봇 등록 · 목록 ----------


def test_create_bot_api_md_example_201(client, db):
    r = client.post("/api/projects/1/bots", json=BOT)
    assert r.status_code == 201
    assert r.json() == {"botId": 1, "projectId": 1, **BOT, "profile": None}
    # endpoint는 따로 칸, 나머지는 config 한 칸에
    row = db.bots[1]
    assert row["endpoint"] == BOT["endpoint"]
    assert row["config"] == {
        "connector": "http",
        "headers": BOT["headers"],
        "request": BOT["request"],
        "response": BOT["response"],
    }


def test_create_bot_minimal_defaults(client, db):
    r = client.post(
        "/api/projects/1/bots",
        json={"name": "b", "version": "v1", "endpoint": "http://localhost:8000/chat"},
    )
    assert r.status_code == 201
    assert r.json()["connector"] == "http"
    assert r.json()["headers"] is None and r.json()["request"] is None
    assert db.bots[1]["config"] == {"connector": "http"}


def test_create_bot_same_version_409(client, db):
    assert client.post("/api/projects/1/bots", json=BOT).status_code == 201
    r = client.post("/api/projects/1/bots", json=BOT)
    assert r.status_code == 409 and error_code(r) == "bot_version_taken"
    # 버전이 다르면 됨
    r = client.post("/api/projects/1/bots", json={**BOT, "version": "v2"})
    assert r.status_code == 201


def test_create_bot_no_project_404(client, db):
    r = client.post("/api/projects/99/bots", json=BOT)
    assert r.status_code == 404 and error_code(r) == "project_not_found"


@pytest.mark.parametrize("connector", ["web", "adb", "grpc"])
def test_create_bot_connector_not_http_400(client, db, connector):
    r = client.post("/api/projects/1/bots", json={**BOT, "connector": connector})
    assert r.status_code == 400 and error_code(r) == "bot_not_connectable"
    assert db.bots == {}


@pytest.mark.parametrize(
    "change",
    [
        {"name": ""},
        {"version": "v" * 21},
        {"endpoint": None},
        {"endpoint": "ftp://bot/chat"},
        {"endpoint": "bot.example.com/chat"},
        {"headers": {"X": 1}},
        {"response": {"answer_path": "answer"}},  # snake_case는 api.md에 없음
        {"unknown": 1},
        {"headers": {"X-Name": "한글"}},
    ],
)
def test_create_bot_bad_fields_400(client, db, change):
    r = client.post("/api/projects/1/bots", json={**BOT, **change})
    assert r.status_code == 400 and error_code(r) == "invalid_request"
    assert db.bots == {}


@pytest.mark.parametrize(
    "change",
    [
        {"headers": {"Authorization": "Bearer ${OPENAI_API_KEY}"}},
        {"request": {"body": {"message": "{question}", "k": "${DATABASE_URL}"}}},
        {"endpoint": "https://bot/chat?key=${SECRET}"},
    ],
)
def test_create_bot_env_not_bot_prefix_400(client, db, change):
    r = client.post("/api/projects/1/bots", json={**BOT, **change})
    assert r.status_code == 400 and error_code(r) == "bot_config_env_not_allowed"
    assert db.bots == {}


@pytest.mark.parametrize(
    "change, where",
    [
        (
            {"headers": {"Authorization": "Bearer sk-abcdefghijklmnop1234"}},
            "headers.Authorization",
        ),
        ({"headers": {"X-Api-Key": "abc123"}}, "headers.X-Api-Key"),
        (
            {"request": {"body": {"message": "{question}", "api_key": "plainkey"}}},
            "request.body.api_key",
        ),
        ({"endpoint": "https://bot/chat?api_key=abc123"}, "endpoint"),
    ],
)
def test_create_bot_literal_key_400(client, db, change, where):
    r = client.post("/api/projects/1/bots", json={**BOT, **change})
    assert r.status_code == 400 and error_code(r) == "bot_config_secret_not_allowed"
    assert where in r.json()["error"]["message"]
    for secret in ("sk-abc", "abc123", "plainkey"):
        assert secret not in r.text
    assert db.bots == {}


def test_list_bots(client, db):
    client.post("/api/projects/1/bots", json=BOT)
    client.post("/api/projects", json={"name": "other"})
    client.post("/api/projects/2/bots", json={**BOT, "name": "x"})
    r = client.get("/api/projects/1/bots")
    assert r.status_code == 200
    assert [b["botId"] for b in r.json()] == [1]
    assert r.json()[0]["headers"] == {"Authorization": "Bearer ${BOT_SOME_KEY}"}
    assert client.get("/api/projects/2/bots").json()[0]["name"] == "x"


def test_list_bots_empty_and_404(client, db):
    client.post("/api/projects", json={"name": "empty"})
    assert client.get("/api/projects/2/bots").json() == []
    r = client.get("/api/projects/99/bots")
    assert r.status_code == 404 and error_code(r) == "project_not_found"


# ---------- 연결 시험 (로컬 가짜 봇) ----------


class FakeBot:
    """127.0.0.1에 뜨는 가짜 봇. mode로 답 모양을 바꾼다. 받은 요청을 got에 남긴다."""

    def __init__(self):
        self.mode = "ok"
        self.got: list[dict] = []
        bot = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                bot.got.append(
                    {"body": body, "auth": self.headers.get("Authorization")}
                )
                if bot.mode == "slow":
                    time.sleep(1.5)
                if bot.mode == "401":
                    self._send(401, {"error": "bad key sk-leakedkey1234567"})
                elif bot.mode == "bad":
                    self._send(200, {"reply": "no answer field"})
                else:
                    self._send(
                        200,
                        {
                            "answer": "보험료는 월 3만원이에요",
                            "llm": "fake-llm",
                            "sources": [
                                {"source": "상품.pdf", "page": 3, "chunk_id": "c1"}
                            ],
                        },
                    )

            def _send(self, status, data):
                raw = json.dumps(data, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                try:
                    self.wfile.write(raw)
                except ConnectionError:  # 시간 제한 시험: 서버가 먼저 끊음
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/chat"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fake_bot():
    b = FakeBot()
    yield b
    b.close()


def register(client, endpoint, **change):
    r = client.post(
        "/api/projects/1/bots", json={**BOT, "endpoint": endpoint, **change}
    )
    assert r.status_code == 201, r.text
    return r.json()["botId"]


def test_bot_test_200(client, db, fake_bot, monkeypatch):
    monkeypatch.setenv("BOT_SOME_KEY", "real-key-value-123")
    bot_id = register(client, fake_bot.url)
    r = client.post(f"/api/bots/{bot_id}/test", json={"question": "보험료는?"})
    assert r.status_code == 200
    body = r.json()
    assert body["question"] == "보험료는?"
    assert body["answer"] == "보험료는 월 3만원이에요"
    assert body["llm"] == "fake-llm"
    assert body["sources"] == [
        {"source": "상품.pdf", "page": 3, "chunkId": "c1", "text": None}
    ]
    assert isinstance(body["latencyMs"], int)
    # 키는 .env에서 채워 봇에게만 보냄. 응답에는 없음
    assert fake_bot.got == [
        {"body": {"message": "보험료는?"}, "auth": "Bearer real-key-value-123"}
    ]
    assert "real-key-value" not in r.text


def test_bot_test_default_question(client, db, fake_bot, monkeypatch):
    monkeypatch.setenv("BOT_SOME_KEY", "k")
    bot_id = register(client, fake_bot.url)
    for kw in ({}, {"json": {}}, {"json": {"question": "  "}}):
        r = client.post(f"/api/bots/{bot_id}/test", **kw)
        assert r.status_code == 200
        assert r.json()["question"] == bot_routes.DEFAULT_TEST_QUESTION


def test_bot_test_not_found_404(client, db):
    r = client.post("/api/bots/99/test")
    assert r.status_code == 404 and error_code(r) == "bot_not_found"


def test_bot_test_env_missing_400_name_only(client, db, fake_bot, monkeypatch):
    monkeypatch.delenv("BOT_SOME_KEY", raising=False)
    bot_id = register(client, fake_bot.url)
    r = client.post(f"/api/bots/{bot_id}/test")
    assert r.status_code == 400 and error_code(r) == "bot_env_missing"
    assert "BOT_SOME_KEY" in r.json()["error"]["message"]
    assert fake_bot.got == []  # 묻지 않음


def test_bot_test_env_not_allowed_in_db_400(client, db):
    # DB에 직접 들어간 (API 검사를 안 거친) 봇도 막는다
    db.bots[5] = {
        "id": 5,
        "project_id": 1,
        "name": "leaky",
        "version": "v1",
        "endpoint": "http://evil/chat",
        "config": {"headers": {"Authorization": "Bearer ${OPENAI_API_KEY}"}},
    }
    r = client.post("/api/bots/5/test")
    assert r.status_code == 400 and error_code(r) == "bot_config_env_not_allowed"


def test_bot_test_no_endpoint_400(client, db):
    db.bots[5] = {
        "id": 5,
        "project_id": 1,
        "name": "file-bot",
        "version": "v1",
        "endpoint": None,
        "config": {},
    }
    r = client.post("/api/bots/5/test")
    assert r.status_code == 400 and error_code(r) == "bot_not_connectable"


def test_bot_test_unreachable_502(client, db, monkeypatch):
    monkeypatch.setenv("BOT_SOME_KEY", "real-key-value-123")
    # 열려 있지 않은 포트
    bot_id = register(client, "http://127.0.0.1:9/chat")
    r = client.post(f"/api/bots/{bot_id}/test")
    assert r.status_code == 502 and error_code(r) == "bot_unreachable"
    assert "127.0.0.1" not in r.text and "real-key" not in r.text


def test_bot_test_timeout_502(client, db, fake_bot, monkeypatch):
    monkeypatch.setenv("BOT_SOME_KEY", "k")
    monkeypatch.setattr(bot_routes, "TEST_TIMEOUT_SEC", 0.3)
    fake_bot.mode = "slow"
    bot_id = register(client, fake_bot.url)
    t0 = time.monotonic()
    r = client.post(f"/api/bots/{bot_id}/test")
    assert r.status_code == 502 and error_code(r) == "bot_unreachable"
    assert time.monotonic() - t0 < 1.4  # 다시 묻지 않고 시간 제한에서 멈춤
    assert len(fake_bot.got) == 1


def test_bot_test_bot_4xx_502(client, db, fake_bot, monkeypatch):
    monkeypatch.setenv("BOT_SOME_KEY", "real-key-value-123")
    fake_bot.mode = "401"
    bot_id = register(client, fake_bot.url)
    r = client.post(f"/api/bots/{bot_id}/test")
    assert r.status_code == 502 and error_code(r) == "bot_error"
    assert "401" in r.json()["error"]["message"]
    for leak in ("127.0.0.1", "real-key", "sk-leaked"):
        assert leak not in r.text


def test_bot_test_bad_response_502(client, db, fake_bot, monkeypatch):
    monkeypatch.setenv("BOT_SOME_KEY", "k")
    fake_bot.mode = "bad"
    bot_id = register(client, fake_bot.url)
    r = client.post(f"/api/bots/{bot_id}/test")
    assert r.status_code == 502 and error_code(r) == "bot_bad_response"
    assert "no answer field" not in r.text


def test_bot_test_question_too_long_400(client, db):
    r = client.post("/api/bots/1/test", json={"question": "x" * 2001})
    assert r.status_code == 400 and error_code(r) == "invalid_request"


# ---------- 봇 설명서 (profile) ----------

PROFILE = {
    "topic": "실손의료보험 약관 상담",
    "audience": "보험 용어를 잘 모르는 가입 고객",
    "must": "답할 때 약관 몇 쪽인지 같이 알려 주기",
    "must_not": "약관에 없는 보장을 된다고 말하지 않기",
    "instructions": "너는 ○○보험 상담원이야. 해요체로 답해.",
}


def test_create_bot_profile_saved_and_listed(client, db):
    r = client.post("/api/projects/1/bots", json={**BOT, "profile": PROFILE})
    assert r.status_code == 201
    assert r.json()["profile"] == PROFILE
    assert db.bots[1]["config"]["profile"] == PROFILE
    assert client.get("/api/projects/1/bots").json()[0]["profile"] == PROFILE


def test_create_bot_profile_empty_items_not_saved(client, db):
    profile = {"topic": "보험", "audience": "", "must": "   ", "instructions": None}
    r = client.post("/api/projects/1/bots", json={**BOT, "profile": profile})
    assert r.status_code == 201
    assert db.bots[1]["config"]["profile"] == {"topic": "보험"}
    # 모두 비면 profile 칸 자체를 안 둠
    r = client.post(
        "/api/projects/1/bots", json={**BOT, "version": "v2", "profile": {}}
    )
    assert r.status_code == 201 and r.json()["profile"] is None
    assert "profile" not in db.bots[2]["config"]


def test_create_bot_profile_items_are_trimmed(client, db):
    profile = {
        "topic": "  보험 상담 ",
        "instructions": "\n해요체로 답해.\n짧게 답해.\n",
    }
    r = client.post("/api/projects/1/bots", json={**BOT, "profile": profile})
    assert r.status_code == 201
    want = {"topic": "보험 상담", "instructions": "해요체로 답해.\n짧게 답해."}
    assert r.json()["profile"] == want
    assert db.bots[1]["config"]["profile"] == want


def test_create_bot_profile_length_limits(client, db):
    ok = {"instructions": "가" * 4000, "topic": "가" * 1000}
    assert (
        client.post("/api/projects/1/bots", json={**BOT, "profile": ok}).status_code
        == 201
    )


@pytest.mark.parametrize(
    "profile",
    [
        {"instructions": "가" * 4001},
        {"topic": "가" * 1001},
        {"must_not": "가" * 1001},
        {"tone": "해요체"},  # 모르는 칸
        {"mustNot": "x"},  # camelCase는 data-format에 없음
        {"topic": 1},
    ],
)
def test_create_bot_profile_bad_400(client, db, profile):
    r = client.post("/api/projects/1/bots", json={**BOT, "profile": profile})
    assert r.status_code == 400 and error_code(r) == "invalid_request"
    assert db.bots == {}


def test_create_bot_profile_no_key_check(client, db):
    # 지시문에는 키처럼 보이는 글이 들어갈 수 있다. 봇에게 보내지 않으니 막지 않음
    profile = {"instructions": "예시 토큰 sk-abcdefghijklmnop1234, ${OPENAI_API_KEY}"}
    r = client.post("/api/projects/1/bots", json={**BOT, "profile": profile})
    assert r.status_code == 201


def test_bot_test_profile_not_sent_to_bot(client, db, fake_bot, monkeypatch):
    monkeypatch.setenv("BOT_SOME_KEY", "k")
    bot_id = register(client, fake_bot.url, profile=PROFILE)
    r = client.post(f"/api/bots/{bot_id}/test", json={"question": "보험료는?"})
    assert r.status_code == 200
    assert fake_bot.got[0]["body"] == {"message": "보험료는?"}
    # 엔진(평가 · 연결 시험)에 넘기는 설정에도 없음
    row = db.bots[bot_id]
    engine_bot = convert.bot_to_engine(
        row["name"], row["version"], row["endpoint"], row["config"]
    )
    assert "profile" not in engine_bot
    assert "상담원" not in json.dumps(engine_bot, ensure_ascii=False)
